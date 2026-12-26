"""The committed pack command: every applicable EXPECTED row has rows, reference/starter/mutant
trees are the repository's trees, and two runs write the same pack."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "tests/pack.py"
sys.path.insert(0, str(ROOT / "trusted" / "native"))

import flight  # noqa: E402
from labkit import matrix  # noqa: E402

EXPECTED = ROOT / "trusted/mutations/EXPECTED"
GIVEN = ROOT / "trusted/given"
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}


def files_of(tree: Path) -> dict[str, bytes]:
    return {p.relative_to(tree).as_posix(): p.read_bytes()
            for p in tree.rglob("*") if p.is_file()}


def run_pack(level: int, out: Path) -> None:
    env = {**os.environ, "PYTHONPATH": os.environ.get(
        "PYTHONPATH", str(Path.home() / "Renode_Lab_DT-factory/factory/kit"))}
    done = subprocess.run([sys.executable, str(PACK), str(level), str(out)], cwd=ROOT, env=env,
                          text=True, capture_output=True)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    outs = {}
    for level in (1, 2):
        first = tmp_path_factory.mktemp(f"pack-l{level}-a") / "out"
        second = tmp_path_factory.mktemp(f"pack-l{level}-b") / "out"
        run_pack(level, first)
        run_pack(level, second)
        outs[level] = (first, second)
    return outs


def rows_of(out: Path) -> dict[str, tuple[str, str]]:
    rows = {}
    for line in (out / "ROWS.tsv").read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        label, tree, env = line.split("\t")
        rows[label] = (tree, env)
    return rows


def reference_files(level: int) -> dict[str, bytes]:
    expected = files_of(GIVEN)
    expected.update({f"src/{p.name}": p.read_bytes()
                     for p in (ROOT / "reference/firmware/src").glob("*.c")})
    if level == 2:
        expected.update({f"src/{p.name}": p.read_bytes()
                         for p in (ROOT / "reference/level2/src").glob("*.c")})
    return expected


@pytest.mark.parametrize("level", [1, 2])
def test_every_applicable_expected_row_is_in_the_pack(packs, level):
    out, _ = packs[level]
    rows = rows_of(out)
    expected = matrix.parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level)).mutants
    labels = {label.split("@", 1)[0] for label in rows}
    for name, want in expected.items():
        if want.declared == "not-applicable":
            continue
        assert name in labels, name
        mine = [(label, env) for label, (tree, env) in rows.items() if label.split("@", 1)[0] == name]
        assert mine, name
        assert all(tree == name for label, (tree, env) in rows.items() if label.split("@", 1)[0] == name)
        if want.declared == matrix.SOLUTION:
            assert all("CS_RUN_ANYWAY=1" not in env for _, env in mine)
        else:
            assert all("CS_RUN_ANYWAY=1" in env for _, env in mine)
    assert "reference@s1" in rows and "reference@s1-again" in rows and "reference@s2" in rows
    assert all(f"starter@s{seed}" in rows for seed in (1, 2, 3))
    assert set(labels) <= set(expected) | {"reference", "starter"}


@pytest.mark.parametrize("level", [1, 2])
def test_reference_tree_is_the_committed_reference(packs, level):
    out, _ = packs[level]
    assert files_of(out / "reference") == reference_files(level)


@pytest.mark.parametrize("level", [1, 2])
def test_starter_tree_is_the_committed_starter(packs, level):
    out, _ = packs[level]
    assert files_of(out / "starter") == files_of(STARTER[level])


@pytest.mark.parametrize("level, mutant", [(1, "counter_ge"), (2, "counter_in_ram")])
def test_a_mutant_tree_is_what_the_scenario_mutant_function_gives(packs, level, mutant, tmp_path):
    out, _ = packs[level]
    patch = ROOT / "trusted/mutations" / (f"l2/{mutant}.patch" if level == 2 else f"{mutant}.patch")
    flight.build(tmp_path / "build", patch, level)
    expected = files_of(GIVEN)
    expected.update({f"src/{p.name}": p.read_bytes()
                     for p in (tmp_path / "build/patched/src").glob("*.c")})
    assert files_of(out / mutant) == expected


@pytest.mark.parametrize("level", [1, 2])
def test_two_runs_give_the_same_pack(packs, level):
    first, second = packs[level]
    done = subprocess.run(["diff", "-r", str(first), str(second)], text=True, capture_output=True)
    assert done.returncode == 0 and not done.stdout, done.stdout