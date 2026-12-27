#!/usr/bin/env python3
"""The verdict of one flown run: its log, store dumps and plan judged by the model's evaluate.

    judge.py RUNDIR [--json]

RUNDIR holds bench.log, store.txt, plan.txt and, from a pod, renode.log and time.txt. A missing
trusted line or a truncated file is void; an absent firmware event is a FAIL (SPEC section 5).
Exit code 0: every check passes; 1: a check fails; 3: void.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "model")]
import gen_plan  # noqa: E402
import watch  # noqa: E402

MARKER = "PUMP_BENCH_FINISHED"


def _read(path: Path) -> str:
    return path.read_text(encoding="ascii", errors="replace") if path.is_file() else ""


def script_fault(run: Path):
    """Why Renode did not end as it must, or None. Read from the pod's files where they exist."""
    if (run / "renode.log").is_file() and MARKER not in _read(run / "renode.log"):
        return "no " + MARKER + " marker in renode.log"
    status = re.search(r"Exit status: (\d+)", _read(run / "time.txt"))
    if status and status.group(1) != "0":
        return "Renode's exit code " + status.group(1)
    return None


def judge(run: Path):
    """{check: "pass" | "fail: why" | "void: why"}."""
    run = Path(run)
    try:
        plan = gen_plan.plan_from_text(_read(run / "plan.txt"))
        text = _read(run / "bench.log")
        if not text.endswith("\n"):
            raise ValueError("bench.log ends inside a line")
        verdicts = watch.evaluate(text.splitlines(), watch.dump_parse(_read(run / "store.txt")), plan)
    except (ValueError, KeyError, IndexError) as e:
        verdicts = {"void": f"unreadable run: {type(e).__name__}: {e}"}
        plan = {"level": 2}
    if "void" in verdicts:
        return {c: "void: " + verdicts["void"] for c in watch.checks(plan["level"])}
    fault = script_fault(run)
    if fault and verdicts["run-completes"] == "pass":
        verdicts["run-completes"] = "fail: " + fault
    return dict(verdicts)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("run", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    verdicts = judge(a.run)
    if a.json:
        print(json.dumps(verdicts))
    else:
        for check, result in verdicts.items():
            print(f"{check:16} {result}")
    if any(r.startswith("void") for r in verdicts.values()):
        return 3
    return 1 if any(r != "pass" for r in verdicts.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
