#!/usr/bin/env python3
"""The `lab batch` pack of a level: reference, starter, every mutant, accepted and red-team firmware at two seeds.

    PYTHONPATH=<labkit> pack.py LEVEL OUT [--seeds 101,202] [--only NAME,...]
    lab batch --image renode-lab/vangate:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS ...
    python3 -m labkit.matrix compare --expected trusted/mutations/EXPECTED --level LEVEL RUNS

VG_FULL=1 in every row: the shift runs although the host suite is red, so run checks are seen.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_matrix  # noqa: E402
from labkit import matrix  # noqa: E402

ROOT = host_matrix.ROOT


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=host_matrix.TREES)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="101,202")
    parser.add_argument("--only", default="", help="reference, starter and these")
    args = parser.parse_args()
    expected = matrix.parse_expected((ROOT / "trusted/mutations/EXPECTED").read_text(), str(args.level)).mutants
    names = [name for name in (args.only.split(",") if args.only else host_matrix.sources())
             if expected[name].declared != "not-applicable"]
    with tempfile.TemporaryDirectory() as folder:
        trees = [f"starter={ROOT / host_matrix.STARTERS[args.level]}"]
        for name in names:
            host_matrix.mutate(args.level, host_matrix.sources()[name], Path(folder) / name)
            trees.append(f"{name}={Path(folder) / name}")
        settings = [f"s{seed}:VG_SEED={seed} VG_FULL=1" for seed in args.seeds.split(",")]
        count = matrix.prepare(ROOT / host_matrix.TREES[args.level], None, args.out, settings, trees=trees)
    rows = args.out / "ROWS.tsv"
    first = next(line for line in rows.read_text().splitlines() if line.startswith("reference@"))
    with rows.open("a") as more:  # the same seed once more: is the run repeatable?
        more.write(first.replace("\t", "-again\t", 1) + "\n")
    print(count + 1, "rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
