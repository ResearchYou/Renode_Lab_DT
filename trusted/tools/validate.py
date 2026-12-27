#!/usr/bin/env python3
"""Judge one run from the model's log and the plan the model was given.

    validate.py oven.log plan.txt [--out result.json]

The judgement is cage.parse_log + cage.evaluate (trusted/model); this file only reads the
files. A check is pass, fail or void (a trusted event is missing or a line cannot be read).
`run-completes` here sees the log only: Renode's exit code and the script's end are the caller's.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import cage  # noqa: E402


def read_plan(path: Path) -> cage.Plan:
    """The cage.Plan of a plan file (gen_plan.py); seed and roles are not in it."""
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) < 3 or lines[0] != "TCPLAN 1" or lines[-1] != "END":
        raise ValueError(f"{path}: not a complete TCPLAN 1 plan")
    plan = cage.Plan(seed=0, level=0, tables=[], ids=[0, 1, 2, 3], need=[[], [], [], []])
    for line in lines[1:-1]:
        key, *v = line.split()
        v = [int(x) for x in v]
        if key == "level":
            plan.level = v[0]
        elif key == "table":
            plan.tables.append(cage.Table(v[0:4], v[4:8], v[8:12], v[12:16], v[16]))
        elif key == "need":
            plan.need[v[0]] = v[1:]
        elif key in ("over", "block", "spin"):
            {"over": plan.over, "block": plan.block, "spin": plan.stuck}[key][(v[0], v[1])] = v[2]
        elif key == "cmd":
            plan.commands.append((v[0], v[1]))
        elif key == "window":
            plan.k, plan.window_us = v[0], v[1] * cage.TICK_US
    if plan.level not in (1, 2, 3) or not plan.tables:
        raise ValueError(f"{path}: no level or table")
    return plan


def judge(log: Path, plan: cage.Plan) -> dict:
    checks = {1: cage.L1_CHECKS, 2: cage.L2_CHECKS, 3: cage.L3_CHECKS}[plan.level]
    result = {"level": plan.level, "checks": dict.fromkeys(checks, "void"), "measures": {}}
    try:
        lines = log.read_text(encoding="ascii").splitlines()
        start = time.perf_counter()
        trace = cage.parse_log(lines)
        parsed = time.perf_counter()
        verdicts, measures = cage.evaluate(trace, plan)
        done = time.perf_counter()
    except (OSError, ValueError, IndexError, KeyError) as error:
        result["error"] = f"{type(error).__name__}: {error}"
        return result
    result.update(checks=verdicts, measures=measures, lines=len(lines),
                  seconds={"parse": round(parsed - start, 3), "evaluate": round(done - parsed, 3)})
    return result


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("log", type=Path)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args(argv)
    result = judge(args.log, read_plan(args.plan))
    text = json.dumps(result, sort_keys=True)
    print(text)
    if args.out:
        args.out.write_text(text + "\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
