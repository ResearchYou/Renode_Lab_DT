#!/usr/bin/env python3
"""The packs `lab batch` flies on the level 1 and level 2 MeterLink images (lk10, lk11).

    python3 -B tests/pack_rows.py --part matrix --out PACK
    python3 -B tests/pack_rows.py --part calibration --out PACK
    python3 -B tests/pack_rows.py --level 2 --part matrix --only window_4 --out PACK

matrix: the reference at seeds 1 and 2 and seed 1 again, every mutant, accepted alternative and
independent design (reference/independent-l<level>/, whole files) at seeds 1 and 2 with ML_RUN_ANYWAY=1, and the graded starter (no ML_RUN_ANYWAY);
at level 2 also the starter past its red host suite (starter_any).
calibration: reference@s1, the graded starter, and ns_zero@s1 (level 1) or window_4@s1
(level 2) with ML_RUN_ANYWAY=1.
An overlay holds the student's two files; patches are applied here (the image has no `patch`).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = {1: "firmware", 2: "firmware"}
STARTER = {1: "firmware", 2: "levels/2/firmware"}
CALIBRATION_MUTANT = {1: "ns_zero", 2: "window_4"}
STUDENT = ("ml_frame.c", "meterlink.c")


def tree(out: Path, source: Path, patch: Path | None = None) -> None:
    """The student's two files, laid over the pack's base when the row runs."""
    (out / "src").mkdir(parents=True)
    for name in STUDENT:
        source_dir = source / "src" if (source / "src").is_dir() else source
        shutil.copyfile(source_dir / name, out / "src" / name)
    if patch:
        subprocess.run(["patch", "-p1", "--no-backup-if-mismatch", "-s", "-i", str(patch)],
                       cwd=out, check=True,
                       env={"PATH": "/usr/bin:/bin"})


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    ap.add_argument("--part", required=True, choices=("calibration", "matrix"))
    ap.add_argument("--only", help="comma separated mutant names: just these rows of matrix")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    level = a.level
    pack = a.out.resolve()
    reference = ROOT / f"reference/firmware-l{level}"
    patches = ROOT / f"trusted/mutations/l{level}"
    alternatives = ROOT / f"reference/alternatives-l{level}"
    independent = sorted((ROOT / f"reference/independent-l{level}").iterdir())
    pack.mkdir(parents=True)
    # the grader takes the two student files only; the base makes each row a tree that builds
    shutil.copytree(ROOT / GIVEN[level], pack / "base",
                    ignore=shutil.ignore_patterns("tests", "__pycache__", "build"))
    tree(pack / "reference", reference)
    rows = []
    if a.part == "calibration":
        tree(pack / "starter", ROOT / STARTER[level])
        cal = CALIBRATION_MUTANT[level]
        tree(pack / cal, reference, patches / f"{cal}.patch")
        rows = [("reference@s1", "reference", "ML_SEED=1"),
                ("starter", "starter", ""),
                (f"{cal}@s1", cal, "ML_SEED=1 ML_RUN_ANYWAY=1")]
    else:
        names = [patch.stem for patch in sorted(patches.glob("*.patch"))]
        names += [patch.stem for patch in sorted(alternatives.glob("*.patch"))]
        names += [folder.name for folder in independent]
        if a.only:
            wanted = set(a.only.split(","))
            unknown = wanted - set(names)
            if unknown:
                raise SystemExit(f"unknown design(s): {', '.join(sorted(unknown))}")
            names = [n for n in names if n in wanted]
            for patch in sorted(patches.glob("*.patch")):
                if patch.stem in wanted:
                    tree(pack / patch.stem, reference, patch)
            for patch in sorted(alternatives.glob("*.patch")):
                if patch.stem in wanted:
                    tree(pack / patch.stem, reference, patch)
            for folder in independent:
                if folder.name in wanted:
                    tree(pack / folder.name, folder)
            rows = [(f"{n}@s{s}", n, f"ML_SEED={s} ML_RUN_ANYWAY=1") for n in names for s in (1, 2)]
        else:
            for patch in sorted(patches.glob("*.patch")):
                tree(pack / patch.stem, reference, patch)
            for patch in sorted(alternatives.glob("*.patch")):
                tree(pack / patch.stem, reference, patch)
            for folder in independent:
                tree(pack / folder.name, folder)
            tree(pack / "starter", ROOT / STARTER[level])
            rows = [("reference@s1", "reference", "ML_SEED=1 ML_RUN_ANYWAY=1"),
                    ("reference@s2", "reference", "ML_SEED=2 ML_RUN_ANYWAY=1"),
                    ("reference@s1-again", "reference", "ML_SEED=1 ML_RUN_ANYWAY=1")]
            rows += [(f"{n}@s{s}", n, f"ML_SEED={s} ML_RUN_ANYWAY=1") for n in names for s in (1, 2)]
            rows.append(("starter", "starter", ""))
            if level == 2:      # what the untouched starter fails once its red host suite does not end the run
                tree(pack / "starter_any", ROOT / STARTER[level])
                rows += [(f"starter_any@s{s}", "starter_any", f"ML_SEED={s} ML_RUN_ANYWAY=1") for s in (1, 2)]
    (pack / "ROWS.tsv").write_text(
        "".join(f"{label}\tbase=base overlay={name}\t{env}\n" for label, name, env in rows),
        encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
