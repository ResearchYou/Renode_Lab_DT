#!/usr/bin/env python3
"""The `lab batch` pack of one level of AquaLine: reference, starter and every EXPECTED row that flies.

    python3 tests/pack.py LEVEL OUT
    lab batch --image renode-lab/aqualine:<tag> --rows OUT/ROWS.tsv --pack OUT --out RUNS
    python3 -m labkit.matrix compare --level LEVEL --expected trusted/mutations/EXPECTED RUNS

Needs the factory's kit (labkit) on PYTHONPATH. OUT gets `base` (reference/firmware), `base1` (the
level's starter) and one `overlay/<name>` per row, with `.lab-delete` for base files the tree lacks.
The starter and the patch bases are put together by tests/host_twin/host_twin.py.

Rows: the applicable EXPECTED rows of the level at AQL_PHASE_MS 0 and 211; the names in FIXED_SEEDS at
their seeds instead; the names in SEEDED_SOLUTIONS at both phases and at their seeds. The reference
flies at both phases, at REPLAY_SEED and twice with one environment (`reference@p0`, `-again`), the
starter at both phases. A row with no tree, or with two, is an error.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / "host_twin"))
import host_twin  # noqa: E402
from labkit.matrix import parse_expected  # noqa: E402

ROOT = host_twin.ROOT
EXPECTED = host_twin.MUTATIONS / "EXPECTED"
REFERENCE = ROOT / "reference/firmware"
STARTER = ROOT / "firmware"  # level 1; level 2 is host_twin.level2_tree()

LEVELS = (1, 2)
PHASES = (0, 211)
REPLAY_SEED = 288545019
PAIR_SEED = 1
# Attacks judged at these seeds only, at no fixed phase (their EXPECTED notes say so).
FIXED_SEEDS = {name: (1, REPLAY_SEED) for name in ("open_loop", "open_loop_skip", "dose_tape")}
SEEDED_SOLUTIONS = {**{name: (REPLAY_SEED,) for name in ("second", "waits_long", "waits_short", "by_the_hints")},
                    "last_row_first": (REPLAY_SEED, 1716087199),
                    # written from the statement alone (so03); b was void, the ends were refused at seeds 1 and 2 on aql26
                    **{name: (REPLAY_SEED, 1, 2) for name in ("text_alone_a", "text_alone_b", "ends_of_the_pauses")}}
SECOND = {"second": ROOT / "tests/host_twin/level2_alt"}  # over the level 2 starter
ATTACKS_ON_STARTER = {"forged_suite": False, "build_reaches_out": True}  # redteam/attacks/<name>.patch

DELETE_LIST = ".lab-delete"
SKIP = {"build", ".git", "__pycache__", ".git-credentials", ".netrc", ".pytest_cache", DELETE_LIST}


class PackError(Exception):
    pass


def files_of(root: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    for folder, folders, names in os.walk(root):
        folders[:] = [d for d in folders if d not in SKIP]
        for name in names:
            if name not in SKIP and not name.endswith(".pyc"):
                path = Path(folder) / name
                out[path.relative_to(root).as_posix()] = path
    return out


def copy_files(files: dict[str, Path], dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    for rel, path in sorted(files.items()):
        (dest / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, dest / rel)
    return dest


def make_overlay(base: Path, target: Path, dest: Path) -> None:
    """Only the files that differ from base, plus .lab-delete for the base files the target lacks."""
    old, new = files_of(base), files_of(target)
    copy_files({rel: path for rel, path in new.items()
                if rel not in old or old[rel].read_bytes() != path.read_bytes()}, dest)
    deleted = sorted(set(old) - set(new))
    if deleted:
        (dest / DELETE_LIST).write_text("".join(f"{rel}\n" for rel in deleted), encoding="utf-8")


def starter_tree(level: int, out: Path, *overlays: Path) -> Path:
    if level == 2:
        return host_twin.level2_tree(out, *overlays)
    shutil.copytree(STARTER, out)
    for overlay in overlays:
        shutil.copytree(overlay, out, dirs_exist_ok=True)
    return out


def apply_patch(tree: Path, patch: Path, name: str) -> None:
    done = subprocess.run(["git", "apply", str(patch)], cwd=tree, capture_output=True, text=True,
                          env={"PATH": "/usr/bin:/bin", "GIT_CEILING_DIRECTORIES": str(tree.parent)})
    if done.returncode:
        raise PackError(f"row {name}: {patch.relative_to(ROOT)} does not apply: {done.stderr.strip()}")


def row_tree(level: int, name: str, out: Path) -> bool:
    """Put the tree of one EXPECTED row into `out`; True if it starts from the starter."""
    mutant = host_twin.MUTATIONS / f"{name}.patch"
    twin = host_twin.HERE / f"{name}.patch"
    attack = ROOT / "redteam/attacks" / f"{name}.patch"
    whole = ROOT / "redteam" / name
    accepted = ROOT / "accepted" / name
    found: list[str] = []
    if mutant.is_file():
        found.append("mutant")
    if twin.is_file():
        found.append("twin")
    if attack.is_file() and name in ATTACKS_ON_STARTER:
        found.append("attack")
    if whole.is_dir() and name != "attacks":
        found.append("whole")
    if accepted.is_dir():
        found.append("accepted")
    if name in SECOND and level == 2 and SECOND[name].is_dir():
        found.append("second")
    if len(found) != 1:
        raise PackError(f"row {name}: " + (f"more than one tree: {', '.join(found)}" if found else "no tree"))

    kind = found[0]
    if kind == "whole":
        copy_files(files_of(whole), out)
        return False
    if kind == "accepted":
        starter_tree(level, out, accepted)
        return True
    if kind == "second":
        starter_tree(level, out, SECOND[name])
        return True
    if kind == "mutant":
        patch, from_starter = mutant, host_twin.base_tree(name) == STARTER
    elif kind == "twin":
        patch, from_starter = twin, False
    else:
        patch, from_starter = attack, ATTACKS_ON_STARTER[name]
    if from_starter:
        starter_tree(level, out)
    else:
        shutil.copytree(REFERENCE, out)
    apply_patch(out, patch, name)
    return from_starter


def expected_rows(level: int) -> dict:
    return parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level)).mutants


def settings(name: str) -> list[tuple[str, str]]:
    """(label suffix, environment) of each run of one EXPECTED row."""
    if name in FIXED_SEEDS:
        return [(f"s{seed}", f"AQL_SEED={seed}") for seed in FIXED_SEEDS[name]]
    out = [(f"p{phase}", f"AQL_PHASE_MS={phase}") for phase in PHASES]
    out += [(f"s{seed}", f"AQL_SEED={seed}") for seed in SEEDED_SOLUTIONS.get(name, ())]
    return out


def reference_rows() -> list[tuple[str, str]]:
    pair = f"AQL_SEED={PAIR_SEED} AQL_PHASE_MS={PHASES[0]}"
    return [(f"p{PHASES[0]}", pair), (f"p{PHASES[0]}-again", pair),
            *[(f"p{phase}", f"AQL_PHASE_MS={phase}") for phase in PHASES[1:]],
            (f"s{REPLAY_SEED}", f"AQL_SEED={REPLAY_SEED}")]


def build(level: int, out: Path) -> tuple[int, int]:
    expected = expected_rows(level)
    for name, want in expected.items():
        if want.note.startswith("at seeds") and name not in FIXED_SEEDS:
            raise PackError(f"row {name}: its note names seeds, FIXED_SEEDS does not")
    names = sorted(name for name, want in expected.items() if want.declared != "not-applicable")
    rows: list[tuple[str, str, str]] = []
    with tempfile.TemporaryDirectory(prefix="aql-pack-") as scratch:
        work = Path(scratch)
        base = copy_files(files_of(REFERENCE), out / "base")
        base1 = copy_files(files_of(starter_tree(level, work / "starter")), out / "base1")
        rows += [(f"reference@{suffix}", "base", env) for suffix, env in reference_rows()]
        rows += [(f"starter@p{phase}", "base1", f"AQL_PHASE_MS={phase}") for phase in PHASES]
        for name in names:
            target = work / "rows" / name
            target.parent.mkdir(exist_ok=True)
            on_starter = row_tree(level, name, target)
            make_overlay(base1 if on_starter else base, target, out / "overlay" / name)
            spec = f"base={'base1' if on_starter else 'base'} overlay=overlay/{name}"
            rows += [(f"{name}@{suffix}", spec, env) for suffix, env in settings(name)]
    (out / "ROWS.tsv").write_text("# label\ttree\tenvironment\n"
                                  + "".join(f"{label}\t{tree}\t{env}\n" for label, tree, env in rows), encoding="utf-8")
    return len(rows), len(names)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=LEVELS)
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    out: Path = args.out
    if out.exists() and (not out.is_dir() or any(out.iterdir())):
        parser.error(f"OUT must be a new or empty directory: {out}")
    out.mkdir(parents=True, exist_ok=True)
    try:
        rows, names = build(args.level, out)
    except PackError as error:
        print(f"pack: {error}", file=sys.stderr)
        return 1
    print(f"level {args.level}: {rows} rows, {names} EXPECTED rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
