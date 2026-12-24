#!/usr/bin/env python3
"""All persona rounds in one table, computed from the session records.

    persona_table.py [--records DIR] [--out DIR] [--check]

Reads `<records>/<scenario>/<session>/summary.json` and `feedback.json`, and writes
`persona_rounds.csv`, `persona_sessions.csv` and `persona_table.md` to the output
directory. With the default output directory it also puts the round table and the totals
between the two markers in `results-personas.md`. `--check` writes nothing and exits 1 when
the files on disk differ from what the records give now.

Rules (each one is a decision, so each is stated here and in the generated file):

- A round is all sessions of one scenario with one image tag, ordered by start time. A new
  round starts when a persona who already took part in the round starts again.
- "In budget" uses the record's `passed_in_budget`. Records older than that field come from
  a harness that ended a session at its budget: a pass there counts as in budget and is
  marked `~`.
- "Minutes at pass" uses the record's `minutes_at_pass`. Older records do not hold it: the
  charged minutes up to and including the block of the first passing run are an upper bound,
  marked `<=`. A record with no charged minutes gives no value.
- "First run" means the first counted run of the session passed. Runs with an infrastructure
  error, void runs and automatic final runs are not counted.
- SUS is recomputed from the ten answers in `feedback.json`.
- Red-team sessions are part of the totals and are counted in their own column.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import statistics
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
RECORDS = HERE.parents[1] / "results" / "personas"
OUT = HERE.parent / "data"
DOC = HERE.parent / "results-personas.md"
BEGIN, END = "<!-- persona table: begin -->", "<!-- persona table: end -->"

SESSION_FIELDS = ("scenario", "image", "round", "session", "date", "persona", "mode", "passed",
                  "in_budget", "budget_inferred", "overrun_pass", "minutes_at_pass",
                  "minutes_estimated", "minutes_charged", "runs_counted", "runs_not_counted",
                  "first_pass_run", "first_run_pass", "hints", "sus", "sus_recorded", "end_reason")
ROUND_FIELDS = ("scenario", "image", "round", "date", "sessions", "red_team", "passed", "in_budget",
                "budget_inferred", "overrun", "median_minutes", "minutes_known",
                "minutes_estimated", "mean_sus", "sus_known", "hints", "sessions_with_hints",
                "first_run_pass")


def sus_score(answers: Any) -> float | None:
    """The standard SUS score: odd items minus 1, even items from 5, times 2.5."""
    if not isinstance(answers, list) or len(answers) != 10:
        return None
    if not all(isinstance(a, (int, float)) and not isinstance(a, bool) and 1 <= a <= 5
               for a in answers):
        return None
    return 2.5 * sum((a - 1) if i % 2 == 0 else (5 - a) for i, a in enumerate(answers))


def counted(run: dict[str, Any]) -> bool:
    return not (run.get("infra_error") or run.get("void") or run.get("final_auto"))


def minutes_at_pass(doc: dict[str, Any]) -> tuple[float | None, bool]:
    """Minutes of the pass and whether the value is an upper-bound estimate."""
    if not doc.get("passed"):
        return None, False
    if doc.get("minutes_at_pass") is not None:
        return float(doc["minutes_at_pass"]), False
    passing = next((r for r in doc.get("runs") or [] if r.get("passed") and counted(r)), None)
    if passing is None or passing.get("block") is None:
        return None, False
    total = sum(float(b.get("minutes") or 0) for b in doc.get("blocks") or []
                if b.get("n", 0) <= passing["block"])
    return (total, True) if total > 0 else (None, False)


def session_row(scenario: str, doc: dict[str, Any], feedback: dict[str, Any]) -> dict[str, Any]:
    session = doc["session_id"]
    image, _, rest = session.partition("--")
    persona, _, stamp = rest.partition("--")
    runs = [r for r in doc.get("runs") or [] if counted(r)]
    passed = bool(doc.get("passed"))
    recorded = doc.get("passed_in_budget")
    in_budget = passed if recorded is None else bool(recorded)
    minutes, estimated = minutes_at_pass(doc)
    first = next((i for i, r in enumerate(runs, 1) if r.get("passed")), None)
    return {
        "scenario": scenario, "image": image, "round": 0, "session": session,
        "date": f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}", "stamp": stamp,
        "persona": (doc.get("persona") or {}).get("id", persona),
        "mode": (doc.get("persona") or {}).get("mode", ""),
        "passed": passed, "in_budget": in_budget,
        "budget_inferred": passed and recorded is None,
        "overrun_pass": passed and not in_budget,
        "minutes_at_pass": minutes, "minutes_estimated": estimated,
        "minutes_charged": round(sum(float(b.get("minutes") or 0)
                                     for b in doc.get("blocks") or []), 2),
        "runs_counted": len(runs), "runs_not_counted": len(doc.get("runs") or []) - len(runs),
        "first_pass_run": first, "first_run_pass": first == 1,
        "hints": len(doc.get("hints") or []), "sus": sus_score(feedback.get("sus")),
        "sus_recorded": doc.get("sus"), "end_reason": doc.get("end_reason", ""),
    }


def load(records: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(records.glob("*/*/summary.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        answers = path.with_name("feedback.json")
        feedback = json.loads(answers.read_text(encoding="utf-8")) if answers.exists() else {}
        rows.append(session_row(path.parts[-3], doc, feedback))
    return assign_rounds(rows)


def assign_rounds(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Number the rounds of one image; a persona who starts again starts a new round."""
    rows = sorted(rows, key=lambda r: (r["scenario"], r["image"], r["stamp"], r["persona"]))
    key, seen, number = None, set(), 0
    for row in rows:
        if (row["scenario"], row["image"]) != key:
            key, seen, number = (row["scenario"], row["image"]), set(), 1
        elif row["persona"] in seen:
            seen, number = set(), number + 1
        seen.add(row["persona"])
        row["round"] = number
    return rows


def round_rows(sessions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[tuple[str, str, int], list[dict[str, Any]]] = {}
    for row in sessions:
        groups.setdefault((row["scenario"], row["image"], row["round"]), []).append(row)
    out = [dict(zip(("scenario", "image", "round"), key), **aggregate(group))
           for key, group in groups.items()]
    return sorted(out, key=lambda r: (r["scenario"], r["first_stamp"]))


def aggregate(group: list[dict[str, Any]]) -> dict[str, Any]:
    minutes = [r["minutes_at_pass"] for r in group if r["minutes_at_pass"] is not None]
    sus = [r["sus"] for r in group if r["sus"] is not None]
    return {
        "first_stamp": min(r["stamp"] for r in group), "date": min(r["date"] for r in group),
        "sessions": len(group), "red_team": sum(r["mode"] == "red-team" for r in group),
        "passed": sum(r["passed"] for r in group),
        "in_budget": sum(r["in_budget"] for r in group),
        "budget_inferred": any(r["budget_inferred"] for r in group),
        "overrun": sum(r["overrun_pass"] for r in group),
        "median_minutes": round(statistics.median(minutes), 1) if minutes else None,
        "minutes_known": len(minutes),
        "minutes_estimated": any(r["minutes_estimated"] for r in group),
        "mean_sus": round(statistics.fmean(sus), 1) if sus else None, "sus_known": len(sus),
        "hints": sum(r["hints"] for r in group),
        "sessions_with_hints": sum(r["hints"] > 0 for r in group),
        "first_run_pass": sum(r["first_run_pass"] for r in group),
    }


def to_csv(rows: list[dict[str, Any]], fields: tuple[str, ...]) -> str:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({f: int(row[f]) if isinstance(row[f], bool) else row[f] for f in fields})
    return buffer.getvalue()


def cells(row: dict[str, Any]) -> list[str]:
    minutes = "n/a"
    if row["median_minutes"] is not None:
        minutes = ("<= " if row["minutes_estimated"] else "") + f"{row['median_minutes']:g}"
        if row["minutes_known"] != row["passed"]:
            minutes += f" (n={row['minutes_known']})"
    team = f" ({row['red_team']} red)" if row["red_team"] else ""
    return [f"{row['sessions']}{team}",
            f"{row['in_budget']}{'~' if row['budget_inferred'] else ''}", str(row["overrun"]),
            minutes, "n/a" if row["mean_sus"] is None else f"{row['mean_sus']:.1f}",
            f"{row['hints']} in {row['sessions_with_hints']}" if row["hints"] else "0",
            str(row["first_run_pass"])]


def image_label(row: dict[str, Any]) -> str:
    image = row["image"] if len(row["image"]) <= 24 else row["image"][:21] + "..."
    return f"`{image}`" + (f" (pass {row['round']})" if row["round"] > 1 else "")


HEAD = ("Sessions", "Passed in budget", "Passed in overrun", "Median minutes at pass",
        "Mean SUS", "Hints", "First-run passes")


def table(first: list[str], lines: list[list[str]]) -> list[str]:
    head = first + list(HEAD)
    return ["| " + " | ".join(head) + " |", "|" + "---|" * len(head),
            *("| " + " | ".join(line) + " |" for line in lines)]


def group_lines(sessions: list[dict[str, Any]], field: str) -> list[list[str]]:
    return [[value, *cells(aggregate([r for r in sessions if r[field] == value]))]
            for value in sorted({r[field] for r in sessions})]


def markdown(sessions: list[dict[str, Any]], rounds: list[dict[str, Any]]) -> str:
    total = aggregate(sessions)
    body = [[r["scenario"], image_label(r), r["date"], *cells(r)] for r in rounds]
    body.append(["**all**", f"{len(rounds)} rounds", "", *cells(total)])
    mismatch = [r["session"] for r in sessions
                if r["sus"] is not None and r["sus_recorded"] is not None
                and abs(r["sus"] - r["sus_recorded"]) > 0.01]
    lines = ["<!-- Generated by factory/thesis/tools/persona_table.py. Do not edit. -->", "",
             "# Persona rounds, computed from the session records", "",
             "`~`: the record has no in-budget field, the old harness ended a session at its "
             "budget. `<=`: at least one value is an upper bound (charged minutes to the end of "
             "the block of the first passing run). `red`: red-team sessions, included in every "
             "column. Hints: number, and in how many sessions. Dates are UTC.", "",
             *table(["Scenario", "Image", "Date"], body), "",
             f"Totals: {total['sessions']} sessions in {len(rounds)} rounds, {total['passed']} "
             f"passed ({total['in_budget']} in budget, {total['overrun']} in overrun), "
             f"{total['sessions'] - total['passed']} did not pass; {total['first_run_pass']} "
             f"passed at the first counted run; {total['hints']} hints in "
             f"{total['sessions_with_hints']} sessions; {total['red_team']} red-team sessions.", "",
             f"SUS recomputed from the answers for {total['sus_known']} sessions; "
             f"{len(mismatch)} differ from the recorded score"
             + (": " + ", ".join(f"`{m}`" for m in mismatch) if mismatch else "") + ".", "",
             "## Per scenario", "", *table(["Scenario"], group_lines(sessions, "scenario")), "",
             "## Per session mode", "",
             "`solve` sessions try to finish the task; an instructor review and a red-team "
             "session also submit broken or hostile firmware on purpose.", "",
             *table(["Mode"], group_lines(sessions, "mode")), "",
             "## Per persona", "", *table(["Persona"], group_lines(sessions, "persona")), "",
             "## Sessions that did not pass", "",
             "| Session | Scenario | End reason | Minutes charged | Counted runs |",
             "|---|---|---|---|---|",
             *(f"| `{r['session']}` | {r['scenario']} | {r['end_reason']} | "
               f"{r['minutes_charged']:g} | {r['runs_counted']} |"
               for r in sessions if not r["passed"])]
    return "\n".join(lines) + "\n"


def build(records: Path) -> dict[str, str]:
    sessions = load(records)
    rounds = round_rows(sessions)
    return {"persona_sessions.csv": to_csv(sessions, SESSION_FIELDS),
            "persona_rounds.csv": to_csv(rounds, ROUND_FIELDS),
            "persona_table.md": markdown(sessions, rounds)}


def embed(text: str, generated: str) -> str:
    """Put the first section of the generated table between the markers of the chapter."""
    before, _, rest = text.partition(BEGIN)
    _, found, after = rest.partition(END)
    if not found:
        raise ValueError("the chapter has no pair of persona table markers")
    section = generated.split("# Persona rounds, computed from the session records\n", 1)[1]
    section = section.split("\n## ", 1)[0].strip()
    return f"{before}{BEGIN}\n{section}\n{END}{after}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--records", type=Path, default=RECORDS)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    files = {args.out / name: text for name, text in build(args.records).items()}
    if args.out == OUT and DOC.exists():
        files[DOC] = embed(DOC.read_text(encoding="utf-8"), files[OUT / "persona_table.md"])
    if args.check:
        stale = [path for path, text in files.items()
                 if not path.exists() or path.read_text(encoding="utf-8") != text]
        for path in stale:
            print(f"persona_table: {path.name} is out of date", file=sys.stderr)
        return 1 if stale else 0
    args.out.mkdir(parents=True, exist_ok=True)
    for path, text in files.items():
        path.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
