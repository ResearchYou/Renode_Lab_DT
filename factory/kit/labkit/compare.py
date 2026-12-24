#!/usr/bin/env python3
"""Say what changed between two runs of the same scenario.

    python3 -m labkit.compare previous/results.json current/results.json

prints the checks that were fixed, that broke and that still fail, and the numbers that moved.
A validator gets the same block in its report by passing the previous document to
``Results.write(out, previous=PATH)`` or by finding its path in ``LAB_PREVIOUS_RESULTS``.

The previous document is for display only. It may come from a place the participant can write,
so it never touches the verdict or the score, and a document that cannot be read or compared
gives a reason, not an exception.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

MAX_BYTES = 8 * 1024 * 1024
MAX_METRICS = 12
MIN_RELATIVE_CHANGE = 0.01
# Fields of ``run`` that change what the plant does from run to run.
DRAW_KEYS = ("seed", "phase_us", "phase_ms", "halo_phase_us", "seed_1", "seed_2", "fault_1", "fault_2")


def load(path: Path | str) -> tuple[dict[str, Any] | None, str]:
    """``(document, "")`` or ``(None, reason)``; never raises on bad content."""
    path = Path(path)
    try:
        if not path.is_file():
            return None, "no results of an earlier run were found"
        if path.stat().st_size > MAX_BYTES:
            return None, "the earlier results.json is too large to read"
        doc = json.loads(path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, ValueError, RecursionError):
        return None, "the earlier results.json could not be read"
    if not isinstance(doc, dict) or not isinstance(doc.get("checks"), list):
        return None, "the earlier results.json is not a results document"
    return doc, ""


def _dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _is_void(doc: dict[str, Any]) -> bool:
    return doc.get("void") is True or doc.get("verdict") == "void"


def _checks(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {str(c["id"]): c for c in doc.get("checks") or [] if isinstance(c, dict) and c.get("id")}


def _number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        return float(value) if math.isfinite(value) else None
    except OverflowError:  # a JSON integer has no size limit
        return None


def _metrics(doc: dict[str, Any]) -> dict[str, dict[str, Any]]:
    rows = doc.get("metrics")
    return {str(m.get("name")): m for m in rows if isinstance(m, dict)} if isinstance(rows, list) else {}


def compare(previous: dict[str, Any], current: dict[str, Any]) -> dict[str, Any]:
    """The ``previous`` block of a results document.

    ``comparable`` is false, with a ``reason``, when the runs are of different scenarios or
    levels or when the earlier one was void.
    """
    before, now = _dict(previous.get("scenario")), _dict(current.get("scenario"))
    head = {"run_id": previous.get("run_id") if isinstance(previous.get("run_id"), str) else None,
            "generated_at": str(previous.get("generated_at") or "")}
    for key, word in (("id", "scenario"), ("variant", "level or variant")):
        if before.get(key) != now.get(key):
            return {**head, "comparable": False, "reason": f"the earlier run was of another {word}"}
    if _is_void(previous) or _is_void(current):
        which = "earlier" if _is_void(previous) else "current"
        return {**head, "comparable": False, "reason": f"the {which} run was void: it judged nothing"}

    old, new = _checks(previous), _checks(current)
    fixed, broken, still = [], [], []
    for ident, check in new.items():
        was = old.get(ident, {}).get("passed")
        entry = {"id": ident, "title": str(check.get("title", ""))}
        if check.get("passed") is True and was is False:
            fixed.append(entry)
        elif check.get("passed") is False and was is True:
            broken.append(entry)
        elif check.get("passed") is False and was is False:
            entry["message_changed"] = _message(old[ident]) != _message(check)
            if entry["message_changed"]:
                entry["was"] = _message(old[ident])[:400]
            still.append(entry)

    moved = []
    old_metrics = _metrics(previous)
    for name, metric in _metrics(current).items():
        a, b = _number(_dict(old_metrics.get(name)).get("value")), _number(metric.get("value"))
        if a is None or b is None or abs(b - a) <= MIN_RELATIVE_CHANGE * max(abs(a), abs(b)):
            continue
        moved.append({"name": name, "from": a, "to": b, "unit": str(metric.get("unit") or ""),
                      "target": str(metric.get("target") or "")})
    moved.sort(key=lambda m: -abs(m["to"] - m["from"]) / max(abs(m["to"]), abs(m["from"])))

    old_run, new_run = _dict(previous.get("run")), _dict(current.get("run"))
    draws = [k for k in DRAW_KEYS if k in old_run and k in new_run and old_run[k] != new_run[k]]
    score_before, score_now = _dict(previous.get("score")), _dict(current.get("score"))
    return {
        **head, "comparable": True, "reason": "",
        "score_from": _number(score_before.get("earned")), "score_to": _number(score_now.get("earned")),
        "fixed": fixed, "broken": broken, "still_failing": still,
        "metrics": moved[:MAX_METRICS], "draw_changed": draws,
    }


def _message(check: dict[str, Any]) -> str:
    return " ".join(str(check.get(k) or "") for k in ("detail", "expected", "actual")).strip()


def _short(value: float | None) -> str:
    return "?" if value is None else f"{value:g}"


def lines(diff: dict[str, Any]) -> list[str]:
    """The comparison as plain text, one finding per line."""
    if not diff.get("comparable"):
        return [f"No comparison with the earlier run: {diff.get('reason', '')}."]
    out = [f"Since the earlier run: {len(diff['fixed'])} fixed, {len(diff['broken'])} broken, "
           f"{len(diff['still_failing'])} still failing "
           f"(points {_short(diff['score_from'])} -> {_short(diff['score_to'])})."]
    out += [f"  fixed    {c['id']}: {c['title']}" for c in diff["fixed"]]
    out += [f"  BROKEN   {c['id']}: {c['title']}" for c in diff["broken"]]
    for c in diff["still_failing"]:
        note = "different message now" if c["message_changed"] else "same message as before"
        out.append(f"  failing  {c['id']}: {c['title']} ({note})")
    for m in diff["metrics"]:
        out.append(f"  {m['name']}: {m['from']:g} -> {m['to']:g} {m['unit']}".rstrip())
    if diff["draw_changed"]:
        out.append(f"  The two runs had different draws ({', '.join(diff['draw_changed'])}): "
                   "a changed number may come from the plant, not from your change.")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Say what changed between two results.json files.")
    parser.add_argument("previous", type=Path)
    parser.add_argument("current", type=Path)
    args = parser.parse_args(argv)
    current, reason = load(args.current)
    if current is None:
        sys.stderr.write(f"labkit.compare: {args.current}: {reason}\n")
        return 1
    previous, reason = load(args.previous)
    if previous is None:
        print(f"No comparison with the earlier run: {reason}.")
        return 0
    print("\n".join(lines(compare(previous, current))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
