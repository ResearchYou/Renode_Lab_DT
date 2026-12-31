#!/usr/bin/env python3
"""The `lab batch` pack of one HALO level: every row of EXPECTED as a tree, and ROWS.tsv.

    python3 trusted/tests/pack.py LEVEL OUT [--phases 1250,8750]

OUT holds `base` (reference/firmware as committed), one overlay per label (`overlay/<label>`,
only what `trusted/tools/mutant_tree.py` changes from the base, plus `.lab-delete` for files
the tree lacks) and `ROWS.tsv`. Every tree comes from importing `mutant_tree.make_tree`: the
one rule for a label's tree, never a second patch applier.

Rows: `reference@p<phase>` at every phase, `reference@p<phase>-again` once for the pair,
and every row of the level's EXPECTED section (starter and every mutant, accepted and
red-team tree) at every phase, environment `HALO_PHASE_US=<phase>`.

The phases come from the rule in the docs: `docs/INSTRUCTOR.md` section 3 says EXPECTED was
"measured, at phases 1250 and 8750 of both levels", and the flown `hc23-matrix/ROWS.tsv` and
the hc24 matrix flights (`mx-l1`, `mx-l2`, 108 rows each) use exactly those two phases for
every label. No label has a phase of its own; `--phases` replaces the pair. The one
exception is the control pair, which repeats the reference at the first phase:

    label              phases
    reference          each --phase, plus `<first phase>-again` (default p1250-again)
    starter, mutants   each --phase (default p1250, p8750)
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/tools"))
if os.environ.get("LABKIT_DIR"):
    sys.path.insert(0, os.environ["LABKIT_DIR"])
import mutant_tree  # noqa: E402
from labkit import matrix  # noqa: E402

DEFAULT_PHASES = (1250, 8750)
SKIP = shutil.ignore_patterns("build", "__pycache__", ".git*", ".git-credentials")


def expected_names(level: int) -> list[str]:
    """The labels of one EXPECTED level section, in file order."""
    text = (ROOT / "trusted/mutations/EXPECTED").read_text(encoding="utf-8")
    return list(matrix.parse_expected(text, str(level)).mutants)


def write_pack(level: int, out: Path, phases: tuple[int, ...] = DEFAULT_PHASES) -> tuple[int, int]:
    """Write the pack into OUT; returns (trees, rows)."""
    if not phases or any(not 0 <= p <= 9999 for p in phases) or len(set(phases)) != len(phases):
        raise SystemExit("pack.py: --phases needs distinct values in 0..9999")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"pack.py: {out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    names = expected_names(level)
    base = out / "base"
    shutil.copytree(ROOT / "reference/firmware", base, symlinks=True, ignore=SKIP)
    rows: list[tuple[str, str, str]] = []
    trees = 1
    with tempfile.TemporaryDirectory(prefix="halo-pack-") as scratch:
        for name in names:
            tree = Path(scratch) / name
            mutant_tree.make_tree(ROOT, name, tree)
            changed = matrix.write_overlay(base, tree, out / "overlay" / name)
            if not changed:
                raise SystemExit(f"pack.py: {name} changes nothing from the reference")
            trees += 1
    for phase in phases:
        env = f"HALO_PHASE_US={phase}"
        rows.append((f"reference@p{phase}", "base", env))
        if phase == phases[0]:
            rows.append((f"reference@p{phase}-again", "base", env))
        for name in names:
            rows.append((f"{name}@p{phase}", f"base=base overlay=overlay/{name}", env))
    lines = ["# label\ttree\tenvironment"]
    lines += ["\t".join(row) for row in rows]
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return trees, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    parser.add_argument("--phases", default=",".join(str(p) for p in DEFAULT_PHASES),
                        help="comma-separated HALO_PHASE_US values (default 1250,8750)")
    args = parser.parse_args()
    try:
        phases = tuple(int(item) for item in args.phases.split(",") if item.strip())
    except ValueError:
        parser.error("--phases must be comma-separated integers")
    trees, rows = write_pack(args.level, args.out, phases)
    print(f"{args.out}: {trees} trees, {rows} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
