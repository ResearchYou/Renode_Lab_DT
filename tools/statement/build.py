#!/usr/bin/env python3
"""Write the four level statements from one source, so that no rule exists in two versions.

    python3 tools/statement/build.py          write ide/problem/problem-l1.md .. problem-l4.md
    python3 tools/statement/build.py --check  exit 1 when a written statement is out of date

The source is tools/statement/problem.src.md. A block between `<!-- level 1,3 -->` and
`<!-- end -->` (each alone on its line) appears only in the statements of those levels.
ide/problem/problem.md is the default level's statement (docker/Dockerfile PG_LEVEL).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path(__file__).resolve().parent / "problem.src.md"
OUT = ROOT / "ide" / "problem"
LEVELS = (1, 2, 3, 4)
DEFAULT_LEVEL = 2
OPEN_RE = re.compile(r"^<!-- level ([1-4](?:,[1-4])*) -->$")


def statement(source: str, level: int) -> str:
    out: list[str] = []
    block: set[int] | None = None
    for number, line in enumerate(source.splitlines(), 1):
        m = OPEN_RE.match(line)
        if m:
            if block is not None:
                raise ValueError(f"line {number}: a level block inside a level block")
            block = {int(x) for x in m.group(1).split(",")}
        elif line == "<!-- end -->":
            if block is None:
                raise ValueError(f"line {number}: end without a level block")
            block = None
        elif block is None or level in block:
            out.append(line)
    if block is not None:
        raise ValueError("the last level block has no end")
    return "\n".join(out) + "\n"


def targets() -> dict[Path, str]:
    source = SOURCE.read_text(encoding="utf-8")
    files = {OUT / f"problem-l{level}.md": statement(source, level) for level in LEVELS}
    files[OUT / "problem.md"] = statement(source, DEFAULT_LEVEL)
    return files


def main(argv: list[str]) -> int:
    stale = [(p, text) for p, text in targets().items()
             if not p.is_file() or p.read_text(encoding="utf-8") != text]
    if argv == ["--check"]:
        for path, _ in stale:
            print(f"out of date: {path.relative_to(ROOT)}")
        return 1 if stale else 0
    for path, text in stale:
        path.write_text(text, encoding="utf-8")
        print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
