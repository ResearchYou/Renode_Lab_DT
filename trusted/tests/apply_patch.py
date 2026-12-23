#!/usr/bin/env python3
"""Apply one unified diff (a/ b/ prefixes, -p1) to a source tree; used when patch(1) is absent."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    diff_path = Path(sys.argv[1])
    root = Path(sys.argv[2])
    lines = diff_path.read_text().splitlines(keepends=True)
    hunks: list[tuple[str, list[tuple[int, list[str], list[str]]]]] = []
    cur: list[tuple[int, list[str], list[str]]] = []
    old_path: str | None = None
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("--- "):
            if old_path is not None:
                hunks.append((old_path, cur))
            old_path = line[4:].split("\t")[0].strip()
            cur = []
            i += 1
            continue
        if line.startswith("+++ "):
            i += 1
            continue
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if m:
            start = int(m.group(1))
            old: list[str] = []
            new: list[str] = []
            i += 1
            while i < len(lines) and not lines[i].startswith(("@@ ", "--- ", "+++ ")):
                h = lines[i]
                if h.startswith("\\"):
                    if old and old[-1].endswith("\n"):
                        old[-1] = old[-1][:-1]
                    if new and new[-1].endswith("\n"):
                        new[-1] = new[-1][:-1]
                    i += 1
                    continue
                tag, body = h[:1], h[1:]
                if tag in (" ", "-"):
                    old.append(body)
                if tag in (" ", "+"):
                    new.append(body)
                i += 1
            cur.append((start, old, new))
            continue
        i += 1
    if old_path is not None:
        hunks.append((old_path, cur))

    for old_path, hs in hunks:
        rel = old_path[2:] if old_path.startswith(("a/", "b/")) else old_path
        target = root / rel
        if not target.is_file():
            raise SystemExit(f"patch: no file {rel}")
        src = target.read_text().splitlines(keepends=True)
        out: list[str] = []
        pos = 0
        for start, old, new in sorted(hs, key=lambda h: h[0]):
            anchor = start - 1
            if src[anchor:anchor + len(old)] != old:
                raise SystemExit(f"patch: hunk mismatch in {rel} at line {start}")
            out.extend(src[pos:anchor])
            out.extend(new)
            pos = anchor + len(old)
        out.extend(src[pos:])
        target.write_text("".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
