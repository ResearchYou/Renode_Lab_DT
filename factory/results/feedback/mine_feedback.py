#!/usr/bin/env python3
"""Turn every persona session's feedback.json into the tables of FEEDBACK-TABLES.md.

    python3 factory/results/feedback/mine_feedback.py            # writes FEEDBACK-TABLES.md
    python3 factory/results/feedback/mine_feedback.py --uncoded  # stuck points without a code

Stuck points carry a code given by hand (one reader, one primary cause per point) in
``stuck_codes.csv``; a new session's points show up as ``uncoded`` until someone reads them.
Suggestions and best moments are free text matched by the word patterns below, so their
counts are a lower bound; one suggestion can count under several themes.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Iterable

HERE = Path(__file__).resolve().parent
PERSONAS = HERE.parent / "personas"
CODES_FILE = HERE / "stuck_codes.csv"
OUTPUT = HERE / "FEEDBACK-TABLES.md"
UNCODED = "uncoded"

# code: (side, label). "harness" is about how personas are run, not about the lab.
CATEGORIES: dict[str, tuple[str, str]] = {
    "difficulty": ("lab", "Real difficulty: the information was there, the work was hard"),
    "wording": ("lab", "Statement: ambiguous, dense, undefined or missing rule"),
    "report": ("lab", "Report or check output: the message does not say what went wrong"),
    "visibility": ("lab", "No view of the state: a printf had to be added to see it"),
    "loop": ("lab", "Feedback loop: a compile slip or one hypothesis costs a twin run"),
    "example": ("lab", "Missing example, expected value or sample test"),
    "background": ("lab", "C or toolchain background (pointers, -Werror, declarations)"),
    "scenario": ("lab", "Scenario or grader defect (limit, stimulus, statement against check)"),
    "hint": ("lab", "Hints did not cover the blocked part"),
    "none": ("lab", "Not stuck (said so)"),
    "platform": ("platform", "Platform failure (run or check did not start)"),
    "clock": ("harness", "Typing clock, run caps, check caps"),
    "artifact": ("harness", "Persona sandbox (no shell, lost edits, wrapper usage)"),
    UNCODED: ("lab", "Not read yet"),
}

SUGGESTION_THEMES: dict[str, str] = {
    "Expected and actual value in the failing line": r"expected (?:vs|value|and|bytes|status|label|slot|next|key|boot)|got[- =]|actual (?:value|label)|both values|assertion(?:'s)? (?:text|values|expression)|which (?:individual )?(?:vector|call|record)|failing assertion",
    "Worked example, diagram or small I/O sample": r"worked|diagram|input/output|i/o|small example|short example|tiny example|sample i/o|slot map|timing diagram|examples? near|failing check examples",
    "Define a term, unit or bound; state a rule once": r"glossary|define\b|definition|abbreviat|spell out|say (?:explicitly|clearly|plainly)|state (?:explicitly|clearly|plainly|whether|in the)|clarify|numeric bounds|unit table|make .*wording|restate",
    "More sample tests (corner cases are only in the graded suite)": r"sample (?:test|check|suite)s?|visible test|public sample|ship (?:the|one|exactly)|native test (?:file|that)|graded native test",
    "Faster run, or progress while it runs": r"faster|progress|stream|heartbeat during|shorten the twin|queue or wait|2-4 minute|partial results|hang for|sooner",
    "Compile-only or native check that costs no run": r"compile-only|compile without|build-only|native[- ]test-only|sample tests only|without a (?:full )?(?:renode|2-4|twin)|fast native|native 'check'|only the vectors|without spending|costs no run|lint command",
    "Show node logs or the trace around the failure": r"\blogs?\b.*(?:report|expose|show|section|print)|(?:show|expose|print|include).*\blogs?\b|tag-sample|gateway evidence|trace (?:or|in) |lock holder|dump",
    "Mark the failing window or event on the plot or timeline": r"timeline|chart|plot\b|fault window|highlight|window boundaries|which command or plan event|plan events|coincides",
    "Shorter statement, the task first": r"too much text|way too long|shorten the problem|less prose|less protocol text|cut the problem|closer to the top|near the top|first screen|one-screen",
    "Fewer or split tasks": r"split|two labs|fewer todos|milestones|smaller (?:guided|blocks|checkpoints)|staged",
    "Quiet the log noise": r"unhandled|warning(?:s)? .*(?:run|log|script)|summari[sz]e the 64|drop the warnings|filter (?:or|the)",
    "Hints by topic, or tied to the failing check": r"hints?\b.*(?:topic|cover|follow|specific|schedule)|hint ladder|hint for the|hint-level",
    "Name the platform failure, retry by itself": r"platform (?:fail|error)|code 255|container not up|infrastructure|start reliably|lab harness itself",
    "Typing clock and caps (persona harness)": r"typing|typed|line budget|allowance|changed lines|check runs per block|per block|line count|line-count|paste a|time budget",
}

PRAISE_THEMES: dict[str, str] = {
    "Checks turning green after the right fix": r"green|passed|pass(?:es)?\b|\d+/\d+|\d+ of \d+|0 failures|failures=0",
    "A physical or protocol effect visible in the numbers": r"latency|p99|restored counter|recovered|epoch|dwell|energy|error \d|clone|rejected|recovery|landing",
    "The statement or its worked example": r"spec|statement|worked example|table|register map|contract",
    "An exact reference value matching": r"byte for byte|vector|crc 0x|known answer|matched",
}


def load_sessions(root: Path) -> list[dict[str, Any]]:
    """One dict per feedback.json: scenario, session, period, mode, feedback, summary."""
    out = []
    for path in sorted(root.glob("*/*/feedback.json")):
        scenario, session = path.parent.parent.name, path.parent.name
        summary_path = path.with_name("summary.json")
        summary = json.loads(summary_path.read_text("utf-8")) if summary_path.is_file() else {}
        stamp = session.rsplit("--", 1)[-1][:8]
        out.append({
            "scenario": scenario,
            "session": session,
            "period": "old" if stamp < "20261223" else "new",
            "mode": (summary.get("persona") or {}).get("mode", "solve"),
            "feedback": json.loads(path.read_text("utf-8")),
            "summary": summary,
        })
    return out


def load_codes(path: Path) -> dict[tuple[str, str, int], str]:
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    codes = {}
    for row in rows:
        if row["code"] not in CATEGORIES:
            raise ValueError(f"unknown code {row['code']!r} for {row['session']}#{row['index']}")
        codes[(row["scenario"], row["session"], int(row["index"]))] = row["code"]
    return codes


def stuck_points(sessions: Iterable[dict[str, Any]],
                 codes: dict[tuple[str, str, int], str]) -> list[dict[str, Any]]:
    out = []
    for s in sessions:
        for i, point in enumerate(s["feedback"].get("stuck_points") or []):
            out.append({
                "scenario": s["scenario"], "session": s["session"], "period": s["period"], "index": i,
                "minutes": float(point.get("minutes") or 0),
                "code": codes.get((s["scenario"], s["session"], i), UNCODED),
                "what": str(point.get("what", "")), "resolved_by": str(point.get("resolved_by", "")),
            })
    return out


def themes(texts: Iterable[tuple[str, str]], patterns: dict[str, str]) -> dict[str, dict[str, set[int]]]:
    """theme -> scenario -> indices of the texts that match."""
    compiled = {name: re.compile(p, re.IGNORECASE) for name, p in patterns.items()}
    hits: dict[str, dict[str, set[int]]] = {name: defaultdict(set) for name in patterns}
    for index, (scenario, text) in enumerate(texts):
        for name, pattern in compiled.items():
            if pattern.search(text):
                hits[name][scenario].add(index)
    return hits


def _table(head: list[str], rows: Iterable[Iterable[Any]]) -> list[str]:
    lines = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    lines += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return lines + [""]


def _median(values: list[float]) -> str:
    return f"{statistics.median(values):.0f}" if values else "-"


def render(sessions: list[dict[str, Any]], codes: dict[tuple[str, str, int], str]) -> str:
    points = stuck_points(sessions, codes)
    scenarios = sorted({s["scenario"] for s in sessions})
    total_minutes = sum(p["minutes"] for p in points)
    out = [
        "# What the persona sessions say about the lab", "",
        "Generated by `mine_feedback.py`; do not edit. Codes: `stuck_codes.csv` (by hand, one reader, "
        "one primary cause per point). Personas are language models playing students: read the counts "
        "as a ranking of problems, not as student statistics. Minutes are the persona's own estimate.", "",
        f"Sessions read: **{len(sessions)}**. Stuck points: **{len(points)}**, "
        f"**{total_minutes:.0f} minutes**. Suggestions: "
        f"**{sum(len(s['feedback'].get('suggestions') or []) for s in sessions)}**.", "",
        "## Stuck points by cause", "",
        "Rounds up to 16 December ran on early images and an early harness; the two right columns are "
        "the state of 23 and 24 December.", "",
    ]
    rows = []
    for code, (side, label) in CATEGORIES.items():
        mine = [p for p in points if p["code"] == code]
        if not mine:
            continue
        new = [p for p in mine if p["period"] == "new"]
        rows.append((sum(p["minutes"] for p in mine), [
            side, label, len(mine), f"{sum(p['minutes'] for p in mine):.0f}",
            f"{100 * sum(p['minutes'] for p in mine) / total_minutes:.0f} %" if total_minutes else "-",
            _median([p["minutes"] for p in mine]), len(new), f"{sum(p['minutes'] for p in new):.0f}"]))
    rows.sort(key=lambda r: (["lab", "platform", "harness"].index(r[1][0]), -r[0]))
    out += _table(["Side", "Cause", "Points", "Minutes", "Share", "Median min", "Points 23-24 Dec",
                   "Minutes 23-24 Dec"], [r[1] for r in rows])
    for side in ("lab", "platform", "harness"):
        mine = [p for p in points if CATEGORIES[p["code"]][0] == side]
        out.append(f"- {side}: {len(mine)} points, {sum(p['minutes'] for p in mine):.0f} minutes")
    out += ["", "## Minutes per scenario and cause", ""]
    used = [c for c in CATEGORIES if any(p["code"] == c for p in points)]
    cells = defaultdict(float)
    for p in points:
        cells[p["scenario"], p["code"]] += p["minutes"]
    out += _table(["Scenario", "Sessions", "Points"] + used, [
        [sc, sum(s["scenario"] == sc for s in sessions), sum(p["scenario"] == sc for p in points)]
        + [f"{cells[sc, c]:.0f}" if cells[sc, c] else "" for c in used] for sc in scenarios])

    unresolved = [p for p in points if re.search(
        r"not resolved|unresolved|never|still open|stays open|ran out|session end|out of time|^nothing",
        p["resolved_by"], re.IGNORECASE)]
    out += [f"Not resolved in the session, by the persona's words: {len(unresolved)} points, "
            f"{sum(p['minutes'] for p in unresolved):.0f} minutes.", "",
            "## Suggestions that recur", ""]
    texts = [(s["scenario"], str(t)) for s in sessions for t in (s["feedback"].get("suggestions") or [])]
    hits = themes(texts, SUGGESTION_THEMES)
    order = sorted(hits, key=lambda n: (-len(hits[n]), -sum(map(len, hits[n].values()))))
    out += _table(["Theme", "Suggestions", "Scenarios", "Where"], [
        [n, sum(map(len, hits[n].values())), len(hits[n]),
         ", ".join(f"{sc} {len(ix)}" for sc, ix in sorted(hits[n].items(), key=lambda kv: -len(kv[1])))]
        for n in order])
    matched = set().union(*(ix for by in hits.values() for ix in by.values())) if texts else set()
    out += [f"{len(texts) - len(matched)} of {len(texts)} suggestions match no theme.", "",
            "## What is praised (`best_moment`)", ""]
    praise = themes([(s["scenario"], str(s["feedback"].get("best_moment", ""))) for s in sessions], PRAISE_THEMES)
    out += _table(["Theme", "Sessions", "Scenarios"], sorted(
        ([n, sum(map(len, by.values())), len(by)] for n, by in praise.items()), key=lambda r: -r[1]))

    out += ["## Ratings per scenario (1 to 5, mean) and SUS (median)", ""]
    keys = ["task_clarity", "difficulty", "fun", "learning", "report_usefulness", "error_messages",
            "realism", "hints_quality"]
    rating_rows = []
    for sc in scenarios:
        mine_s = [s for s in sessions if s["scenario"] == sc]
        cells_r: list[Any] = [sc, len(mine_s)]
        for k in keys:
            vals = [s["feedback"]["ratings"][k] for s in mine_s
                    if isinstance((s["feedback"].get("ratings") or {}).get(k), (int, float))]
            cells_r.append(f"{statistics.mean(vals):.1f}" if vals else "-")
        sus = [s["summary"]["sus"] for s in mine_s if isinstance(s["summary"].get("sus"), (int, float))]
        rating_rows.append(cells_r + [_median(sus)])
    out += _table(["Scenario", "Sessions"] + keys + ["SUS"], rating_rows)
    end = Counter(s["summary"].get("end_reason", "unknown") for s in sessions)
    out += ["End reasons: " + ", ".join(f"{k} {v}" for k, v in end.most_common()) + ".", ""]
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--personas", type=Path, default=PERSONAS)
    parser.add_argument("--codes", type=Path, default=CODES_FILE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--uncoded", action="store_true", help="print stuck points without a code and stop")
    args = parser.parse_args(argv)
    sessions, codes = load_sessions(args.personas), load_codes(args.codes)
    if args.uncoded:
        for p in stuck_points(sessions, codes):
            if p["code"] == UNCODED:
                print(f"{p['scenario']},{p['session']},{p['index']}\t{p['minutes']:.0f} min\t{p['what']}")
        return 0
    args.output.write_text(render(sessions, codes), encoding="utf-8")
    print(f"{args.output}: {len(sessions)} sessions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
