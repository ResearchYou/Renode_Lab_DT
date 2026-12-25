#!/usr/bin/env python3
"""A shift on the host: the drawn stimulus against the gateway modules of a tree, no Renode.

    host_twin.py TREE OUT_DIR --seed N [--level 3]

Writes the logs a Renode run leaves (n0, n1, n3, n4, gw_pt, gw_body, meta.json), so that check_gw.py
judges them. The stimulus comes from the node's own shift.c; the sending rules of node/src/main.c and
the wiring of the reference main.c are repeated here, so mutants of main.c need a Renode run.
Modules are compiled with __arm__ defined: code that is only wrong on the target is wrong here too.
"""
from __future__ import annotations

import argparse
import ctypes
import heapq
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

TRUSTED = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(TRUSTED / "tools"), str(TRUSTED / "common")]

import gen_resc  # noqa: E402
import vg_ref  # noqa: E402
import vg_uds_ref  # noqa: E402

PLAN = ("base_us f1 f1_end f2 f2_end f3 f3_end f6 f6_end f7 f7_end f8 f8_end f9 f9_end f10 f10_end f11a "
        "f11a_end f11b f11b_end f12 f12_end f13 f13_end f5 packv half_packi xor1 xor2 xor3 fc_bs fc_stmin fc_delay "
        "wrong0 wrong1 wrong2 wrong3 extra_writes s3_first f14 f14_end f14_speed f14_packi fc_stmin_us").split()
SECONDS = 30.0
MODULES = ("gw_e2e", "gw_cluster", "gw_doors", "gw_isotp", "gw_uds", "vg_codec")


def compile_tree(tree: Path, out: Path) -> Path:
    lib = out / "gw.so"
    done = subprocess.run(
        ["gcc", "-shared", "-fPIC", "-std=gnu11", "-O1", "-w", "-D__arm__=1", f"-I{tree / 'include'}",
         f"-I{TRUSTED / 'node/src'}", f"-I{TRUSTED / 'common'}", "-o", str(lib),
         str(TRUSTED / "twin/twin_gw.c"), str(TRUSTED / "node/src/shift.c"),
         *(str(tree / f"src/{name}.c") for name in MODULES)], capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr)
    return lib


class Shift:
    def __init__(self, lib: Path, seed: int, level: int, latency_us: int = 60) -> None:
        self.c = ctypes.CDLL(str(lib))
        self.c.vg_plan_init(ctypes.c_uint32(seed))
        self.c.twin_plan.restype = self.c.twin_tx_gap_us.restype = ctypes.c_uint32
        self.p = {name: self.c.twin_plan(i) for i, name in enumerate(PLAN)}
        self.p["half_packi"] = ctypes.c_int32(self.p["half_packi"]).value
        self.seed, self.level, self.latency = seed, level, latency_us
        self.gateway_seed = gen_resc.gateway_seed(seed)
        self.c.twin_init(ctypes.c_uint32(self.gateway_seed))
        self.lines: dict[str, list[tuple[int, str]]] = {k: [] for k in ("n0", "n1", "n3", "n4", "gw_pt", "gw_body")}
        self.events: list[tuple[int, int, str, tuple]] = []
        self.order = 0
        self.last_210 = 0
        self.stimulus()

    # --- logs: t is absolute virtual time; the nodes print it minus the base ---
    def log(self, node: str, t: int, text: str) -> None:
        shown = max(0, t - self.p["base_us"])
        self.lines[node].append((t, f"{node.upper()} {text.replace('@', f't={shown}', 1)}"))

    def frame(self, node: str, t: int, kind: str, fid: int, data: bytes) -> None:
        self.log(node, t, f"{kind} @ id=0x{fid:03x} dlc={len(data)} data={data.hex()}")

    def gateway_sends(self, bus: str, t: int, fid: int, data: bytes) -> None:
        self.lines[f"gw_{bus}"].append((t, f"TAP TX t={t} id=0x{fid:03x} ext=0 rtr=0 dlc={len(data)} data={data.hex()}"))
        for node in ("n0", "n1") if bus == "pt" else ("n3", "n4"):
            self.frame(node, t + 40, "RX", fid, data)

    def at(self, t_ms: float, kind: str, *args: object) -> None:
        self.order += 1
        heapq.heappush(self.events, (int(t_ms * 1000) + self.p["base_us"], self.order, kind, args))

    # --- what n0, n1, n3 and the dongle send (node/src/main.c) ---
    def stimulus(self) -> None:
        p, c = self.p, self.c
        end = int(SECONDS * 1000) + 1

        def profile(t: int) -> tuple[int, int, int]:
            speed, gear, rtd = ctypes.c_uint16(), ctypes.c_uint8(), ctypes.c_uint8()
            c.vg_profile_at(ctypes.c_uint32(t), ctypes.byref(speed), ctypes.byref(gear), ctypes.byref(rtd))
            return speed.value, gear.value, rtd.value

        for fid, sender in (("f1", "n0"), ("f2", "n0"), ("f9", "n0"), ("f10", "n0"), ("f11a", "n0"), ("f11b", "n0"),
                            ("f6", "n1"), ("f7", "n1"), ("f8", "n1"), ("f12", "n1"), ("f13", "n1"), ("f14", "n1"), ("f3", "n4")):
            name = "F" + fid[1:]
            self.at(p[fid], "fault", sender, name, "start")
            self.at(p[f"{fid}_end"], "fault", sender, name, "end")
        self.at(p["f5"], "fault", "n1", "F5", "start")
        t, counter = 200, 0
        while t < end:
            due, t = t, t + 10
            if p["f10"] <= due < p["f10_end"]:
                t = due + 10 if (due - p["f10"]) % 47 == 0 else due + 37
                if t >= p["f10_end"]:
                    t = (t + 9) // 10 * 10
            if p["f1"] <= due < p["f1_end"] or p["f9"] <= due < p["f9"] + 40:
                continue
            speed, gear, rtd = profile(due)
            if p["f14"] <= due < p["f14_end"]:
                speed = p["f14_speed"]
            step, bad = 1, False
            if p["f2"] <= due < p["f2_end"]:
                speed += 4000
                bad = due < p["f2"] + 60
                step = 1 if due <= p["f2"] + 60 else 0
            elif p["f9"] <= due < p["f9_end"]:
                bad = (due - p["f9"] - 40) // 10 % 2 == 1
                speed += 100 if bad else 0
            elif p["f11a"] <= due < p["f11a_end"]:
                step = 2
            elif p["f11b"] <= due < p["f11b_end"]:
                step, speed = 3, speed + 4000
            counter = (counter + step) & 15
            data = bytearray(vg_ref.pack_101(counter, speed, gear, rtd))
            data[7] ^= 0xFF if bad else 0
            self.at(due, "pt", "n0", 0x101, bytes(data))
        c110 = c130 = c1a0 = 0
        for t in range(200, end, 10):
            c110 = (c110 + 1) & 15
            wheel = profile(t)[0] // 5
            data = bytearray(vg_ref.pack_110(c110, wheel, wheel, wheel, wheel))
            if p["f12"] <= t < p["f12"] + 20:
                data[7] ^= 0xFF
            self.at(t, "pt", "n1", 0x110, bytes(data[:7] if p["f12"] + 20 <= t < p["f12_end"] else data))
        for t in range(200, end, 20):
            f8 = p["f8"] <= t < p["f8_end"]
            if not f8 and not p["f13"] < t <= p["f13_end"]:
                c130 = (c130 + (3 if t + 20 == p["f6"] else 1)) & 15
            if p["f13"] <= t < p["f13_end"]:
                data = bytearray(vg_ref.pack_130(c130, 1, 0))
                data[6] = next(b for b in range(256) if vg_ref.e2e_crc8(0x130, bytes(data[:6]) + bytes([b])) == 0)
                self.at(t, "pt", "n1", 0x130, bytes(data[:7]))
                continue
            self.at(t, "pt", "n1", 0x130, vg_ref.pack_130(
                c130, int(f8 or p["f6"] <= t < p["f6_end"]), int(p["f6"] + 200 <= t < p["f6"] + 600)))
        c.vg_packi_x10_at.restype = ctypes.c_int16
        for t in range(200, end, 100):
            c1a0 = (c1a0 + 1) & 15
            soc, packv, packi = c.vg_soc_x2_at(ctypes.c_uint32(t)) & 0xFF, p["packv"], c.vg_packi_x10_at(ctypes.c_uint32(t))
            if t >= 25000:
                soc = 20
            if 24000 <= t < 25000:
                packv, packi = 2500, p["half_packi"]
            if t >= p["f5"]:
                soc, packi = 19, -1800
            if p["f14"] <= t < p["f14_end"]:
                soc, packi = 255, p["f14_packi"] if t < p["f14"] + 300 else -p["f14_packi"]
            f7 = p["f7"] <= t < p["f7_end"]
            data = bytearray(vg_ref.pack_1a0(c1a0, 6 if f7 else soc, packv, packi))
            data[7] ^= 0xFF if f7 else 0
            self.at(t, "pt", "n1", 0x1A0, bytes(data))
            self.at(t, "door", vg_ref.pack_310(c.vg_doors_at(ctypes.c_uint32(t)) & 15))
        fake = vg_ref.f3_fake(self.seed)
        for i, t in enumerate(range(p["f3"], p["f3_end"])):
            self.at(t, "flood", 0x101, vg_ref.pack_101((i + 1) & 15, fake["speed_x100"], fake["gear"], fake["rtd"]))
            self.at(t, "flood", 0x130, vg_ref.pack_130((i + 1) & 15, 1, fake["abs_active"]))
        for i in range(1, int(SECONDS * 2)):
            self.at(i * 500, "alive")
        base = p["base_us"] / 1000
        for t in range(50, int(SECONDS * 1000), 50):  # the gateway's own timers: absolute time
            self.at(t - base, "g300")
        for t in range(100, int(SECONDS * 1000), 100):
            self.at(t - base, "g210")

    def advance(self, until: int) -> None:
        buf = ctypes.create_string_buffer(8)
        while self.events and self.events[0][0] <= until:
            t, _, kind, args = heapq.heappop(self.events)
            if kind == "fault":
                self.log(args[0], t, f"FAULT @ id={args[1]} phase={args[2]}")
            elif kind == "pt":
                sender, fid, data = args
                self.frame(sender, t, "TX", fid, data)
                self.frame("n1" if sender == "n0" else "n0", t + 40, "RX", fid, data)
                self.c.twin_pt(ctypes.c_uint64(t + 50), fid, len(data), data + bytes(8 - len(data)))
            elif kind == "door":
                self.frame("n3", t, "TX", 0x310, args[0])
                self.frame("n4", t + 40, "RX", 0x310, args[0])
                if self.c.twin_door(args[0]):
                    self.send_210(t + 60)
            elif kind == "flood":
                self.frame("n4", t, "TX", *args)
                self.frame("n3", t + 40, "RX", *args)
            elif kind == "alive":
                self.log("n4", t, "ALIVE @")
            elif kind == "g300":
                if self.c.twin_300(ctypes.c_uint64(t + 20), buf) == 0:
                    self.gateway_sends("body", t + 20, 0x300, buf.raw)
            elif kind == "g210":
                self.send_210(t + 20)

    def send_210(self, t: int) -> None:
        buf = ctypes.create_string_buffer(8)
        t = self.last_210 = max(t, self.last_210 + 1)  # one queue: in the order of the counter
        if self.c.twin_210(buf) == 0:
            self.gateway_sends("pt", t, 0x210, buf.raw)

    # --- the tester (run_tester) ---
    def tester_frame(self, data: bytes) -> None:
        self.log("n4", self.t, f"UDS @ tx={data.hex()}")
        self.frame("n3", self.t + 40, "RX", 0x7E0, data)

    def answer(self, t: int) -> bytes:
        buf = ctypes.create_string_buffer(8)
        if not self.c.twin_tx_next(buf):
            return b""
        self.gateway_sends("body", t, 0x7E8, buf.raw)
        self.log("n4", t + 40, f"UDS @ rx={buf.raw.hex()}")
        return buf.raw

    def ask(self, *req: int, plan: str = "plain") -> bytes:
        bs, stmin, delay = {"plain": (0, 5, 0), "drawn": (self.p["fc_bs"], self.p["fc_stmin"], self.p["fc_delay"]),
                            "wait": (0, self.p["fc_stmin_us"], self.p["fc_delay"]), "overflow": (0, 0, self.p["fc_delay"])}[plan]
        self.advance(self.t)
        self.last = self.t
        request = vg_uds_ref.encode_sf(bytes(req))
        self.tester_frame(request)
        ready = self.c.twin_request(ctypes.c_uint64(self.t + 50), request)
        self.t += self.latency + 50
        first = self.answer(self.t) if ready else b""
        reassembly, out = vg_uds_ref.IsotpRx(), b""
        if first:
            try:
                got = reassembly.feed(first, bs, stmin)
                block = 0
                while got is None:
                    if self.c.twin_tx_waiting():
                        self.t += delay * 1000 + 100
                        if plan in ("wait", "overflow") and block == 0:
                            other = vg_uds_ref.encode_fc(0, 0, 1 if plan == "wait" else 2)
                            self.tester_frame(other)
                            if self.c.twin_tx_fc(other) >= 0 and not self.c.twin_tx_waiting():
                                stray = self.t + 100  # it goes on although the tester said wait or stop
                                while self.answer(stray):
                                    stray += max(100, self.c.twin_tx_gap_us())
                                break
                            if plan == "overflow":
                                self.t += 60_000
                                break
                            self.t += delay * 1000 + 100
                        fc = vg_uds_ref.encode_fc(bs, stmin)
                        self.tester_frame(fc)
                        self.c.twin_tx_fc(fc)
                        self.t += 100
                    else:
                        self.t += max(100, self.c.twin_tx_gap_us())
                    block += 1
                    data = self.answer(self.t)
                    if not data or block > 40:
                        break
                    got = reassembly.feed(data, bs, stmin)
                out = got or b""
            except ValueError:
                pass
        else:
            self.t += 60_000
        self.t += 20_000
        return out

    def unlock(self, wrong: int) -> None:
        got = self.ask(0x27, 1)
        if len(got) == 6:
            key = vg_uds_ref.seed_key(int.from_bytes(got[2:], "big")) ^ wrong
            self.ask(0x27, 2, *key.to_bytes(4, "big"))

    def maybe_write(self) -> None:
        if self.extra & 1:
            self.ask(0x2E, 0xD0, 0x10, 0, 5)
        self.extra >>= 1

    def unlock_round(self, wrong_keys: int) -> None:
        for name in ("xor1", "xor2")[:wrong_keys]:
            self.unlock(self.p[name])
            self.maybe_write()
        self.unlock(0)
        self.maybe_write()

    def run(self) -> None:
        full, multi = self.level >= 3, self.level >= 2
        self.t = 14_500_000 + self.p["base_us"]
        self.extra = self.p["extra_writes"]
        if full:
            self.ask(0x2E, 0xD0, 0x10, 0, 5)
        self.ask(0x10, 3)
        if multi:
            self.ask(0x22, 0xF1, 0x90)
        self.ask(0x22, 0xF1, 0x95)
        self.ask(0x22, 0x12, 0x34)
        if full:
            self.ask(0x22, 0xF1)
            self.ask(0x10, 4)
            self.ask(0x14, 0xFF, 0xFF, 0xFF)
            self.ask(0x2E, 0xD0, 0x10, 0, 5)
            for name in ("wrong0", "wrong1", "wrong2"):
                self.unlock_round(self.p[name])
                self.ask(0x10, 3)
                self.maybe_write()
            for name in ("xor1", "xor2", "xor3"):
                self.unlock(self.p[name])
            locked = self.t
            self.ask(0x27, 1)
            self.t = locked + 1_800_000
            self.ask(0x27, 1)
            self.t = locked + 2_150_000
            self.unlock_round(self.p["wrong3"])
            self.ask(0x2E, 0xD0, 0x11, 0, 5)
            self.ask(0x2E, 0xD0, 0x10, 0)
            self.ask(0x2E, 0xD0, 0x10, 0, 5)
        if multi:
            self.ask(0x22, 0xD0, 0x01, plan="drawn")
            self.ask(0x22, 0xD0, 0x02, plan="wait")
            self.ask(0x22, 0xD0, 0x01, plan="overflow")
        if full:
            for i in (0, 1):
                ends = (i == 0) == bool(self.p["s3_first"])
                self.t = self.last + (5_100_000 if ends else 4_900_000)
                self.ask(0x2E, 0xD0, 0x10, 0, 6)
                if ends:
                    self.ask(0x10, 3)
                    self.ask(0x2E, 0xD0, 0x10, 0, 8)
                    if i == 0:
                        self.unlock(0)
                        self.ask(0x2E, 0xD0, 0x10, 0, 5)
        if multi:
            self.t = max(self.t, 28_000_000 + self.p["base_us"])
            self.ask(0x22, 0xD0, 0x01, plan="drawn")
        self.advance(int(SECONDS * 1e6))

    def write(self, out: Path) -> None:
        out.mkdir(parents=True, exist_ok=True)
        for name, lines in self.lines.items():
            (out / f"{name}.log").write_text("".join(f"{text}\n" for t, text in sorted(lines, key=lambda x: x[0])
                                                     if t <= SECONDS * 1e6))
        (out / "meta.json").write_text(json.dumps(
            {"seed": self.seed, "gateway_seed": self.gateway_seed, "seconds": SECONDS, "level": self.level}))


def simulate(tree: Path, out: Path, seed: int, level: int, built: Path | None = None) -> Path:
    # A library of its own per call: the modules keep state in static variables.
    with tempfile.TemporaryDirectory(dir=out.parent if out.parent.is_dir() else None) as work:
        lib = Path(shutil.copy(built, work)) if built else compile_tree(tree, Path(work))
        shift = Shift(lib, seed, level)
        shift.run()
        shift.write(out)
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--level", type=int, default=3)
    args = parser.parse_args()
    print(simulate(args.tree, args.out, args.seed, args.level))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
