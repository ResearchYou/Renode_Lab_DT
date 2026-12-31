"""The pack command: every applicable EXPECTED row, the committed trees, and the same pack twice."""

from __future__ import annotations

import collections
import os
import subprocess
import sys
from pathlib import Path

import pytest
from labkit.matrix import parse_expected

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
sys.path.insert(0, str(ROOT / "tests/half_solutions"))
import fly  # noqa: E402

LEVELS = (1, 2)
REFERENCE = {1: ROOT / "reference/station", 2: ROOT / "reference/station_l2"}
STARTER = {1: ROOT / "firmware", 2: ROOT / "reference/station"}
GIVEN = ROOT / "levels/2/given"
STARTER_GIVEN = {2: {"include/quakenet2.h": "quakenet2.h",
                     "tests/test_level2.c": "test_level2.c",
                     "tests/Makefile": "Makefile"}}
EXPECTED = {1: ROOT / "tests/mutations/EXPECTED", 2: ROOT / "tests/mutations_l2/EXPECTED"}
MUTANT = {1: "arm-frame", 2: "arm-no-peak"}
SKIP = {"build", "__pycache__", "test_quakenet"}
DELETE_LIST = ".lab-delete"


def run_pack(level: int, out: Path) -> None:
    env = {**os.environ, "PYTHONPATH": str(KIT), "PYTHONDONTWRITEBYTECODE": "1"}
    subprocess.run([sys.executable, str(ROOT / "tests/mutations/pack.py"), str(level), str(out)],
                   cwd=ROOT, env=env, check=True)


@pytest.fixture(scope="module")
def packs(tmp_path_factory):
    base = tmp_path_factory.mktemp("pack")
    out = {}
    for level in LEVELS:
        first, second = base / f"l{level}-a", base / f"l{level}-b"
        run_pack(level, first)
        run_pack(level, second)
        out[level] = (first, second)
    return out


def walk_bytes(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in root.rglob("*"):
        rel = path.relative_to(root)
        if not path.is_file() or path.name == DELETE_LIST or SKIP & set(rel.parts):
            continue
        files[rel.as_posix()] = path.read_bytes()
    return files


def materialize(pack: Path, spec: str) -> dict[str, bytes]:
    if not spec.startswith("base="):
        return walk_bytes(pack / spec)
    parts: dict[str, list[str]] = {"base": [], "overlay": []}
    for item in spec.split():
        key, _, value = item.partition("=")
        parts[key].append(value)
    assert len(parts["base"]) == 1, spec
    files = walk_bytes(pack / parts["base"][0])
    for overlay in parts["overlay"]:
        doomed = pack / overlay / DELETE_LIST
        if doomed.is_file():
            for line in doomed.read_text(encoding="utf-8").splitlines():
                name = line.strip().rstrip("/")
                if not name:
                    continue
                for key in [k for k in files if k == name or k.startswith(name + "/")]:
                    del files[key]
        files.update(walk_bytes(pack / overlay))
    return files


def read_rows(out: Path) -> list[tuple[str, str, str]]:
    rows = []
    for raw in (out / "ROWS.tsv").read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        fields = raw.split("\t")
        rows.append((fields[0].strip(), fields[1].strip(), fields[2] if len(fields) > 2 else ""))
    return rows


def tree_of(out: Path, name: str) -> str:
    specs = {tree for label, tree, _ in read_rows(out) if label.partition("@")[0] == name}
    assert len(specs) == 1, (name, specs)
    return specs.pop()


@pytest.mark.parametrize("level", LEVELS)
def test_every_applicable_expected_row_has_rows(level, packs):
    expected = parse_expected(EXPECTED[level].read_text(encoding="utf-8"),
                              str(level) if level == 1 else None).mutants
    settings: dict[str, set[str]] = collections.defaultdict(set)
    for label, _, _ in read_rows(packs[level][0]):
        name, _, setting = label.partition("@")
        settings[name].add(setting)
    for name, want in expected.items():
        if want.declared == "not-applicable":
            assert name not in settings, name
        else:
            assert settings.get(name) == {"s1"}, name
    assert settings["reference"] == {"s1", "s1-again"}
    assert settings["starter"] == {"s1"}


@pytest.mark.parametrize("level", LEVELS)
def test_reference_and_starter_trees_are_the_committed_ones(level, packs):
    out = packs[level][0]
    assert materialize(out, tree_of(out, "reference")) == walk_bytes(REFERENCE[level])
    expected = walk_bytes(STARTER[level])
    if level == 2:
        expected.update({dest: (GIVEN / name).read_bytes()
                         for dest, name in STARTER_GIVEN[2].items()})
    assert materialize(out, tree_of(out, "starter")) == expected


def test_the_starter_of_level_2_is_reference_station_plus_the_three_given_files(packs):
    out = packs[2][0]
    base = walk_bytes(STARTER[2])
    given = {dest: (GIVEN / name).read_bytes() for dest, name in STARTER_GIVEN[2].items()}
    got = materialize(out, tree_of(out, "starter"))
    expected = {**base, **given}
    assert got == expected
    assert {dest for dest in given if got.get(dest) != base.get(dest)} == set(given)
    assert set(got) - set(base) == {"include/quakenet2.h", "tests/test_level2.c"}


@pytest.mark.parametrize("level", LEVELS)
def test_a_named_mutant_tree_is_what_the_scenario_mutant_rule_gives(level, packs, tmp_path):
    out = packs[level][0]
    name = MUTANT[level]
    patch = ROOT / ("tests/mutations" if level == 1 else "tests/mutations_l2") / f"{name}.patch"
    src = fly.sim.tree(REFERENCE[level], patch, tmp_path)
    assert materialize(out, tree_of(out, name)) == walk_bytes(src)


@pytest.mark.parametrize("level", LEVELS)
def test_two_runs_give_the_same_pack(level, packs):
    first, second = packs[level]
    done = subprocess.run(["diff", "-r", str(first), str(second)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr