#!/usr/bin/env python3
"""Typing budget for persona sessions: count and cap the code a persona changes per block.

A real participant types a limited amount of code in 20 minutes. The session driver and
``twin.py`` use this module to measure a block's changes against the block-start snapshot
and, when a persona goes over its cap, keep only the first changes (file order, then hunk
order; a long insertion is cut after the lines that fit), as if time ran out mid-typing.

    changed_lines(start_dir, firmware_dir)            -> 57
    truncate(start_dir, firmware_dir, budget=37)      -> (37, 20)   kept, dropped
"""

from __future__ import annotations

import difflib
from pathlib import Path

MAX_TEXT_BYTES = 1024 * 1024
SKIP_PARTS = ("build", ".git", "__pycache__")


def _files(root: Path) -> set[str]:
    if not root.is_dir():
        return set()
    names = set()
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if path.is_file() and not any(part in SKIP_PARTS for part in rel.parts):
            names.add(rel.as_posix())
    return names


def _read(path: Path) -> list[str] | None:
    """Lines of a text file, ``[]`` if missing, ``None`` if binary or too large."""
    if not path.is_file():
        return []
    data = path.read_bytes()
    if len(data) > MAX_TEXT_BYTES or b"\0" in data:
        return None
    return data.decode("utf-8", errors="replace").splitlines()


def _cost(lines: list[str]) -> int:
    return sum(1 for line in lines if line.strip())


def changed_lines(start: Path, end: Path) -> int:
    """Added plus removed non-blank lines across every text file of the two trees."""
    total = 0
    for name in sorted(_files(start) | _files(end)):
        before, after = _read(start / name), _read(end / name)
        if before is None or after is None:
            continue
        matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag != "equal":
                total += _cost(before[i1:i2]) + _cost(after[j1:j2])
    return total


def truncate(start: Path, end: Path, budget: int) -> tuple[int, int]:
    """Rewrite ``end`` so that at most ``budget`` changed lines remain; return (kept, dropped)."""
    kept = dropped = 0
    for name in sorted(_files(start) | _files(end)):
        before, after = _read(start / name), _read(end / name)
        if before is None or after is None:
            continue
        matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
        out: list[str] = []
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            old, new = before[i1:i2], after[j1:j2]
            if tag == "equal":
                out += old
                continue
            cost = _cost(old) + _cost(new)
            left = budget - kept
            if cost <= left:
                out += new
                kept += cost
            elif _cost(old) < left:
                # Typing a replacement: the old lines go first, then as much new text as fits.
                spent = _cost(old)
                for line in new:
                    if line.strip():
                        if spent == left:
                            break
                        spent += 1
                    out.append(line)
                kept += spent
                dropped += cost - spent
            else:
                out += old
                dropped += cost
        if out == after:
            continue
        target = end / name
        if not out and not (start / name).exists():
            target.unlink(missing_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(out) + "\n", encoding="utf-8")
    return kept, dropped
