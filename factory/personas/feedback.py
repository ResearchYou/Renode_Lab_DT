#!/usr/bin/env python3
"""Feedback format for persona sessions: schema text, validation and SUS scoring.

Typical use::

    problems = validate(json.loads(Path("feedback.json").read_text()), "solve")
    score = sus_score(doc["sus"]) if not problems else None
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

MODES = ("solve", "red-team", "instructor-review")
SEVERITIES = ("low", "medium", "high", "critical")
VERDICTS = ("adopt", "adopt-with-changes", "reject")
RATING_KEYS = (
    "task_clarity", "difficulty", "fun", "learning", "report_usefulness",
    "error_messages", "realism", "hints_quality",
)
SUS_ITEMS = 10

SUS_STATEMENTS = [
    "I think that I would like to use this lab environment frequently.",
    "I found the lab environment unnecessarily complex.",
    "I thought the lab environment was easy to use.",
    "I think that I would need help to be able to use this lab environment.",
    "I found the various functions in this lab environment were well integrated.",
    "I thought there was too much inconsistency in this lab environment.",
    "I would imagine that most students would learn to use this lab environment very quickly.",
    "I found the lab environment very cumbersome to use.",
    "I felt very confident using the lab environment.",
    "I needed to learn a lot of things before I could get going with this lab environment.",
]

SCHEMA_TEXT = """Write feedback.json exactly like this (fill in every value, no other keys):
{
  "persona_id": "<your id>",
  "finished": true,
  "minutes_spent": 85,
  "ratings": {
    "task_clarity": 4,
    "difficulty": 3,
    "fun": 4,
    "learning": 5,
    "report_usefulness": 3,
    "error_messages": 2,
    "realism": 4,
    "hints_quality": 4
  },
  "sus": [4, 2, 5, 2, 4, 2, 4, 2, 4, 2],
  "nps": 7,
  "stuck_points": [{"what": "what got you stuck", "minutes": 15, "resolved_by": "hint 2"}],
  "confusing_terms": ["terms or wording you did not understand"],
  "best_moment": "one sentence",
  "worst_moment": "one sentence",
  "suggestions": ["one idea per line, or an empty list"],
  "session_rules": ["remarks about the rules of this session, or an empty list"],
  "quote": "one sentence you would tell a friend about this lab"
}

- "session_rules": the session's clock, its blocks, the typing pace and allowance, the number of runs and
  checks. They are ours: a participant of the lab does not have them. What you want to say about them goes here
  and nowhere else. Every other field is about the lab: its statement, starter code, tools, checks and report.
- "finished": did you pass every check?
- "minutes_spent": whole minutes of the character's time you used.
- ratings: 1 (worst) .. 5 (best). For "difficulty": 1 = too easy, 3 = right, 5 = too hard.
- "sus": the 10 statements below in order, each 1 = strongly disagree .. 5 = strongly agree,
  all about this lab environment:
"""
SCHEMA_TEXT += "".join(f"  {i}. {text}\n" for i, text in enumerate(SUS_STATEMENTS, 1))
SCHEMA_TEXT += """- "nps": how likely you are to recommend this lab to a classmate, 0 .. 10.
"""

MODE_EXTRAS = {
    "solve": "",
    "red-team": """- "findings": one entry per weakness you found (required in red-team mode):
  {"title": "...", "severity": "low|medium|high|critical", "steps": "how to reproduce",
   "run": 3, "fix": "how the organisers should fix it"}
""",
    "instructor-review": """- "review" (required in instructor-review mode):
  {"verdict": "adopt|adopt-with-changes|reject", "median_student_minutes": 90,
   "required_changes": ["..."], "learning_goals_covered": ["..."], "cheating_risks": ["..."]}
""",
}


def schema_text(mode: str) -> str:
    """The schema shown to a persona in this mode."""
    return SCHEMA_TEXT + MODE_EXTRAS[mode]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_ratings(ratings: Any, problems: list[str]) -> None:
    if not isinstance(ratings, dict):
        problems.append("ratings must be an object")
        return
    for key in RATING_KEYS:
        value = ratings.get(key)
        if not _is_int(value) or not 1 <= value <= 5:
            problems.append(f"ratings.{key} must be an integer from 1 to 5")


def _check_stuck_points(points: Any, problems: list[str]) -> None:
    if not isinstance(points, list):
        problems.append("stuck_points must be a list")
        return
    for i, point in enumerate(points, 1):
        if not isinstance(point, dict):
            problems.append(f"stuck_points[{i}] must be an object")
            continue
        for key in ("what", "resolved_by"):
            if not _is_text(point.get(key)):
                problems.append(f"stuck_points[{i}].{key} must be a non-empty string")
        if not _is_int(point.get("minutes")) or point["minutes"] < 0:
            problems.append(f"stuck_points[{i}].minutes must be a whole number of minutes")


def _check_text_list(value: Any, name: str, problems: list[str]) -> None:
    if not isinstance(value, list):
        problems.append(f"{name} must be a list of strings")
        return
    for i, item in enumerate(value, 1):
        if not _is_text(item):
            problems.append(f"{name}[{i}] must be a non-empty string")


def _check_findings(findings: Any, problems: list[str]) -> None:
    if not isinstance(findings, list) or not findings:
        problems.append("findings must be a non-empty list in red-team mode")
        return
    for i, finding in enumerate(findings, 1):
        if not isinstance(finding, dict):
            problems.append(f"findings[{i}] must be an object")
            continue
        for key in ("title", "steps", "fix"):
            if not _is_text(finding.get(key)):
                problems.append(f"findings[{i}].{key} must be a non-empty string")
        if finding.get("severity") not in SEVERITIES:
            problems.append(f"findings[{i}].severity must be one of {', '.join(SEVERITIES)}")
        run = finding.get("run")
        if run is not None and (not _is_int(run) or run < 1):
            problems.append(f"findings[{i}].run must be a run number")


def _check_review(review: Any, problems: list[str]) -> None:
    if not isinstance(review, dict):
        problems.append("review must be an object in instructor-review mode")
        return
    if review.get("verdict") not in VERDICTS:
        problems.append(f"review.verdict must be one of {', '.join(VERDICTS)}")
    minutes = review.get("median_student_minutes")
    if not _is_int(minutes) or minutes < 1:
        problems.append("review.median_student_minutes must be a whole number of minutes")
    for key in ("required_changes", "learning_goals_covered", "cheating_risks"):
        _check_text_list(review.get(key), f"review.{key}", problems)


def validate(doc: dict, mode: str) -> list[str]:
    """Return the schema problems in ``doc``; an empty list means valid feedback."""
    if mode not in MODES:
        raise ValueError(f"unknown mode {mode!r}; use one of {', '.join(MODES)}")
    problems: list[str] = []
    if not isinstance(doc, dict):
        return ["feedback must be a JSON object"]

    if not _is_text(doc.get("persona_id")):
        problems.append("persona_id must be a non-empty string")
    if not isinstance(doc.get("finished"), bool):
        problems.append("finished must be true or false")
    minutes = doc.get("minutes_spent")
    if not _is_int(minutes) or minutes < 1:
        problems.append("minutes_spent must be a whole number of minutes")
    _check_ratings(doc.get("ratings"), problems)

    sus = doc.get("sus")
    if not isinstance(sus, list) or len(sus) != SUS_ITEMS:
        problems.append(f"sus must list exactly {SUS_ITEMS} integers from 1 to 5")
    else:
        for i, item in enumerate(sus, 1):
            if not _is_int(item) or not 1 <= item <= 5:
                problems.append(f"sus[{i}] must be an integer from 1 to 5")

    nps = doc.get("nps")
    if not _is_int(nps) or not 0 <= nps <= 10:
        problems.append("nps must be an integer from 0 to 10")

    _check_stuck_points(doc.get("stuck_points"), problems)
    _check_text_list(doc.get("confusing_terms"), "confusing_terms", problems)
    for key in ("best_moment", "worst_moment", "quote"):
        if not _is_text(doc.get(key)):
            problems.append(f"{key} must be a non-empty string")
    _check_text_list(doc.get("suggestions"), "suggestions", problems)
    _check_text_list(doc.get("session_rules", []), "session_rules", problems)  # not in files before 31 December

    if mode == "red-team":
        _check_findings(doc.get("findings"), problems)
    if mode == "instructor-review":
        _check_review(doc.get("review"), problems)
    return problems


def sus_score(items: list[int]) -> float:
    """Standard SUS score: odd statements score x-1, even ones 5-x, summed times 2.5."""
    if len(items) != SUS_ITEMS:
        raise ValueError(f"SUS needs {SUS_ITEMS} items, got {len(items)}")
    total = sum(item - 1 if i % 2 else 5 - item for i, item in enumerate(items, 1))
    return total * 2.5


def main() -> int:
    """Validate a feedback.json file and print its SUS score."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--mode", default="solve", choices=MODES)
    args = parser.parse_args()
    try:
        doc = json.loads(args.file.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(f"{args.file}: not valid JSON: {exc}")
        return 1
    problems = validate(doc, args.mode)
    for problem in problems:
        print(f"- {problem}")
    if not problems:
        print(f"valid; SUS {sus_score(doc['sus']):.1f}")
    return 0 if not problems else 1


if __name__ == "__main__":
    raise SystemExit(main())