#!/usr/bin/env python3
"""The `lab batch` pack of one level: every row of EXPECTED as a firmware tree, and ROWS.tsv.

    python3 tests/pack.py LEVEL OUT [--seeds 3,977,4242]

Rows: the reference at seeds 1 and 2, at seed 1 again and once at a seed the image draws, the starter and the
spin tree graded as a participant is, the starter with UV_RUN_ANYWAY=1, every patch at seeds 1 and 2, and the reference at the
seeds named. `labkit.matrix compare --level LEVEL --expected trusted/mutations/EXPECTED RUNS` reads the runs.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware", 3: ROOT / "levels/3/firmware"}
SKIP = shutil.ignore_patterns("build", "__pycache__", ".git*")


def write_pack(level: int, out: Path, seeds: tuple[int, ...] = ()) -> int:
    reference = ROOT / f"reference/firmware-l{level}"
    shutil.copytree(reference, out / "reference", ignore=SKIP)
    shutil.copytree(STARTER[level], out / "starter", ignore=SKIP)
    rows = [("reference@s1", "reference", "UV_SEED=1"), ("reference@s2", "reference", "UV_SEED=2"),
            ("reference@s1-again", "reference", "UV_SEED=1"), ("reference-graded", "reference", "")]
    for s in (1, 2):
        rows += [(f"spin-graded@s{s}", "spin", f"UV_SEED={s}"),
                 (f"starter@s{s}", "starter", f"UV_SEED={s}"),
                 (f"starter_anyway@s{s}", "starter", f"UV_SEED={s} UV_RUN_ANYWAY=1")]
    for patch in sorted((ROOT / f"trusted/mutations/l{level}").glob("*.patch")):
        tree = out / patch.stem
        shutil.copytree(reference, tree, ignore=SKIP)
        subprocess.run(["patch", "-s", "-p1", "--no-backup-if-mismatch", "-d", str(tree), "-i", str(patch)], check=True)
        anyway = "" if patch.stem == "spin" else " UV_RUN_ANYWAY=1"
        rows += [(f"{patch.stem}@s{s}", patch.stem, f"UV_SEED={s}{anyway}") for s in (1, 2)]
    rows += [(f"reference@s{s}", "reference", f"UV_SEED={s}") for s in seeds]
    (out / "ROWS.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2, 3))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="")
    a = parser.parse_args()
    print(write_pack(a.level, a.out, tuple(int(s) for s in a.seeds.split(",") if s)), "rows")
