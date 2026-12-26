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
sys.path.insert(0, str(ROOT / "tests/mutations"))
import predict  # noqa: E402

LEVELS = (1, 2)
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
MUTANT = {1: "correction_sign", 2: "bmca_first_wins"}
SKIP = {"build", ".git", "__pycache__", ".git-credentials", ".netrc", ".pytest_cache"}
SKIP_TOP = {"output", "lab-runs"}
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
    for folder, folders, names in os.walk(root):
        here = Path(folder)
        rel_dir = here.relative_to(root)
        folders[:] = [d for d in folders if d not in SKIP and not (rel_dir == Path(".") and d in SKIP_TOP)]
        for name in names:
            if name in SKIP or name == DELETE_LIST or name.endswith(".pyc"):
                continue
            path = here / name
            files[(rel_dir / name).as_posix()] = os.readlink(path).encode() if path.is_symlink() else path.read_bytes()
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
def test_every_applicable_expected_row_has_rows_at_both_seeds(level, packs):
    expected = parse_expected((ROOT / "tests/mutations/EXPECTED").read_text(), str(level)).mutants
    settings: dict[str, set[str]] = collections.defaultdict(set)
    for label, _, _ in read_rows(packs[level][0]):
        name, _, setting = label.partition("@")
        settings[name].add(setting)
    for name, want in expected.items():
        if want.declared == "not-applicable":
            assert name not in settings, name
        else:
            assert settings.get(name) == {"11", "12"}, name
    assert settings["reference"] == {"11", "11-again", "12"}
    assert settings["starter"] == {"11", "12"}


@pytest.mark.parametrize("level", LEVELS)
def test_reference_and_starter_trees_are_the_committed_ones(level, packs):
    out = packs[level][0]
    assert materialize(out, tree_of(out, "reference")) == walk_bytes(ROOT / f"reference/firmware-l{level}")
    assert materialize(out, tree_of(out, "starter")) == walk_bytes(STARTER[level])


@pytest.mark.parametrize("level", LEVELS)
def test_a_named_mutant_tree_is_what_the_scenario_mutant_function_gives(level, packs, tmp_path):
    out = packs[level][0]
    name = MUTANT[level]
    assert materialize(out, tree_of(out, name)) == walk_bytes(predict.patched(level, name, tmp_path))


@pytest.mark.parametrize("level", LEVELS)
def test_two_runs_give_the_same_pack(level, packs):
    first, second = packs[level]
    done = subprocess.run(["diff", "-r", str(first), str(second)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr
