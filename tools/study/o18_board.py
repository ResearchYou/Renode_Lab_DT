#!/usr/bin/env python3
"""o18 analysis: read the board rows (results.json and the plant logs) of the o15 matrix.

    o18_board.py MATRIX_DIR...   one JSON object per matrix level to stdout

For each label `NAME@sSEED` it reports the failed flight checks (from results.json) and,
from the validator's own rules on both flight logs, the relative distance beyond the limit
of every failed rule: (value - limit) / limit for a high limit, (limit - value) / limit for
a low limit, (|value| - limit) / limit for a symmetric limit. A failure that is a count
(limit 0) or a missing value has no distance and is marked "counted".
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted" / "tools")]

import flight_metrics as fm  # noqa: E402
import validate  # noqa: E402


def distance(rule) -> tuple[float | None, str]:
    if rule.value is None:
        return None, f"{rule.what}: missing ({rule.actual})"
    text = str(rule)
    if rule.high == 0 or rule.low == 0:
        return None, f"{text} [counted]"
    if rule.high < float("inf") and rule.value > rule.high:
        return (rule.value - rule.high) / abs(rule.high), text
    if rule.low > -float("inf") and rule.value < rule.low:
        return (rule.low - rule.value) / abs(rule.low), text
    return 0.0, text


def judge_flight(flight: Path) -> dict[str, list[tuple[float | None, str]]]:
    rows, events = validate._read_flight(flight)
    kind, fault_t = fm.fault_event(events)
    metrics = fm.measure(rows, events)
    out: dict[str, list[tuple[float | None, str]]] = {}
    for cid in validate.FLIGHT_IDS:
        if cid == "anti-windup" and kind == "stuck":
            continue
        args = (metrics[cid], fault_t) if cid == "failsafe-landing" else (metrics[cid],)
        for rule in getattr(validate, "rules_" + cid.replace("-", "_"))(*args):
            if not rule.ok:
                out.setdefault(cid, []).append(distance(rule))
    validate._read_flight.cache_clear()
    return out


def main(dirs: list[str]) -> None:
    result = {}
    for d in dirs:
        root = Path(d)
        level = root.name.split("-")[1]
        for label_dir in sorted(root.glob("p*/output/batch/*@s*")):
            label = label_dir.name
            checks = json.loads((label_dir / "results.json").read_text())["checks"]
            failed = {c["id"] for c in checks if not c["passed"] and c["id"] in validate.FLIGHT_IDS}
            rules: dict[str, list[tuple[float | None, str]]] = {}
            for flight in (label_dir / "output/logs/flight1", label_dir / "output/logs/flight2"):
                for cid, items in judge_flight(flight).items():
                    rules.setdefault(cid, []).extend(items)
            entry = {}
            for cid in sorted(failed | set(rules)):
                items = rules.get(cid, [])
                numeric = [dist for dist, _ in items if dist is not None]
                entry[cid] = {
                    "failed": cid in failed,
                    "distance": max(numeric) if numeric else None,
                    "counted": bool(items) and not numeric,
                    "rules": [text for _, text in items],
                }
            result.setdefault(level, {})[label] = entry
    print(json.dumps(result, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])