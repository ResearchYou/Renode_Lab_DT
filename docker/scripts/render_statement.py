#!/usr/bin/env python3
"""Render the participant statement for one level from ide/problem/.

Usage: render_statement.py LEVEL PROBLEM_DIR OUTPUT_FILE

The common statement is ide/problem/problem.md with @LEVEL@ replaced. The current level's
intro block opens the statement, followed by the common part, the current level's detail,
and the lower levels under a heading that says they are given code that stays graded.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

BEGIN = "<!-- level-intro:begin -->"
END = "<!-- level-intro:end -->"


def split_level(text: str) -> tuple[str, str]:
    """(intro block, detail) of a level file; the detail keeps its level heading."""
    assert BEGIN in text and END in text
    before, rest = text.split(BEGIN, 1)
    intro, after = rest.split(END, 1)
    detail = before + after
    detail = re.sub(r"\n{3,}", "\n\n", detail)
    return intro.strip(), detail.strip("\n")


def render(level: int, problem_dir: Path, out: Path) -> None:
    problem = (problem_dir / "problem.md").read_text()
    title, rest = problem.split("\n", 1)
    levels = {n: split_level((problem_dir / f"level-{n}.md").read_text())
              for n in range(1, level + 1)}
    intro, detail = levels[level]
    parts = [title.strip().replace("@LEVEL@", str(level)), "", intro, "",
             rest.replace("@LEVEL@", str(level)).lstrip("\n").rstrip(), "",
             detail]
    if level > 1:
        parts += ["", f"## Given code from levels 1 to {level - 1}: already written, stays graded", ""]
        for n in range(1, level):
            lower = re.sub(r"^## Level ", "### Level ", levels[n][1], count=1, flags=re.M)
            parts += [lower.rstrip(), ""]
    out.write_text("\n".join(parts).rstrip() + "\n")


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    render(int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
