#!/usr/bin/env python3
"""How near the passed runs of the persona rounds came to their processor budget.

    persona_budget.py collect [--sessions DIR]   # data/persona_budget.csv from the graders' logs (only on the lab host)
    persona_budget.py                            # the least room a scenario, from that CSV

Every passed judged run of data/judged_runs.csv whose log holds Renode's own record (`cpu_seconds`, `cpu_budget_seconds`). A run with
several parts counts with the part that had the least room. Runs of graders that print no such record are counted by
`collect` and left out.
"""
from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
FIELDS = ("scenario", "image", "session", "run", "cpu_s", "budget_s")
RECORD = re.compile(r"['\"]cpu_seconds['\"]: ([\d.]+), ['\"]cpu_budget_seconds['\"]: ([\d.]+)")
LARGEST = 3_000_000


def nearest(text: str) -> tuple[float, float] | None:
    """(used, budget) of the part of a run that had the least room."""
    parts = [(float(a), float(b)) for a, b in RECORD.findall(text) if float(b) > 0 and float(a) > 0]
    return min(parts, key=lambda part: part[1] / part[0]) if parts else None


def collect(sessions: Path) -> int:
    rows, without = [], Counter()
    for run in csv.DictReader((DATA / "judged_runs.csv").open()):
        if run["passed"] != "1":
            continue
        log = sessions / run["session"] / "private/runs" / f"r{int(run['run']):02d}" / "log.txt"
        found = nearest(log.read_text(errors="replace")) if log.is_file() and log.stat().st_size < LARGEST else None
        if found is None:
            without[run["scenario"]] += 1
            continue
        rows.append([run["scenario"], run["image"], run["session"], run["run"], *found])
    with (DATA / "persona_budget.csv").open("w", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows(rows)
    print(f"{len(rows)} passed runs with a record; without one: {dict(without)}", file=sys.stderr)
    return 0


def table() -> str:
    runs: dict[str, list[tuple[float, dict]]] = {}
    for row in csv.DictReader((DATA / "persona_budget.csv").open()):
        runs.setdefault(row["scenario"], []).append((float(row["budget_s"]) / float(row["cpu_s"]), row))
    lines = ["| Scenario | Passed runs | Least room (budget / used) | Where |", "|---|---:|---:|---|"]
    for name, found in sorted(runs.items(), key=lambda item: min(r for r, _ in item[1])):
        room, row = min(found, key=lambda item: item[0])
        lines.append(f"| {name} | {len(found)} | {room:.2f} | `{row['image']}`, {float(row['cpu_s']):.0f} of {float(row['budget_s']):.0f} s |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("what", nargs="?", choices=["collect"])
    parser.add_argument("--sessions", type=Path, default=Path.home() / "lab-sessions")
    args = parser.parse_args()
    if args.what:
        return collect(args.sessions)
    print(table())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
