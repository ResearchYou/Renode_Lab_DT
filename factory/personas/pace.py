#!/usr/bin/env python3
"""Typing clock for persona sessions: what the code a persona changes costs in session time.

A real participant types a limited amount of code per block. The session driver and
``twin.py`` measure a block's changes against the block-start snapshot and charge the time
that much typing takes; nothing is ever deleted.

    changed_lines(start_dir, firmware_dir)        -> 57
    block_cost_minutes(57, 25, 20)                -> 45.6
    typing_minutes(57, 25, 20)                    -> 45.6   (12 lines -> 9.6)
    scaled_pace(25, 40)                           -> 50     (persona paces are per 20 minutes)
"""

from __future__ import annotations

import difflib
from pathlib import Path

MAX_TEXT_BYTES = 1024 * 1024
PACE_BLOCK_MINUTES = 20  # persona files give lines_per_block for a 20-minute block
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


def block_cost_minutes(typed: int, pace_lines: int | None, block_minutes: int) -> float:
    """Minutes a block took: its own length, or longer when more was typed than the pace allows.

    Typing ``k`` times the per-block pace takes ``k`` blocks of time, so a persona that writes
    a whole solution at once pays for it in session minutes instead of losing code.
    """
    if not pace_lines or typed <= pace_lines:
        return float(block_minutes)
    return block_minutes * typed / pace_lines


def typing_minutes(typed: int, pace_lines: int | None, block_minutes: int) -> float:
    """Minutes the typing alone has taken so far: pro rata, with no minimum.

    ``twin.py`` compares this with the session time left before a run, so a block with little
    typing can still run even when less than a whole block of time remains.
    """
    if not pace_lines:
        return 0.0
    return block_minutes * typed / pace_lines


def scaled_pace(lines_per_block: int | None, block_minutes: int) -> int | None:
    """A persona's 20-minute pace converted to the session's block length."""
    if not lines_per_block:
        return None
    return max(1, round(lines_per_block * block_minutes / PACE_BLOCK_MINUTES))


def allowance(pace_lines: int | None) -> int | None:
    """Hard changed-line allowance for one block: at most twice the block's pace."""
    if not pace_lines:
        return None
    return 2 * pace_lines
