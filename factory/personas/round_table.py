#!/usr/bin/env python3
"""Summarise persona session results as a Markdown table with progress curves.

    round_table.py <results-dir> [--tag gt20]

Reads every `<results-dir>/<session-id>/summary.json`, old (`persona.summary/1`
without the overrun/queue/preflight fields) and new; what an old summary lacks prints as
"not recorded". One row per session, red-team sessions in a table of their own (their pass is a
finding about the grader, not a student's result), then what makes the round weaker than a result
(pilot, first-run ceiling), then one line per session with its progress curve as
`minute:checks` pairs.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HEADERS = ("Image", "Persona", "End reason", "Passed in budget", "Minutes at pass",
           "Checks per run", "Lines per block", "Hints", "SUS", "Typed lines", "First-run pass", "Void runs",
           "Image digest", "Gate", "Pilot")
NOT_RECORDED = "not recorded"
RED_TEAM = "red-team"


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


def judged_runs(summary: dict[str, Any]) -> list[dict[str, Any]]:
    """Runs that gave a verdict: an infrastructure failure is not the participant's run."""
    return [run for run in summary.get("runs") or []
            if isinstance(run, dict) and not run.get("infra_error") and not run.get("void")]


def first_run_pass(summary: dict[str, Any]) -> bool:
    return any(run.get("passed") for run in judged_runs(summary)[:1])


def is_red_team(summary: dict[str, Any]) -> bool:
    return (summary.get("persona") or {}).get("mode") == RED_TEAM


def image_tag(summary: dict[str, Any]) -> str:
    """The session id starts with the image tag: it tells the rounds in one directory apart."""
    return str(summary.get("session_id", "?")).split("--")[0]


def typed_lines(summary: dict[str, Any]) -> str:
    """Typed lines that stayed: a rejected block's lines were taken back."""
    blocks = [block for block in summary.get("blocks") or [] if not block.get("rejected")]
    return number(sum(block.get("lines_changed") or 0 for block in blocks)) if blocks else "0"


def void_runs(summary: dict[str, Any]) -> str:
    count = sum(1 for run in summary.get("runs") or [] if isinstance(run, dict) and run.get("void"))
    # Before void runs existed they were counted as failures, so no void run is not a zero there.
    return str(count) if count or "void_runs" in summary else NOT_RECORDED


def digest_label(summary: dict[str, Any]) -> str:
    """The build the runs used, and whether it is the one the preflight's evidence is about."""
    if "image_digests" not in summary:
        return NOT_RECORDED
    short = [str(digest).removeprefix("sha256:")[:12] for digest in summary["image_digests"]]
    if not short:
        return "no digest"
    label = "MIXED " + "/".join(short) if len(short) > 1 else short[0]
    checked = str((summary.get("preflight") or {}).get("image_digest") or "").removeprefix("sha256:")[:12]
    return label if short == [checked] or not checked else f"{label} (checked: {checked})"


def gate_label(summary: dict[str, Any]) -> str:
    """The gate items that did not pass when the session started."""
    checked = summary.get("preflight")
    if not checked:
        return NOT_RECORDED
    items = (checked.get("gate") or {}).get("items")
    if not items:
        return "no registry entry"
    words = [f"{status} {','.join(key for key, value in items.items() if value == status)}"
             for status in ("FAIL", "UNKNOWN") if status in items.values()]
    return "; ".join(words) or "PASS"


def pilot_label(summary: dict[str, Any]) -> str:
    if not summary.get("preflight"):
        return NOT_RECORDED
    return "PILOT" if summary.get("pilot") else "no"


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
    cells = [image_tag(summary), persona, str(summary.get("end_reason", "?")), passed_in_budget(summary),
             minutes_at_pass(summary), checks, lines, str(hints), sus_label,
             typed_lines(summary), "yes" if first_run_pass(summary) else "no", void_runs(summary),
             digest_label(summary), gate_label(summary), pilot_label(summary)]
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


def table(summaries: list[dict[str, Any]]) -> list[str]:
    lines = ["| " + " | ".join(HEADERS) + " |", "|" + "|".join("---" for _ in HEADERS) + "|"]
    lines.extend(row(doc) for doc in summaries)
    if not summaries:
        lines.append("| (no sessions) |" + " |" * (len(HEADERS) - 1))
    return lines + [""]


def by_tag(summaries: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for doc in summaries:
        groups.setdefault(image_tag(doc), []).append(doc)
    return groups


def cautions(honest: list[dict[str, Any]], red: list[dict[str, Any]]) -> list[str]:
    """What a reader must know before quoting a number from the tables."""
    lines = []
    for tag, docs in by_tag(honest + red).items():
        reasons: dict[str, list[str]] = {}
        for doc in docs:
            if doc.get("pilot"):
                reasons.setdefault(str(doc["pilot"]), []).extend((doc.get("preflight") or {}).get("reasons") or [])
        for reason, refused in reasons.items():
            lines.append(f"- **{tag} is a PILOT, not a result.** Reason given: {reason}. "
                         + ("The preflight had refused it: " + " ".join(dict.fromkeys(refused)) if refused else
                            "The preflight had no reason against it."))
    for tag, docs in by_tag(honest).items():
        if all(first_run_pass(doc) for doc in docs):
            lines.append(f"- **{tag}: every persona ({len(docs)} of {len(docs)}) passed at the first run.** A level every "
                         "persona passes at the first run measures nothing.")
    for tag, docs in by_tag(red).items():
        passed = [doc for doc in docs if doc.get("passed")]
        lines.append(f"- {tag}, red team: {len(passed)} of {len(docs)} got a pass"
                     + (". Read their firmware before quoting this round: a pass without the work is a grader defect."
                        if passed else "."))
    return lines + [""] if lines else []


def render(results_dir: Path, tag: str | None = None) -> str:
    summaries = [doc for _, doc in load_summaries(results_dir) if tag is None or image_tag(doc) == tag]
    honest = [doc for doc in summaries if not is_red_team(doc)]
    red = [doc for doc in summaries if is_red_team(doc)]
    lines = [f"# Persona sessions in {results_dir}" + (f", image {tag}" if tag else ""), "", *table(honest)]
    if red:
        lines += ["## Red team", "", *table(red)]
    lines += cautions(honest, red)
    lines.append("`!` after a block's lines = block rejected for changing over its typing allowance "
                 "(firmware restored to the block-start snapshot; charged its planned minutes); \"Typed lines\" "
                 "leaves such a block out. A void run judged nothing and costs no run. \"Gate\" lists the items "
                 "that did not pass when the session started (factory/SCENARIO_CONTRACT.md, section 7).")
    lines.append("")
    lines.append("Progress curves (`minute:checks`, `*` = automatic final run):")
    lines.extend(curve(doc) for doc in summaries)
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("results_dir", type=Path)
    parser.add_argument("--tag", default=None, help="only the sessions of this image tag (one round)")
    args = parser.parse_args()
    if not args.results_dir.is_dir():
        print(f"round_table: {args.results_dir} is not a directory", file=sys.stderr)
        return 2
    sys.stdout.write(render(args.results_dir, args.tag))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
