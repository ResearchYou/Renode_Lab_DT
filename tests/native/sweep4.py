"""Level 4 beyond the graded script: one power cut, or two in a row, at any flash operation.

    sweep4.py FIRMWARE_DIR [--all]

A graded run has 13 cuts at drawn places. This tool repeats the session with one place at a time:
the N-th flash operation from the moment an AUTH is sent, and once more at the M-th operation
after that. It prints every place at which the token breaks a rule. --all takes every word of the
records around both changes of sector (2,184 sessions, minutes); without it, 60 places.
"""

from __future__ import annotations

import argparse
import concurrent.futures
import tempfile
from dataclasses import replace
from pathlib import Path

import twin                         # first: it puts the harness on the path
import judge4
import token_script4 as ts4

RECORD = ts4.RECORD_WORDS + 1       # a record, and the erase that may come before it
# An AUTH in the middle of a sector, the last one in it, and the first two in the next.
AUTHS = (20, 53, 54, 55, 106, 107, 108)


def places(everything: bool) -> list[tuple[int, int, int]]:
    """(AUTH number, operation of the first cut, operation of the second cut or 0)"""
    if everything:
        return [(a, n, m) for a in AUTHS for n in range(1, RECORD + 1) for m in (0, 1, 2, 40)]
    return [(a, n, m) for a in AUTHS for n in (1, 2, 40, RECORD) for m in (0, 1)] + \
        [(20, 40, 2), (54, 1, 40), (107, 1, 2), (107, 2, 40)]


def broken(exe: Path, work: Path, place: tuple[int, int, int]) -> list[str]:
    auth, first, second = place
    rows = [replace(row, cuts=()) for row in ts4.build(4)]
    at = [i for i, row in enumerate(rows) if row.kind != "replay"][auth - 1]
    cuts = (f"op:{first}:MID_RECORD",) + ((f"op:{second}:TWICE",) if second else ())
    rows[at] = replace(rows[at], cuts=cuts)
    log = twin.session4(exe, rows, work / "-".join(map(str, place)))
    return [f"{v.name}: {v.detail}" for v in judge4.judge(rows, log)
            if not v.passed and "made no flash operation at which" not in v.detail]


def sweep(firmware: Path, everything: bool = False) -> tuple[int, dict[tuple[int, int, int], list[str]]]:
    with tempfile.TemporaryDirectory(prefix="yk-sweep-") as tmp:
        exe = twin.build(firmware, Path(tmp), arm=True, host="twin_nor.c")
        todo = places(everything)
        with concurrent.futures.ThreadPoolExecutor(4) as pool:
            results = pool.map(lambda place: broken(exe, Path(tmp), place), todo)
        return len(todo), {place: found for place, found in zip(todo, results) if found}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("firmware", type=Path)
    parser.add_argument("--all", action="store_true")
    args = parser.parse_args()
    tried, bad = sweep(args.firmware, args.all)
    for (auth, first, second), found in bad.items():
        print(f"AUTH {auth}, operation {first}, then {second or '-'}: {found[0]}")
    print(f"{tried - len(bad)} of {tried} places survived")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
