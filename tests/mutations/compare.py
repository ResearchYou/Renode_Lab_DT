#!/usr/bin/env python3
"""Compare collected results.json files with EXPECTED: compare.py RUNS_DIR

A run directory belongs to a mutant when its name is the mutant's name, or ends with it after
a dash, optionally followed by a seed (`yk13-mut-in_place-s7`). Every run of a mutant has to
agree with its line: a mutant that is caught on one seed only is not caught.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def expected_table(path: Path) -> dict[str, list[str]]:
    table = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].split()
        if line:
            table[line[0]] = [] if line[1] == "-" else sorted(line[1].split(","))
    return table


def mutant_of(run: str, names: list[str]) -> str | None:
    run = re.sub(r"-s\d+$", "", run).replace("_", "-")
    hits = [n for n in names if re.search(rf"(^|-){re.escape(n.replace('_', '-'))}$", run)]
    return max(hits, key=len, default=None)     # arm_in_place is not a run of in_place


def outcome(path: Path) -> list[str] | str:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return f"unreadable: {error}"
    if doc.get("void"):
        return "void run"
    return sorted(c["id"] for c in doc["checks"] if not c["passed"])


def compare(table: dict[str, list[str]], base: Path) -> list[str]:
    """One line per run, starting with OK or DIFF, and a DIFF line per mutant without a run."""
    lines = []
    seen = set()
    for path in sorted(base.rglob("results.json")):
        run = path.relative_to(base).parts[0]
        name = mutant_of(run, list(table))
        if name is None:
            continue
        seen.add(name)
        got = outcome(path)
        shown = got if isinstance(got, str) else ",".join(got) or "-"
        if got == table[name]:
            lines.append(f"OK {name} {run} failed={shown}")
        else:
            lines.append(f"DIFF {name} {run} expected={','.join(table[name]) or '-'} got={shown}")
    return lines + [f"DIFF {name} no run found" for name in table if name not in seen]


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        print("usage: compare.py RUNS_DIR", file=sys.stderr)
        return 2
    lines = compare(expected_table(Path(__file__).with_name("EXPECTED")), Path(sys.argv[1]))
    print("\n".join(lines))
    return 1 if any(line.startswith("DIFF") for line in lines) else 0


if __name__ == "__main__":
    raise SystemExit(main())
