#!/usr/bin/env python3
"""Write the plan MeterPeer.cs flies. The draws are meter.py's (the hub's host model, imported,
not copied; METER_DIR names its directory); the other kinds are step 1's measurement plans.

    gen_plan.py --kind draw --seed 1 --level 1 --out plan.txt
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

METER_DIR = Path(os.environ.get(
    "METER_DIR", Path.home() / "Renode_Lab_DT-factory/factory/plans/tickless"))
sys.path.insert(0, str(METER_DIR))
import meter  # noqa: E402

CAP = meter.CAP_INSTR


def text(*, level=1, period_ms, end_us=meter.RUN_US, temps=(), edges=(), reqs=(), windows=(),
         bursts=(), lone_bytes=(), snaps=(), marks=False, halt=True, cap=CAP) -> str:
    """reqs: (index, time of the last byte, frame bytes)."""
    out = ["METERPLAN 1", f"level {level}", f"period_ms {period_ms}", f"end_us {int(end_us)}",
           f"cap {cap}", f"halt {int(halt)}", f"marks {int(marks)}"]
    if temps:
        out.append("temp " + " ".join(str(v) for v in temps))
    out += [f"edge {round(t)}" for t in edges]
    out += [f"req {i} {round(t)} " + " ".join(f"{b:02x}" for b in f) for i, t, f in reqs]
    out += [f"byte {round(t)} {b:02x}" for t, b in lone_bytes]
    out += [f"snap {round(t)}" for t in snaps]
    out += [f"win {n} {round(a)} {round(b)}" for n, (a, b) in enumerate(windows)]
    out += [f"bwin {n} {round(a)} {round(b)} {k}" for n, (a, b, k) in enumerate(bursts)]
    out.append("END")
    return "\n".join(out) + "\n"


def drawn(seed: int, level: int, **kw) -> str:
    p = meter.draw(seed, level)
    return text(level=level, period_ms=p.period_ms, temps=p.temps, edges=p.edges,
                reqs=[(i, r.t, r.frame()) for i, r in enumerate(p.reqs)],
                windows=p.windows, bursts=p.bursts, **kw)


def quiet(end_us: int = meter.RUN_US, period_ms: int = 1000, **kw) -> str:
    """No stimulus: one window from 1 s to 1 s before the end."""
    return text(period_ms=period_ms, end_us=end_us, windows=[(1_000_000, end_us - 1_000_000)], **kw)


def cost() -> str:
    """Isolated events in 500 ms slots, each between two instruction snapshots. The grid instant
    of slot n is n * 500 ms + about 1 ms. A tickless kernel also wakes about every 99.9 ms after
    the last timer (the 24-bit SysTick), so the events sit halfway between those wakes: the edge
    at +50 ms, a lone byte at +150 ms, a request (ending there) at +250 ms, two snapshots with
    nothing between at +400 ms. The grid pair opens 450 us into the slot, after the wake that
    ends the slot before."""
    edges, reqs, lone, snaps = [], [], [], []
    for n in range(1, 59):
        s = n * 500_000
        snaps += [s + 450, s + 6_000]
        edges.append(s + 50_000)
        snaps += [s + 49_000, s + 51_000]
        lone.append((s + 150_000, 0x00))
        snaps += [s + 149_000, s + 151_000]
        t = s + 250_000
        reqs.append((n - 1, t, meter.request_build(meter.CMD_READ, 0, n)))
        snaps += [t - 6 * meter.BYTE_US - 1_000, t + 3_000]
        snaps += [s + 399_000, s + 401_000]
    return text(period_ms=500, temps=list(range(100, 160)), edges=edges, reqs=reqs,
                lone_bytes=lone, snaps=snaps, marks=True)


def smoke() -> str:
    """Two virtual seconds that touch every register: two edges and one request."""
    return text(period_ms=1000, end_us=2_000_000, temps=[2150, -525], edges=[500_000, 600_000],
                reqs=[(0, 1_200_000, meter.request_build(meter.CMD_READ, 0, 0x1234))], marks=True)


def mask() -> str:
    """Two edges and one request while the probe holds interrupts from k * 1 s for 200 ms."""
    edges, reqs = [], []
    for k in (1, 2, 3):
        edges += [k * 1_000_000 + 50_000, k * 1_000_000 + 100_000]
        reqs.append((k - 1, k * 1_000_000 + 150_000, meter.request_build(meter.CMD_READ, 0, k)))
    # halt off: the busy wait of 200 ms is over the cap, and the question is about the mask
    return text(period_ms=1000, end_us=4_000_000, edges=edges, reqs=reqs, marks=True, halt=False)


def poll() -> str:
    """Five frames, 500 ms apart, to the polling probe."""
    reqs = [(k, 500_000 * (k + 1), meter.request_build(meter.CMD_READ, 0, 0x1100 + k))
            for k in range(5)]
    return text(period_ms=1000, end_us=3_000_000, reqs=reqs, marks=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="draw",
                    choices=["draw", "smoke", "quiet", "cost", "mask", "poll", "print", "grid", "spin"])
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--level", type=int, default=1, choices=[1, 2])
    ap.add_argument("--seconds", type=float, default=30.0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    end = int(a.seconds * 1e6)
    if a.kind == "draw":
        s = drawn(a.seed, a.level)
    elif a.kind == "smoke":
        s = smoke()
    elif a.kind == "quiet":
        s = quiet(end)
    elif a.kind == "cost":
        s = cost()
    elif a.kind == "mask":
        s = mask()
    elif a.kind == "poll":
        s = poll()
    elif a.kind == "print":
        s = text(period_ms=1000, end_us=1_000_000, marks=True)
    elif a.kind == "grid":
        s = text(period_ms=1000, end_us=end, temps=list(range(100, 140)))
    else:
        s = text(period_ms=1000, end_us=end)
    a.out.write_text(s, encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
