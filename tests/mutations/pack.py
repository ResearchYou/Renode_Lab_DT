#!/usr/bin/env python3
"""The `lab batch` pack of one level: every row of EXPECTED as a firmware tree, and ROWS.tsv.

    python3 tests/mutations/pack.py LEVEL OUT [--seeds 13,14]
    python3 -m labkit.matrix compare --level LEVEL --expected tests/mutations/EXPECTED RUNS

The trees are predict.py's, laid over the files a participant does not write. Rows: the reference at seeds 11, 12 and
11 again, the starter graded as a participant is, everything of EXPECTED at both seeds past a red host suite, and the
reference at the seeds named.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import predict  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

SEEDS = (11, 12)
GIVEN = {1: ("main.c", "hub.c", "journal.c"), 2: ("main.c", "hub.c")}
SKIP = shutil.ignore_patterns("build", "__pycache__", ".git*")


def write_pack(level: int, out: Path, seeds: tuple[int, ...] = ()) -> int:
    reference = predict.ROOT / f"reference/firmware-l{level}"
    shutil.copytree(reference, out / "reference", ignore=SKIP)
    shutil.copytree(predict.STARTER[level], out / "starter", ignore=SKIP)
    rows = [("reference@s11", "reference", "PV_SEED=11"), ("reference@s12", "reference", "PV_SEED=12"),
            ("reference@s11-again", "reference", "PV_SEED=11"), ("starter@strict", "starter", "PV_SEED=11")]
    names = parse_expected((HERE / "EXPECTED").read_text(), str(level)).mutants
    for name in names:
        with tempfile.TemporaryDirectory() as tmp:
            tree = predict.patched(name, Path(tmp), level)
            shutil.copytree(reference, out / name, ignore=SKIP)
            shutil.copytree(tree, out / name, ignore=SKIP, dirs_exist_ok=True)
            for source in (out / name / "src").glob("*.c"):  # what the row's author left out is missing for the grader too
                if source.name not in GIVEN[level] and not (tree / "src" / source.name).exists():
                    source.unlink()
    rows += [(f"{name}@s{seed}", name, f"PV_SEED={seed} PV_RUN_ANYWAY=1") for name in [*names, "starter"] for seed in SEEDS]
    rows += [(f"reference@s{seed}", "reference", f"PV_SEED={seed}") for seed in seeds]
    (out / "ROWS.tsv").write_text("".join("\t".join(row) + "\n" for row in rows))
    return len(rows)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="")
    a = parser.parse_args()
    print(write_pack(a.level, a.out, tuple(int(s) for s in a.seeds.split(",") if s)), "rows")
