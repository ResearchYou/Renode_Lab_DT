#!/usr/bin/env python3
"""A probe run: how far past the budget each stuck release of job 1 was cut."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from measure import read_log, summary  # noqa: E402

LO = 1
PERIOD_US = 20_000
LAST = 400


def cuts(log, budget: int):
    """Per begun release n of job 1: (steps past the budget, cut?, pre-empted?, B time)."""
    out: dict = {}
    for e in log:
        t, ev = e[0], e[1]
        if ev == "B" and e[2] == LO:
            out[e[3]] = {"steps": 0, "cut": None, "preempted": False, "begin": t, "after": 0}
        elif ev == "S" and e[2] == LO:
            out[e[3]]["steps"] += 1
        elif ev == "SPIN" and e[2] == LO:
            out[e[3]]["steps"] += e[4]
            out[e[3]]["after"] += out[e[3]]["cut"] is not None
        elif ev == "OVR" and e[2] == LO:
            out[e[3]]["cut"] = t
        elif ev in ("B", "S") and e[2] == 0:
            for r in out.values():
                if r["cut"] is None:
                    r["preempted"] = True
    for r in out.values():
        r["past"] = r["steps"] - budget
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--plan", type=Path, required=True)
    args = ap.parse_args(argv)
    tab = [x.split()[1:] for x in args.plan.read_text().splitlines() if x.startswith("table ")]
    budget = int(tab[-1][8 + LO])
    log = read_log(args.run / "oven.log")
    rel = cuts(log, budget)
    done = [r for r in rel.values() if r["cut"] is not None]
    print(f"M releases begun={len(rel)} of {LAST} cut={len(done)} "
          f"missing={len(set(range(1, LAST + 1)) - set(rel))} "
          f"spins_after_cut={sum(r['after'] for r in rel.values())} "
          f"early={sum(r['past'] < 0 for r in done)} over10={sum(r['past'] > 10 for r in done)}")
    print(summary("past_budget_all", [r["past"] for r in done]))
    print(summary("past_budget_preempted", [r["past"] for r in done if r["preempted"]]))
    print(summary("past_budget_alone", [r["past"] for r in done if not r["preempted"]]))
    # releases that no job delays (even n) against the grid of the second one
    off = [round(r["begin"] - rel[2]["begin"] - (n - 2) * PERIOD_US * (1 - 1e-5))
           for n, r in rel.items() if n % 2 == 0]
    print(summary("even_b_off_grid_us", off))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
