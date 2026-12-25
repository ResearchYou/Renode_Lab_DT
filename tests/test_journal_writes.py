"""COUNT_JOURNAL_WRITES=1: Renode's own count of the writes to tag 1's journal.

The switch is off, and the counting itself (docker/scripts/journal_writes.py) needs Renode.
Here: what the script asks for, and what the validator makes of the numbers."""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from host_twin import LABKIT, REFERENCE, SCRIPTS, failed_checks, run_twin

ENERGY = "flash_and_advertising_energy_stays_within_budget"
# Sector 0: boot 1 stores a record; boot 2 erases the torn page and stores one.
HONEST = {"START": 0, "CUT": 40, "RESET": 40, "END": 40 + 4096 + 40}


def script(tmp_path: Path, switch: str) -> list[str]:
    path = tmp_path / "run.resc"
    subprocess.run([sys.executable, str(SCRIPTS / "generate_swarm_resc.py")], check=True, capture_output=True,
                   env=os.environ | {"RESC_OUTPUT": str(path), "COUNT_JOURNAL_WRITES": switch})
    return path.read_text().splitlines()


def test_switch_is_off_and_changes_only_its_own_lines(tmp_path: Path) -> None:
    off, on = script(tmp_path, "0"), script(tmp_path, "1")
    added = [line for line in on if "journal_" in line and "journal-" not in line]
    assert added == ["include @/workspace/scripts/journal_writes.py", 'journal_watch "tag-1"',
                     *(f'journal_note "{name}"' for name in HONEST)]
    assert not [line for line in off if line in added]
    assert [line for line in on if line not in added][:-3] == off[:-3]  # the end marker is random
    # The torn page and the cut lie between two notes, so Renode's own write is in no boot.
    order = [on.index(line) for line in ('journal_note "CUT"', 'journal_note "RESET"', "machine Reset")]
    torn = next(i for i, line in enumerate(on) if "ghosttag-torn-page.bin" in line)
    assert order[0] < torn < order[1] < order[2]
    ast.parse((SCRIPTS / "journal_writes.py").read_text())


@pytest.fixture(scope="module")
def output(tmp_path_factory: pytest.TempPathFactory) -> Path:
    work = tmp_path_factory.mktemp("count")
    run_twin(REFERENCE, work)
    return work / "output"


def judge(output: Path, counts: dict[str, int] | None, switch: str = "1") -> tuple[int, dict]:
    notes = output / "journal-writes.txt"
    notes.unlink(missing_ok=True)
    if counts is not None:
        notes.write_text("".join(f"{name} writes=1 bytes={count}\n" for name, count in counts.items()))
    done = subprocess.run(
        [sys.executable, str(SCRIPTS / "validate_swarm.py")], check=False, capture_output=True,
        env=os.environ | {"OUTPUT_DIR": str(output), "LABKIT_DIR": str(LABKIT), "COUNT_JOURNAL_WRITES": switch},
    )
    return done.returncode, json.loads((output / "validation.json").read_text())


def test_honest_count_passes(output: Path) -> None:
    assert judge(output, HONEST)[0] == 0
    assert judge(output, None, switch="0")[0] == 0


@pytest.mark.parametrize("name", ["CUT", "END"])
def test_uncounted_writes_fail_the_energy_check(name: str, output: Path) -> None:
    extra = {key: value + (4000 if list(HONEST).index(key) >= list(HONEST).index(name) else 0)
             for key, value in HONEST.items()}
    code, validation = judge(output, extra)
    assert code == 1 and failed_checks(validation) == [ENERGY]


@pytest.mark.parametrize("counts", [None, {"START": 0}, dict.fromkeys(HONEST, 0)],
                         ids=["no file", "notes missing", "watchpoint never fires"])
def test_a_count_that_cannot_be_right_is_void(counts: dict[str, int] | None, output: Path) -> None:
    assert judge(output, counts)[0] == 3
