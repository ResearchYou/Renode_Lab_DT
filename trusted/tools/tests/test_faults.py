"""The fault schedule: one header (common/faults.h), the CMU's own encoder, and the validator.

The CMU firmware needs the cross toolchain, but its record encoder (cmu/src/model.c) and its answer
path (cmu/src/chain.c) are plain C: trusted/tests/test_sense.c and test_answers.c compile those very
files natively and print what a module reports and what the BMU receives.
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

HEADER = (TRUSTED / "common/faults.h").read_text()
FAULTS = {name: int(value) for name, value in re.findall(r"^#define (F\w+) (\d+)u?$", HEADER, re.M)}
BASE = {"f7_tick": FAULTS["F7_START_TICK"], "f10_tick": FAULTS["F10_START_TICK"]}
SENSE = {name: (int(cell), int(mv), BASE[base] + int(first), BASE[base] + int(last))
         for name, cell, mv, base, first, last
         in re.findall(r'X\("([^"]+)", (\d), (\d+)u, (\w+), (\d+)u, (\d+)u\)', HEADER)}


def test_the_validator_uses_the_schedule_of_faults_h_for_seed_0() -> None:
    fixed, problem = check_bms.run_stimulus({})
    assert problem is None and len(SENSE) == 5
    assert (fixed.f4_start_us, fixed.f4_end_us) == (FAULTS["F4_START_US"], FAULTS["F4_END_US"])
    assert (fixed.f5_after_us, fixed.f8_after_us) == (FAULTS["F5_AFTER_US"], FAULTS["F8_AFTER_US"])
    assert fixed.f9_after_us == FAULTS["F9_AFTER_US"]
    assert (fixed.f7_tick, fixed.f10_tick) == (FAULTS["F7_START_TICK"], FAULTS["F10_START_TICK"])


def test_no_trusted_source_repeats_a_fault_time() -> None:
    literal = re.compile(r"\b(22000000|22800000|10000000|10050000|18500000|3340|3540)u\b")
    for path in (TRUSTED / "cmu/src").glob("*.[ch]"):
        assert not literal.search(path.read_text()), path


def native(directory: Path, name: str) -> Path:
    cc = shutil.which("cc")
    if cc is None:
        pytest.skip("no native C compiler")
    exe = directory / name
    subprocess.run([cc, "-std=gnu11", "-Wall", "-Wextra", "-Wno-unused-value", "-Wno-unused-variable",
                    f"-I{TOOLS}/host_twin/include", f"-I{TRUSTED}", f"-I{TRUSTED}/common", "-o", exe,
                    TRUSTED / f"tests/{name}.c", TRUSTED / "common/chain_frame.c",
                    TRUSTED / "common/pack_model.c", TRUSTED / "common/stimulus.c", "-lm"], check=True)
    return exe


@pytest.fixture(scope="module")
def reported(tmp_path_factory: pytest.TempPathFactory) -> dict[int, dict[int, list[int]]]:
    exe = native(tmp_path_factory.mktemp("sense"), "test_sense")
    out = {}
    for node in (2, 3):
        text = subprocess.run([exe, str(node)], check=True, capture_output=True, text=True).stdout
        rows = [[int(v) for v in line.split()] for line in text.splitlines() if not line.startswith("LOG")]
        out[node] = {row[0]: row[1:] for row in rows}
    return out


@pytest.mark.parametrize("fault", list(SENSE))
def test_module_2_reports_the_sense_fault_in_its_window_only(reported, fault: str) -> None:
    cell, mv, first, last = SENSE[fault]
    window = range(first, last + 1)
    for tick, cells in reported[2].items():
        assert (cells[cell] == mv) == (tick in window), (tick, cells)


def test_the_other_modules_report_their_true_cells(reported) -> None:
    assert all(cells == [3900] * 4 for cells in reported[3].values())


def test_f10_offers_each_table_a_value_that_tells_a_wrong_one_apart() -> None:
    """The 2 A step from both sides and one point on each sloped leg, short of any protection."""
    f10 = [mv for name, (_cell, mv, _a, _b) in SENSE.items() if name.startswith("F10")]
    assert [check_bms.charge_table_da(mv) for mv in f10[:2]] == [60, 20] and f10[1] - f10[0] == 1
    assert [check_bms.discharge_table_da(mv, 250) for mv in f10[2:]] == [400.0, 100.0]
    assert all(2850 < mv < 4200 for mv in f10)
    assert SENSE["F7"][1] == 4200  # the threshold itself: `>` instead of `>=` misses it


def test_every_phase_gets_f5_and_f8_in_different_slots(tmp_path: Path) -> None:
    """With F8 at 10.05 s it dropped F5's bad answer for every slot phase from 48 ms on, so half of the
    runs never offered a wrong CRC; and with two clocks for the bad record and the bad CRC a slot that
    straddles 10.0 s delivered 2500 mV with a good CRC."""
    exe = native(tmp_path, "test_answers")
    for phase in [*range(0, 100_000, 2_500), 98_200, 98_500, 98_900, 99_100, 99_900]:
        out = subprocess.run([exe, str(phase)], check=True, capture_output=True, text=True).stdout
        rows = [(int(t), what, int(mv)) for t, what, mv in (line.split() for line in out.splitlines())]
        bad = [(t, mv) for t, what, mv in rows if what == "bad"]
        lost = [t for t, what, _mv in rows if what == "none"]
        assert len(bad) == 1 and bad[0][1] == 2500, (phase, rows)
        assert len(lost) == 1 and lost[0] - bad[0][0] >= 90_000, (phase, rows)
        assert not [t for t, what, mv in rows if what == "good" and mv == 2500], (phase, rows)
