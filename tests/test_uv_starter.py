"""The starter is the level 1 tree with the three student files reduced to stubs."""
import random
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "trusted/native"))
import suite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STARTER = ROOT / "firmware"
REFERENCE = ROOT / "reference/firmware-l1"
STUDENT = ("src/control.c", "src/plan.c", "src/seq.c")


def _files(tree):
    return sorted(p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file())


def test_the_given_files_are_the_reference_trees_own():
    assert _files(STARTER) == _files(REFERENCE)
    for name in _files(STARTER):
        same = (STARTER / name).read_bytes() == (REFERENCE / name).read_bytes()
        assert same != (name in STUDENT), name


def test_the_quick_check_builds_the_starter_and_fails_it():
    out = subprocess.run(["bash", str(STARTER / "tests/run.sh")], capture_output=True, text=True)
    assert out.returncode == 1, out.stderr
    assert "tests: 8 cases, 7 failed" in out.stdout


def test_the_quick_check_of_level_3_fails_its_untouched_starter():
    """Only plan_decode is missing from that starter, so the quick check has a case of it."""
    given = subprocess.run(["bash", str(ROOT / "levels/3/firmware/tests/run.sh")], capture_output=True, text=True)
    assert given.returncode == 1, given.stderr
    assert "10 cases, 1 failed" in given.stdout
    solved = subprocess.run(["bash", str(ROOT / "reference/firmware-l3/tests/run.sh")],
                            capture_output=True, text=True)
    assert solved.returncode == 0 and "10 cases, 0 failed" in solved.stdout, solved.stdout


def test_the_starter_stays_within_the_size_bound(tmp_path):
    sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/personas"))
    import pace

    for name, tree in (("s", STARTER), ("r", REFERENCE)):
        shutil.copytree(tree, tmp_path / name, ignore=shutil.ignore_patterns("tests"))
    typed = pace.typed_lines_by_file(tmp_path / "s", tmp_path / "r")
    print(typed, sum(typed.values()))
    assert set(typed) == set(STUDENT) and sum(typed.values()) <= 250


def _code(path):
    """The file without its comments and blank lines."""
    text = re.sub(r"/\*.*?\*/", "", path.read_text(), flags=re.S)
    return [line.rstrip() for line in text.splitlines() if line.strip()]


@pytest.mark.parametrize("level", [2, 3])
def test_a_later_starter_is_the_solution_below_it_with_stubs(level, tmp_path):
    starter, below = ROOT / f"levels/{level}/firmware", ROOT / f"reference/firmware-l{level - 1}"
    given = ROOT / f"reference/firmware-l{level}"
    assert _files(starter) == _files(given)
    for name in _files(starter):
        if name not in STUDENT and name != "src/frame.c":
            assert (starter / name).read_bytes() == (given / name).read_bytes(), name
    for name in STUDENT:
        assert _code(starter / name) == _code(below / name), name
    got = suite.run_local(suite.build(starter, tmp_path, level), suite.cases(random.Random(1), level))
    red = {name for name, ok in got.items() if not ok}
    prefixes = ("crc_", "parse_") if level == 2 else ("plan_decode",)
    assert red and all(name.startswith(prefixes) for name in red), red


@pytest.mark.parametrize("level", [1, 2, 3])
def test_typed_lines_of_each_level_stay_within_the_size_bound(level, tmp_path):
    sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/personas"))
    import pace

    starter = STARTER if level == 1 else ROOT / f"levels/{level}/firmware"
    for name, tree in (("s", starter), ("r", ROOT / f"reference/firmware-l{level}")):
        shutil.copytree(tree, tmp_path / name, ignore=shutil.ignore_patterns("tests"))
    typed = pace.typed_lines_by_file(tmp_path / "s", tmp_path / "r")
    print(typed, sum(typed.values()))
    assert sum(typed.values()) <= 250
