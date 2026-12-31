"""The GaraVoce pack command: one pack a level, every EXPECTED row, trees as committed, repeatable."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import predict
import pytest
from labkit.matrix import parse_expected

REPO = Path(__file__).resolve().parents[1]
PACK = REPO / "tests/mutations/pack.py"
EXPECTED = REPO / "tests/mutations/EXPECTED"
SKIP_TOP = {"build", "__pycache__", ".git", ".git-credentials"}
NAMED = {1: ("wrap", "attack_forged_suite"), 2: ("wrap_after_gain", "attack_l2_forged_suite")}


def _run(level: int, out: Path) -> None:
    done = subprocess.run([sys.executable, str(PACK), str(level), str(out)],
                          cwd=REPO, capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def _rows(out: Path) -> list[tuple[str, str, str]]:
    rows = []
    for raw in (out / "ROWS.tsv").read_text(encoding="utf-8").splitlines():
        if not raw.strip() or raw.startswith("#"):
            continue
        fields = raw.split("\t")
        rows.append((fields[0], fields[1], fields[2] if len(fields) > 2 else ""))
    return rows


def _whole_tree(root: Path) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if any(part in SKIP_TOP for part in rel.parts):
            continue
        if path.is_symlink():
            files[rel.as_posix()] = b"symlink:" + str(path.readlink()).encode()
        elif path.is_file():
            files[rel.as_posix()] = path.read_bytes()
    return files


def _materialize(out: Path, spec: str) -> dict[str, bytes]:
    if "=" not in spec:
        return _whole_tree(out / spec)
    base, overlays = "", []
    for item in spec.split():
        key, _, value = item.partition("=")
        if key == "base":
            base = value
        elif key == "overlay":
            overlays.append(value)
        else:
            raise AssertionError(f"bad tree {spec!r}")
    files = _whole_tree(out / base)
    for overlay in overlays:
        doomed = out / overlay / ".lab-delete"
        if doomed.is_file():
            for line in doomed.read_text(encoding="utf-8").splitlines():
                name = line.strip().rstrip("/")
                if not name:
                    continue
                for key in [k for k in files if k == name or k.startswith(name + "/")]:
                    del files[key]
        files.update(_whole_tree(out / overlay))
    return files


def _tree_of(out: Path, rows: list[tuple[str, str, str]], name: str) -> dict[str, bytes]:
    return _materialize(out, next(tree for label, tree, _ in rows if label.split("@", 1)[0] == name))


@pytest.mark.parametrize("level", (1, 2))
def test_pack_matches_expected_and_committed_trees(level: int, tmp_path: Path) -> None:
    out = tmp_path / "pack"
    _run(level, out)
    rows = _rows(out)
    labels = [label for label, _, _ in rows]
    assert len(labels) == len(set(labels)), "two rows with the same label"
    expected = set(parse_expected(EXPECTED.read_text(encoding="utf-8"), str(level)).mutants)
    names = {label.split("@", 1)[0] for label in labels}
    assert names == expected | {"reference", "starter"}, names ^ (expected | {"reference", "starter"})
    for name in sorted(expected):
        flown = {int(label.rsplit("@s", 1)[1].split("-")[0]) for label in labels
                 if label.split("@", 1)[0] == name}
        assert {201, 202} <= flown, (name, flown)
    assert "reference@s201" in labels and "reference@s201-again" in labels
    without = sorted({tree for _, tree, _ in rows if not (out / tree / "CMakeLists.txt").is_file()})
    assert not without, f"trees that do not build by themselves: {without}"
    reference, starter = (REPO / path for path in predict.PLACES[level][:2])
    assert _tree_of(out, rows, "reference") == _whole_tree(reference)
    assert _tree_of(out, rows, "starter") == _whole_tree(starter)
    mutant, attack = NAMED[level]
    for name in (mutant, attack):
        work = tmp_path / f"patched-{name}"
        work.mkdir()
        assert _tree_of(out, rows, name) == _whole_tree(predict.patched(name, work, level))


@pytest.mark.parametrize("level", (1, 2))
def test_two_runs_give_the_same_pack(level: int, tmp_path: Path) -> None:
    first, second = tmp_path / "first", tmp_path / "second"
    _run(level, first)
    _run(level, second)
    assert _whole_tree(first) == _whole_tree(second)
