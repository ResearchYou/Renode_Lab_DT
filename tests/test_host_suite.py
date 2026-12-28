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


@pytest.mark.parametrize("level", (1, 2))
def test_the_references_are_green(level):
    assert run(level, f"reference/firmware-l{level}/src/sc_pure.c") == (0, CASES[level], CASES[level])
