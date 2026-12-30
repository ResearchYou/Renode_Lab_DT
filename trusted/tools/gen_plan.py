#!/usr/bin/env python3
"""Write the bench's plan of one run from cargo.draw (the model draws nothing the plan holds).

    gen_plan.py --level 1 --seed N --out DIR/name        -> DIR/name.txt

cargo.py is the factory hub's (CL_HUB overrides the directory) and is never changed.  Level 1
only: the model has no level 2 events yet.
"""
import argparse
import os
import sys
from pathlib import Path

HUB = Path(os.environ.get("CL_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/cargolog")))
if str(HUB) not in sys.path:
    sys.path.insert(0, str(HUB))
import cargo  # noqa: E402


def text(plan):
    """The CLPLAN 1 text of a level 1 plan."""
    if plan.level != 1 or plan.erase_cuts or plan.late_cuts or plan.prog_fail or plan.erase_fail:
        raise ValueError("level 1 plans only")
    out = ["CLPLAN 1", f"level {plan.level}", f"seed {plan.seed}"]
    out += [f"factory_bad {s}" for s in plan.factory_bad]
    out += [f"op {op} {lpn}" for op, lpn in plan.script]
    out += [f"flip {i} {lpn} {bits} {field}" for i, (lpn, bits, field) in sorted(plan.flips.items())]
    out += [f"cut_after {i}" for i in sorted(plan.cut_after)]
    out += [f"prog_cut {n} {k}" for n, k in plan.prog_cuts]
    out.append("END")
    return "\n".join(out) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1,), default=1)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    path = Path(a.out + ".txt")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text(cargo.draw(a.level, a.seed)), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
