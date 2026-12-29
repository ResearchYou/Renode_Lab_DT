"""The given scheduler on a clock that advances on every reading (1 us a reading).

The host twin's clock, like Renode's shared clock, does not move between two readings in one turn
of a machine, so the two readings of the due time are equal there. On a clock of its own they are
not; this driver runs the main loop's
sched_due(), clock reading, sched_run() sequence for 1.0 s of virtual time and counts the polls.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_twin

TREES = ["firmware", "reference/firmware"]


def counts(tree: Path, tmp_path: Path) -> dict[str, int]:
    out = tmp_path / tree.parent.name
    out.mkdir(parents=True, exist_ok=True)
    binary = out / "sched_clock_driver"
    subprocess.run(
        ["gcc", "-std=gnu11", "-O1", "-w", "-I", str(host_twin.HERE / "shim"), "-I", str(tree / "src"),
         "-I", str(tree / "include"), str(host_twin.HERE / "sched_clock_driver.c"), str(tree / "src/sched.c"),
         "-o", str(binary)],
        check=True,
    )
    done = subprocess.run([str(binary)], capture_output=True, text=True, check=True)
    return {key: int(value) for key, value in (field.split("=") for field in done.stdout.split())}


@pytest.mark.parametrize("name", TREES)
def test_the_clock_that_moves_on_every_reading_still_dispatches_the_polls(tmp_path: Path, name: str) -> None:
    seen = counts(host_twin.ROOT / name, tmp_path)
    assert seen["tank"] >= 4, seen
    assert seen["analyzer"] >= 4, seen