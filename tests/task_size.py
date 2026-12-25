#!/usr/bin/env python3
"""Changed lines from the starter to the reference, per level and file: python3 tests/task_size.py

"code" leaves out blank lines and lines that are only a comment. The build and the tests of the
two trees must be identical, or the number would not be the participant's work. A header that the
statement gives (level 2: quakenet2.h) is compared with the given one. "typed" is the added lines
of code: what a participant writes, without the lines that go away.
"""

from __future__ import annotations

import difflib
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 250
GIVEN = ROOT / "levels/2/problem/level2"
LEVELS = {1: ("firmware", "reference/station"), 2: ("reference/station", "reference/station_l2")}


def lines(path: Path, code_only: bool) -> list[str]:
    text = path.read_text(encoding="utf-8")
    if code_only:
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    out = [line.rstrip() for line in text.splitlines()]
    return [line for line in out if line.strip()] if code_only else out


def changed(a: list[str], b: list[str]) -> tuple[int, int]:
    diff = [d for d in difflib.ndiff(a, b) if d[:2] in ("+ ", "- ")]
    return sum(d[0] == "+" for d in diff), sum(d[0] == "-" for d in diff)


def table(starter: Path, reference: Path) -> dict[str, tuple[int, int, int, int]]:
    names = sorted({str(p.relative_to(t)) for t in (starter, reference)
                    for p in t.rglob("*") if p.is_file() and p.suffix != ""} | {"tests/Makefile"})
    out = {}
    for name in names:
        a, b = starter / name, reference / name
        if not a.is_file():
            a = GIVEN / Path(name).name
        full, code = (changed(lines(a, c), lines(b, c)) for c in (False, True))
        out[name] = (*full, *code)
    return out


def main() -> int:
    ok = True
    for level, (starter, reference) in LEVELS.items():
        rows = table(ROOT / starter, ROOT / reference)
        print(f"level {level}: {starter} -> {reference}")
        for name, (p, m, cp, cm) in rows.items():
            print(f"  {name:26s} +{p} -{m}   code +{cp} -{cm}")
        total = sum(p + m for p, m, _, _ in rows.values())
        code = sum(p + m for _, _, p, m in rows.values())
        typed = sum(p for _, _, p, _ in rows.values())
        print(f"  total {total} changed lines, {code} of code, {typed} typed (limit {LIMIT})")
        ok &= total <= LIMIT
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
