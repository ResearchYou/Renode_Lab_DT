#!/usr/bin/env python3
"""Typed lines of a CargoLog reference against a starter: the non-blank lines of each of the
four source files that the reference adds, line by line (difflib), per file and in sum.

    typed_lines.py STARTER REFERENCE

STARTER and REFERENCE may be firmware roots (holding src/) or src directories themselves.
"""
from __future__ import annotations

import difflib
import sys
from pathlib import Path

FILES = ("cl_pure.c", "cl_flash.c", "cl_flash.h", "cl_ftl.c")


def src_dir(path: str | Path) -> Path:
    path = Path(path)
    return path / "src" if (path / "src" / FILES[0]).is_file() else path


def added_lines(starter: Path, reference: Path) -> int:
    old = starter.read_text(encoding="ascii").splitlines()
    new = reference.read_text(encoding="ascii").splitlines()
    count = 0
    for line in difflib.ndiff(old, new):
        if line.startswith("+ ") and line[2:].strip():
            count += 1
    return count


def counts(starter: str | Path, reference: str | Path) -> tuple[dict[str, int], int]:
    s, r = src_dir(starter), src_dir(reference)
    per = {name: added_lines(s / name, r / name) for name in FILES}
    return per, sum(per.values())


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: typed_lines.py STARTER REFERENCE", file=sys.stderr)
        return 2
    per, total = counts(argv[0], argv[1])
    for name, n in per.items():
        print(f"{name} {n}")
    print(f"total {total}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
