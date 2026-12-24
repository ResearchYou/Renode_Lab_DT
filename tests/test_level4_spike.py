"""spike/level4: the level 3 solution loses its state at some cuts, the level 4 one at none."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPIKE = ROOT / "spike" / "level4"


def sweep(firmware: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(SPIKE / "sweep.py"), str(firmware)],
                          capture_output=True, text=True, check=False)


def test_the_level_4_solution_survives_every_sampled_cut(tmp_path):
    subprocess.run(["cp", "-R", str(ROOT / "reference"), str(tmp_path)], check=True)
    with (SPIKE / "solution.patch").open() as patch:
        subprocess.run(["patch", "-s", "-p1", "-d", str(tmp_path)], stdin=patch, check=True)
    done = sweep(tmp_path / "reference/firmware")
    assert done.returncode == 0, done.stdout


def test_the_level_3_solution_fails_when_an_erase_is_cut():
    done = sweep(ROOT / "reference/firmware")
    assert done.returncode == 1 and "20 of 28 cuts survived" in done.stdout
