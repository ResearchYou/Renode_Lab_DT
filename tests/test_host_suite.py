"""firmware/tests/run.sh: the starters are red, the references green."""
import os
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
CASES = {1: 16, 2: 23}


def run(level, source=None):
    env = dict(os.environ, SC_LEVEL=str(level))
    if source:
        env["SC_PURE"] = str(ROOT / source)
    p = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh")], env=env,
                       capture_output=True, text=True, timeout=120)
    m = re.search(r"(\d+) of (\d+) passed", p.stdout)
    passed, cases = int(m.group(1)), int(m.group(2))
    return p.returncode, passed, cases


def test_the_starters_are_red():
    rc, passed, cases = run(1)
    assert rc != 0 and cases == 16 and passed < cases
    rc, passed, cases = run(2)
    assert rc != 0 and cases == 23 and passed < cases


def test_the_level2_starter_is_level1_reference_plus_stubs():
    p = subprocess.run(["bash", str(ROOT / "levels/2/firmware/tests/run.sh")], env=dict(os.environ, SC_LEVEL="2"),
                       capture_output=True, text=True, timeout=120)
    m = re.search(r"(\d+) of (\d+) passed", p.stdout)
    assert p.returncode != 0 and m and int(m.group(2)) == 23 and int(m.group(1)) < 23


@pytest.mark.parametrize("level", (1, 2))
def test_the_references_are_green(level):
    assert run(level, f"reference/firmware-l{level}/src/sc_pure.c") == (0, CASES[level], CASES[level])


@pytest.mark.parametrize("level", (1, 2))
def test_the_trusted_host_suite_on_starters_and_references(level):
    import suite
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        exe = suite.build(ROOT / "reference" / f"firmware-l{level}", Path(tmp), level)
        got = suite.run_local(exe, suite.cases(__import__("random").Random(1), level))
        assert all(got.values()) and len(got) == CASES[level]
    with tempfile.TemporaryDirectory() as tmp:
        starter = ROOT / ("firmware" if level == 1 else "levels/2/firmware")
        exe = suite.build(starter, Path(tmp), level)
        got = suite.run_local(exe, suite.cases(__import__("random").Random(1), level))
        assert not all(got.values())
        if level == 2:
            # the level 2 starter passes the level 1 cases and fails the level 2 ones
            assert all(ok for k, ok in got.items() if not any(
                x in k for x in ("limit_step", "stalled")))
