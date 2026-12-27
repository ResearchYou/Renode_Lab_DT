#!/usr/bin/env python3
"""The verdict of one run: peer.log and the plan it was flown with, judged by meter.evaluate.

    judge.py LOG PLAN [--json]

A log that is truncated, has no END or cannot be read is void. Exit code 0: every check passes;
1: a check fails; 3: void.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import meter  # noqa: E402


def plan_from_text(text: str) -> meter.Plan:
    """The stimulus of a METERPLAN 1 file as the model's Plan (what evaluate reads of it)."""
    head, edges, reqs, temps, windows, bursts = {}, [], [], [], [], []
    rows = text.splitlines()
    if len(rows) < 3 or rows[0] != "METERPLAN 1" or rows[-1] != "END":
        raise ValueError("not a complete METERPLAN 1 plan")
    for row in rows[1:-1]:
        key, *w = row.split(" ")
        if key == "temp":
            temps += [int(v) for v in w]
        elif key == "edge":
            edges.append(float(w[0]))
        elif key == "req":
            cmd, arg, nonce = meter.parse_request(bytes(int(b, 16) for b in w[2:]))
            reqs.append(meter.Req(float(w[1]), cmd, arg, nonce))
        elif key == "win":
            windows.append((float(w[1]), float(w[2])))
        elif key == "bwin":
            bursts.append((float(w[1]), float(w[2]), int(w[3])))
        else:
            head[key] = int(w[0])
    new = next((r.arg for r in reqs if r.cmd == meter.CMD_PERIOD), 0)
    return meter.Plan(0, head["level"], head["period_ms"], new, 0, edges, reqs, temps,
                      windows, bursts)


def checks_of(level: int) -> list:
    return (meter.CHECKS_L1 if level == 1 else meter.CHECKS_L2) + ["run-completes"]


def judge(lines: list, plan: meter.Plan, reasons: dict = None):
    """(verdicts {check: (result, reason)}, measurements)."""
    void = None
    # the peer's last line: a log that stops anywhere else was cut
    if not lines or lines[-1].split(" ")[1:] != ["END"]:
        void = "no END line at the end of the log"
    else:
        try:
            return meter.evaluate(lines, plan, reasons)
        except (ValueError, KeyError, IndexError, ZeroDivisionError) as e:
            void = f"unreadable log: {type(e).__name__}: {e}"
    return {c: ("void", void) for c in checks_of(plan.level)}, {}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("log", type=Path)
    ap.add_argument("plan", type=Path)
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    plan = plan_from_text(a.plan.read_text(encoding="ascii"))
    log = a.log.read_text(encoding="ascii", errors="replace") if a.log.is_file() else ""
    verdicts, m = judge(log.splitlines(), plan)
    if a.json:
        print(json.dumps({"verdicts": verdicts, "measured": m}))
    else:
        for check, (result, reason) in verdicts.items():
            print(f"{check:16} {result:5} {reason}".rstrip())
        print("measured " + " ".join(f"{k}={v:.0f}" for k, v in m.items()))
    results = {r for r, _ in verdicts.values()}
    return 3 if "void" in results else 1 if "fail" in results else 0


if __name__ == "__main__":
    raise SystemExit(main())
