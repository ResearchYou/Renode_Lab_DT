"""The fault schedule: one header (common/faults.h), the CMU's own encoder, and the validator.

The CMU firmware needs the cross toolchain, but its record encoder (cmu/src/model.c) is plain C:
trusted/tests/test_sense.c compiles that very file natively and prints what a module reports at
every slot of the run.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
TRUSTED = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import check_bms  # noqa: E402

FAULTS = {name: int(value) for name, value in
          re.findall(r"^#define (F\w+|SENSE_\w+) (\d+)u?$", (TRUSTED / "common/faults.h").read_text(), re.M)}


def test_the_validator_uses_the_schedule_of_faults_h() -> None:
    assert check_bms.F4_START_US == FAULTS["F4_START_US"]
    assert check_bms.F4_END_US == FAULTS["F4_END_US"]
    assert check_bms.F5_AFTER_US == FAULTS["F5_AFTER_US"]
    assert check_bms.F7_START_US == FAULTS["F7_START_TICK"] * check_bms.TICK_US


def test_no_trusted_source_repeats_a_fault_time() -> None:
    literal = re.compile(r"\b(22000000|22800000|10000000|10050000|18500000|3340|3540)u\b")
    for path in (TRUSTED / "cmu/src").glob("*.[ch]"):
        assert not literal.search(path.read_text()), path


@pytest.fixture(scope="module")
def reported(tmp_path_factory: pytest.TempPathFactory) -> dict[int, dict[int, list[int]]]:
    cc = shutil.which("cc")
    if cc is None:
        pytest.skip("no native C compiler")
    exe = tmp_path_factory.mktemp("sense") / "test_sense"
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Wno-unused-value", f"-I{TOOLS}/host_twin/include",
                    f"-I{TRUSTED}", f"-I{TRUSTED}/common", "-o", exe, TRUSTED / "tests/test_sense.c",
                    TRUSTED / "common/chain_frame.c", TRUSTED / "common/pack_model.c", "-lm"], check=True)
    out = {}
    for node in (2, 3):
        text = subprocess.run([exe, str(node)], check=True, capture_output=True, text=True).stdout
        rows = [[int(v) for v in line.split()] for line in text.splitlines() if not line.startswith("LOG")]
        out[node] = {row[0]: row[1:] for row in rows}
    return out


@pytest.mark.parametrize("fault", ["F7", "F10_HIGH", "F10_LOW"])
def test_module_2_reports_the_sense_fault_in_its_window_only(reported, fault: str) -> None:
    cell, mv = FAULTS[f"{fault}_CELL"], FAULTS[f"{fault}_MV"]
    window = range(FAULTS[f"{fault}_START_TICK"], FAULTS[f"{fault}_END_TICK"] + 1)
    for tick, cells in reported[2].items():
        assert (cells[cell] == mv) == (tick in window), (tick, cells)


def test_the_other_modules_report_their_true_cells(reported) -> None:
    assert all(cells == [3900] * 4 for cells in reported[3].values())


def test_f10_reaches_a_derating_step_but_no_protection_threshold() -> None:
    assert check_bms.charge_table_da(FAULTS["F10_HIGH_MV"]) == 20
    assert check_bms.discharge_table_da(FAULTS["F10_LOW_MV"], 250) == 100.0
    assert FAULTS["F10_HIGH_MV"] < 4200 and FAULTS["F10_LOW_MV"] > 2850
