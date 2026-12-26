"""trusted/twin/pack.py: the trees and rows of both levels against the commit's own files."""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from labkit.matrix import parse_expected

import mutant_tree

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "trusted" / "twin" / "pack.py"
EXPECTED = ROOT / "trusted" / "mutations" / "EXPECTED"


def run_pack(level: int, out: Path) -> None:
    done = subprocess.run([sys.executable, str(PACK), str(level), str(out)],
                          cwd=ROOT, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def files_of(tree: Path) -> dict[str, bytes]:
    return {path.relative_to(tree).as_posix(): path.read_bytes()
            for path in tree.rglob("*") if path.is_file()}


def given_files() -> dict[str, bytes]:
    return files_of(ROOT / "given")


def rows_of(path: Path) -> dict[str, tuple[str, str]]:
    rows = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = raw.split("\t")
        rows[fields[0].strip()] = (fields[1].strip() if len(fields) > 1 else "",
                                   fields[2].strip() if len(fields) > 2 else "")
    return rows


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    root = tmp_path_factory.mktemp("pack")
    packs = {}
    for level in (1, 2):
        first, second = root / f"l{level}-a", root / f"l{level}-b"
        run_pack(level, first)
        run_pack(level, second)
        packs[level] = (first, second)
    return packs


@pytest.mark.parametrize("level", [1, 2])
def test_every_applicable_expected_row_of_the_level_has_rows(packs, level):
    out, _ = packs[level]
    rows = rows_of(out / "ROWS.tsv")
    expected = parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level)).mutants
    applicable = {name: want for name, want in expected.items()
                  if want.declared != "not-applicable"}
    labels = {label.split("@")[0] for label in rows}
    assert labels == set(applicable) | {"reference", "starter"}
    for name, want in applicable.items():
        got = {label for label in rows if label.split("@")[0] == name}
        if want.declared == "solution":
            assert got == {f"{name}@s1"}, name
        else:
            assert got == {f"{name}@s1", f"{name}@s2"}, name
    assert {label for label in rows if label.startswith("reference@")} == {
        "reference@s1", "reference@s1-again", "reference@s2"}
    assert {label for label in rows if label.startswith("starter@")} == {"starter@s1"}
    for label, (_tree, env) in rows.items():
        assert f"CG_SEED={label.split('@s')[1].split('-')[0]}" in env, label


@pytest.mark.parametrize("level", [1, 2])
def test_reference_tree_is_the_committed_reference(packs, level):
    out, _ = packs[level]
    expected = given_files()
    if level == 1:
        for path in sorted((ROOT / "reference" / "level1" / "src").glob("*")):
            expected["src/" + path.name] = path.read_bytes()
    else:
        for path in sorted((ROOT / "accepted" / "l2_poll" / "src").glob("*")):
            expected["src/" + path.name] = path.read_bytes()
        expected["src/gateway.c"] = (ROOT / "reference" / "level2" / "src" / "gateway.c").read_bytes()
    assert files_of(out / "reference") == expected


@pytest.mark.parametrize("level", [1, 2])
def test_starter_tree_is_the_committed_starter(packs, level):
    out, _ = packs[level]
    committed = ROOT / ("firmware" if level == 1 else "levels/2/firmware")
    assert files_of(out / "starter") == files_of(committed)


@pytest.mark.parametrize("level,name", [(1, "no_silence"), (2, "lifo_queue")])
def test_a_mutant_tree_is_what_mutant_tree_builds(packs, level, name, tmp_path):
    out, _ = packs[level]
    built = tmp_path / name
    assert mutant_tree.main([name, str(built)]) == 0
    expected = given_files()
    for path in sorted((built / "src").glob("*")):
        expected["src/" + path.name] = path.read_bytes()
    assert files_of(out / name) == expected


@pytest.mark.parametrize("level", [1, 2])
def test_two_runs_give_the_same_pack(packs, level):
    first, second = packs[level]
    done = subprocess.run(["diff", "-r", str(first), str(second)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr