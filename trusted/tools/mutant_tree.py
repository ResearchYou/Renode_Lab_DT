#!/usr/bin/env python3
"""Make the firmware tree of one row of trusted/mutations/EXPECTED.

    mutant_tree.py NAME DEST [--repo REPO]

`starter` is firmware/ as it is and `reference` is reference/firmware as it is. Every other
name is trusted/mutations/NAME.patch on a copy of its base tree: firmware/ when the first line
of the patch is `# base: starter`, reference/firmware otherwise. The patch is a unified diff
with paths a/... and b/...; it is applied at the exact line numbers it names, so a patch that
no longer fits its base stops the run instead of building something else. A file whose old side
is /dev/null is created. The name of a directory in redteam/ or accepted/ is that tree
as it is.

Exit 0 on success, 2 when the name is unknown or the patch does not apply.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

STARTER_BASE = "# base: starter"


class PatchError(Exception):
    """The patch does not fit its base tree."""


def parse_patch(text: str) -> dict[str, list[tuple[int, list[str], list[str]]]]:
    """Path (without a/ or b/) -> hunks (first old line, old lines, new lines)."""
    files: dict[str, list[tuple[int, list[str], list[str]]]] = {}
    lines = text.splitlines(keepends=True)
    old_name = path = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        i += 1
        if line.startswith("--- "):
            old_name = line[4:].split("\t")[0].strip()
            continue
        if line.startswith("+++ "):
            new_name = line[4:].split("\t")[0].strip()
            name = new_name if old_name == "/dev/null" else old_name
            path = name[2:] if name.startswith(("a/", "b/")) else name
            files.setdefault(path, [])
            continue
        m = re.match(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", line)
        if not m:
            continue
        left = [int(m.group(2) or 1), int(m.group(4) or 1)]
        old: list[str] = []
        new: list[str] = []
        while i < len(lines) and (left[0] > 0 or left[1] > 0 or lines[i].startswith("\\")):
            tag, body = lines[i][:1], lines[i][1:]
            i += 1
            if tag == "\\":  # "No newline at end of file" belongs to the line before it
                for side in (old, new):
                    if side and side[-1].endswith("\n"):
                        side[-1] = side[-1][:-1]
                continue
            if tag in (" ", "-"):
                old.append(body)
                left[0] -= 1
            if tag in (" ", "+"):
                new.append(body)
                left[1] -= 1
        files[path].append((int(m.group(1)), old, new))
    return files


def apply_patch(root: Path, text: str) -> None:
    files = parse_patch(text)
    if not any(files.values()):
        raise PatchError("the patch has no hunk")
    for rel, hunks in files.items():
        target = root / rel
        src = target.read_text(encoding="utf-8").splitlines(keepends=True) if target.is_file() else []
        out: list[str] = []
        cur = 0
        for start, old, new in sorted(hunks, key=lambda h: h[0]):
            pos = max(start - 1, 0)
            if src[pos : pos + len(old)] != old or (not old and not new):
                raise PatchError(f"hunk mismatch in {rel} at line {start}")
            out += src[cur:pos] + new
            cur = pos + len(old)
        target.write_text("".join(out + src[cur:]), encoding="utf-8")


def base_of(repo: Path, name: str) -> Path:
    if name == "starter":
        return repo / "firmware"
    for whole in ("redteam", "accepted"):
        if (repo / whole / name / "prj.conf").is_file():
            return repo / whole / name
    if name != "reference":
        patch = repo / "trusted/mutations" / f"{name}.patch"
        if not patch.is_file():
            raise PatchError(f"no patch {patch}")
        if patch.read_text(encoding="utf-8").startswith(STARTER_BASE):
            return repo / "firmware"
    return repo / "reference/firmware"


def make_tree(repo: Path, name: str, dest: Path) -> None:
    base = base_of(repo, name)
    shutil.copytree(base, dest, dirs_exist_ok=True)
    if base.name == "firmware" and name not in ("starter", "reference"):
        patch = repo / "trusted/mutations" / f"{name}.patch"
        apply_patch(dest, patch.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("dest", type=Path)
    parser.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[2])
    args = parser.parse_args()
    try:
        make_tree(args.repo, args.name, args.dest)
    except PatchError as exc:
        print(f"mutant_tree.py: {args.name}: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
