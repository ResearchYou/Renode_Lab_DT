#!/usr/bin/env python3
"""tc07 Q1: what a tick costs the job it interrupts, from the step lines of a run.

    python3 trusted/smoke/tc07/tickcost.py RUNDIR ...

An interval is between two step lines of one release, consecutive steps with no other line
between them. It holds a tick when tick k of the grid lies in it; the grid is START - 6 us and
the kernel clock's 10 ppm. Printed: the interval minus the nominal step, with and without a tick,
and two tick intervals of the first run. Level 3 minus level 2 is what the supervisor costs.
"""
import statistics
import sys
from pathlib import Path

STEP, TICK, PPB, WAKE = 50, 500, 10_100, 6


def intervals(path):
    """(holds a tick, excess over the nominal step, the two lines)"""
    origin, last = None, None
    for line in path.read_text().splitlines():
        p = line.split()
        t = int(p[0])
        if p[1] == "START":
            origin = t - WAKE
        if p[1] != "S":
            last = None
            continue
        if last and origin is not None and p[2:4] == last[1][2:4] and int(p[4]) == int(last[1][4]) + 1:
            a = last[0]
            unit = TICK * (1 - PPB * 1e-9)
            k = int((t - origin) // unit)
            yield a < origin + k * unit <= t, t - a - STEP, (" ".join(last[1]), line)
        last = (t, p)


def main(argv):
    got = {True: [], False: []}
    shown = 0
    for run in argv:
        for tick, excess, lines in intervals(Path(run) / "oven.log"):
            got[tick].append(excess)
            if tick and shown < 2 and excess >= 8:
                print(f"{Path(run).name}: {lines[0]} | {lines[1]}")
                shown += 1
    for tick, v in got.items():
        v.sort()
        q = lambda f: v[int(f * (len(v) - 1))]
        print(f"{'tick' if tick else 'no tick':7s} n={len(v)} min={v[0]} p1={q(.01)} p10={q(.1)} "
              f"median={statistics.median(v)} mean={statistics.fmean(v):.2f} p90={q(.9)} p99={q(.99)} max={v[-1]}")


if __name__ == "__main__":
    main(sys.argv[1:])
