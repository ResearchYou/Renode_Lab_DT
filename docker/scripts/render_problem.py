#!/usr/bin/env python3
"""Render the level-specific participant statement from ide/problem/problem.md.

The source is one Markdown file with level blocks:

    <!-- level 1,3 -->
    ... lines shown at levels 1 and 3 only ...
    <!-- end level -->

Lines outside a block appear at every level. Marker lines are removed. Blocks are
not nested; the renderer rejects unclosed, nested or unknown markers.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

START = re.compile(r"^<!--\s*level\s+([123](?:\s*,\s*[123])*)\s*-->\s*$")
END = re.compile(r"^<!--\s*end\s+level\s*-->\s*$")
FORBIDDEN = re.compile(r"^<!--\s*(?:level|end\s+level)\b")


def render(text: str, level: int) -> str:
    if level not in (1, 2, 3):
        raise ValueError(f"level must be 1, 2 or 3, got {level!r}")
    out: list[str] = []
    active: set[int] | None = None
    for number, line in enumerate(text.splitlines(keepends=True), start=1):
        start = START.match(line.rstrip("\r\n"))
        if start:
            if active is not None:
                raise ValueError(f"line {number}: nested level block")
            active = {int(part) for part in start.group(1).replace(" ", "").split(",")}
            continue
        if END.match(line.rstrip("\r\n")):
            if active is None:
                raise ValueError(f"line {number}: end of level block without a start")
            active = None
            continue
        if FORBIDDEN.match(line):
            raise ValueError(f"line {number}: malformed level marker: {line.strip()}")
        if active is None or level in active:
            out.append(line)
    if active is not None:
        raise ValueError("unclosed level block at end of file")
    return re.sub(r"\n{3,}", "\n\n", "".join(out))


def main(argv: list[str]) -> int:
    if len(argv) not in (3, 4):
        print("usage: render_problem.py LEVEL INPUT [OUTPUT]", file=sys.stderr)
        return 2
    try:
        level = int(argv[1])
        source = Path(argv[2]).read_text(encoding="utf-8")
        rendered = render(source, level)
    except (OSError, ValueError) as error:
        print(f"render_problem: {error}", file=sys.stderr)
        return 1
    if len(argv) == 4:
        Path(argv[3]).write_text(rendered, encoding="utf-8")
    else:
        sys.stdout.write(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
