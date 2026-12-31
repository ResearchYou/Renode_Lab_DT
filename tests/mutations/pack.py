#!/usr/bin/env python3
"""The `lab batch` pack of one GaraVoce level: every row as a firmware tree, and ROWS.tsv.

    python3 tests/mutations/pack.py LEVEL OUT [--seeds 201,202]

OUT holds `base` (reference/firmware-l<level> as committed), `starter` (firmware or
levels/2/firmware as committed), one whole tree per label of the level's EXPECTED section
(named by the label) and `ROWS.tsv`. Every mutant, accepted solution and red-team tree comes
from `predict.patched(level=LEVEL)`: the one rule for a label's tree, never a second patch
applier; a red-team tree of `src` only gets the level's base under it. The rows environment is `GV_SEED=<seed> GV_RUN_ANYWAY=1` (EXPECTED's header: the
rows are for runs with GV_RUN_ANYWAY=1; without it a red native-tests ends the run).

Seeds. EXPECTED's header names the seeds of the host-twin predictions (level 1: 1, 2, 201
to 203; level 2: 1, 2, 201 to 204), not of a pack: the flown rows files of gv04 (pack
ROWS.tsv, ROWS-s201.tsv, ROWS-s202.tsv) and of gv06 (`mx-l1`, `mx-l2`) fly every EXPECTED
label, reference and starter at seeds 201 and 202, and no label has a note naming a seed of
its own. The default rule is therefore the simplest that gives the flown rows: every
EXPECTED label, and starter, at each --seeds value (default 201,202), with the exceptions:

    label              seeds
    reference          pair seed (first --seeds, default 201) once and once as
                       `reference@s<seed>-again`; every seed of docs/margins.json's `drawn`
                       lists (the seeds the Renode margins were measured at: 201, 202, 2004,
                       2006, 2009, 2010, 2011, 2018, 2030, 2036, 2053, 2072, 2073, 2074, 2081,
                       2100, 3001..3010), read from the file, not copied here
    starter            each --seeds value (as the flown matrix rows), plus 203: the seed of
                       the gv06 `lab run` of orch/starter-l<level>, which flew without a rows
                       file
    EXPECTED labels    each --seeds value; `--seeds` replaces the pair of seeds
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
if os.environ.get("LABKIT_DIR"):
    sys.path.insert(0, os.environ["LABKIT_DIR"])
import predict  # noqa: E402  (its import loads the host twin modules but builds nothing)
from labkit.matrix import parse_expected  # noqa: E402

DEFAULT_SEEDS = (201, 202)
STARTER_RUN_SEED = 203
SKIP = shutil.ignore_patterns("build", "__pycache__", ".git*", ".git-credentials")


def expected_names(level: int) -> list[str]:
    """The labels of one EXPECTED level section, in file order."""
    text = (ROOT / "tests/mutations/EXPECTED").read_text(encoding="utf-8")
    return list(parse_expected(text, str(level)).mutants)


def margin_seeds() -> tuple[int, ...]:
    """The seeds the Renode margins were measured at, from docs/margins.json's `drawn` text."""
    document = json.loads((ROOT / "docs/margins.json").read_text(encoding="utf-8"))
    seeds: list[int] = []
    for row in document.get("margins", []):
        match = re.search(r"seeds ([\d,\s]+)", row.get("drawn", ""))
        if match:
            for item in re.findall(r"\d+", match.group(1)):
                if int(item) not in seeds:
                    seeds.append(int(item))
    if not seeds:
        raise SystemExit("pack.py: docs/margins.json names no drawn seeds")
    return tuple(seeds)


def write_pack(level: int, out: Path, seeds: tuple[int, ...] = DEFAULT_SEEDS) -> tuple[int, int]:
    """Write the pack into OUT; returns (trees, rows)."""
    if not seeds or len(set(seeds)) != len(seeds):
        raise SystemExit("pack.py: --seeds needs distinct values")
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"pack.py: {out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    reference, starter = (ROOT / path for path in predict.PLACES[level][:2])
    shutil.copytree(reference, out / "base", symlinks=True, ignore=SKIP)
    shutil.copytree(starter, out / "starter", symlinks=True, ignore=SKIP)
    names = expected_names(level)
    trees = 2
    with tempfile.TemporaryDirectory(prefix="gara-pack-") as scratch:
        for name in names:
            work = Path(scratch) / name
            work.mkdir()
            tree = predict.patched(name, work, level)
            if not (tree / "CMakeLists.txt").is_file():
                # Two red-team trees hold `src` only. `lab batch` refuses a tree that cannot build by itself
                # (the entrypoint would run the image's starter in its place), so the level's base lies under it.
                shutil.copytree(out / "base", out / name, symlinks=True)
            shutil.copytree(tree, out / name, symlinks=True, ignore=SKIP, dirs_exist_ok=True)
            trees += 1
    rows: list[tuple[str, str, str]] = []
    seen: set[str] = set()

    def add(label: str, tree: str, seed: int) -> None:
        if label not in seen:
            seen.add(label)
            rows.append((label, tree, f"GV_SEED={seed} GV_RUN_ANYWAY=1"))

    for number, seed in enumerate(seeds):
        add(f"reference@s{seed}", "base", seed)
        if number == 0:
            add(f"reference@s{seed}-again", "base", seed)
        add(f"starter@s{seed}", "starter", seed)
        for name in names:
            add(f"{name}@s{seed}", name, seed)
    for seed in margin_seeds():
        add(f"reference@s{seed}", "base", seed)
    add(f"starter@s{STARTER_RUN_SEED}", "starter", STARTER_RUN_SEED)
    lines = ["# label\ttree\tenvironment"]
    lines += ["\t".join(row) for row in rows]
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return trees, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default=",".join(str(s) for s in DEFAULT_SEEDS),
                        help="comma-separated GV_SEED values (default 201,202)")
    args = parser.parse_args()
    try:
        seeds = tuple(int(item) for item in args.seeds.split(",") if item.strip())
    except ValueError:
        parser.error("--seeds must be comma-separated integers")
    trees, rows = write_pack(args.level, args.out, seeds)
    print(f"{args.out}: {trees} trees, {rows} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
