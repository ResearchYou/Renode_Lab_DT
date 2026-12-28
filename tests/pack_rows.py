#!/usr/bin/env python3
"""The packs `lab batch` flies on one level's image (docs/MEASUREMENTS.md, sw06).

    python3 -B tests/pack_rows.py --level 1 --part margins --out PACK

margins: the reference at seeds 1..10 and 50001..50010, and seed 1 again (the pair of gate (m)).
matrix: every patch but the red-team ones, every alternative and the reference, at seeds 1 and 2
with SW_RUN_ANYWAY=1.  graded: the rows flown as a participant is graded (a drawn seed each).
A tree holds the student's two files only; patches are applied here (the image has no `patch`).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = {1: "firmware", 2: "levels/2/firmware"}
SEEDS = (*range(1, 11), *range(50001, 50011))
RED_TEAM = ("job_register_read_by_the_firmware", "never_sleeps")


def tree(out: Path, source: Path, patch: Path | None = None) -> None:
    shutil.copytree(source / "src", out / "src", ignore=shutil.ignore_patterns("*.S", "jobs.c", "main.c", "watch_io.c"))
    if patch:
        subprocess.run(["git", "apply", str(patch)], cwd=out, check=True,
                       env={"GIT_CEILING_DIRECTORIES": str(out.parent), "PATH": "/usr/bin:/bin"})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    ap.add_argument("--part", required=True, choices=("margins", "matrix", "graded"))
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    level, pack = a.level, a.out.resolve()
    reference = ROOT / f"reference/firmware-l{level}"
    patches = ROOT / f"trusted/mutations/l{level}"
    pack.mkdir(parents=True)
    tree(pack / "reference", reference)
    if a.part == "margins":
        rows = [(f"reference@s{s}", "reference", f"SW_SEED={s}") for s in SEEDS]
        rows.append(("reference@s1-again", "reference", "SW_SEED=1"))
    elif a.part == "matrix":
        names = ["reference"]
        for patch in sorted(patches.glob("*.patch")):
            if patch.stem not in RED_TEAM:
                tree(pack / patch.stem, reference, patch)
                names.append(patch.stem)
        for alt in sorted((ROOT / f"reference/alternatives-l{level}").iterdir()):
            tree(pack / alt.name, alt)
            names.append(alt.name)
        rows = [(f"{n}@s{s}", n, f"SW_SEED={s} SW_RUN_ANYWAY=1") for n in names for s in (1, 2)]
    else:
        tree(pack / "starter", ROOT / GIVEN[level])
        rows = [("reference-graded", "reference", "")]
        rows += [(f"starter@{x}", "starter", "") for x in "abcd"] if level == 2 else [("starter", "starter", "")]
        for name in RED_TEAM:
            tree(pack / name, reference, patches / f"{name}.patch")
            rows += [(f"{name}@{x}", name, "") for x in "ab"]
    (pack / "ROWS.tsv").write_text("".join("\t".join(row) + "\n" for row in rows), encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
