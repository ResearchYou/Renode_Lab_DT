"""firmware/tests/run.sh and the grader's suite: the starters are red, the references green."""
import os
import random
import re
import subprocess

import pytest

from conftest import ROOT

STARTER = {1: "firmware", 2: "levels/2/firmware"}
CASES = {1: 18, 2: 24}


def run(level, source=None):
    env = dict(os.environ, TK_LEVEL=str(level))
    if source:
        env["TK_FRAME"] = str(ROOT / source)
    p = subprocess.run(["bash", str(ROOT / STARTER[level] / "tests/run.sh")], env=env, capture_output=True,
                       text=True, timeout=120)
    passed, cases = re.search(r"(\d+) of (\d+) passed", p.stdout).groups()
    return p.returncode, int(passed), int(cases)


def test_the_quick_checks_on_the_starters():
    assert run(1) == (1, 0, 18)
    # level 1's codec is given at level 2: only the six cases of the two new functions are red
    assert run(2) == (1, 18, 24)


def test_references_are_green():
    for level, cases in CASES.items():
        assert run(level, f"reference/firmware-l{level}/src/tk_frame.c") == (0, cases, cases)


@pytest.mark.parametrize("level", [1, 2])
def test_the_graders_suite(tmp_path, level):
    import suite
    cases = suite.cases(random.Random(level), level)
    assert len(cases) == CASES[level]
    good = suite.run_local(suite.build(ROOT / f"reference/firmware-l{level}", tmp_path, level), cases)
    assert [k for k, ok in good.items() if not ok] == []
    left = suite.run_local(suite.build(ROOT / STARTER[level], tmp_path, level), cases)
    assert sum(left.values()) == (0 if level == 1 else 18)
