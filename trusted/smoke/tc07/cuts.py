#!/usr/bin/env python3
"""tc07 Q2: the steps past the budget of every cut of a stuck release, as `cage.CUTS` wants them.

    python3 trusted/smoke/tc07/cuts.py RUNDIR ...

A RUNDIR is named l3-[<mechanism>-]s<seed>. Printed per mechanism, apart for releases that another
job interrupted (a line of that job between the release's B and its OVR: True) and the others.
"""
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools"))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402

MECH = {None: "B", "c1": "C1", "c2": "C2"}


def main(argv):
    got = {}
    behaving = Counter()
    for arg in argv:
        run = Path(arg)
        mech = MECH[re.fullmatch(r"l3-(?:(c1|c2)-)?s\d+", run.name)[1]]
        plan = validate.read_plan(run / "plan.txt")
        steps, between, current = Counter(), {}, {}      # current: job -> its latest release
        for line in (run / "oven.log").read_text().splitlines():
            p = line.split()
            if p[1] not in ("B", "S", "SPIN", "OVR"):
                continue
            key = (int(p[2]), int(p[3]))
            if p[1] == "OVR":
                if key not in plan.stuck:
                    behaving[mech] += 1
                    continue
                past = steps[key] - plan.table.budget[key[0]]
                got.setdefault((mech, between[key]), Counter())[past] += 1
                current.pop(key[0], None)
                continue
            for job, other in current.items():
                if job != key[0]:
                    between[other] = True
            if p[1] == "B":
                current[key[0]], between[key] = key, False
            else:
                steps[key] += 1 if p[1] == "S" else int(p[4])
    for (mech, pre), hist in sorted(got.items()):
        lo, hi = min(hist), max(hist)
        print(f"{mech} preempted={pre}: n={sum(hist.values())} past {lo}..{hi} "
              f"_hist({lo}, ({', '.join(str(hist[v]) for v in range(lo, hi + 1))}))")
    print("behaving releases cut:", dict(behaving))


if __name__ == "__main__":
    main(sys.argv[1:])
