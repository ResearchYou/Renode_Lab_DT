#!/usr/bin/env python3
"""pg_trace.c and pg_ref.py must produce identical event traces.

usage:
    python3 -m pytest -q trusted/tests/test_equivalence.py
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"
TOOLS_DIR = TESTS_DIR.parent / "tools"
TRACE_BIN = TESTS_DIR / "pg_trace"
PLAN_GEN = TOOLS_DIR / "generate_plan.py"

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


# ---- operator trace (ps-03a) ----------------------------------------------------------------

def _plan_operator(segment: str, seed: int) -> list[dict[str, Any]]:
    """The operator table of one plan: count, then (t_ms, id, apart, seed) in plan order."""
    out = subprocess.run(
        [sys.executable, str(PLAN_GEN), "--seed", str(seed), "--segment", segment],
        capture_output=True, text=True, check=True,
    ).stdout
    events = []
    for line in out.splitlines():
        e = json.loads(line)
        if e["id"] in pg_ref.OP_IDS:
            events.append(e)
    events.sort(key=lambda e: (e["t_s"], e["id"]))
    words = [len(events)]
    for e in events:
        if e["id"] == "O1":
            apart = (int(e.get("apart_ms", 0)) & 0xFF) | ((int(e.get("seed", 0)) & 0xFF) << 8)
            seed_word = 0
        elif "hold_ms" in e:
            apart = int(e["hold_ms"]) & 0xFFFF
            seed_word = 0
        else:
            apart = int(e.get("apart_ms", 0)) & 0xFFFF
            seed_word = 0
        words += [round(e["t_s"] * 1000), pg_ref.OP_ID_NUM[e["id"]], apart, seed_word]
    return words


def _c_operator_trace(segment: str, seed: int, end_ms: int) -> str:
    words = _plan_operator(segment, seed)
    stdin = f"{words[0]}\n" + "".join(
        f"{words[1 + 4 * i]} {words[2 + 4 * i]} {words[3 + 4 * i]} {words[4 + 4 * i]}\n"
        for i in range(words[0])
    )
    return subprocess.run(
        [str(TRACE_BIN), segment, str(end_ms)], input=stdin, capture_output=True, text=True, check=True,
    ).stdout


def _py_operator_trace(segment: str, seed: int, end_ms: int) -> str:
    words = _plan_operator(segment, seed)
    evs = [
        pg_ref.OpEvent(words[1 + 4 * i], words[2 + 4 * i], words[3 + 4 * i], words[4 + 4 * i])
        for i in range(words[0])
    ]
    return pg_ref.op_trace(evs, end_ms)


@pytest.mark.parametrize("segment", ["P", "E"])
@pytest.mark.parametrize("seed", [1, 2])
def test_operator_c_and_python_traces_are_identical(segment: str, seed: int, c_trace_build: None) -> None:
    end_ms = 20000 if segment == "E" else 25000
    c_out = _c_operator_trace(segment, seed, end_ms)
    py_out = _py_operator_trace(segment, seed, end_ms)
    c_lines = c_out.splitlines()
    py_lines = py_out.splitlines()
    for i, (c_line, py_line) in enumerate(zip(c_lines, py_lines)):
        assert c_line == py_line, f"{segment} seed {seed} line {i + 1}: C {c_line!r}, Python {py_line!r}"
    assert len(c_lines) == len(py_lines)
    assert c_out == py_out
    assert "EVT " in c_out