#!/usr/bin/env python3
"""The packs `lab batch` flies on one level's image (docs/MEASUREMENTS.md, step 5).

    PYTHONPATH=$HOME/Renode_Lab_DT-factory/factory/kit python3 -B tests/pack_rows.py --level 1 --part margins --out PACK

all: what the image's matrix flies (factory/bin/fly-matrix): matrix, margins and graded in one pack.
alone: the reference at seed 1.  margins: the reference at seeds 1..10 and 50001..50010 and seed 1
again (the pair of gate (m)).  matrix: every patch and alternative and the reference at seeds 1 and 2
with QT_RUN_ANYWAY=1.  graded: the rows flown as a participant is graded.  Patches are applied here
(the image has none); every tree is the level's given firmware with the student's files laid over it.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GIVEN = {1: "firmware", 2: "levels/2/firmware"}
SEEDS = (*range(1, 11), *range(50001, 50011))


def compose(out: Path, level: int, *overlays: Path) -> Path:
    shutil.copytree(ROOT / GIVEN[level], out, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    for over in overlays:
        shutil.copytree(over, out, dirs_exist_ok=True)
    return out


def patched(out: Path, level: int, name: str) -> Path:
    compose(out, level, ROOT / f"reference/firmware-l{level}")
    subprocess.run(["git", "apply", str(ROOT / f"trusted/mutations/l{level}/{name}.patch")], cwd=out, check=True)
    return out


def graded(pack: Path, level: int, reference: str) -> list[str]:
    """Rows without a seed, as a participant is graded."""
    compose(pack / "starter", level)
    rows = [f"reference-graded\t{reference}\t", "starter\tstarter\t"]
    for name in ("yield_poller", "polled_flag"):
        patched(pack / f"{name}-graded", level, name)
        rows += [f"{name}-graded@{x}\t{name}-graded\t" for x in "ab"]
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    ap.add_argument("--part", required=True, choices=("all", "alone", "margins", "matrix", "graded", "added"))
    ap.add_argument("--name", action="append", default=[], help="added: these alternatives alone, at seeds 1 and 2")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    level, pack = a.level, a.out.resolve()
    reference = ROOT / f"reference/firmware-l{level}"
    alternatives = sorted((ROOT / f"reference/alternatives-l{level}").iterdir())
    if a.part in ("matrix", "all"):
        with tempfile.TemporaryDirectory() as tmp:
            made = Path(tmp)
            cmd = [sys.executable, "-B", "-m", "labkit.matrix", "prepare", "--reference",
                   str(compose(made / "reference", level, reference)), "--patches",
                   str(ROOT / f"trusted/mutations/l{level}"), "--out", str(pack)]
            for seed in (1, 2):
                cmd += ["--setting", f"s{seed}:QT_SEED={seed} QT_RUN_ANYWAY=1"]
            for alt in alternatives:
                cmd += ["--tree", f"{alt.name}={compose(made / alt.name, level, reference, alt)}"]
            kit = os.environ.get("LABKIT_DIR", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))
            subprocess.run(cmd, check=True, env={"PYTHONPATH": kit, "PATH": "/usr/bin:/bin"})
        if a.part == "all":
            again = "QT_SEED=1 QT_RUN_ANYWAY=1"      # as the matrix flies reference@s1: the pair of gate (m)
            rows = [f"reference@s1-again\tbase\t{again}"]    # base: the reference's tree
            rows += [f"reference@s{s}\tbase\tQT_SEED={s} QT_RUN_ANYWAY=1" for s in SEEDS if s > 2]
            rows += graded(pack, level, "base")
            with (pack / "ROWS.tsv").open("a", encoding="ascii") as out:
                out.write("".join(row + "\n" for row in rows))
            print(f"{len(rows)} rows more in {pack}")
        return 0
    pack.mkdir(parents=True)
    compose(pack / "reference", level, reference)
    if a.part == "alone":
        rows = ["reference@s1\treference\tQT_SEED=1"]
    elif a.part == "margins":
        rows = [f"reference@s{s}\treference\tQT_SEED={s}" for s in SEEDS]
        rows.append("reference@s1-again\treference\tQT_SEED=1")
    elif a.part == "added":
        rows = []
        for name in a.name:
            compose(pack / name, level, reference, ROOT / f"reference/alternatives-l{level}/{name}")
            rows += [f"{name}@s{s}\t{name}\tQT_SEED={s} QT_RUN_ANYWAY=1" for s in (1, 2)]
    else:
        rows = graded(pack, level, "reference")
    (pack / "ROWS.tsv").write_text("".join(row + "\n" for row in rows), encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
