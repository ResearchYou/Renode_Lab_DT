#!/usr/bin/env python3
"""tc06 Q3: every cut of level 3 runs, stuck or not, in steps past and short of the budget.

    python3 trusted/smoke/tc06/q3.py RUNDIR ...
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402


def main(argv):
    past, behaving, stuck = [], [], 0
    for arg in argv:
        run = Path(arg)
        plan = validate.read_plan(run / "plan.txt")
        lines = (run / "oven.log").read_text().splitlines()
        trace = cage.parse_log(lines)
        done = {}
        for j, n, _, count, _, _ in trace.segments:
            done[(j, n)] = done.get((j, n), 0) + count
        for j, n, _, count, _ in trace.spins:
            done[(j, n)] = done.get((j, n), 0) + count
        for _, j, n in trace.ovr:
            v = done.get((j, n), 0) - plan.table.budget[j]
            past.append(v)
            if (j, n) in plan.stuck:
                stuck += 1
            else:
                ovr = next(line for line in lines if line.endswith(f" OVR {j} {n}"))
                behaving.append(f"{run.name} job {j} release {n}: {done.get((j, n), 0)} of budget "
                                f"{plan.table.budget[j]}, needs {plan.need_of(j, n)} | {ovr}")
    short = [max(0, -v) for v in past]
    print(f"runs {len(argv)} cuts {len(past)} (stuck {stuck}, behaving {len(behaving)}) past min {min(past)} "
          f"med {statistics.median(past)} max {max(past)} | short max {max(short)} | margin to {cage.U_STEPS}: "
          f"{100 * (1 - max(past) / cage.U_STEPS):.1f} % to {cage.ALLOWANCE_STEPS}: "
          f"{100 * (1 - max(short) / cage.ALLOWANCE_STEPS):.1f} %")
    for line in behaving[:40]:
        print("  BEHAVING", line)


if __name__ == "__main__":
    main(sys.argv[1:])
