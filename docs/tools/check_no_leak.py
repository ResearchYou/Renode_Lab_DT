#!/usr/bin/env python3
"""Report reference implementation lines leaked into the documents or the starter.

A leak is a line of 30 or more non-blank characters that appears in one of the three
reference modules (reference/firmware/src/{fusion,control,health}.c) and also either
appears inside a fenced code block of the participant documents (ide/problem/problem*.md
and docs/*.md) or is a line of the starter stubs (firmware/src/{fusion,control,health}.c).
Lines that also appear in a header are shared interface text and are skipped. Prints
nothing when there is no leak.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODULES = ("fusion", "control", "health")
REF_FILES = [ROOT / "reference" / "firmware" / "src" / f"{m}.c" for m in MODULES]
STARTER_FILES = [ROOT / "firmware" / "src" / f"{m}.c" for m in MODULES]
DOCS = sorted((ROOT / "ide" / "problem").glob("problem*.md")) + sorted((ROOT / "docs").glob("*.md"))
HEADER_FILES = sorted(
    list((ROOT / "reference" / "firmware" / "include").glob("*.h"))
    + list((ROOT / "reference" / "firmware" / "src").glob("*.h"))
)

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def lines_of(paths: list[Path]) -> set[str]:
    out: set[str] = set()
    for path in paths:
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            stripped = line.strip()
            if stripped:
                out.add(stripped)
    return out


def code_block_lines(path: Path) -> list[str]:
    out: list[str] = []
    if not path.is_file():
        return out
    fence: str | None = None
    for line in path.read_text(errors="replace").splitlines():
        m = FENCE_RE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
            continue
        if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = None
            continue
        stripped = line.strip()
        if stripped and len(stripped) >= 30:
            out.append(stripped)
    return out


def main() -> int:
    ref_lines = lines_of(REF_FILES)
    header_lines = lines_of(HEADER_FILES)
    leaks: list[str] = []
    for doc in DOCS:
        for line in code_block_lines(doc):
            if line in ref_lines and line not in header_lines:
                leaks.append(line)
    for path in STARTER_FILES:
        if not path.is_file():
            continue
        for line in path.read_text(errors="replace").splitlines():
            stripped = line.strip()
            if len(stripped) >= 30 and stripped in ref_lines and stripped not in header_lines:
                leaks.append(stripped)
    for line in leaks:
        print(line)
    return 1 if leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())
