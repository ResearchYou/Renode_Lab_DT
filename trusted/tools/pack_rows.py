#!/usr/bin/env python3
"""The pack and rows of one level's image proof, for `lab batch` on that level's image.

    python3 trusted/tools/pack_rows.py --level 2 --out PACK [--part margins|graded]

margins: the reference at seeds 1..10 and 50001..50010, nothing else set.  graded: the reference, the
untouched starter, the never-yielding firmware and busy_wait, each as a participant is graded.  The
mutant matrix is labkit's: `python3 -m labkit.matrix prepare --reference reference/firmware-l2
--patches trusted/mutations/l2 --setting "s1:TC_SEED=1 TC_RUN_ANYWAY=1" --setting "s2:..."`.
Patches are applied here (the image has no patch).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEEDS = (*range(1, 11), *range(50001, 50011))
STARTER = {1: "firmware", 2: "levels/2/firmware", 3: "levels/3/firmware"}
NEVER = {1: "job_never_yields", 2: "job_never_yields_l2", 3: "job_never_yields_l3"}


def tree(pack: Path, name: str, source: Path, patch: Path | None = None) -> None:
    out = pack / name
    shutil.copytree(source, out, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    if patch:
        subprocess.run(["git", "apply", str(patch)], cwd=out, check=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2, 3))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--part", choices=("margins", "graded"))
    args = ap.parse_args(argv)
    level, pack = args.level, args.out.resolve()
    pack.mkdir(parents=True)
    ref = ROOT / f"reference/firmware-l{level}"
    faults = ROOT / f"trusted/mutations/l{level}"
    tree(pack, "reference", ref)
    rows = []
    if args.part != "graded":
        rows += [f"reference@s{seed}\treference\tTC_SEED={seed}" for seed in SEEDS]
    if args.part != "margins":
        tree(pack, "starter", ROOT / STARTER[level])
        tree(pack, "never", ref, faults / f"{NEVER[level]}.patch")
        tree(pack, "busy", ref, faults / "busy_wait.patch")
        rows += ["reference-graded\treference", "starter\tstarter", "never-graded\tnever", "busy_wait-graded\tbusy"]
    (pack / "ROWS.tsv").write_text("".join(row + "\n" for row in rows), encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
