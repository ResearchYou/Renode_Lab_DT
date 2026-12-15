#!/usr/bin/env python3
"""pg_trace.c and pg_ref.py must produce identical event traces.

usage:
    python3 -m pytest -q trusted/tests/test_equivalence.py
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
TRACE_BIN = TESTS_DIR / "pg_trace"

# What each scenario must show and what it must not, whatever the two texts look like.
EXPECTED = {
    "crc": (["rx=1 crc"], ["timeout"]),
    "seq_repeat": (["rx=2 sequence"], ["timeout"]),
    "seq_swap": (["rx=3 sequence\n", "rx=3 sequence\n"], ["timeout"]),
    "seq_drop": (["rx=0 sequence"], ["timeout"]),
    "insert_old": (["rx=1 sequence"], ["timeout"]),
    "insert_1s": (["rx=1 sequence"], ["timeout"]),
    "masquerade": (["rx=2 crc"], ["rx=2 sequence", "timeout"]),
    "wrong_addr": (["rx=0 crc"], ["timeout"]),
    "timeout": (["rx=3 timeout"], ["crc", "sequence"]),
    "benign_delay": ([], ["timeout", "crc", "sequence"]),
}


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("pg_ref", COMMON_DIR / "pg_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["pg_ref"] = module
    spec.loader.exec_module(module)
    return module


pg_ref = _load_ref()


@pytest.fixture(scope="module")
def c_trace(c_trace_build: None) -> str:
    return subprocess.run([str(TRACE_BIN)], capture_output=True, text=True, check=True).stdout


@pytest.fixture(scope="module")
def c_trace_build() -> None:
    subprocess.run(["make", "-s", "-C", str(TESTS_DIR)], check=True)


def sections(text: str) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    name = ""
    for line in text.splitlines():
        if line.startswith("== "):
            name = line[3:]
            out[name] = []
        elif name:
            out[name].append(line)
    return out


def test_c_and_python_traces_are_identical(c_trace: str) -> None:
    py_out = pg_ref.trace()
    c_lines = c_trace.splitlines()
    py_lines = py_out.splitlines()
    for i, (c_line, py_line) in enumerate(zip(c_lines, py_lines)):
        assert c_line == py_line, f"line {i + 1}: C {c_line!r}, Python {py_line!r}"
    assert len(c_lines) == len(py_lines)
    assert c_trace == py_out


def test_traces_cover_every_scenario(c_trace: str) -> None:
    assert list(sections(c_trace)) == [name for name, _first, _conn in pg_ref.SCENARIOS]


@pytest.mark.parametrize("name", list(EXPECTED))
def test_scenario_shows_its_error_class(c_trace: str, name: str) -> None:
    text = "\n".join(sections(c_trace)[name])
    must, must_not = EXPECTED[name]
    for needle in must:
        assert needle in text, f"{name}: missing {needle!r}"
    for needle in must_not:
        assert needle not in text, f"{name}: unexpected {needle!r}"


def test_clean_run_has_errors_on_no_connection(c_trace: str) -> None:
    text = "\n".join(sections(c_trace)["clean"])
    assert "timeout" not in text and "crc" not in text and "sequence" not in text
    assert "t=2000001 tx=3 frame" in text