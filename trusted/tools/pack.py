#!/usr/bin/env python3
"""Write the SkyPatch level 1 matrix pack for `lab batch` from this commit.

    python3 trusted/tools/pack.py LEVEL OUT

LEVEL must be 1. Copies every patch of trusted/mutations, redteam and accepted into one
directory, runs labkit.matrix prepare against reference/firmware at settings s11 (SP_SEED=11)
and s47 (SP_SEED=47) with the starter tree firmware/ as `starter`, appends the pair row
reference@s11-again, and touches base/CMakeLists.txt (lab batch expects one; the grader builds
the station itself). See docs/MUTANTS.md.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    if args.level != 1:
        parser.error("SkyPatch has only level 1")
    root = Path(__file__).resolve().parents[2]
    try:
        from labkit import matrix
    except ModuleNotFoundError:
        sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"))
        from labkit import matrix
    with tempfile.TemporaryDirectory(prefix="skypatch-pack-") as scratch:
        patches = Path(scratch) / "PATCHES"
        patches.mkdir()
        for folder in ("trusted/mutations", "redteam", "accepted"):
            for patch in sorted((root / folder).glob("*.patch")):
                shutil.copy2(patch, patches / patch.name)
        matrix.prepare(root / "reference/firmware", patches, args.out,
                       ["s11:SP_SEED=11", "s47:SP_SEED=47"], trees=["starter=firmware"])
    rows = args.out / "ROWS.tsv"
    lines = rows.read_text().splitlines()
    again = next((line.replace("reference@s11\t", "reference@s11-again\t", 1)
                  for line in lines if line.startswith("reference@s11\t")), "")
    if not again:
        raise SystemExit("pack.py: the prepared pack has no reference@s11 row")
    rows.write_text("\n".join([*lines, again]) + "\n")
    (args.out / "base/CMakeLists.txt").touch()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())