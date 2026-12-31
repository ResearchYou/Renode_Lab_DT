#!/usr/bin/env python3
"""The packs `lab batch` flies on the PartiSafe images.

    python3 -B tests/pack_rows.py --level 2 --part matrix --out PACK
    python3 -B tests/pack_rows.py --part calibration --out PACK
    python3 -B tests/pack_rows.py --level 1 --part matrix --only NAME[,NAME] --out PACK

matrix: reference@s1, reference@s2, reference@s1-again and every mutant, accepted alternative and
independent design (reference/independent-l<level>/, whole files) at seeds 1 and 2 with
PS_RUN_ANYWAY=1, and the graded starter starter@s1 without PS_RUN_ANYWAY.
calibration: reference@s1, starter@s1 and report_no_address@s1 (level 2: no_back_off@s1) with
PS_RUN_ANYWAY=1.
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
CALIBRATION_MUTANT = {1: "report_no_address", 2: "no_back_off"}
STUDENT = ("ps_pure.c", "supervisor.c")
SEEDS = (1, 2)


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
    ap.add_argument("--only", help="comma separated design names: just these rows of matrix")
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
    level_plugin = ROOT / f"levels/{level}/firmware/src/plugin.c"
    if level_plugin.is_file():
        shutil.copyfile(level_plugin, pack / "base" / "src" / "plugin.c")
    tree(pack / "reference", reference)
    rows = []
    if a.part == "calibration":
        tree(pack / "starter", ROOT / STARTER[level])
        cal = CALIBRATION_MUTANT[level]
        tree(pack / cal, reference, patches / f"{cal}.patch")
        rows = [("reference@s1", "reference", "PS_SEED=1 PS_RUN_ANYWAY=1"),
                ("starter@s1", "starter", "PS_SEED=1"),
                (f"{cal}@s1", cal, "PS_SEED=1 PS_RUN_ANYWAY=1")]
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
            rows = [(f"{n}@s{s}", n, f"PS_SEED={s} PS_RUN_ANYWAY=1")
                    for n in names for s in SEEDS]
        else:
            for patch in sorted(patches.glob("*.patch")):
                tree(pack / patch.stem, reference, patch)
            for patch in sorted(alternatives.glob("*.patch")):
                tree(pack / patch.stem, reference, patch)
            for folder in independent:
                tree(pack / folder.name, folder)
            tree(pack / "starter", ROOT / STARTER[level])
            rows = [("reference@s1", "reference", "PS_SEED=1 PS_RUN_ANYWAY=1"),
                    ("reference@s2", "reference", "PS_SEED=2 PS_RUN_ANYWAY=1"),
                    ("reference@s1-again", "reference", "PS_SEED=1 PS_RUN_ANYWAY=1")]
            rows += [(f"{n}@s{s}", n, f"PS_SEED={s} PS_RUN_ANYWAY=1")
                     for n in names for s in SEEDS]
            rows.append(("starter@s1", "starter", "PS_SEED=1"))
    (pack / "ROWS.tsv").write_text(
        "".join(f"{label}\tbase=base overlay={name}\t{env}\n" for label, name, env in rows),
        encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
