#!/usr/bin/env python3
"""Typed lines the level 2 reference adds over level 1, per file and per requirement column.

    python3 trusted/tools/typed_lines.py

The rule is factory/personas/pace.py's (non-blank lines new or rewritten; a line longer than 12
characters that already occurred in the old tree is free), applied to the four student files.
A level 2 line belongs to the column of the nearest "col:" comment above it (bus: frames and
reception, R8; clock: discipline, wave, silence, flash, RESET, R9 R10 R13 R14; plan: plan
change and preemption, R11 R12; base: level 1's own loop, rewritten for the level 2 clock,
counted with clock). Given twice: comments removed (the gate's count) and with comments.
"""
from __future__ import annotations

import difflib
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
FILES = ("src/seq.c", "src/plan.c", "src/frame.c", "src/control.c")
COLUMNS = ("bus", "clock", "plan")
MOVE_MIN = 12
COMMENT = re.compile(r"/\*.*?\*/|//[^\n]*", re.S)


def lines(path: Path, strip: bool) -> list[str]:
    """The file's lines; with strip, comment text removed and the line numbers kept."""
    if not path.exists():
        return []
    text = path.read_text()
    if strip:
        text = COMMENT.sub(lambda m: "\n" * m.group().count("\n"), text)
    return text.splitlines()


def columns(path: Path) -> list[str]:
    """The column of every line of a level 2 file."""
    out, col = [], "base"
    for line in path.read_text().splitlines():
        found = re.search(r"col: (\w+)", line)
        if found and "/*" in line:
            col = found.group(1)
        out.append("clock" if col == "base" else col)
    return out


def count(strip: bool, old: Path = ROOT / "reference/firmware-l1",
          new: Path = ROOT / "reference/firmware-l2") -> dict[str, Counter]:
    free = Counter(x.strip() for f in FILES for x in lines(old / f, strip) if len(x.strip()) > MOVE_MIN)
    typed = []
    for name in FILES:
        before, after = lines(old / name, strip), lines(new / name, strip)
        cols = columns(new / name) if (new / name).exists() else []
        for tag, _, _, j1, j2 in difflib.SequenceMatcher(None, before, after, autojunk=False).get_opcodes():
            for j in range(j1, j2):
                text = after[j].strip()
                if not text:
                    continue
                if tag == "equal":
                    if len(text) > MOVE_MIN and free[text] > 0:
                        free[text] -= 1
                else:
                    typed.append((name, text, cols[j]))
    out = {name: Counter() for name in FILES}
    for name, text, col in typed:
        if len(text) > MOVE_MIN and free[text] > 0:
            free[text] -= 1
        else:
            out[name][col] += 1
    return out


def main() -> int:
    for strip, title in ((True, "comments removed"), (False, "with comments")):
        got = count(strip)
        print(f"typed lines over level 1, {title}")
        print(f"{'file':14s}" + "".join(f"{c:>7s}" for c in COLUMNS) + "  total")
        for name, per in [*got.items(), ("total", sum(got.values(), Counter()))]:
            print(f"{name:14s}" + "".join(f"{per[c]:7d}" for c in COLUMNS) + f"  {sum(per.values()):5d}")
    sizes = {f: sum(bool(x.strip()) for x in lines(ROOT / "reference/firmware-l2" / f, True)) for f in FILES}
    print("level 2 student files, non-blank non-comment: "
          + ", ".join(f"{k} {v}" for k, v in sizes.items()) + f", total {sum(sizes.values())}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
