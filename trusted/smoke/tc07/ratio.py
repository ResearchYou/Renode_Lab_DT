#!/usr/bin/env python3
"""tc07 Q1: worst completion over deadline per seed, twin minus host model on the same draw.

    python3 trusted/smoke/tc07/ratio.py RUNDIR ...

A RUNDIR is named l3-s<seed>; its plan must be the one the current `draw` gives.
"""
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402


def main(argv):
    diffs = []
    for arg in argv:
        run = Path(arg)
        seed = int(run.name.split("-s")[1])
        plan = validate.read_plan(run / "plan.txt")
        drawn = cage.draw(seed, 3)
        if drawn.table.budget != plan.table.budget or drawn.table.period != plan.table.period:
            raise SystemExit(f"{run}: the draw has changed since this run")
        twin = validate.judge(run / "oven.log", plan)["measures"]["deadline_ratio"]
        _, host = cage.evaluate(cage.simulate(drawn), drawn)
        diffs.append((twin - host["deadline_ratio"], seed, twin, host["deadline_ratio"]))
    values = [d[0] for d in diffs]
    print(f"twin - host: n={len(values)} min={min(values):.4f} median={statistics.median(values):.4f} "
          f"max={max(values):.4f} mean |.|={statistics.fmean(map(abs, values)):.4f}")
    for d, seed, t, h in (min(diffs), max(diffs), max(diffs, key=lambda x: x[2])):
        print(f"  seed {seed}: twin {t:.3f} host {h:.3f} diff {d:.4f}")


if __name__ == "__main__":
    main(sys.argv[1:])
