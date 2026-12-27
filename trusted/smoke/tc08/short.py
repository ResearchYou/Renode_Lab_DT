#!/usr/bin/env python3
"""tc08: every cut of level 3 runs against the release's budget, by budget range.

    python3 trusted/smoke/tc08/short.py RUNDIR ...

Steps short = budget - (steps and spin rounds run); negative is past the budget. The margin is what
is left of the allowance (cage.ALLOWANCE_STEPS) by the shortest cut.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402

RANGES = ((0, 99), (100, 199), (200, 299), (300, 400))


def main(argv):
    cuts, behaving = [], 0                      # (budget, steps short)
    for arg in argv:
        run = Path(arg)
        plan = validate.read_plan(run / "plan.txt")
        trace = cage.parse_log((run / "oven.log").read_text().splitlines())
        done = {}
        for j, n, _, count, _, _ in trace.segments:
            done[(j, n)] = done.get((j, n), 0) + count
        for j, n, _, count, _ in trace.spins:
            done[(j, n)] = done.get((j, n), 0) + count
        for _, j, n in trace.ovr:
            budget = plan.table.budget[j]
            cuts.append((budget, budget - done.get((j, n), 0)))
            behaving += (j, n) not in plan.stuck
    past = [-s for _, s in cuts]
    short = max(0, max(s for _, s in cuts))
    print(f"runs {len(argv)} cuts {len(cuts)} behaving cut {behaving} | past min {min(past)} median "
          f"{statistics.median(past)} max {max(past)} | short max {short}, margin to {cage.ALLOWANCE_STEPS}: "
          f"{100 * (1 - short / cage.ALLOWANCE_STEPS):.0f} %")
    print("| budget, steps | cuts | short max | short median | cuts short of the budget |")
    print("|---|---:|---:|---:|---:|")
    for lo, hi in RANGES:
        got = [s for b, s in cuts if lo <= b <= hi]
        if got:
            print(f"| {lo}..{hi} | {len(got)} | {max(0, max(got))} | {statistics.median(got)} | "
                  f"{sum(s > 0 for s in got)} |")


if __name__ == "__main__":
    main(sys.argv[1:])
