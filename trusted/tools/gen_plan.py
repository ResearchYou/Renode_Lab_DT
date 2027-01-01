#!/usr/bin/env python3
"""Write P's plan text from gate.draw (P draws nothing; S never sees it).

    gen_plan.py --level L --seed N [--stall-us U] --out FILE

Lines, times in us from the plan's zero (T0 on the twin), sorted by time:
    S t src num kind reason hex     sensor datagram
    C t idx name port role          connect
    W t idx tag hex                 bytes to send (HELLO, HELLO_PART1/2, GLUED, PING)
    R t idx 0|1                     stop / resume reading
    F t idx                         the application stops sending frames (log only)
    X t idx                         close
"""
import argparse
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
import gate  # noqa: E402

T0_US = 500_000          # the plan's zero on P's clock: both boards are up by then
STALL_LO, STALL_HI = 5_000_000, 12_000_001


class _FixedStall(random.Random):
    """gate's generator with the one draw of the slow client's stall replaced."""

    def __init__(self, seed, stall_us):
        super().__init__(seed)
        self.stall_us = stall_us

    def randrange(self, start, stop=None, step=1):
        value = super().randrange(start, stop, step)
        if (start, stop) == (STALL_LO, STALL_HI):
            return self.stall_us
        return value


def make(level, seed, stall_us=0):
    if not stall_us:
        return gate.draw(level, seed)
    if level != 2:
        raise ValueError("only level 2 has a stall")
    return gate._draw_l2(_FixedStall(seed * 1000003 + level * 9176 + 17, stall_us), seed)


def actions(plan):
    """(t, order, text) of every action of P."""
    out = []
    for e in plan.sensor_events:
        if e.t < plan.end_us:
            out.append((e.t, 1, f"S {e.t} {e.src} {e.num} {e.kind} {e.reason or '-'} {e.raw.hex()}"))
    for i, c in enumerate(plan.conns):
        if c.connect_us >= plan.end_us:
            continue
        out.append((c.connect_us, 2, f"C {c.connect_us} {i} {c.cid} {c.port} {c.role}"))
        mine = []
        # A glued time carries one segment, PING+HELLO (the statement); gate.client_task also sends
        # that HELLO alone just before it (docs/SPEC-DELTA-sg04.md).
        for t, mask, split_us, cut in c.hellos:
            if t in c.glued:
                continue
            raw = gate.hello_frame(mask)
            if split_us:
                mine.append((t, f"W {t} {i} HELLO_PART1 {raw[:cut].hex()}"))
                mine.append((t + split_us, f"W {t + split_us} {i} HELLO_PART2 {raw[cut:].hex()}"))
            else:
                mine.append((t, f"W {t} {i} HELLO {raw.hex()}"))
        for t in c.pings:
            if c.stop_frames_us is not None and t > c.stop_frames_us:
                continue
            if t in c.glued:
                raw = gate.ping_frame() + gate.hello_frame(c.glued[t][0])
                mine.append((t, f"W {t} {i} GLUED {raw.hex()}"))
            else:
                mine.append((t, f"W {t} {i} PING {gate.ping_frame().hex()}"))
        if c.stop_read_us is not None:
            mine.append((c.stop_read_us, f"R {c.stop_read_us} {i} 0"))
        if c.resume_read_us is not None:
            mine.append((c.resume_read_us, f"R {c.resume_read_us} {i} 1"))
        if c.stop_frames_us is not None:
            mine.append((c.stop_frames_us, f"F {c.stop_frames_us} {i}"))
        if c.close_us is not None:
            mine.append((c.close_us, f"X {c.close_us} {i}"))
        for t, line in mine:
            if t < plan.end_us and (c.close_us is None or t <= c.close_us):
                out.append((t, 0 if line[0] == "X" else 3, line))
    out.sort(key=lambda a: (a[0], a[1]))
    return out


def text(plan, stall_us=0):
    head = ["SGPLAN 1", f"level {plan.level}", f"seed {plan.seed}", f"stall_us {stall_us}",
            f"t0_us {T0_US}", f"end_us {plan.end_us}"]
    return "\n".join(head + [a[2] for a in actions(plan)] + ["END"]) + "\n"


def header(plan_text):
    lines = plan_text.splitlines()
    if not lines or lines[0] != "SGPLAN 1" or lines[-1] != "END":
        raise ValueError("not a complete SGPLAN 1 plan")
    return {k: int(v) for k, v in (line.split() for line in lines[1:6])}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--stall-us", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    # the trailing NUL ends the text in P's flash page
    a.out.write_bytes(text(make(a.level, a.seed, a.stall_us), a.stall_us).encode("ascii") + b"\0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
