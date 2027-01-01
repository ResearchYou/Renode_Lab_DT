#!/usr/bin/env python3
"""Judged runs of the persona rounds that missed a limit by little: where a check may be stricter than its statement.

    python3 factory/personas/near_miss.py [--within 0.02] [--only] [RESULTS_DIR]

Reads every rNN.txt under RESULTS_DIR (factory/results/personas), takes the [FAIL] lines above the report and
compares each stated limit with the numbers before it. A limit of 0 has no share: there a number counts as near
up to 100 times --within (2 of its unit by default). --only keeps runs in which a single check failed; those are the ones to read first (both faults
of UndaVerde found on 1 January 2027 were such runs: a green of 999.6 ms against "at least 1000 ms", and a
green band 0.2 ms late against 0).
"""
from __future__ import annotations

import argparse
import collections
import re
from pathlib import Path
from typing import Iterator

LIMIT = re.compile(r"(?:limits?|at most|at least|allowed|within|budget)[^0-9;-]{0,25}(-?\d+(?:\.\d+)?)")
NUMBER = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?")
PART = re.compile(r"; |, (?=controller|station|node)")
MAX_BYTES = 2_000_000  # a longer log is not a report


def failures(text: str) -> list[str]:
    """The [FAIL] lines of a run's output, without the repetition in its report."""
    return re.findall(r"^\[FAIL\] (.*)$", text.split("=== Report ===")[0], re.M)


def near(line: str, within: float) -> Iterator[tuple[float, float, str]]:
    """(value, limit, text) of every limit in a failed check's line that was missed by at most `within` of it."""
    for part in PART.split(line):
        for m in LIMIT.finditer(part):
            limit = float(m[1])
            before = part[max(0, m.start() - 140):m.start()]
            for number in reversed(NUMBER.findall(before)):
                value = float(number)
                close = abs(value - limit) <= within * abs(limit) if limit else abs(value) <= 100 * within
                if value != limit and close:
                    yield value, limit, part.strip()
                    break


def scan(root: Path, within: float, only: bool) -> dict[tuple[str, str], list[tuple[str, int, float, float, str]]]:
    """{(scenario, check): [(session/run, checks failed, value, limit, text)]}"""
    found = collections.defaultdict(list)
    for path in sorted(root.glob("*/*/r[0-9]*.txt")):
        if path.stat().st_size > MAX_BYTES:
            continue
        lines = failures(path.read_text(errors="replace"))
        if only and len(lines) != 1:
            continue
        for line in lines:
            check = line.split(":")[0]
            for value, limit, text in near(line, within):
                found[(path.parts[-3], check)].append((f"{path.parts[-2]}/{path.stem}", len(lines), value, limit, text))
                break
    return found


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("results", type=Path, nargs="?", default=Path(__file__).resolve().parents[1] / "results/personas")
    parser.add_argument("--within", type=float, default=0.02, help="share of the limit (default 0.02)")
    parser.add_argument("--only", action="store_true", help="only runs in which one check failed")
    args = parser.parse_args()
    found = scan(args.results, args.within, args.only)
    for (scenario, check), rows in sorted(found.items(), key=lambda kv: (-len({r[0].split("/")[0] for r in kv[1]}), kv[0])):
        sessions = len({row[0].split("/")[0] for row in rows})
        print(f"{scenario}: {check}: {len(rows)} runs of {sessions} sessions")
        for run, failed, value, limit, text in rows[:5]:
            print(f"    {run} ({failed} failed): {value:g} against {limit:g}: {text[-150:]}")


if __name__ == "__main__":
    main()
