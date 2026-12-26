#!/usr/bin/env python3
"""Typed lines from each level's starter to its reference, against the SPEC limits 250 and 450.

    python3 tests/task_size.py

The rule is the factory's pace.py: non-blank lines that are new or rewritten in the reference,
tests/ left out; moved code is free (a line longer than 12 characters that already occurred in
the starter is not counted).  Level 1: firmware/ to reference/level1.  Level 2: levels/2/firmware
to reference/level1 with reference/level2's files over it (gate item (a) counts the same).
"""
from __future__ import annotations

import argparse
import difflib
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_PARTS = ("build", ".git", "__pycache__")
MOVE_MIN_LINE_LENGTH = 12
LIMITS = {1: 250, 2: 450}


def _files(root: Path) -> set[str]:
    if not root.is_dir():
        return set()
    return {p.relative_to(root).as_posix() for p in root.rglob("*")
            if p.is_file() and not any(part in SKIP_PARTS for part in p.relative_to(root).parts)}


def _read(path: Path) -> list[str] | None:
    if not path.is_file():
        return []
    data = path.read_bytes()
    if len(data) > 1024 * 1024 or b"\0" in data:
        return None
    return data.decode("utf-8", errors="replace").splitlines()


def typed_lines_by_file(start: Path, end: Path) -> dict[str, int]:
    old_lines: Counter[str] = Counter()
    for name in sorted(_files(start)):
        for line in _read(start / name) or ():
            stripped = line.strip()
            if stripped and len(stripped) > MOVE_MIN_LINE_LENGTH:
                old_lines[stripped] += 1
    new_lines: list[tuple[str, str]] = []
    for name in sorted(_files(start) | _files(end)):
        before, after = _read(start / name), _read(end / name)
        if before is None or after is None:
            continue
        matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
        for tag, _i1, _i2, j1, j2 in matcher.get_opcodes():
            for line in after[j1:j2]:
                stripped = line.strip()
                if not stripped:
                    continue
                if tag == "equal":
                    if len(stripped) > MOVE_MIN_LINE_LENGTH and old_lines[stripped] > 0:
                        old_lines[stripped] -= 1
                else:
                    new_lines.append((name, stripped))
    typed: Counter[str] = Counter()
    for name, stripped in new_lines:
        if len(stripped) > MOVE_MIN_LINE_LENGTH and old_lines[stripped] > 0:
            old_lines[stripped] -= 1
        else:
            typed[name] += 1
    return dict(typed)


def task_lines(typed: dict[str, int]) -> dict[str, int]:
    return {name: n for name, n in typed.items() if not name.startswith("tests/")}


def measure(scratch: Path | None = None) -> dict[int, dict]:
    own = scratch or Path(tempfile.mkdtemp(prefix="task-size-"))
    l1 = task_lines(typed_lines_by_file(ROOT / "firmware", ROOT / "reference" / "level1"))
    end2 = own / "reference-l2"
    shutil.copytree(ROOT / "reference" / "level1", end2)
    for path in (ROOT / "reference" / "level2").rglob("*"):
        if path.is_file():
            target = end2 / path.relative_to(ROOT / "reference" / "level2")
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    l2 = task_lines(typed_lines_by_file(ROOT / "levels" / "2" / "firmware", end2))
    return {1: {"typed": sum(l1.values()), "files": l1, "limit": LIMITS[1]},
            2: {"typed": sum(l2.values()), "files": l2, "limit": LIMITS[2]}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.parse_args(argv)
    result = measure()
    ok = True
    for level, row in result.items():
        print(f"level {level}: {row['typed']} typed lines against limit {row['limit']}")
        ok = ok and row["typed"] <= row["limit"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
