#!/usr/bin/env python3
"""Typed lines from one level's reference to the next, by the gate's own clock.

    python3 trusted/tools/typed_lines.py

The count is factory/personas/pace.py's typed_lines_by_file on the two trees: non-blank lines new or
rewritten, comments included, a line longer than 12 characters that moved is free. Printed beside
it: the same with comment text removed from both trees. Only the student's files are a level's
size; anything else that differs between the trees is given to the student and shown apart.
"""
from __future__ import annotations

import os
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, os.environ.get("PACE_DIR", str(Path.home() / "Renode_Lab_DT-factory/factory/personas")))
import pace  # noqa: E402

STUDENT = ("src/seq.c", "src/plan.c", "src/frame.c", "src/control.c")
LIMIT = 250
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def without_comments(tree: Path, into: Path) -> Path:
    for path in tree.rglob("*"):
        if path.is_file():
            out = into / path.relative_to(tree)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(COMMENT.sub(lambda m: "\n" * m.group().count("\n"), path.read_text()))
    return into


def count(old: Path, new: Path) -> tuple[dict[str, int], dict[str, int]]:
    """({file: typed} with comments, the same without)."""
    with tempfile.TemporaryDirectory() as tmp:
        bare = [without_comments(t, Path(tmp) / str(i)) for i, t in enumerate((old, new))]
        return pace.typed_lines_by_file(old, new), pace.typed_lines_by_file(*bare)


def main() -> int:
    trees = [ROOT / f"reference/firmware-l{level}" for level in (1, 2, 3)]
    for level, (old, new) in enumerate(zip(trees, trees[1:]), start=2):
        with_c, bare = count(old, new)
        print(f"typed lines, level {level - 1} to level {level} (limit {LIMIT})")
        print(f"{'file':28s}{'comments':>9s}{'without':>9s}")
        for name in STUDENT:
            print(f"{name:28s}{with_c.get(name, 0):9d}{bare.get(name, 0):9d}")
        total = [sum(c.get(f, 0) for f in STUDENT) for c in (with_c, bare)]
        print(f"{'student total':28s}{total[0]:9d}{total[1]:9d}")
        for name in sorted((with_c.keys() | bare.keys()) - set(STUDENT)):
            print(f"{'given: ' + name:28s}{with_c.get(name, 0):9d}{bare.get(name, 0):9d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
