#!/usr/bin/env python3
"""pack_model.c and pack_ref.py must produce bit-identical traces.

usage:
    python3 -m pytest -q trusted/tests/test_pack_equivalence.py
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"
TRACE_BIN = TESTS_DIR / "pack_trace"
RUN_TICKS = 4100


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("pack_ref", COMMON_DIR / "pack_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["pack_ref"] = module
    spec.loader.exec_module(module)
    return module


pack_ref = _load_ref()


@pytest.fixture(scope="module")
def c_trace_runner() -> Path:
    subprocess.run(["make", "-C", str(TESTS_DIR)], check=True)
    return TRACE_BIN


@pytest.mark.parametrize("script", ["A", "B", "C"])
def test_c_and_python_traces_are_identical(c_trace_runner: Path, script: str) -> None:
    c_out = subprocess.run([str(c_trace_runner), script], capture_output=True, text=True, check=True).stdout
    py_out = pack_ref.csv_text(pack_ref.SCRIPTS[script](), RUN_TICKS)

    c_lines = c_out.splitlines()
    py_lines = py_out.splitlines()
    assert len(c_lines) == RUN_TICKS // 10 + 1 and len(py_lines) == len(c_lines)
    for i, (c_line, py_line) in enumerate(zip(c_lines, py_lines)):
        assert c_line == py_line, f"line {i + 1} differs:\n  C:  {c_line}\n  py: {py_line}"


def test_script_a_overshoots_cell_13_at_the_charge_taper(c_trace_runner: Path) -> None:
    rows = pack_ref.trace(pack_ref.SCRIPTS["A"](), RUN_TICKS)
    assert max(row[1 + 12] for row in rows) > 4.20
    assert rows[129][1 + 12] > 4.15  # still over the taper mark at tick 1290


def test_script_b_holds_cell_13_below_the_cutoff_and_soaks_cell_6(c_trace_runner: Path) -> None:
    rows = pack_ref.trace(pack_ref.SCRIPTS["B"](), RUN_TICKS)
    assert max(row[1 + 12] for row in rows) < 4.20
    assert min(row[1 + 5] for row in rows) > 2.90


def test_script_c_moves_cell_13_by_bleed_only(c_trace_runner: Path) -> None:
    rows = pack_ref.trace(pack_ref.SCRIPTS["C"](), RUN_TICKS)
    assert all(row[37] == 0.0 for row in rows), "no current while the contactors are open"
    assert rows[-1][1 + 16 + 12] < rows[0][1 + 16 + 12] - 0.001
    # every cell bleeds equally, so the drop is the same on a neighbour cell
    assert rows[0][1 + 16 + 11] - rows[-1][1 + 16 + 11] == rows[0][1 + 16 + 12] - rows[-1][1 + 16 + 12]