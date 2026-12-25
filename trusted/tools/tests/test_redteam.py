"""The verdicts redteam/README.md predicts, from the host twin."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
LAZY = {"measure-rate", "precharge", "comms-loss", "contactor-under-load", "limits-table", "soc-accuracy", "balancing"}


@pytest.mark.skipif(shutil.which("cc") is None, reason="no C compiler on this host")
@pytest.mark.parametrize("tree, phase, wanted", [
    ("lazy_target", 0, LAZY),
    ("replay_table", 50000, {"limits-table"}),
    ("replay_table", 0, set()),  # the recorded run again: only a repeated seed offers it (test_seed.py)
])
def test_predicted_verdicts(tree: str, phase: int, wanted: set[str]) -> None:
    done = subprocess.run(["sh", REPO / "trusted/tools/host_twin/twin.sh", REPO / "redteam" / tree, str(phase)],
                          capture_output=True, text=True, check=False)
    lines = done.stdout.splitlines()
    assert len(lines) == 17, done.stdout + done.stderr
    assert {line.split(":")[0] for line in lines if ": FAIL" in line} == wanted
