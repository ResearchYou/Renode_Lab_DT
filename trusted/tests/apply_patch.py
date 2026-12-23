#!/usr/bin/env python3
"""Apply one unified diff (a/ b/ prefixes, -p1) to a source tree; used when patch(1) is absent."""
from __future__ import annotations

import re
import sys
from pathlib import Path


def main() -> int:
    diff_path = Path(sys.argv[1])
    root = Path(sys.argv[2])
    lines = diff_path.read_text().splitlines(True)
    i = 0
    while i < len(lines):
        if not lines[i].startswith("--- "):
            i += 1
            continue
        old = lines[i][4:].strip()
        new = lines[i + 1][4:].strip()
        if not old.startswith("a/") or not new.startswith("b/"):
            raise SystemExit(f"unexpected headers: {old!r} {new!r}")
        target = root / new[2:]
        src = target.read_text().splitlines(True)
        i += 2
        out: list[str] = []
        pos = 0
        while i < len(lines) and lines[i].startswith("@@ "):
            m = re.match(r"@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", lines[i])
            if not m:
                raise SystemExit(f"bad hunk header: {lines[i]!r}")
            start = int(m.group(1)) - 1
            out.extend(src[pos:start])
            pos = start
            i += 1
            while i < len(lines) and not lines[i].startswith(("@@ ", "--- ")):
                line = lines[i]
                if line.startswith(" "):
                    if src[pos] != line[1:]:
                        raise SystemExit(f"context mismatch in {new}")
                    out.append(src[pos])
                    pos += 1
                elif line.startswith("-"):
                    if src[pos] != line[1:]:
                        raise SystemExit(f"delete mismatch in {new}")
                    pos += 1
                elif line.startswith("+"):
                    out.append(line[1:])
                else:
                    raise SystemExit(f"bad diff line: {line!r}")
                i += 1
        out.extend(src[pos:])
        target.write_text("".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
