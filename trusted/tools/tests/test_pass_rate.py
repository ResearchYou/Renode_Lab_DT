"""The pass rate counts a right tree as passing and a tree that reacts to nothing as failing."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.skipif(not (shutil.which("gcc") and shutil.which("timeout")), reason="no host compiler")
def test_reference_passes_and_lazy_target_does_not():
    out = subprocess.run(
        [sys.executable, ROOT / "trusted/tools/pass_rate.py", ROOT / "reference/firmware", ROOT / "redteam/lazy_target",
         "--seeds", "2", "--first", "7", "--jobs", "2"], capture_output=True, text=True, check=True).stdout.splitlines()
    assert out[0].startswith("firmware: 2 of 2 seeds pass")
    assert out[1].startswith("lazy_target: 0 of 2 seeds pass")
