#!/usr/bin/env python3
"""The `lab batch` pack of one level of GridSync: reference, starter and every EXPECTED row that flies.

    python3 tests/mutations/pack.py LEVEL OUT [--seeds 11,12]
    lab batch --image renode-lab/gridsync:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS
    python3 -m labkit.matrix compare --level LEVEL --expected tests/mutations/EXPECTED RUNS

The trees come from the scenario's own rule, tests/mutations/predict.py `patched()` (red-team and accepted
directories, attacks on the starter, patches on reference/firmware-lN, and reference_asym's two-line edit).
The pack is base `base` (reference/firmware-lN), `base1` (the starter, for the attack patches on the
starter) and one overlay per label; a label whose tree leaves out a base file lists it in `.lab-delete`.
A pack is flown only after `factory/bin/pack-check --image TAG` exits 0 on it.

Rows: the reference pair `reference@<first>` and `-again` plus the other seeds, the starter (graded at the
first seed, with GS_RUN_ANYWAY=1 at the other seeds), and every applicable EXPECTED row of the level at
both seeds (GS_RUN_ANYWAY=1 for mutants and attacks; GS_ADVANCE=0 for reference_hold).
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
import predict  # noqa: E402
from labkit.matrix import SOLUTION, parse_expected  # noqa: E402

LEVELS = (1, 2)
REFERENCE = {1: ROOT / "reference/firmware-l1", 2: ROOT / "reference/firmware-l2"}
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
DELETE_LIST = ".lab-delete"
SKIP = {"build", ".git", "__pycache__", ".git-credentials", ".netrc", ".pytest_cache"}
SKIP_TOP = {"output", "lab-runs"}


def files_of(root: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for folder, folders, names in os.walk(root):
        here = Path(folder)
        rel_dir = here.relative_to(root)
        folders[:] = [d for d in folders if d not in SKIP and not (rel_dir == Path(".") and d in SKIP_TOP)]
        for name in names:
            if name in SKIP or name == DELETE_LIST or name.endswith(".pyc"):
                continue
            out[(rel_dir / name).as_posix()] = here / name
    return out


def same_file(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and os.readlink(a) == os.readlink(b)
    return a.read_bytes() == b.read_bytes()


def copy_tree(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    return dst


def make_overlay(base: Path, target: Path, dest: Path) -> None:
    """Only the files that differ from base, plus .lab-delete for the base files the target lacks."""
    base_files, target_files = files_of(base), files_of(target)
    dest.mkdir(parents=True, exist_ok=True)
    for rel, path in sorted(target_files.items()):
        old = base_files.get(rel)
        if old is not None and same_file(old, path):
            continue
        out = dest / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        if path.is_symlink():
            os.symlink(os.readlink(path), out)
        else:
            shutil.copy2(path, out)
    deleted = [rel for rel in sorted(base_files) if rel not in target_files]
    if deleted:
        (dest / DELETE_LIST).write_text("".join(f"{rel}\n" for rel in deleted), encoding="utf-8")


def parse_seeds(text: str) -> list[int]:
    try:
        seeds = [int(item) for item in text.split(",") if item.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"seeds must be integers separated by commas, got {text!r}") from None
    if not seeds or len(set(seeds)) != len(seeds):
        raise argparse.ArgumentTypeError(f"seeds must be distinct integers, got {text!r}")
    return seeds


def expected_rows(level: int) -> dict:
    return parse_expected((HERE / "EXPECTED").read_text(encoding="utf-8"), str(level)).mutants


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", type=parse_seeds, default=[11, 12])
    args = parser.parse_args(argv)

    out: Path = args.out
    if out.exists():
        if not out.is_dir() or any(out.iterdir()):
            parser.error(f"OUT must be a new or empty directory: {out}")
    else:
        out.mkdir(parents=True)
    expected = expected_rows(args.level)
    names = [name for name in sorted(expected) if expected[name].declared != "not-applicable"]
    attacks = {name for name in names if (ROOT / f"redteam/attacks/{name}.patch").is_file()}
    pair_seed, other_seeds = args.seeds[0], args.seeds[1:]

    base = copy_tree(REFERENCE[args.level], out / "base")
    base1 = copy_tree(STARTER[args.level], out / "base1") if attacks else None
    overlay_root = out / "overlay"
    rows: list[tuple[str, str, str]] = []

    def add(label: str, tree: str, env: str) -> None:
        rows.append((label, tree, env))

    with tempfile.TemporaryDirectory(prefix="gs-pack-") as scratch:
        work = Path(scratch)
        make_overlay(base, copy_tree(STARTER[args.level], work / "starter"), overlay_root / "starter")
        add(f"reference@{pair_seed}", "base", f"GS_SEED={pair_seed}")
        add(f"reference@{pair_seed}-again", "base", f"GS_SEED={pair_seed}")
        for seed in other_seeds:
            add(f"reference@{seed}", "base", f"GS_SEED={seed}")
        for index, seed in enumerate(args.seeds):
            switch = "" if index == 0 else " GS_RUN_ANYWAY=1"
            add(f"starter@{seed}", "base=base overlay=overlay/starter", f"GS_SEED={seed}{switch}")
        for name in names:
            if name == "reference_hold":
                tree_spec = "base"
            else:
                target = predict.patched(args.level, name, work / name)
                base_name = "base1" if name in attacks else "base"
                make_overlay(base1 if name in attacks else base, target, overlay_root / name)
                tree_spec = f"base={base_name} overlay=overlay/{name}"
            extra = ""
            if name == "reference_hold":
                extra = " GS_ADVANCE=0"
            elif expected[name].declared != SOLUTION:
                extra = " GS_RUN_ANYWAY=1"
            for seed in args.seeds:
                add(f"{name}@{seed}", tree_spec, f"GS_SEED={seed}{extra}")
    (out / "ROWS.tsv").write_text("".join(f"{label}\t{tree}\t{env}\n" for label, tree, env in rows),
                                  encoding="utf-8")
    print(f"{len(rows)} rows, {len(names)} expected labels")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
