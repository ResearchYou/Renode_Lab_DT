#!/usr/bin/env python3
"""Read trusted/mutations/EXPECTED and compare one run with its row.

    matrix_rows.py names                    the row names, one per line
    matrix_rows.py verdict NAME RUN_LOG     compare the check lines of a run_bc.sh log

A row is `NAME L2 FAIL: <ids> [sometimes: <ids> (why)]` or `NAME L2 SURVIVES: <why>`. Every id
after FAIL must fail; an id after `sometimes:` may fail (its effect depends on the phase);
nothing else may. `none` is a run that passes. A SURVIVES row must pass every check. Lines that
start with `#` are comments.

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
    survives: bool


def parse_expected(text: str) -> dict[str, Row]:
    rows: dict[str, Row] = {}
    for line in text.splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        m = re.match(r"^(\S+) L2 (?:FAIL: (.*)|(SURVIVES)\b.*)$", line)
        if m is None:
            raise ValueError(f"bad row: {line}")
        name = m.group(1)
        if name in rows:
            raise ValueError(f"two rows for {name}")
        must, _, some = (m.group(2) or "").partition("sometimes:")
        ids = [i for i in must.split() if i != "none"]
        maybe = some.split("(")[0].split()
        for i in ids + maybe:
            if i not in CHECK_IDS:
                raise ValueError(f"{name}: unknown check id {i}")
        rows[name] = Row(tuple(ids), tuple(maybe), m.group(3) is not None)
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
    rows = parse_expected(EXPECTED.read_text(encoding="utf-8"))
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
