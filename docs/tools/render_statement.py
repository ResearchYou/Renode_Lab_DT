#!/usr/bin/env python3
"""Write ide/problem/problem-l1.md to -l3.md, and problem.md (level 1), from one text.

A line of docs/statement/problem.md.in that starts with [1], [2] or [3] belongs to that level, one that
starts with [13] to levels 1 and 3."""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "docs" / "statement" / "problem.md.in"


def render(level: int) -> str:
    out = []
    for line in SOURCE.read_text().splitlines():
        mark = re.match(r"\[([123]+)\]", line)
        if mark is None or str(level) in mark[1]:
            out.append(line[mark.end():] if mark else line)
    return "\n".join(out) + "\n"


def files() -> dict[Path, str]:
    folder = ROOT / "ide" / "problem"
    texts = {folder / f"problem-l{level}.md": render(level) for level in (1, 2, 3)}
    texts[folder / "problem.md"] = render(1)
    return texts


if __name__ == "__main__":
    for path, text in files().items():
        path.write_text(text)
        print(path.relative_to(ROOT), len(text.split()), "words")
