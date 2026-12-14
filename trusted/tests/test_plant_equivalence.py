#!/usr/bin/env python3
"""plant_model.c and plant_ref.py must produce bit-identical traces.

usage:
    python3 -m pytest -q trusted/tests/test_plant_equivalence.py
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"
TRACE_BIN = TESTS_DIR / "plant_trace"
RUN_SECONDS = 30.0


def _load_ref():
    spec = importlib.util.spec_from_file_location("plant_ref", COMMON_DIR / "plant_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["plant_ref"] = module
    spec.loader.exec_module(module)
    return module


plant_ref = _load_ref()


@pytest.fixture(scope="module")
def c_trace_runner() -> Path:
    subprocess.run(["make", "-C", str(TESTS_DIR)], check=True)
    return TRACE_BIN


@pytest.mark.parametrize("script", ["A", "B", "C"])
def test_c_and_python_traces_are_identical(c_trace_runner: Path, script: str) -> None:
    c_out = subprocess.run([str(c_trace_runner), script], capture_output=True, text=True, check=True).stdout
    py_out = plant_ref.csv_text(plant_ref.SCRIPTS[script](), RUN_SECONDS)

    c_lines = c_out.splitlines()
    py_lines = py_out.splitlines()
    assert len(c_lines) == 301 and len(py_lines) == 301
    for i, (c_line, py_line) in enumerate(zip(c_lines, py_lines)):
        assert c_line == py_line, f"line {i + 1} differs:\n  C:  {c_line}\n  py: {py_line}"


def test_script_a_ends_with_a_partly_filled_tank(c_trace_runner: Path) -> None:
    rows = plant_ref.trace(plant_ref.SCRIPTS["A"](), RUN_SECONDS)
    assert 900.0 <= rows[-1]["level_mm"] <= 2100.0


def test_script_b_trips_the_overtemp_fault(c_trace_runner: Path) -> None:
    rows = plant_ref.trace(plant_ref.SCRIPTS["B"](), RUN_SECONDS)
    assert rows[-1]["pump_fault"] == 1