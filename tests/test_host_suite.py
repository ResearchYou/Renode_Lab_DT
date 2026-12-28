"""firmware/tests/run.sh: the stubs are red, the references green."""
import os
import re
import subprocess

from conftest import ROOT


def run(level, source=None):
    env = dict(os.environ, TK_LEVEL=str(level))
    if source:
        env["TK_FRAME"] = str(ROOT / source)
    p = subprocess.run(["bash", str(ROOT / "firmware/tests/run.sh")], env=env, capture_output=True,
                       text=True, timeout=120)
    passed, cases = re.search(r"(\d+) of (\d+) passed", p.stdout).groups()
    return p.returncode, int(passed), int(cases)


def test_stubs_are_red():
    for level, cases in ((1, 18), (2, 24)):
        assert run(level) == (1, 0, cases)


def test_references_are_green():
    for level, cases in ((1, 18), (2, 24)):
        assert run(level, f"reference/firmware-l{level}/src/tk_frame.c") == (0, cases, cases)
