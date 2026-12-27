#!/usr/bin/env python3
"""Judge twin runs and set them against the host model on the same seeds.

    python3 trusted/tools/proof.py RUNDIR ...

A RUNDIR holds a run's oven.log and plan.txt and is named l<level>-[<mechanism>-]s<seed>
(mechanism b0, c1 or c2 of reference/alternatives-l3, or a1, which did not pass and is in git at
commit d34e6960; none is the reference, B). Printed per
level and mechanism: one row a run with each check, the worst measures, the log's size and the
validator's seconds; then the worst of the twin and of the host model with the margin to each
limit. For level 3, the steps of every cut of a stuck release past its budget.
"""
from __future__ import annotations

import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import validate  # noqa: E402  (puts trusted/model on sys.path)
import cage  # noqa: E402

MEASURES = {1: ["early_us", "latency_us", "release0_idle_us", "deadline_ratio", "lower_steps"]}
MEASURES[2] = MEASURES[1] + ["overshoot_steps", "ovr_report_us", "miss_report_us", "mode_lag_us"]
MEASURES[3] = MEASURES[1] + ["stuck_over_steps", "stuck_short_steps", "ovr_report_us",
                             "miss_report_us", "mode_lag_us"]
LIMIT = {name: limit for name, limit, _, _ in cage.LIMITS}
MECH = {"": "B", "a1": "A1", "b0": "B0", "c1": "C1", "c2": "C2"}


def past_budget(trace, plan):
    """Steps and spin rounds past the budget, for every stuck release that was spinning."""
    done, spun = {}, {}
    for j, n, _, count, _, _ in trace.segments:
        done[(j, n)] = done.get((j, n), 0) + count
    for j, n, _, count, _ in trace.spins:
        spun[(j, n)] = spun.get((j, n), 0) + count
    return [done.get(k, 0) + spun[k] - plan.table.budget[k[0]] for k in sorted(plan.stuck) if k in spun]


def spread(values):
    if not values:
        return "n=0"
    return f"n={len(values)} min={min(values)} median={statistics.median(values)} max={max(values)}"


def fmt(name, v):
    return f"{v:.3f}" if name == "deadline_ratio" else str(v)


def group(level, mech, runs):
    names = MEASURES[level]
    checks = {1: cage.L1_CHECKS, 2: cage.L2_CHECKS, 3: cage.L3_CHECKS}[level]
    print(f"\n== level {level}, mechanism {MECH[mech] if level == 3 else '-'}, {len(runs)} runs ==")
    print("seed " + " ".join(checks) + " | " + " ".join(names) + " | lines bytes parse evaluate")
    worst, host, passed, cuts, model_cuts = {}, {}, dict.fromkeys(checks, 0), [], []
    pol = cage.Policy() if not mech else cage.P(mech, mech=MECH[mech])
    for seed, run in sorted(runs):
        plan = validate.read_plan(run / "plan.txt")
        got = validate.judge(run / "oven.log", plan)
        m = got["measures"]
        for c, v in got["checks"].items():
            passed[c] += v == "pass"
        drawn = cage.draw(seed, level)
        model_trace = cage.simulate(drawn, pol)
        _, model = cage.evaluate(model_trace, drawn)
        for name in names:                        # a measure that never occurs is not written
            if name in m:
                worst[name] = max(worst.get(name, (m[name], seed)), (m[name], seed))
            if name in model:
                host[name] = max(host.get(name, (model[name], seed)), (model[name], seed))
        if level == 3:
            trace = cage.parse_log((run / "oven.log").read_text().splitlines())
            cuts += past_budget(trace, plan)
            model_cuts += past_budget(model_trace, drawn)
        sec = got.get("seconds", {})
        print(f"{seed:4d} " + " ".join(got["checks"].values()) + " | "
              + " ".join(fmt(n, m[n]) if n in m else "-" for n in names)
              + f" | {got.get('lines')} {(run / 'oven.log').stat().st_size} "
              f"{sec.get('parse')} {sec.get('evaluate')}")
    print("passed of " + str(len(runs)) + ": " + " ".join(f"{c}={v}" for c, v in passed.items()))
    print("worst of the twin and of the host model on the same seeds")
    for name in names:
        t, ts = worst.get(name, (0, "-"))
        h, hs = host.get(name, (0, "-"))
        limit = LIMIT[name]
        margin = "" if limit is None else f" limit {limit} margin {100 * (limit - t) / limit:.1f} %"
        print(f"{name:18s} twin {t:10.3f} (seed {ts}) host {h:10.3f} (seed {hs}){margin}")
    if level == 3:
        for who, past in (("twin", cuts), ("host", model_cuts)):
            short = [max(0, -v) for v in past]
            print(f"Q1 {MECH[mech]:3s} {who} past: {spread(past)} | short: {spread(short)} | margin to "
                  f"{cage.U_STEPS}: {100 * (1 - max(past, default=0) / cage.U_STEPS):.1f} % to "
                  f"{cage.ALLOWANCE_STEPS}: {100 * (1 - max(short, default=0) / cage.ALLOWANCE_STEPS):.1f} %")


def main(argv=None) -> int:
    groups: dict = {}
    for arg in (sys.argv[1:] if argv is None else argv):
        run = Path(arg)
        m = re.fullmatch(r"l([123])-(?:(a1|b0|c1|c2)-)?s(\d+)", run.name)
        if not m:
            raise SystemExit(f"{run}: not l<level>-[<mechanism>-]s<seed>")
        groups.setdefault((int(m[1]), m[2] or ""), []).append((int(m[3]), run))
    for (level, mech), runs in sorted(groups.items()):
        group(level, mech, runs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
