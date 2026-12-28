#!/usr/bin/env python3
"""Read method logs and pull structured fields out of them.

Scenario harnesses call ``events`` to turn emulator output such as::

    PLC_POLL seq=12 period_ms=100.2 name="tank A"

into ``[{"seq": 12, "period_ms": 100.2, "name": "tank A", "_line": 0, ...}]``.
"""

from __future__ import annotations

import re
import shlex
from pathlib import Path
from typing import Any

ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_INT_RE = re.compile(r"^-?\d+$")
_HEX_RE = re.compile(r"^0x[0-9a-fA-F]+$")
_FLOAT_RE = re.compile(r"^-?\d+\.\d*$")


def read_lines(path: Path) -> list[str]:
    """Lines of ``path`` without CR, ANSI escapes or the trailing empty line; ``[]`` if missing."""
    try:
        text = Path(path).read_bytes().decode("utf-8", errors="replace")
    except FileNotFoundError:
        return []
    lines = [ANSI_RE.sub("", line.replace("\r", "")) for line in text.split("\n")]
    if lines and lines[-1] == "":
        lines.pop()
    return lines


def _convert(value: str) -> str | int | float:
    if _INT_RE.match(value):
        return int(value)
    if _HEX_RE.match(value):
        return int(value, 16)
    if _FLOAT_RE.match(value):
        return float(value)
    return value


def parse_kv(text: str) -> dict[str, str | int | float]:
    """Parse ``key=value`` tokens; quoted values keep their spaces."""
    try:
        tokens = shlex.split(text)
    except ValueError:
        return {}
    out: dict[str, str | int | float] = {}
    for token in tokens:
        key, sep, value = token.partition("=")
        if not sep or not key:
            continue
        out[key] = _convert(value)
    return out


def events(lines: list[str], prefix: str) -> list[dict[str, Any]]:
    """Parsed key/value fields of every line carrying ``prefix`` as a whole token."""
    pattern = re.compile(rf"(?<![A-Za-z0-9_]){re.escape(prefix)}(?![A-Za-z0-9_])")
    out: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        match = pattern.search(line)
        if not match:
            continue
        fields: dict[str, Any] = parse_kv(line[match.end():])
        fields["_line"] = index
        out.append(fields)
    return out