#!/usr/bin/env python3
"""A closed loop of one CarpatSat run on this machine, without Renode.

    flight.py --seeds 1-40 --level 1|2 [--patch trusted/mutations/NAME.patch] [--out DIR]

The bus side is the twin (cs_twin.Twin), the ground side sends the plan's commands on the radio
node's triggers, and the computer is the C of the given files and the reference, compiled with gcc
against the stand-in for Zephyr and stepped every 50 ms. Each flight writes bus.log, radio.log and
plan.json in the formats of docs/TRUSTED.md, and trusted/tools/check_run.py judges them.

At level 2 the power cuts are flown with the hook of the Renode run (trusted/tools/cs_hook.py) behind
a stand-in monitor: the MRAM of the computer is kept as it was when the ACK had arrived, the hook
damages it, and 300 ms later a freshly loaded library starts, its __noinit RAM filled with 0xA5.

Time is in whole milliseconds, frames take none and interrupts do not exist: this checks the rules,
not the timing of a real node.
"""
from __future__ import annotations

import argparse
import contextlib
import ctypes
import io
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "tools"), str(HERE)]

import check_run  # noqa: E402
import cs_hook  # noqa: E402
from cs_plan import MRAM, MRAM_CFG_MAGIC, POWER_ON_MS, Plan, draw  # noqa: E402
from cs_twin import Twin  # noqa: E402
from fake_monitor import FakeMonitor  # noqa: E402

GIVEN = ROOT / "trusted" / "given"
REFERENCE = ROOT / "reference" / "firmware"
REFERENCE2 = ROOT / "reference" / "level2"
MODULES = ("ccsds.c", "telecommand.c", "modes.c", "housekeeping.c")
LEVEL2_MODULES = ("planner.c", "record.c", "fault.c")   # given at level 1, the computer's at level 2
LOOP_MS = 50
FRAME_GAP_MS = 2
REPEAT_DELAY_MS = 150
CUT_ACK_TIMEOUT_MS, HOLD_MS = 350, 300          # as in trusted/node/radio
REPLAY_DELAY_MS, NEXT_DELAY_MS = 2500, 3200
MRAM_SIZE = 0x2000


def build(out_dir: Path, patch: Path | None = None, level: int = 1) -> Path:
    """Compile the computer into a shared library, with a one-line change if `patch` says so. At
    level 2 the reference's own planner.c, record.c and fault.c replace the given ones."""
    tree = out_dir / "patched"
    shutil.copytree(REFERENCE / "src", tree / "src")
    if level == 2:
        shutil.copytree(REFERENCE2 / "src", tree / "src", dirs_exist_ok=True)
    if patch is not None:
        subprocess.run(["patch", "-s", "-p1", "-d", str(tree), "-i", str(patch.resolve())], check=True)
    given = [p for p in sorted((GIVEN / "src").glob("*.c")) if level == 1 or p.name not in LEVEL2_MODULES]
    modules = MODULES + (LEVEL2_MODULES if level == 2 else ())
    lib = out_dir / "obc.so"
    subprocess.run(
        ["gcc", "-std=gnu11", "-O1", "-Wall", "-Werror", "-fsanitize=undefined",
         "-fno-sanitize-recover", "-shared", "-fPIC",
         "-I", str(ROOT / "tests/host/include"), "-I", str(GIVEN / "include"), "-I", str(HERE),
         "-include", str(HERE / "host.h"), "-DOBC_MRAM_BASE=((uintptr_t)host_mram)",
         "-Dmain=obc_target_main", *map(str, given),
         *(str(tree / "src" / name) for name in modules), str(HERE / "host.c"), "-o", str(lib)],
        check=True)
    return lib


def first_mram(plan: Plan) -> bytes:
    """The MRAM before the first boot: the configuration page and nothing else."""
    config = struct.pack("<I16sIHH", MRAM_CFG_MAGIC, plan.key, plan.last_counter, plan.last_seq, 0)
    return config.ljust(MRAM_SIZE, b"\0")


class Computer:
    """The compiled computer from one power-on to the next cut: a copy of the library of its own, so
    that its statics start afresh. `boot_ms` is when the power came, on the clock of the bench; the
    computer's own clock starts there."""

    def __init__(self, lib: Path, mram: bytes, own_copy: Path, boot_ms: int = 0):
        shutil.copyfile(lib, own_copy)
        self.c = ctypes.CDLL(str(own_copy))
        self.c.host_set_time.argtypes = [ctypes.c_int64]
        self.c.host_mram_at.argtypes = [ctypes.c_int64, ctypes.c_char_p]
        self.c.host_rx.argtypes = [ctypes.c_uint32, ctypes.c_char_p]
        self.c.obc_step.argtypes = [ctypes.c_uint32]
        self.boot_ms = boot_ms
        self.started = False
        self.c.host_ram_fill()
        ctypes.memmove((ctypes.c_uint8 * MRAM_SIZE).in_dll(self.c, "host_mram"), mram, MRAM_SIZE)

    def mram_at(self, t_ms: int) -> bytes:
        out = ctypes.create_string_buffer(MRAM_SIZE)
        self.c.host_mram_at(t_ms - self.boot_ms, out)
        return out.raw

    def run(self, t_ms: int) -> list[tuple[int, int, bytes]]:
        """What happens at t_ms of the bench: the start of main, then a pass of the loop every
        LOOP_MS; the frames sent, with their times."""
        since = t_ms - self.boot_ms - POWER_ON_MS
        if since < 0 or since % LOOP_MS:
            return []
        if not self.started:
            self.started = True
            self.c.host_set_time(POWER_ON_MS)
            self.c.obc_init()
        return [(at + self.boot_ms, can_id, data) for at, can_id, data in self.step(t_ms - self.boot_ms)]

    def receive(self, can_id: int, data: bytes) -> None:
        self.c.host_rx(can_id, data)

    def step(self, t_ms: int) -> list[tuple[int, int, bytes]]:
        """One pass of the main loop; the frames it sent, with their times."""
        self.c.host_set_time(t_ms)
        self.c.obc_step(t_ms)
        ms, can_id, data = ctypes.c_int64(), ctypes.c_uint32(), ctypes.create_string_buffer(8)
        frames = []
        while self.c.host_tx(ctypes.byref(ms), ctypes.byref(can_id), data):
            frames.append((ms.value, can_id.value, data.raw))
        return frames


class Ground:
    """The radio node: its triggers, its command frames and its log of the telemetry."""

    def __init__(self, plan: Plan):
        self.plan = plan
        self.log = [f"{POWER_ON_MS} BOOT node=radio seed={plan.seed} level={plan.level}"]
        self.sent: set[int] = set()
        self.busy_until = POWER_ON_MS
        self.seen = {"soc_545": False, "soc_550": False}
        self.refuse_sent: int | None = None
        self.frames: list[tuple[int, int, bytes]] = []     # on their way to the computer
        self.rx_frames = 0
        self._msg_id = 0
        self._tlm: tuple[int, int, int, dict[int, bytes]] | None = None
        self.pending_cut: tuple[int, int, int] | None = None      # number, counter, sent at
        self.cut_ans: dict[int, int] = {}
        self.marks: list[str] = []                  # ANS and REL lines the hook has not seen
        self._release: tuple[int, str] | None = None

    def _cut(self, t: int) -> None:
        n = self.pending_cut[0]
        self.pending_cut = None
        self.cut_ans[n] = t
        self.marks.append(f"ANS n={n} t={t} bad=0")
        self._release = (t + HOLD_MS, f"REL n={n} t={t + HOLD_MS} dt={HOLD_MS}")
        self.busy_until = max(self.busy_until, t + HOLD_MS)       # the node sleeps until then

    def tick(self, t: int) -> list[str]:
        """The ANS and REL lines due at t."""
        if self.pending_cut and t >= self.pending_cut[2] + CUT_ACK_TIMEOUT_MS:
            self._cut(t)
        if self._release and t >= self._release[0]:
            self.marks.append(self._release[1])
            self._release = None
        marks, self.marks = self.marks, []
        return marks

    def hear_eps(self, data: bytes) -> None:
        for name, value in (("soc_545", 109), ("soc_550", 110)):
            self.seen[name] |= data[0] == value

    def _ready(self, cmd, t: int) -> bool:
        if cmd.trigger == "":
            return cmd.time_ms <= min(t, self.plan.end_ms)
        if cmd.trigger in self.seen:
            return self.seen[cmd.trigger]
        if cmd.trigger == "after_refuse":
            return self.refuse_sent is not None and t >= self.refuse_sent + REPEAT_DELAY_MS
        cut = 1 if cmd.trigger.startswith("cut1") else 2
        delay = REPLAY_DELAY_MS if cmd.trigger.endswith("replay") else NEXT_DELAY_MS
        return cut in self.cut_ans and t >= self.cut_ans[cut] + delay

    def send(self, t: int) -> None:
        if t < self.busy_until:
            return
        for cmd in self.plan.commands:
            if cmd.index in self.sent or not self._ready(cmd, t):
                continue
            self.sent.add(cmd.index)
            self.log.append(f"{t} CMD n={cmd.index} t={t} counter={cmd.counter} opcode={cmd.opcode} "
                            f"arg={cmd.arg} expect={cmd.expect} cut={cmd.cut} data={cmd.data}")
            data = bytes.fromhex(cmd.data)
            mid = self._msg_id = (self._msg_id + 1) & 0xFF
            self.frames.append((t, 0x300, bytes([mid, 20, 4, 0xA5, 0x5A, 0, 0, 0])))
            for j in range(4):
                self.frames.append((t + (j + 1) * FRAME_GAP_MS, 0x301,
                                    bytes([mid, j]) + data[5 * j:5 * j + 5] + b"\x5a"))
            self.busy_until = t + 5 * FRAME_GAP_MS
            if cmd.trigger == "soc_545":
                self.refuse_sent = self.busy_until
            if cmd.cut:
                self.pending_cut = (cmd.cut, cmd.counter, self.busy_until)
            return

    def receive(self, t: int, can_id: int, d: bytes) -> None:
        self.log.append(f"{t} RX id=0x{can_id:03x} dlc=8 data={d.hex()}")
        self.rx_frames += 1
        if can_id == 0x310:
            if d[3] == 0xA5 and d[4] == 0x5A and 1 <= d[1] <= 20 and 1 <= d[2] <= 4:
                self._tlm = (d[0], d[1], d[2], {})
            return
        if self._tlm is None or d[7] != 0x5A or d[0] != self._tlm[0] or d[1] >= self._tlm[2]:
            return
        _, length, count, parts = self._tlm
        parts[d[1]] = d[2:7]
        if len(parts) < count:
            return
        self._tlm = None
        p = b"".join(parts[i] for i in range(count))[:length]
        self.log.append(f"{t} TELEM len={length} data={p.hex()}")
        if length >= 12 and p[6] == 1:
            counter = int.from_bytes(p[7:11], "big")
            self.log.append(f"{t} ACK counter={counter} code={p[11]}")
            if self.pending_cut and counter == self.pending_cut[1] and p[11] == 0:
                self._cut(t)
        elif length >= 17 and p[6] == 2:
            self.log.append(f"{t} HK mode={p[7]} soc={p[8]} rate={int.from_bytes(p[9:11], 'big')} "
                            f"sw={p[11]} sun={p[12]} last_counter={int.from_bytes(p[13:17], 'big')}")


def bus_report(t: int, kind: str, value, counter: int) -> tuple[str, int, bytes] | None:
    """The log line of one thing the bus node does, and the CAN frame it sends."""
    if kind == "EVT":
        return f"{t} EVT name={value}", 0, b""
    if kind == "EPS":
        r = value
        pay_w, arr_w = round(r.payload_w * 10), round(r.array_w * 10)
        flags = int(r.sun) | r.adcs << 1 | r.heater << 2 | r.payload << 3
        line = (f"{t} EPS id=0x100 soc_mp={round(r.soc * 1000)} rep_u8={r.soc_u8} sun={int(r.sun)} "
                f"adcs={int(r.adcs)} heater={int(r.heater)} payload={int(r.payload)} pay_w={pay_w} "
                f"arr_w={arr_w} load_mw={round(r.load_w * 1000)}")
        return line, 0x100, bytes([r.soc_u8, flags, pay_w, arr_w, 0, 0, 0, 0])
    if kind == "ORB":
        entry, exit_ = value
        return (f"{t} ORB id=0x101 entry_ds={entry} exit_ds={exit_}", 0x101,
                struct.pack("<HH4x", entry, exit_))
    return (f"{t} RATE id=0x110 rate_x100={value} cnt={counter & 0xFF}", 0x110,
            struct.pack("<HB5x", value, counter & 0xFF))


class Board:
    """The computer's machine: powered or cut. It is what the stand-in monitor acts on."""

    def __init__(self, lib: Path, plan: Plan, tmp: Path):
        self.lib, self.tmp, self.copies = lib, tmp, 0
        self.ram = {cs_hook.RAM_WORD: cs_hook.RAM_FILL, cs_hook.RAM_WORD2: cs_hook.RAM_FILL}
        self.mram = bytearray(first_mram(plan))     # while the power is off
        self.now = 0
        self.computer: Computer | None = None
        self.monitor = FakeMonitor(self.read, self.write, self.reset)
        self.power_on(0)

    def power_on(self, boot_ms: int) -> None:
        self.copies += 1
        self.computer = Computer(self.lib, bytes(self.mram), self.tmp / f"obc-{self.copies}.so", boot_ms)

    def reset(self) -> None:
        self.mram[:] = self.computer.mram_at(self.now)
        self.computer = None
        self.ram[cs_hook.RAM_WORD] = cs_hook.RAM_FILL
        self.ram[cs_hook.RAM_WORD2] = cs_hook.RAM_FILL

    def read(self, addr: int) -> int:
        if addr >= MRAM["cfg"]:
            return int.from_bytes(self.mram[addr - MRAM["cfg"]:addr - MRAM["cfg"] + 4], "little")
        return self.ram.get(addr, 0)

    def write(self, addr: int, value: int) -> None:
        if addr >= MRAM["cfg"]:
            self.mram[addr - MRAM["cfg"]:addr - MRAM["cfg"] + 4] = value.to_bytes(4, "little")
        else:
            self.ram[addr] = value

    def receive(self, can_id: int, data: bytes) -> None:
        if self.computer:
            self.computer.receive(can_id, data)


def fly(seed: int, lib: Path, out: Path, level: int = 1) -> None:
    """Fly one seed and write its logs into `out`."""
    plan = draw(seed, level)
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan.to_dict()) + "\n", encoding="utf-8")
    (out / "driver.log").write_text("", encoding="utf-8")
    twin, ground = Twin(plan), Ground(plan)
    bus = [f"{POWER_ON_MS} BOOT node=bus seed={seed} level={level}"]
    from_obc: list[tuple[int, int, bytes]] = []
    rate_count = 0
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        board = Board(lib, plan, Path(tmp))
        cs_hook.start(board.monitor, {f["cut"]: (f["which"], f["bit"]) for f in plan.flips},
                      {"A": MRAM["copy_a"], "B": MRAM["copy_b"]}, str(out / "driver.log"))
        for t in range(POWER_ON_MS, plan.end_ms):
            board.now = t
            for kind, value in twin.step(t):
                line, can_id, data = bus_report(t, kind, value, rate_count)
                rate_count += kind == "RATE"
                bus.append(line)
                if can_id:
                    board.receive(can_id, data)
                if can_id == 0x100:
                    ground.hear_eps(data)
            ground.send(t)
            while ground.frames and ground.frames[0][0] <= t:
                board.receive(*ground.frames.pop(0)[1:])
            if board.computer:
                from_obc += board.computer.run(t)
            while from_obc and from_obc[0][0] <= t:
                _, can_id, data = from_obc.pop(0)
                bus.append(f"{t} RX id=0x{can_id:03x} dlc=8 data={data.hex()}")
                if can_id == 0x200:
                    twin.switch(t, data[0] & 7)
                elif can_id in (0x310, 0x311):
                    ground.receive(t, can_id, data)
                if ground.pending_cut is None and ground.marks:
                    break                       # the cut: nothing more leaves the computer
            for mark in ground.tick(t):
                cs_hook.hook_line(mark)
                if mark.startswith("ANS"):
                    from_obc.clear()
                else:
                    board.power_on(t)
        if level == 2:
            cs_hook.finish()
    bus.append(f"{plan.end_ms} EVT name={'end' if level == 2 else 'level_1_end'}")
    bus.append(f"{plan.end_ms} END txerr=0 rx_bad=0 violation=0 state=0 tec=0 rec=0")
    ground.log.append(f"{plan.end_ms} END txerr=0 rx_bad=0 rx_frames={ground.rx_frames} violation=0 "
                      "state=0 tec=0 rec=0")
    (out / "bus.log").write_text("\n".join(bus) + "\n", encoding="utf-8")
    (out / "radio.log").write_text("\n".join(ground.log) + "\n", encoding="utf-8")


def seed_list(text: str) -> list[int]:
    seeds: list[int] = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        seeds += range(int(a), int(b or a) + 1)
    return seeds


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", default="1", help="e.g. 1-40 or 1,5,9")
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    ap.add_argument("--patch", type=Path, help="a change of the reference (trusted/mutations)")
    ap.add_argument("--out", type=Path, help="keep the logs in OUT/s<seed>")
    args = ap.parse_args(argv)
    seeds = seed_list(args.seeds)
    worst: dict[str, tuple[float, int]] = {}
    failed: dict[str, list[int]] = {}
    passed = 0
    with tempfile.TemporaryDirectory() as tmp:
        lib = build(Path(tmp), args.patch, args.level)
        for seed in seeds:
            out = (args.out or Path(tmp)) / f"s{seed}"
            fly(seed, lib, out, args.level)
            problems, results = check_run.judge(out)
            bad = [rid for rid, r in results.items() if not r.ok]
            for rid, r in results.items():
                if r.worst is not None and (rid not in worst or (
                        r.worst < worst[rid][0] if r.sense == "min" else r.worst > worst[rid][0])):
                    worst[rid] = (r.worst, seed)
                if not r.ok:
                    failed.setdefault(rid, []).append(seed)
            for problem in problems:
                print(f"seed {seed}: RUN FAIL {problem}")
            for rid in bad:
                print(f"seed {seed}: {results[rid].line(rid)}")
            passed += not bad and not problems
    last = 15 if args.level == 2 else 10
    print(f"{passed} of {len(seeds)} seeds pass R1 to R{last}")
    for rid in (f"R{i}" for i in range(1, last + 1)):
        value, seed = worst.get(rid, (None, None))
        note = f"  FAILED on seeds {failed[rid][:8]}" if rid in failed else ""
        print(f"  {rid:3s} worst={'-' if value is None else format(value, 'g')} seed={seed}{note}")
    return 0 if passed == len(seeds) else 1


if __name__ == "__main__":
    raise SystemExit(main())
