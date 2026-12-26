#!/usr/bin/env python3
"""The `lab batch` pack of one ColdGate level: every tree a rows file flies and OUT/ROWS.tsv.

    PYTHONPATH=<labkit> python3 trusted/twin/pack.py LEVEL OUT [--seeds 1,2]
    lab batch --image renode-lab/coldgate:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS

The trees are whole firmware trees, one directory per label (the part before `@`):
reference (given/ + reference/level<LEVEL>, or accepted/l2_poll with reference/level2's
gateway.c), starter (firmware/ or levels/2/firmware/), the red-team control `silent`
(given/ + the level's accepted base with trusted/redteam/silent/src/gateway.c), every
accepted solution (given/ + accepted/<dir>/src, from the note `accepted/<dir>`) and every
applicable EXPECTED row of the level built by trusted/tools/mutant_tree.py (accepted base
+ patch).  Mutants that fail the host suite (all but the __arm__ split patches) get
CG_RUN_ANYWAY=1 so the board run follows the red host suite.

Rows: reference at the first seed twice (`@s<seed>` and `@s<seed>-again`, the pair) and at
every other seed, the starter and accepted solutions at the first seed, the red-team
control and every mutant at every seed.  A row EXPECTED marks class=not-applicable is left
out.  A pack is flown only after factory/bin/pack-check exits 0 on it (contract rule 11).
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

from labkit import matrix

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import mutant_tree as mutant_rule  # noqa: E402

EXPECTED = ROOT / "trusted" / "mutations" / "EXPECTED"
GIVEN = ROOT / "given"
SILENT = ROOT / "trusted" / "redteam" / "silent" / "src" / "gateway.c"
ACCEPTED_NOTE = re.compile(r"^accepted/([A-Za-z0-9_]+)")
BASES = {1: "poll_200", 2: "l2_poll"}


class PackError(Exception):
    pass


def _given(dst: Path) -> None:
    shutil.copytree(GIVEN, dst, symlinks=True)


def _overlay(src: Path, dst: Path) -> None:
    if not src.is_dir():
        raise PackError(f"no directory {src}")
    shutil.copytree(src, dst, dirs_exist_ok=True, symlinks=True)


def reference_tree(level: int, dst: Path) -> None:
    _given(dst)
    if level == 1:
        _overlay(ROOT / "reference" / "level1" / "src", dst / "src")
    else:
        _overlay(ROOT / "accepted" / "l2_poll" / "src", dst / "src")
        shutil.copy2(ROOT / "reference" / "level2" / "src" / "gateway.c", dst / "src" / "gateway.c")


def starter_tree(level: int, dst: Path) -> None:
    source = ROOT / ("firmware" if level == 1 else f"levels/{level}/firmware")
    shutil.copytree(source, dst, symlinks=True)


def accepted_tree(name: str, note: str, dst: Path) -> None:
    match = ACCEPTED_NOTE.match(note)
    if not match:
        raise PackError(f"solution {name}: note does not name accepted/<dir>: {note!r}")
    _given(dst)
    _overlay(ROOT / "accepted" / match[1] / "src", dst / "src")


def redteam_tree(name: str, level: int, dst: Path) -> None:
    source = ROOT / "trusted" / "redteam" / name / "src" / "gateway.c"
    if not source.is_file():
        raise PackError(f"red-team row {name}: no {source}")
    _given(dst)
    _overlay(ROOT / "accepted" / BASES[level] / "src", dst / "src")
    shutil.copy2(source, dst / "src" / "gateway.c")


def build_mutant(name: str, dst: Path) -> None:
    done = mutant_rule.main([name, str(dst)])
    if done:
        raise PackError(f"mutant_tree.py {name} exited {done}")
    _overlay(GIVEN, dst)


def mutant_env(name: str, seed: str) -> str:
    patch = mutant_rule.find_patch(name)
    if patch is None:
        raise PackError(f"missing {name}.patch")
    env = f"CG_SEED={seed}"
    if b"__arm__" not in patch.read_bytes():
        env += " CG_RUN_ANYWAY=1"
    return env


def parse_seeds(text: str) -> list[str]:
    seeds = [part.strip() for part in text.split(",") if part.strip()]
    if not seeds or any(not seed.isdigit() for seed in seeds) or len(set(seeds)) != len(seeds):
        raise PackError(f"--seeds needs distinct positive integers, got {text!r}")
    return seeds


def write_pack(level: int, out: Path, seeds: list[str]) -> int:
    if out.exists() and any(out.iterdir()):
        raise PackError(f"{out} is not empty")
    expected = matrix.parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level)).mutants
    applicable = {name: want for name, want in expected.items()
                  if want.declared != "not-applicable"}
    solutions = [name for name, want in applicable.items() if want.declared == matrix.SOLUTION]
    redteam = [name for name, want in applicable.items() if want.declared == matrix.RED_TEAM]
    mutants = [name for name, want in applicable.items()
               if want.declared not in (matrix.SOLUTION, matrix.RED_TEAM)]
    if redteam != ["silent"]:
        raise PackError(f"unexpected red-team rows: {', '.join(redteam)}")
    out.mkdir(parents=True, exist_ok=True)
    reference_tree(level, out / "reference")
    starter_tree(level, out / "starter")
    for name in solutions:
        accepted_tree(name, applicable[name].note, out / name)
    for name in redteam:
        redteam_tree(name, level, out / name)
    for name in mutants:
        build_mutant(name, out / name)

    first = seeds[0]
    rows: list[tuple[str, str, str]] = [
        (f"reference@s{first}", "reference", f"CG_SEED={first}"),
        (f"reference@s{first}-again", "reference", f"CG_SEED={first}"),
        (f"starter@s{first}", "starter", f"CG_SEED={first}"),
    ]
    for name in redteam:
        rows.append((f"{name}@s{first}", name, f"CG_SEED={first}"))
    for name in solutions:
        rows.append((f"{name}@s{first}", name, f"CG_SEED={first}"))
    for name in mutants:
        rows.append((f"{name}@s{first}", name, mutant_env(name, first)))
    for seed in seeds[1:]:
        for name in mutants:
            rows.append((f"{name}@s{seed}", name, mutant_env(name, seed)))
        rows.append((f"reference@s{seed}", "reference", f"CG_SEED={seed}"))
        for name in redteam:
            rows.append((f"{name}@s{seed}", name, f"CG_SEED={seed}"))

    lines = ["# label\ttree\tenvironment"]
    lines += [f"{label}\t{tree}\t{env}" for label, tree, env in rows]
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(rows)



def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=sorted(BASES))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", default="1,2")
    args = parser.parse_args(argv)
    try:
        count = write_pack(args.level, args.out, parse_seeds(args.seeds))
    except (PackError, OSError, matrix.MatrixError) as exc:
        print(f"pack: {exc}", file=sys.stderr)
        return 2
    print(f"{count} rows in {args.out / 'ROWS.tsv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())