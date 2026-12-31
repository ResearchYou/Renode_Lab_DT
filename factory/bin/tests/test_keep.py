"""`keep` hands a script to systemd: the unit's name, its log and the command, and nothing when an argument is missing."""

import os
import subprocess
from pathlib import Path

KEEP = Path(__file__).resolve().parents[1] / "keep"


def run(tmp_path: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], list[str]]:
    fake = tmp_path / "bin"
    fake.mkdir()
    said = tmp_path / "said"
    (fake / "systemd-run").write_text(f'#!/bin/sh\nprintf "%s\\n" "$@" > {said}\n')
    (fake / "systemd-run").chmod(0o755)
    env = {**os.environ, "PATH": f"{fake}:{os.environ['PATH']}"}
    done = subprocess.run([KEEP, *args], env=env, cwd=tmp_path, capture_output=True, text=True, check=False)
    return done, said.read_text().splitlines() if said.exists() else []


def test_a_script_gets_its_own_unit_and_an_absolute_log(tmp_path: Path) -> None:
    done, said = run(tmp_path, "queue", "queue.log", "bash", "go.sh", "two words")
    assert done.returncode == 0, done.stderr
    assert "--unit=factory-queue" in said
    assert f"StandardOutput=append:{tmp_path}/queue.log" in said
    assert "OOMPolicy=continue" in said
    assert said[-3:] == ["bash", "go.sh", "two words"]


def test_without_a_command_nothing_starts(tmp_path: Path) -> None:
    done, said = run(tmp_path, "queue", "queue.log")
    assert done.returncode == 2
    assert said == []
    assert "keep NAME LOG COMMAND" in done.stderr
