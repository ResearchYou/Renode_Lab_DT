#!/usr/bin/env python3
"""Typing clock for persona sessions: what the code a persona types costs in session time.

A real participant types a limited amount of code per block. The session driver and
``twin.py`` measure a block's typed lines against the block-start snapshot and charge the
time that much typing takes; deleting code costs no typing time.

``changed_lines`` counts the non-blank lines that are new or rewritten (the ``after`` side of
every non-equal diff opcode). Removed lines cost nothing, so a file deleted costs nothing and
a new file costs its non-blank lines. Moving code is free: a new-tree line whose stripped text
already occurred in the old tree (any file) as a non-blank line longer than 12 characters,
and more times than it has been matched so far, is not counted. Lines of 12 characters or
fewer (like ``}`` or ``break;``) always cost 1 when new or rewritten.

    changed_lines(start_dir, firmware_dir)        -> 57
    block_cost_minutes(57, 25, 20)                -> 45.6
    typing_minutes(57, 25, 20)                    -> 45.6   (12 lines -> 9.6)
    scaled_pace(25, 40)                           -> 50     (persona paces are per 20 minutes)
"""

from __future__ import annotations

import difflib
from collections import Counter
from pathlib import Path

MAX_TEXT_BYTES = 1024 * 1024
PACE_BLOCK_MINUTES = 20  # persona files give lines_per_block for a 20-minute block
SKIP_PARTS = ("build", ".git", "__pycache__")
MOVE_MIN_LINE_LENGTH = 12  # only lines longer than this can be free as moved code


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


def _old_long_lines(root: Path) -> Counter[str]:
    """Non-blank stripped lines longer than 12 characters in the old tree, with counts."""
    counts: Counter[str] = Counter()
    for name in sorted(_files(root)):
        before = _read(root / name)
        if before is None:
            continue
        for line in before:
            stripped = line.strip()
            if stripped and len(stripped) > MOVE_MIN_LINE_LENGTH:
                counts[stripped] += 1
    return counts


def typed_lines_by_file(start: Path, end: Path) -> dict[str, int]:
    """Typed lines of every text file that has any: non-blank lines new or rewritten in ``end``.

    Counts the non-blank lines on the ``after`` side of every non-equal diff opcode over all
    text files. Removed lines cost nothing: a file deleted costs nothing, and a new file
    costs its non-blank lines. Moving code is free: a typed line whose stripped text already
    occurred in the old tree (any file) as a non-blank line longer than 12 characters, and
    more times than it has been matched so far, is not counted. Unchanged lines consume their
    old occurrence first, so a new duplicate of an unchanged line is typed. Lines of 12
    characters or fewer always cost 1. Matching is deterministic: files and opcodes are
    visited in sorted order.
    """
    old_lines = _old_long_lines(start)
    new_lines: list[tuple[str, str]] = []
    for name in sorted(_files(start) | _files(end)):
        before, after = _read(start / name), _read(end / name)
        if before is None or after is None:
            continue
        matcher = difflib.SequenceMatcher(None, before, after, autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            for line in after[j1:j2]:
                stripped = line.strip()
                if not stripped:
                    continue
                if tag == "equal":
                    # Unchanged lines keep their old occurrence; moved lines match the rest.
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


def changed_lines(start: Path, end: Path) -> int:
    """Typed lines over all files (the rule is in ``typed_lines_by_file``); deleting is free."""
    return sum(typed_lines_by_file(start, end).values())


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
    """Hard typed-line allowance for one block: at most twice the block's pace."""
    if not pace_lines:
        return None
    return 2 * pace_lines
