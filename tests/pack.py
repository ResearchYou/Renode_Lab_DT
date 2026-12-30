#!/usr/bin/env python3
"""The `lab batch` pack of a CarpatSat level: reference, starter, every EXPECTED row of the level.

    python3 tests/pack.py LEVEL OUT [--seeds 1,2,3]
    lab batch --image renode-lab/carpatsat:cs15-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS ...

The trees are whole directories named by the row's second column.  The reference, mutant and
accepted trees are built by the scenario's own rule (trusted/native/flight.build: reference/firmware,
plus reference/level2 at level 2, patched with `patch -p1`), then set on the trusted/given tree the
grader puts back in place.  The starter is the committed starter of the level (firmware/ at level 1,
levels/2/firmware/ at level 2).  CS_RUN_ANYWAY=1 is on mutant rows only, so a red host suite still
reaches the run checks; a `pass` row (accepted/) runs normally.
"""
from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "native"))

import flight  # noqa: E402
from labkit import matrix  # noqa: E402

EXPECTED = ROOT / "trusted/mutations/EXPECTED"
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
GIVEN = ROOT / "trusted/given"
# A CAN frame is pending at the first power cut: until cs16 the emulator's controller kept it over the reset and
# never raised its interrupt again, and every firmware failed at this seed (trusted/renode/LabSTMCAN.cs, lab fix 6).
CAN_RESET_SEED = 873731267


def seed_tokens(text: str) -> list[str]:
    tokens = [part.strip() for part in text.split(",") if part.strip()]
    if not tokens:
        raise SystemExit("--seeds needs at least one seed")
    return tokens


def settings(level: int, seeds: list[str]) -> dict[str, list[str]]:
    """The scenario's settings: reference pair and matrix seeds, starter seeds, and rules per level.

    Level 1 rows run at the first two seeds; level 2 rows at all three.  The reference has the
    pair (`s<first>` and `s<first>-again`) and the second matrix seed.
    """
    ref = seeds[:2]
    rows = seeds[:2] if level == 1 else seeds[:3]
    return {"reference": ref, "starter": seeds[:3], "row": rows}


def patch_of(name: str, level: int, expected: matrix.Expectation) -> Path:
    if expected.declared == matrix.SOLUTION:
        path = ROOT / "accepted" / f"{name}.patch"
    else:
        folder = ROOT / "trusted/mutations" / (f"l{level}" if level == 2 else "")
        path = folder / f"{name}.patch"
    if not path.is_file():
        raise SystemExit(f"no patch for {name} at level {level}: {path}")
    return path


def base_tree(dest: Path) -> None:
    shutil.copytree(GIVEN, dest)


def copy_reference(tree: Path, patch: Path | None, level: int) -> None:
    """Build the reference (and `patch`) with the tests' own tree rule, then copy its src/ over."""
    with tempfile.TemporaryDirectory(prefix="pack-") as tmp:
        flight.build(Path(tmp), patch, level)
        patched = Path(tmp) / "patched"
        shutil.copytree(patched / "src", tree / "src", dirs_exist_ok=True)


def build_tree(out: Path, label: str, level: int, expectation: matrix.Expectation | None) -> None:
    tree = out / label
    if label == "reference":
        base_tree(tree)
        copy_reference(tree, None, level)
    elif label == "starter":
        shutil.copytree(STARTER[level], tree)
    else:
        assert expectation is not None
        base_tree(tree)
        copy_reference(tree, patch_of(label, level, expectation), level)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--only", default="", help="reference, starter and these comma-separated names")
    args = parser.parse_args(argv)

    seeds = seed_tokens(args.seeds)
    expected = matrix.parse_expected(EXPECTED.read_text(encoding="utf-8"), str(args.level)).mutants
    setting = settings(args.level, seeds)
    only = {name for name in args.only.split(",") if name}

    if args.out.exists() and any(args.out.iterdir()):
        raise SystemExit(f"{args.out} is not empty")
    args.out.mkdir(parents=True, exist_ok=True)

    rows: list[str] = ["# label\ttree\tenvironment"]
    trees: dict[str, matrix.Expectation | None] = {"reference": None, "starter": None}

    first = setting["reference"][0]
    rows.append(f"reference@s{first}\treference\tCS_SEED={first}")
    rows.append(f"reference@s{first}-again\treference\tCS_SEED={first}")
    for seed in setting["reference"][1:]:
        rows.append(f"reference@s{seed}\treference\tCS_SEED={seed}")
    if args.level == 2:
        rows.append(f"reference@s{CAN_RESET_SEED}\treference\tCS_SEED={CAN_RESET_SEED}")
    for seed in setting["starter"]:
        rows.append(f"starter@s{seed}\tstarter\tCS_SEED={seed}")

    for name, want in expected.items():
        if want.declared == "not-applicable":
            continue
        if only and name not in only:
            continue
        trees[name] = want
        for seed in setting["row"]:
            env = f"CS_SEED={seed}" if want.declared == matrix.SOLUTION else f"CS_SEED={seed} CS_RUN_ANYWAY=1"
            rows.append(f"{name}@s{seed}\t{name}\t{env}")

    if only:
        trees = {name: want for name, want in trees.items() if name in ("reference", "starter") or name in only}

    for label, want in trees.items():
        build_tree(args.out, label, args.level, want)
    (args.out / "ROWS.tsv").write_text("\n".join(rows) + "\n", encoding="utf-8")
    print(f"{len(rows) - 1} rows, {len(trees)} trees in {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())