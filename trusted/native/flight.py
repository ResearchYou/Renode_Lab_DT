#!/usr/bin/env python3
"""A closed loop of one CarpatSat run on this machine, without Renode.

    flight.py --seeds 1-40 --level 1 [--patch trusted/mutations/NAME.patch] [--out DIR]

The bus side is the twin (cs_twin.Twin), the ground side sends the plan's commands on the radio
node's triggers, and the computer is the C of the given files and the reference, compiled with gcc
against the stand-in for Zephyr and stepped every 50 ms. Each flight writes bus.log, radio.log and
plan.json in the formats of docs/TRUSTED.md, and trusted/tools/check_run.py judges them.

Time is in whole milliseconds, frames take none and interrupts do not exist: this checks the rules,
not the timing of a real node. Level 1 only (the power cuts are not flown here).
"""
from __future__ import annotations

import argparse
import ctypes
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "tools")]

import check_run  # noqa: E402
from cs_plan import MRAM_CFG_MAGIC, POWER_ON_MS, Plan, draw  # noqa: E402
from cs_twin import Twin  # noqa: E402

GIVEN = ROOT / "trusted" / "given"
REFERENCE = ROOT / "reference" / "firmware"
REFERENCE2 = ROOT / "reference" / "level2"
MODULES = ("ccsds.c", "telecommand.c", "modes.c", "housekeeping.c")
LEVEL2_MODULES = ("planner.c", "record.c", "fault.c")   # given at level 1, the computer's at level 2
LOOP_MS = 50
FRAME_GAP_MS = 2
REPEAT_DELAY_MS = 150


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


class Computer:
    """The compiled computer; a copy of the library per flight, so that its statics start afresh."""

    def __init__(self, lib: Path, plan: Plan, own_copy: Path):
        shutil.copyfile(lib, own_copy)
        self.c = ctypes.CDLL(str(own_copy))
        self.c.host_set_time.argtypes = [ctypes.c_int64]
        self.c.host_rx.argtypes = [ctypes.c_uint32, ctypes.c_char_p]
        self.c.obc_step.argtypes = [ctypes.c_uint32]
        config = struct.pack("<I16sIHH", MRAM_CFG_MAGIC, plan.key, plan.last_counter, plan.last_seq, 0)
        mram = (ctypes.c_uint8 * 0x2000).in_dll(self.c, "host_mram")
        ctypes.memmove(mram, config, len(config))
        self.c.host_set_time(POWER_ON_MS)
        self.c.obc_init()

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
        return False                                        # the cuts: level 2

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
            self.log.append(f"{t} ACK counter={int.from_bytes(p[7:11], 'big')} code={p[11]}")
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


def fly(seed: int, lib: Path, out: Path, level: int = 1) -> None:
    """Fly one seed and write its logs into `out`."""
    if level != 1:
        raise ValueError("the native flight knows level 1 only")
    plan = draw(seed, level)
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.json").write_text(json.dumps(plan.to_dict()) + "\n", encoding="utf-8")
    twin, ground = Twin(plan), Ground(plan)
    with tempfile.TemporaryDirectory() as tmp:
        obc = Computer(lib, plan, Path(tmp) / f"obc-{seed}.so")
    bus = [f"{POWER_ON_MS} BOOT node=bus seed={seed} level={level}"]
    from_obc: list[tuple[int, int, bytes]] = []
    rate_count = 0
    for t in range(POWER_ON_MS, plan.end_ms):
        for kind, value in twin.step(t):
            line, can_id, data = bus_report(t, kind, value, rate_count)
            rate_count += kind == "RATE"
            bus.append(line)
            if can_id:
                obc.receive(can_id, data)
            if can_id == 0x100:
                ground.hear_eps(data)
        ground.send(t)
        while ground.frames and ground.frames[0][0] <= t:
            obc.receive(*ground.frames.pop(0)[1:])
        if (t - POWER_ON_MS) % LOOP_MS == 0:
            from_obc += obc.step(t)
        while from_obc and from_obc[0][0] <= t:
            _, can_id, data = from_obc.pop(0)
            bus.append(f"{t} RX id=0x{can_id:03x} dlc=8 data={data.hex()}")
            if can_id == 0x200:
                twin.switch(t, data[0] & 7)
            elif can_id in (0x310, 0x311):
                ground.receive(t, can_id, data)
    bus.append(f"{plan.end_ms} EVT name=level_1_end")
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
    ap.add_argument("--level", type=int, default=1, choices=(1,))
    ap.add_argument("--patch", type=Path, help="a change of the reference (trusted/mutations)")
    ap.add_argument("--out", type=Path, help="keep the logs in OUT/s<seed>")
    args = ap.parse_args(argv)
    seeds = seed_list(args.seeds)
    worst: dict[str, tuple[float, int]] = {}
    failed: dict[str, list[int]] = {}
    passed = 0
    with tempfile.TemporaryDirectory() as tmp:
        lib = build(Path(tmp), args.patch)
        for seed in seeds:
            out = (args.out or Path(tmp)) / f"s{seed}"
            fly(seed, lib, out, args.level)
            problems, results = check_run.judge(out)
            bad = [rid for rid, r in results.items() if not r.ok]
            for rid, r in results.items():
                if r.worst is not None and (rid not in worst or r.worst > worst[rid][0]):
                    worst[rid] = (r.worst, seed)
                if not r.ok:
                    failed.setdefault(rid, []).append(seed)
            for problem in problems:
                print(f"seed {seed}: RUN FAIL {problem}")
            for rid in bad:
                print(f"seed {seed}: {results[rid].line(rid)}")
            passed += not bad and not problems
    print(f"{passed} of {len(seeds)} seeds pass R1 to R10")
    for rid in (f"R{i}" for i in range(1, 11)):
        value, seed = worst.get(rid, (None, None))
        note = f"  FAILED on seeds {failed[rid][:8]}" if rid in failed else ""
        print(f"  {rid:3s} worst={'-' if value is None else format(value, 'g')} seed={seed}{note}")
    return 0 if passed == len(seeds) else 1


if __name__ == "__main__":
    raise SystemExit(main())
