#!/usr/bin/env python3
"""Build the tree of one mutant: accepted gateway src copied, its patch applied.

    mutant_tree.py NAME OUT

NAME is a row of trusted/mutations/EXPECTED (its base= says which accepted gateway src is copied
to OUT/src) and trusted/mutations/NAME.patch is applied with patch -p1 inside OUT.  A name whose
patch is in trusted/mutations/l2/ takes its base from that directory: accepted/l2_poll/src.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MUTATIONS = ROOT / "trusted" / "mutations"


def find_patch(name: str) -> Path | None:
    for directory in (MUTATIONS, MUTATIONS / "l2"):
        patch = directory / f"{name}.patch"
        if patch.is_file():
            return patch
    return None


def base_of(name: str, patch: Path | None = None) -> str:
    if patch is not None and patch.parent.name == "l2":
        return "l2_poll"
    for line in (MUTATIONS / "EXPECTED").read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        fields = line.split()
        if fields[0] != name:
            continue
        for field in fields[1:]:
            if field.startswith("base="):
                base = field[5:]
                if base not in ("poll_200", "threads_450", "l2_poll"):
                    raise SystemExit(f"EXPECTED row {name}: bad base {base}")
                return base
        raise SystemExit(f"EXPECTED row {name}: no base=")
    raise SystemExit(f"EXPECTED has no row {name}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Copy an accepted src/ and apply one mutant patch.")
    ap.add_argument("name")
    ap.add_argument("out", type=Path)
    a = ap.parse_args(argv)
    patch = find_patch(a.name)
    if patch is None:
        print(f"mutant_tree: missing {a.name}.patch", file=sys.stderr)
        return 2
    base = base_of(a.name, patch)
    dst = a.out / "src"
    if dst.exists():
        shutil.rmtree(dst)
    a.out.mkdir(parents=True, exist_ok=True)
    shutil.copytree(ROOT / "accepted" / base / "src", dst)
    done = subprocess.run(["patch", "-p1", "-i", str(patch)], cwd=a.out, capture_output=True, text=True)
    if done.returncode != 0:
        print(f"mutant_tree: patch failed for {a.name}: {done.stdout}{done.stderr}", file=sys.stderr)
        return done.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())