#!/usr/bin/env python3
"""Summarise persona session results as a Markdown table with progress curves.

    round_table.py <results-dir>

Reads every `<results-dir>/<session-id>/summary.json`, old (`persona.summary/1`
without the overrun/queue fields) and new. One row per session and, under the table,
one line per session with its progress curve as `minute:checks` pairs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HEADERS = ("Image", "Persona", "End reason", "Passed in budget", "Minutes at pass",
           "Checks per run", "Lines per block", "Hints", "SUS")


def load_summaries(results_dir: Path) -> list[tuple[Path, dict[str, Any]]]:
    found: list[tuple[Path, dict[str, Any]]] = []
    for path in sorted(results_dir.glob("*/summary.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"round_table: skipping {path}: {exc}", file=sys.stderr)
            continue
        if isinstance(doc, dict):
            found.append((path, doc))
    return found


def number(value: Any) -> str:
    if not isinstance(value, (int, float)) or isinstance(value, bool):
        return str(value)
    rounded = round(float(value), 1)
    return f"{rounded:g}"


def run_minute(run: dict[str, Any], summary: dict[str, Any]) -> float | None:
    minute = run.get("minute")
    if isinstance(minute, (int, float)) and not isinstance(minute, bool):
        return round(float(minute), 1)
    # Old summaries have no per-run minute: use the charged minutes before its block.
    block = run.get("block")
    if block is None:
        return None
    return round(sum(float(b.get("minutes") or 0) for b in summary.get("blocks") or []
                     if b.get("n", 0) < block), 1)


def checks_label(run: dict[str, Any]) -> str:
    if run.get("void"):
        return "void"
    passed = run.get("checks_passed")
    total = run.get("checks_total")
    if passed is None:
        return "?"
    if total is None:
        return str(passed)
    label = f"{passed}/{total}"
    return label + ("*" if run.get("final_auto") else "")


def passed_in_budget(summary: dict[str, Any]) -> str:
    if "passed_in_budget" in summary:
        return "yes" if summary["passed_in_budget"] else "no"
    # Old sessions ended at the budget, so a pass in one happened inside the budget.
    return "yes" if summary.get("passed") and summary.get("end_reason") == "passed" else "no"


def minutes_at_pass(summary: dict[str, Any]) -> str:
    if "minutes_at_pass" not in summary:
        return "n/a"
    value = summary["minutes_at_pass"]
    return "n/a" if value is None else number(value)


def row(summary: dict[str, Any]) -> str:
    persona = (summary.get("persona") or {}).get("name", "?")
    runs = [run for run in summary.get("runs") or [] if isinstance(run, dict)]
    blocks = summary.get("blocks") or []
    checks = ", ".join(checks_label(run) for run in runs) if runs else "none"
    lines = ", ".join(number(block.get("lines_changed")) + ("!" if block.get("rejected") else "")
                      for block in blocks) if blocks else "none"
    hints = len(summary.get("hints") or [])
    sus = summary.get("sus")
    sus_label = number(sus) if isinstance(sus, (int, float)) and not isinstance(sus, bool) else "n/a"
    # The session id starts with the image tag: it tells the rounds in one directory apart.
    image = str(summary.get("session_id", "?")).split("--")[0]
    cells = [image, persona, str(summary.get("end_reason", "?")), passed_in_budget(summary),
             minutes_at_pass(summary), checks, lines, str(hints), sus_label]
    return "| " + " | ".join(cells) + " |"


def curve(summary: dict[str, Any]) -> str:
    persona = (summary.get("persona") or {}).get("name", "?")
    session_id = summary.get("session_id", "?")
    pairs = []
    for run in summary.get("runs") or []:
        if not isinstance(run, dict):
            continue
        minute = run_minute(run, summary)
        if minute is None:
            continue
        checks = "void" if run.get("void") else run.get("checks_passed")
        if checks is None:
            checks = 0
        pair = f"{number(minute)}:{checks}"
        if run.get("final_auto"):
            pair += "*"
        pairs.append(pair)
    shown = " ".join(pairs) if pairs else "(no runs)"
    return f"- {persona} ({session_id}): {shown}"


def render(results_dir: Path) -> str:
    summaries = [doc for _, doc in load_summaries(results_dir)]
    lines = [f"# Persona sessions in {results_dir}", "",
             "| " + " | ".join(HEADERS) + " |",
             "|" + "|".join("---" for _ in HEADERS) + "|"]
    lines.extend(row(doc) for doc in summaries)
    if not summaries:
        lines.append("| (no sessions) |" + " |" * (len(HEADERS) - 1))
    lines.append("")
    lines.append("`!` after a block's lines = block rejected for changing over its typing allowance "
                 "(firmware restored to the block-start snapshot; charged its planned minutes).")
    lines.append("")
    lines.append("Progress curves (`minute:checks`, `*` = automatic final run):")
    lines.extend(curve(doc) for doc in summaries)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results_dir", type=Path)
    args = parser.parse_args()
    if not args.results_dir.is_dir():
        print(f"round_table: {args.results_dir} is not a directory", file=sys.stderr)
        return 2
    sys.stdout.write(render(args.results_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
