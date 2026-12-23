#!/usr/bin/env python3
"""Report lines copied from reference/firmware/src/*.c into code blocks of the docs.

A leak is a line of 30 or more non-blank characters that appears inside a fenced code block
of ide/problem/problem.md, docs/hints.md or docs/INSTRUCTOR.md and also appears in one of
reference/firmware/src/*.c. Lines that also appear in a header (reference/firmware/include/*.h
or reference/firmware/src/*.h) are shared interface text and are skipped. Prints nothing when
there is no leak.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DOCS = (
    ROOT / "ide" / "problem" / "problem.md",
    ROOT / "docs" / "hints.md",
    ROOT / "docs" / "INSTRUCTOR.md",
)
C_FILES = sorted((ROOT / "reference" / "firmware" / "src").glob("*.c"))
HEADER_FILES = sorted(
    list((ROOT / "reference" / "firmware" / "include").glob("*.h"))
    + list((ROOT / "reference" / "firmware" / "src").glob("*.h"))
)

FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})")


def lines_of(paths: list[Path]) -> set[str]:
    out: set[str] = set()
    for path in paths:
        for line in path.read_text(errors="replace").splitlines():
            stripped = line.strip()
            if stripped:
                out.add(stripped)
    return out


def code_block_lines(path: Path) -> list[str]:
    out: list[str] = []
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
    c_lines = lines_of(C_FILES)
    header_lines = lines_of(HEADER_FILES)
    leaks: list[str] = []
    for doc in DOCS:
        if not doc.is_file():
            continue
        for line in code_block_lines(doc):
            if line in c_lines and line not in header_lines:
                leaks.append(line)
    for line in leaks:
        print(line)
    return 1 if leaks else 0


if __name__ == "__main__":
    raise SystemExit(main())