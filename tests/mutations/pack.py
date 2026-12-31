#!/usr/bin/env python3
"""The `lab batch` pack of one QuakeNet level: reference, starter and every flown EXPECTED row.

    python3 tests/mutations/pack.py LEVEL OUT [--seeds 1]
    lab batch --image renode-lab/quakenet:<tag> --rows OUT/ROWS.tsv --pack OUT --out RUNS
    python3 -m labkit.matrix compare --expected tests/mutations/EXPECTED RUNS

The trees are the level's reference (`reference/station`, or `reference/station_l2` for level 2) as
`base`, and one overlay per label holding the files that differ from it (plus `.lab-delete` for a
file the base has and the tree does not).  A label's tree comes from the repository's own rule:
`tests/mutations/<name>.patch` or `tests/mutations_l2/<name>.patch`, a patch in
`tests/half_solutions/l<LEVEL>/`, a patch in `accepted/`, or a whole tree in `redteam/<name>`;
patches are applied by `tests/half_solutions/fly.py`'s own `sim.tree` (imported, not a second
rule).  The starter is the level's committed starter (`firmware/`, or `reference/station` for
level 2).

Rows: `reference@s<first>` and `reference@s<first>-again` at the first seed, one `reference@s<n>`
at every other seed, `starter@s<n>` at every seed, and every applicable EXPECTED row of the level
at every seed (`name: pass` solutions too; a `not-applicable` row is left out).  A row of class
`red-team` whose note starts `at seeds ...` (contract rule 8) is flown at its FIXED seeds instead:
`--seeds 1` gives its first fixed seed (the first setting), and any other `--seeds` gives its
remaining fixed seeds, whatever number was passed on the command line.  Environment: `QN_SEED=<n>`
on every row; `QN_MATRIX=1` when the row names `native-tests` beside another check in `always=`, so
a red host suite goes on to the run; `QN_AUDIT=1` on a `class=red-team` row whose `always=` or
`sometimes=` names `station-audit`.  At a setting other than the first, a red-team row that runs
the audit also gets a no-audit control row `<name>@s<n>-noaudit`, and the reference gets its audit
control `reference@s<n>-audit`, so no two rows of one label share a setting.  `OUT/CHEAP.tsv` and
`OUT/REST.tsv` split the rows as the matrix runner does (cheap: build, or only the host suite;
reference rows are in REST).

A pack is flown only after `factory/bin/pack-check` exits 0 on it (contract rule 11).
"""
from __future__ import annotations

import argparse
import filecmp
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tests/half_solutions")]
import fly  # noqa: E402
from labkit import matrix  # noqa: E402

REF = {1: ROOT / "reference/station", 2: ROOT / "reference/station_l2"}
STARTER = {1: ROOT / "firmware", 2: ROOT / "reference/station"}
GIVEN = ROOT / "levels/2/given"
STARTER_GIVEN = {2: {"include/quakenet2.h": "quakenet2.h",
                     "tests/test_level2.c": "test_level2.c",
                     "tests/Makefile": "Makefile"}}
EXPECTED = {1: ROOT / "tests/mutations/EXPECTED", 2: ROOT / "tests/mutations_l2/EXPECTED"}
SKIP = {"build", "__pycache__", "test_quakenet"}
FIXED_SEEDS = re.compile(r"at seeds? (\d+(?:(?:, *(?:and )?| and )\d+)*)(?![\w-])")


def files(root: Path) -> set[Path]:
    return {p.relative_to(root) for p in root.rglob("*")
            if p.is_file() and not SKIP & set(p.relative_to(root).parts)}


def copy_tree(src: Path, dst: Path) -> None:
    for rel in sorted(files(src)):
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(src / rel, dst / rel)


def overlay(src: Path, base: Path, into: Path) -> None:
    """Only the files that differ from base, plus .lab-delete for the base files the tree lacks."""
    base_files = files(base)
    for rel in sorted(files(src)):
        if rel not in base_files or not filecmp.cmp(src / rel, base / rel, shallow=False):
            (into / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(src / rel, into / rel)
    gone = sorted(map(str, base_files - files(src)))
    if gone:
        into.mkdir(parents=True, exist_ok=True)
        (into / ".lab-delete").write_text("\n".join(gone) + "\n")


def source_of(level: int, name: str) -> tuple[str, Path]:
    tests = ROOT / ("tests/mutations" if level == 1 else "tests/mutations_l2")
    if (tests / f"{name}.patch").is_file():
        return "patch", tests / f"{name}.patch"
    half = ROOT / f"tests/half_solutions/l{level}"
    if (half / f"{name}.patch").is_file():
        return "patch", half / f"{name}.patch"
    if (ROOT / "accepted" / f"{name}.patch").is_file():
        return "patch", ROOT / "accepted" / f"{name}.patch"
    red = ROOT / "redteam" / name
    if red.is_dir():
        return "tree", red
    raise SystemExit(f"no source for level {level} row {name}")


def expected_of(level: int):
    text = EXPECTED[level].read_text(encoding="utf-8")
    section = str(level) if f"[level {level}]" in text else None
    return matrix.parse_expected(text, section)


def fixed_seeds(note: str) -> list[int]:
    found = FIXED_SEEDS.match(note or "")
    return [int(x) for x in re.findall(r"\d+", found[1])] if found else []


def row_seeds(want, seeds: list[int]) -> list[int]:
    """The settings of one EXPECTED row: fixed seeds for an attack whose note names them."""
    if want.declared == matrix.RED_TEAM:
        fixed = fixed_seeds(want.note)
        if fixed:
            out: list[int] = []
            for seed in seeds:
                if seed == fixed[0]:
                    out.append(fixed[0])
                else:
                    out.extend(s for s in fixed[1:] if s not in out)
            return out
    return list(seeds)


def environment(seed: int, want, audit: bool) -> str:
    env = [f"QN_SEED={seed}"]
    if "native-tests" in want.always and any(c != "native-tests" for c in want.always):
        env.append("QN_MATRIX=1")
    if audit:
        env.append("QN_AUDIT=1")
    return " ".join(env)


def parse_seeds(text: str) -> list[int]:
    try:
        seeds = [int(item) for item in text.split(",") if item.strip()]
    except ValueError:
        raise argparse.ArgumentTypeError(f"seeds must be integers separated by commas, got {text!r}") from None
    if not seeds or len(set(seeds)) != len(seeds) or any(seed < 0 for seed in seeds):
        raise argparse.ArgumentTypeError(f"seeds must be distinct non-negative integers, got {text!r}")
    return seeds


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=sorted(REF))
    parser.add_argument("out", type=Path)
    parser.add_argument("--seeds", type=parse_seeds, default=[1])
    args = parser.parse_args(argv)

    out: Path = args.out
    if out.exists():
        if not out.is_dir() or any(out.iterdir()):
            parser.error(f"OUT must be a new or empty directory: {out}")
    else:
        out.mkdir(parents=True)

    level = args.level
    base = out / "base"
    copy_tree(REF[level], base)
    overlay(STARTER[level], base, out / "overlay/starter")
    for dest, name in STARTER_GIVEN.get(level, {}).items():
        target = out / "overlay/starter" / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(GIVEN / name, target)
    expected = expected_of(level)

    rows: list[tuple[bool, str]] = []
    audit_seeds: list[int] = []

    first = args.seeds[0]
    rows.append((False, f"reference@s{first}\tbase\tQN_SEED={first}"))
    rows.append((False, f"reference@s{first}-again\tbase\tQN_SEED={first}"))
    for seed in args.seeds[1:]:
        rows.append((False, f"reference@s{seed}\tbase\tQN_SEED={seed}"))
    for seed in args.seeds:
        rows.append((True, f"starter@s{seed}\tbase=base overlay=overlay/starter\tQN_SEED={seed}"))

    for name, want in sorted(expected.mutants.items(), key=lambda kv: kv[0]):
        if want.declared == "not-applicable":
            continue
        kind, src = source_of(level, name)
        with tempfile.TemporaryDirectory(prefix="qn-pack-") as tmp:
            tree = fly.sim.tree(REF[level], src, Path(tmp) / "t") if kind == "patch" else src
            overlay(tree, base, out / "overlay" / name)
        audit = want.declared == matrix.RED_TEAM and (
            "station-audit" in (want.always | want.sometimes))
        is_cheap = ("build" in want.always) or (
            "native-tests" in want.always and not (want.always - {"native-tests"})
            and want.declared != "equivalent")
        for seed in row_seeds(want, args.seeds):
            line = f"{name}@s{seed}\tbase=base overlay=overlay/{name}\t{environment(seed, want, audit)}"
            rows.append((is_cheap, line))
            if audit and seed != 1:
                audit_seeds.append(seed)
                control = f"{name}@s{seed}-noaudit\tbase=base overlay=overlay/{name}\t" \
                          f"{environment(seed, want, False)}"
                rows.append((is_cheap, control))

    for seed in sorted(set(audit_seeds)):
        rows.append((False, f"reference@s{seed}-audit\tbase\tQN_SEED={seed} QN_AUDIT=1"))

    cheap_lines = [line for cheap, line in rows if cheap and not line.startswith("reference@")]
    rest_all = [line for cheap, line in rows if not cheap]
    ordered = cheap_lines + rest_all
    header = "# label\ttree\tenvironment\n"
    (out / "ROWS.tsv").write_text(header + "\n".join(ordered) + "\n", encoding="utf-8")
    (out / "CHEAP.tsv").write_text(header + "\n".join(cheap_lines) + "\n", encoding="utf-8")
    (out / "REST.tsv").write_text(header + "\n".join(rest_all) + "\n", encoding="utf-8")
    print(f"level {level}: {len(ordered)} rows ({len(cheap_lines)} cheap), "
          f"{len(expected.mutants)} EXPECTED rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())