#!/usr/bin/env python3
"""Apply one of trusted/mutations/*.patch to a tree without the `patch` binary.

    apply_patch.py PATCH TREE

The patches are unified diffs written by the repository against src/main.c with the
Level:/Base:/Why: header lines.  This applies context hunks exactly; any mismatch exits 1.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def apply(text: str, tree: Path) -> None:
    lines = text.splitlines(keepends=True)
    i = 0
    files = []
    while i < len(lines):
        if lines[i].startswith("--- "):
            old = lines[i][4:].strip()
            new = lines[i + 1][4:].strip()
            i += 2
            files.append((old, new, []))
            continue
        if files:
            files[-1][2].append(lines[i])
        i += 1
    if not files:
        raise SystemExit("no diff in patch")
    for old, new, body in files:
        rel = old[2:] if old.startswith("a/") else old
        target = tree / rel
        src = target.read_text(encoding="utf-8").splitlines(keepends=True)
        out = []
        pos = 0
        idx = 0
        while idx < len(body):
            m = HUNK.match(body[idx])
            if not m:
                idx += 1
                continue
            old_start = int(m.group(1))
            idx += 1
            start = old_start - 1
            if start < pos:
                raise SystemExit(f"hunk order error in {rel}")
            out.extend(src[pos:start])
            cur = start
            while idx < len(body) and not body[idx].startswith("@@ "):
                line = body[idx]
                tag = line[:1]
                text = line[1:]
                if tag == " ":
                    if src[cur] != text:
                        raise SystemExit(f"context mismatch in {rel} at line {cur + 1}: "
                                         f"{src[cur]!r} != {text!r}")
                    out.append(text)
                    cur += 1
                elif tag == "-":
                    if src[cur] != text:
                        raise SystemExit(f"remove mismatch in {rel} at line {cur + 1}: "
                                         f"{src[cur]!r} != {text!r}")
                    cur += 1
                elif tag == "+":
                    out.append(text)
                elif tag == "\\":
                    pass
                else:
                    raise SystemExit(f"bad patch line in {rel}: {line!r}")
                idx += 1
            pos = cur
        out.extend(src[pos:])
        target.write_text("".join(out), encoding="utf-8")
        print(f"patched {rel}")


def main(argv=None) -> int:
    ap = argv if argv is not None else sys.argv[1:]
    if len(ap) != 2:
        raise SystemExit("usage: apply_patch.py PATCH TREE")
    apply(Path(ap[0]).read_text(encoding="utf-8"), Path(ap[1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())