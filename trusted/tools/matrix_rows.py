#!/usr/bin/env python3
"""Read trusted/mutations/EXPECTED and compare one run with its row.

    matrix_rows.py names                    the row names, one per line
    matrix_rows.py verdict NAME RUN_LOG [LEVEL]     compare the check lines of a run_bc.sh log

The format is labkit.matrix's: a `[level N]` section per level, and in it
`NAME: always=<ids> sometimes=<ids> [class=<class>] [note=<text>]`, ids separated by commas, `-` for
none. Every id of `always` must fail; one of `sometimes` may fail; nothing else may. A row with a
class equivalent or not-required must pass every check, and so must `NAME: pass`, a solution that is
accepted on purpose, and `reference`, which has no line. class=red-team names what stops an attack.
Lines that start with `#` are comments.

`verdict` prints `MUTATION <name>: expected FAIL <ids> got FAIL <ids> MATCH|MISMATCH`, and
MISMATCH with the reason when the log has no complete set of check lines (a failed build or a
crashed run) or the run was void: a run that judged nothing never matches, not even a row that
expects no failure. The exception is a run the firmware ended: `run-completes` fails and nothing
else is judged. Exit 0 on MATCH, 1 on MISMATCH, 2 on an unknown name.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import NamedTuple

EXPECTED = Path(__file__).resolve().parent.parent / "mutations" / "EXPECTED"
CHECK_IDS = ("run-completes", "boot", "hk-deadline", "hk-latency", "hk-consistent", "meteo-fresh",
             "science", "uplink", "dump-log", "no-safe-mode", "trace")


class Row(NamedTuple):
    must: tuple[str, ...]
    sometimes: tuple[str, ...]
    declared: str = ""  # its class, "solution" for `NAME: pass`, "" for an ordinary mutant


def _ids(name: str, text: str) -> tuple[str, ...]:
    ids = () if text == "-" else tuple(text.split(","))
    for i in ids:
        if i not in CHECK_IDS:
            raise ValueError(f"{name}: unknown check id {i}")
    return ids


def parse_expected(text: str, level: int = 2) -> dict[str, Row]:
    rows: dict[str, Row] = {"reference": Row((), ())}
    section, seen = 0, set()
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if m := re.fullmatch(r"\[level (\d)\]", line):
            section = int(m[1])
            continue
        line = re.sub(r"^([\w-]+): pass\b", r"\1: always=- sometimes=- class=solution", line)
        m = re.fullmatch(r"([\w-]+): always=(\S+) sometimes=(\S+)"
                         r"(?: class=(equivalent|not-required|red-team|solution))?(?: note=.*)?", line)
        if m is None or not section:
            raise ValueError(f"bad row: {line}")
        name, row = m[1], Row(_ids(m[1], m[2]), _ids(m[1], m[3]), m[4] or "")
        if (section, name) in seen or name == "reference":
            raise ValueError(f"two rows for {name}")
        if (row.declared in ("", "red-team")) != bool(row.must):
            raise ValueError(f"{name}: a row names what fails or has a class that passes")
        seen.add((section, name))
        if section == level:
            rows[name] = row
    return rows


def compare(name: str, row: Row, log: str) -> tuple[bool, str]:
    lines = log.partition("\n== checks")[2]
    got = dict(re.findall(r"^([a-z-]+): (PASS|FAIL)\b", lines, re.MULTILINE))
    failed = [i for i in CHECK_IDS if got.get(i) == "FAIL"]
    void = re.search(r"^VOID: (.*)$", lines, re.MULTILINE)
    want = " ".join(row.must) or "none"
    if row.sometimes:
        want += " sometimes: " + " ".join(row.sometimes)
    head = f"MUTATION {name}: expected FAIL {want} got "
    if set(got) != set(CHECK_IDS) and got != {"run-completes": "FAIL"}:
        return False, head + "no result (build or run failed) MISMATCH"
    if void:
        return False, head + f"a void run ({void.group(1)}) MISMATCH"
    ok = set(row.must) <= set(failed) <= set(row.must) | set(row.sometimes)
    return ok, head + f"FAIL {' '.join(failed) or 'none'} {'MATCH' if ok else 'MISMATCH'}"


def main() -> int:
    level = int(sys.argv.pop()) if len(sys.argv) == 5 and sys.argv[4] in ("1", "2") else 2
    rows = parse_expected(EXPECTED.read_text(encoding="utf-8"), level)
    if sys.argv[1:] == ["names"]:
        print("\n".join(rows))
        return 0
    if len(sys.argv) != 4 or sys.argv[1] != "verdict":
        print(__doc__, file=sys.stderr)
        return 2
    if sys.argv[2] not in rows:
        print(f"matrix_rows.py: unknown name: {sys.argv[2]}", file=sys.stderr)
        return 2
    log = Path(sys.argv[3])
    text = log.read_text(encoding="utf-8", errors="replace") if log.is_file() else ""
    ok, line = compare(sys.argv[2], rows[sys.argv[2]], text)
    print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
