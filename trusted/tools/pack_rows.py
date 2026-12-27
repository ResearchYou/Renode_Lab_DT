#!/usr/bin/env python3
"""The pack and rows of the image proof of one level, for `lab batch` on that level's image.

    python3 trusted/tools/pack_rows.py --level 2 --out PACK

Rows: the reference, the untouched starter, the never-yielding firmware and three faults, each at
seeds 1 and 2 with TC_RUN_ANYWAY=1 and once graded as a participant is; at level 3 also the three
accepted alternatives at seeds 1 and 2.  Patches are applied here (the image has no patch).
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MUTANTS = {1: ("priority_by_period", "relative_sleep", "rta_floor"),
           2: ("no_budget", "no_miss", "never_trip"),
           3: ("two_ticks_early", "handler", "created_late")}
STARTER = {1: "firmware", 2: "levels/2/firmware", 3: "levels/3/firmware"}


def tree(pack: Path, name: str, source: Path, patch: str = "", sched: Path | None = None) -> None:
    out = pack / name
    shutil.copytree(source, out, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    if patch:
        subprocess.run(["git", "apply", str(ROOT / f"trusted/mutants/{patch}.patch")], cwd=out, check=True)
    if sched:
        shutil.copyfile(sched, out / "src/sched.c")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2, 3))
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    level, pack = args.level, args.out.resolve()
    pack.mkdir(parents=True)
    ref = ROOT / f"reference/firmware-l{level}"
    tree(pack, "reference", ref)
    tree(pack, "starter", ROOT / STARTER[level])
    tree(pack, "never", ref, f"never_yields_l{level}")
    for name in MUTANTS[level]:
        tree(pack, name, ref, name)
    rows = []
    for name in ("reference", "starter", "never", *MUTANTS[level]):
        rows += [f"{name}@s{seed}\t{name}\tTC_SEED={seed} TC_RUN_ANYWAY=1" for seed in (1, 2)]
        rows.append(f"{name}@graded\t{name}")
    if level == 3:
        for alt in ("b0", "c1", "c2"):
            tree(pack, alt, ref, sched=ROOT / f"reference/alternatives-l3/sched_{alt}.c")
            rows += [f"{alt}@s{seed}\t{alt}\tTC_SEED={seed} TC_RUN_ANYWAY=1" for seed in (1, 2)]
    (pack / "ROWS.tsv").write_text("".join(row + "\n" for row in rows), encoding="ascii")
    print(f"{len(rows)} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
