#!/usr/bin/env python3
"""The packs `lab batch` flies on one level's image (docs/MEASUREMENTS.md, bn06).

    python3 -B tests/pack_rows.py --level 1 [--part margins] --out PACK

margins: the reference at seeds 1..10 and 50001..50010, and seed 1 again (the pair of gate (m)).
matrix: every patch but the red-team ones, every accepted alternative and the reference, at seeds 1
and 2 with TK_RUN_ANYWAY=1.  graded: the rows flown as a participant is graded (a drawn seed each).
all (the default): the three together, every row of EXPECTED, one pack a level.
An overlay holds the student's two files; patches are applied here (the image has no `patch`).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = {1: "firmware", 2: "levels/2/firmware"}
SEEDS = (*range(1, 11), *range(50001, 50011))
RED_TEAM = ("never_sleeps", "never_sleeps_yield", "never_sleeps_register", "writes_the_graders_files")


def tree(out: Path, source: Path, patch: Path | None = None) -> None:
    """The student's two files, laid over the pack's base when the row runs."""
    (out / "src").mkdir(parents=True)
    for name in ("tk_frame.c", "turnkeeper.c"):
        shutil.copyfile(source / "src" / name, out / "src" / name)
    if patch:
        subprocess.run(["git", "apply", str(patch)], cwd=out / "src", check=True,
                       env={"GIT_CEILING_DIRECTORIES": str(out), "PATH": "/usr/bin:/bin"})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    ap.add_argument("--part", choices=("all", "margins", "matrix", "graded"), default="all")
    ap.add_argument("--only", help="comma separated names: just these firmwares of the part")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    level, pack = a.level, a.out.resolve()
    reference = ROOT / f"reference/firmware-l{level}"
    patches = ROOT / f"trusted/mutations/l{level}"
    pack.mkdir(parents=True)
    # the grader takes the two student files only; the base makes each row a tree that builds
    shutil.copytree(ROOT / GIVEN[level], pack / "base", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    tree(pack / "reference", reference)
    rows = []
    if a.part in ("all", "margins"):
        rows += [(f"reference@s{s}", "reference", f"TK_SEED={s}") for s in SEEDS]
        rows.append(("reference@s1-again", "reference", "TK_SEED=1"))
    if a.part in ("all", "matrix"):
        names = ["reference"] if a.part == "matrix" else []
        for patch in sorted(patches.glob("*.patch")):
            if patch.stem not in RED_TEAM:
                tree(pack / patch.stem, reference, patch)
                names.append(patch.stem)
        for patch in sorted((ROOT / f"reference/alternatives-l{level}").glob("*.patch")):
            tree(pack / patch.stem, reference, patch)
            names.append(patch.stem)
        if a.only:
            names = [n for n in names if n in a.only.split(",")]
        rows += [(f"{n}@s{s}", n, f"TK_SEED={s} TK_RUN_ANYWAY=1") for n in names for s in (1, 2)]
    if a.part in ("all", "graded"):
        tree(pack / "starter", ROOT / GIVEN[level])
        rows.append(("reference-graded", "reference", ""))
        rows += [(f"starter@{x}", "starter", "") for x in "abcd"]
        for name in RED_TEAM:
            tree(pack / name, reference, patches / f"{name}.patch")
            rows += [(f"{name}@{x}", name, "") for x in "ab"]
    (pack / "ROWS.tsv").write_text("".join(f"{label}\tbase=base overlay={name}\t{env}\n" for label, name, env in rows),
                                   encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
