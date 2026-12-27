"""The starter is the level 1 tree with the three student files reduced to stubs."""
import shutil
import subprocess
import sys
from pathlib import Path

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


def test_the_starter_stays_within_the_size_bound(tmp_path):
    sys.path.insert(0, str(Path.home() / "Renode_Lab_DT-factory/factory/personas"))
    import pace

    for name, tree in (("s", STARTER), ("r", REFERENCE)):
        shutil.copytree(tree, tmp_path / name, ignore=shutil.ignore_patterns("tests"))
    typed = pace.typed_lines_by_file(tmp_path / "s", tmp_path / "r")
    print(typed, sum(typed.values()))
    assert set(typed) == set(STUDENT) and sum(typed.values()) <= 250
