"""A run that stopped before the twin: which checks did not run, and why."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docker/scripts"))

import ghosttag_checks  # noqa: E402
import validate_swarm  # noqa: E402


@pytest.mark.parametrize("level", ["1", "3"])
def test_check_table_is_the_validators(level: str, tmp_path: Path) -> None:
    done = subprocess.run(
        [sys.executable, str(ROOT / "docker/scripts/validate_swarm.py")], check=False, capture_output=True,
        env=os.environ | {"OUTPUT_DIR": str(tmp_path), "GHOSTTAG_LEVEL": level},
    )
    assert done.returncode == 1
    labels = [check["label"] for check in json.loads((tmp_path / "validation.json").read_text())["checks"]]
    assert labels == ghosttag_checks.run_labels(int(level))


def test_a_built_run_without_a_twin_log_is_void(tmp_path: Path) -> None:
    for name, text in (("protocol-tests.status", "0"), ("protocol-build.status", "0"), ("firmware-built.txt", "")):
        (tmp_path / name).write_text(text)
    assert validate_swarm.twin_skip_reason(tmp_path)[0] == ""
    done = subprocess.run(
        [sys.executable, str(ROOT / "docker/scripts/validate_swarm.py")], check=False, capture_output=True,
        text=True, env=os.environ | {"OUTPUT_DIR": str(tmp_path)},
    )
    assert done.returncode == 3 and "the twin left no log" in done.stdout
