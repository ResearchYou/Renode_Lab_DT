#!/usr/bin/env python3
"""Compare collected results.json files with EXPECTED and EXPECTED_L4: compare.py RUNS_DIR

A run directory belongs to a mutant when its name is the mutant's name, or ends with it after
a dash, optionally followed by a seed (`yk13-mut-in_place-s7`). Every run of a mutant has to
agree with its line: a mutant that is caught on one seed only is not caught. A line of
EXPECTED_L4 also lists checks that fail on some seeds and not on others.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path


def ids(text: str) -> set[str]:
    return set() if text == "-" else set(text.split(","))


def expected_table(path: Path) -> dict[str, tuple[set[str], set[str]]]:
    """Mutant -> check ids that always fail, check ids that may fail."""
    table = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].split()
        if line and line[0] == "L4":
            table[line[1].rstrip(":")] = ids(line[2].split("=")[1]), ids(line[3].split("=")[1])
        elif line:
            table[line[0]] = ids(line[1]), set()
    return table


def mutant_of(run: str, names: list[str]) -> str | None:
    run = re.sub(r"-s\d+$", "", run).replace("_", "-")
    hits = [n for n in names if re.search(rf"(^|-){re.escape(n.replace('_', '-'))}$", run)]
    return max(hits, key=len, default=None)     # arm_in_place is not a run of in_place


def outcome(path: Path) -> set[str] | str:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return f"unreadable: {error}"
    if doc.get("void"):
        return "void run"
    return {c["id"] for c in doc["checks"] if not c["passed"]}


def compare(table: dict[str, tuple[set[str], set[str]]], base: Path) -> list[str]:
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
        shown = got if isinstance(got, str) else ",".join(sorted(got)) or "-"
        always, sometimes = table[name]
        if not isinstance(got, str) and always <= got <= always | sometimes:
            lines.append(f"OK {name} {run} failed={shown}")
        else:
            lines.append(f"DIFF {name} {run} expected={','.join(sorted(always)) or '-'} got={shown}")
    return lines + [f"DIFF {name} no run found" for name in table if name not in seen]


def main() -> int:
    if len(sys.argv) != 2 or not Path(sys.argv[1]).is_dir():
        print("usage: compare.py RUNS_DIR", file=sys.stderr)
        return 2
    here = Path(__file__).parent
    table = expected_table(here / "EXPECTED") | expected_table(here / "EXPECTED_L4")
    lines = compare(table, Path(sys.argv[1]))
    print("\n".join(lines))
    return 1 if any(line.startswith("DIFF") for line in lines) else 0


if __name__ == "__main__":
    raise SystemExit(main())
