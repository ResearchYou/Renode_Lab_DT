#!/usr/bin/env python3
"""A variant's flown rows beside the model's rows on the same plans.

    rows.py OUT... [--why] [--times CHECK ...]

Rows are OUT/output/output/l<L>s<seed>-<variant>/. VARIANT is a row of the model, "reference"
or "level1" (the level 1 reference on a level 2 plan). One line a row: the failed checks of the
twin and of the model, and DIFF where the sets differ. --why prints every failed check's value on
both sides where they differ; --times prints a check's value on both sides.
"""
import argparse
import sys

import judge
import proof


def fails(result):
    return " ".join(judge.failed(result)) or "-"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--why", action="store_true")
    ap.add_argument("--times", action="append", default=[])
    a = ap.parse_args(argv)
    found = proof.rows(a.runs)
    for (level, seed, name), d in sorted(found.items(), key=lambda x: (x[0][0], x[0][2], x[0][1])):
        plan = (d / "plan.txt").read_text(encoding="ascii").splitlines()
        lines = judge.read_log(d / "motor.log") if (d / "motor.log").exists() else []
        result, miss, verdict = judge.judge(lines, plan)
        _, mres = judge.model_row(plan, name)
        mlines = (d / "motor.log").read_text(errors="replace") if False else None
        mverdict = "pass" if not judge.failed(mres) else "fail"
        same = judge.failed(result) == judge.failed(mres)
        print(f"l{level}s{seed} {name}: twin {verdict} [{fails(result)}] | "
              f"model {mverdict} [{fails(mres)}]{'' if same else '  DIFF'}")
        for q in a.times:
            for who, m in (("twin", result), ("model", mres)):
                if q in m:
                    print(f"    {who} {q}: {m[q][1]}")
        if a.why and not same:
            for c in sorted(set(judge.failed(result)) | set(judge.failed(mres))):
                t = result.get(c)
                mm = mres.get(c)
                if (t is None or t[0]) != (mm is None or mm[0]):
                    print(f"    {c}: twin {t} | model {mm}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
