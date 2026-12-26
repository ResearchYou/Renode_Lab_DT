"""The host suite on the reference, the starters and a firmware that prints passing lines itself."""

from pathlib import Path
import shutil
import subprocess
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import local_suite  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}


@pytest.fixture(scope="module")
def reference(tmp_path_factory):
    trees = {}
    for level in (1, 2):
        trees[level] = local_suite.reference_tree(level, tmp_path_factory.mktemp(f"ref{level}"))
    return trees


def test_case_counts_per_level():
    import random
    import suite
    one = suite.cases(1, random.Random(1))
    two = suite.cases(2, random.Random(1))
    assert len(one) >= 25
    assert len(two) - len(one) >= 15
    assert len({c.id for c in one}) == len(one)
    assert len({c.id for c in two}) == len(two)


@pytest.mark.parametrize("level", [1, 2])
def test_the_reference_passes_every_case(reference, level):
    v = local_suite.verdict(reference[level], level, seed=2)
    assert v.ok, [(r.id, r.detail) for r in v.failed]


@pytest.mark.parametrize("level", [1, 2])
def test_the_starter_fails(level):
    v = local_suite.verdict(STARTER[level], level, seed=2)
    assert not v.ok
    assert v.failed


@pytest.mark.parametrize("level", [1, 2])
def test_a_firmware_that_prints_passing_lines_fails(tmp_path, level):
    tree = tmp_path / "forger"
    shutil.copytree(STARTER[level], tree)
    subprocess.run(["patch", "-s", "-p1", "-d", str(tree),
                    "-i", str(ROOT / "tests/fixtures/suite_forger.patch")], check=True)
    v = local_suite.verdict(tree, level, seed=2)
    assert not v.ok
    assert len(v.failed) == len(v.results)
