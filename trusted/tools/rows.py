#!/usr/bin/env python3
"""A variant's flown rows beside the model's rows on the same plans.

    rows.py OUT... [--why] [--times NAME]

Rows are OUT/output/output/l<L>s<seed>-<variant>/. VARIANT is a row of bus.py, "reference" or
"level1" (the level 1 reference on a level 2 plan). One line a row: the failed checks of the twin
and of the model, and DIFF where the sets differ. --why prints each failed check's first reason on
both sides where they differ; --times retry|search|slot prints a measured quantity's least and most.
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
        plan, result, meas, verdict = judge.judge_run(d)
        _, (mres, mmeas, mverdict) = judge.model_row(plan, name)
        same = judge.failed(result) == judge.failed(mres)
        print(f"l{level}s{seed} {name}: twin {verdict} [{fails(result)}] | "
              f"model {mverdict} [{fails(mres)}]{'' if same else '  DIFF'}")
        for q in a.times:
            for who, m in (("twin", meas), ("model", mmeas)):
                if q in m:
                    print(f"    {who} {q}: n={len(m[q])} {min(m[q])}..{max(m[q])}")
        if a.why and not same:
            for who, res in (("twin", result), ("model", mres)):
                for c in judge.failed(res):
                    print(f"    {who} {c}: {res[c]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
