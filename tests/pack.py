#!/usr/bin/env python3
"""The `lab batch` pack of one level: every row of EXPECTED as a firmware tree, and ROWS.tsv.

    python3 tests/pack.py LEVEL OUT [--seeds 3,977]

Rows: the reference at seeds 1 and 2, at seed 1 again with the same tree and environment, and
graded once without a seed; at seeds 1 and 2 the starter graded as shipped and with CL_RUN_ANYWAY=1,
the untouched stubs `silent` with CL_RUN_ANYWAY=1, and every patch of trusted/mutations/lLEVEL,
with CL_RUN_ANYWAY=1 on the rows whose patch changes src/cl_pure.c; and the reference at the
seeds named with --seeds.  `labkit.matrix compare --level LEVEL --expected trusted/mutations/EXPECTED
RUNS` reads the runs.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = ROOT / "firmware"
STARTER = {1: ROOT / "firmware/src", 2: ROOT / "levels/2/firmware/src"}
SILENT = ROOT / "firmware"
STUDENT = ("cl_pure.c", "cl_flash.c", "cl_flash.h", "cl_ftl.c")
SKIP = shutil.ignore_patterns("build", "__pycache__", ".git*")


def pure_patch(patch: Path) -> bool:
    """The patch makes the host suite red: it changes a pure function, and not for the target only."""
    text = patch.read_text(encoding="ascii")
    return "+++ b/src/cl_pure.c" in text and "defined(__arm__)" not in text


def write_pack(level: int, out: Path, seeds: tuple[int, ...] = ()) -> int:
    reference_src = ROOT / f"reference/firmware-l{level}/src"
    out = Path(out)
    # a pack tree is a full firmware tree: the harness's given files plus the participant's four
    def tree(dest, src):
        shutil.copytree(GIVEN, dest, ignore=SKIP)
        for name in STUDENT:
            (dest / "src" / name).write_bytes((src / name).read_bytes())

    tree(out / "reference", reference_src)
    tree(out / "starter", STARTER[level])
    shutil.copytree(SILENT, out / "silent", ignore=SKIP)
    rows = [("reference@s1", "reference", "CL_SEED=1"),
            ("reference@s1-again", "reference", "CL_SEED=1"),
            ("reference@s2", "reference", "CL_SEED=2"),
            ("reference-graded", "reference", "")]
    for s in (1, 2):
        rows += [(f"silent@s{s}", "silent", f"CL_SEED={s} CL_RUN_ANYWAY=1"),
                 (f"starter@s{s}", "starter", f"CL_SEED={s}"),
                 (f"starter_anyway@s{s}", "starter", f"CL_SEED={s} CL_RUN_ANYWAY=1")]
    for patch in sorted((ROOT / f"trusted/mutations/l{level}").glob("*.patch")):
        dest = out / patch.stem
        shutil.copytree(out / "reference", dest, ignore=SKIP)
        subprocess.run(["patch", "-s", "-p1", "--no-backup-if-mismatch", "-d", str(dest),
                        "-i", str(patch)], check=True)
        anyway = " CL_RUN_ANYWAY=1" if pure_patch(patch) else ""
        rows += [(f"{patch.stem}@s{s}", patch.stem, f"CL_SEED={s}{anyway}") for s in (1, 2)]
    rows += [(f"reference@s{s}", "reference", f"CL_SEED={s}") for s in seeds if s not in (1, 2)]
    rows.sort(key=lambda row: row[0])
    (out / "ROWS.tsv").write_text("".join("\t".join(r) + "\n" for r in rows), encoding="ascii")
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="")
    a = parser.parse_args()
    print(write_pack(a.level, a.out, tuple(int(s) for s in a.seeds.split(",") if s)), "rows")
