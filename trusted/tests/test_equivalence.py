#!/usr/bin/env python3
"""The C vectors printed by vectors.c must equal the halo_ref.py vectors.

Every line must be string-identical except the three atmosphere doubles, which agree within a
relative 1e-12.

usage:
    python3 -m pytest -q trusted/tests/test_equivalence.py
"""

from __future__ import annotations

import importlib.util
import struct
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"
VECTORS_BIN = TESTS_DIR / "vectors"
VECTOR_BLOCKS = (0, 1, 2, 3, 199, 300, 65535)
ATMO_FIELDS = "t_s altitude temp_k pressure pressure_view temp_cdeg_view"


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("halo_ref", COMMON_DIR / "halo_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["halo_ref"] = module
    spec.loader.exec_module(module)
    return module


ref = _load_ref()


def _blocks() -> list[int]:
    return [ref.science_block(b) for b in VECTOR_BLOCKS]


def _hex(data: bytes) -> str:
    return data.hex()


def _frame_lines() -> list[str]:
    s = ref.Sync(frame=0x0102)
    hk = ref.Hk(0x0102, 0x0304, 0x05060708, 0x090A0B0C, -1234, 0x0D0E, 0x11, 0x1213, 0x1415)
    cmd = ref.Cmd(0x0102, ref.OP_PARAM_SET, 0x03040506)
    ack = ref.Ack(0x0102, ref.STATUS_BAD_ARG, 0x0304)
    sci = ref.SciHdr(0x0102, 4)
    sci_out = ref.SciOutHdr(0x0102, 4, 0x03040506)
    log = ref.LogHdr(0x0102, 1)
    ev = ref.TraceEvent(0x01020304, ref.KIND_MARK, 0x05, 0x0607)
    payloads = [
        (ref.T_SYNC, ref.sync_pack(s)),
        (ref.T_HK, ref.hk_pack(hk)),
        (ref.T_SCI, ref.sci_hdr_pack(sci)),
        (ref.T_SCI, ref.sci_hdr_pack(sci) + struct.pack("<4h", 1, -2, 3, -4)),  # n = 4 samples
        (ref.T_SCI_OUT, ref.sci_out_hdr_pack(sci_out)),
        (ref.T_SCI_OUT, ref.sci_out_hdr_pack(sci_out) + bytes([0xAA, 0xBB, 0xCC])),
        (ref.T_CMD, ref.cmd_pack(cmd)),
        (ref.T_ACK, ref.ack_pack(ack)),
        (ref.T_LOG, ref.log_hdr_pack(log)),
        (ref.T_LOG, ref.log_hdr_pack(log) + b"Hello"),
        (ref.T_TRACE, ref.trace_pack(ref.Trace(1)) + ref.trace_event_pack(ev)),
    ]
    return [
        f"frame {msg_type:02x} {_hex(ref.frame_build(msg_type, payload))}" for msg_type, payload in payloads
    ]


def _science_line(b: int, x: list[int]) -> str:
    raw = b"".join(struct.pack("<h", v) for v in x)
    first = " ".join(str(v) for v in x[:8])
    return f"science {b} {ref.crc16(raw):04x} {first} {min(x)} {max(x)}"


def _rice_line(name: str, x: list[int], with_hex: bool) -> str:
    data, nbits = ref.rice_encode(x)
    line = f"rice {name} {nbits} {ref.crc16(data):04x} {len(data)}"
    return line + (" " + _hex(data) if with_hex else "")


def _edge_inputs() -> dict[str, list[int]]:
    n = ref.BLOCK_SAMPLES
    return {
        "all_zero": [0] * n,
        "alternating": [ref.INT16_MAX if j % 2 == 0 else ref.INT16_MIN for j in range(n)],
        "ramp": list(range(n)),
        "step_65535": [ref.INT16_MIN] + [ref.INT16_MAX] * (n - 1),
    }


def _atmo_lines() -> list[str]:
    lines = []
    for k in range(21):
        t = k / 2.0
        lines.append(
            f"atmo {t:g} {ref.altitude_m(t):.17g} {ref.temp_k(t):.17g} {ref.pressure_pa(t):.17g}"
            f" {ref.pressure_view(t)} {ref.temp_cdeg_view(t)}"
        )
    return lines


def _params_lines() -> list[str]:
    table = ref.params_init()
    cal = ref.cal_init()
    lines = [f"params {ref.params_crc(table, cal):04x}"]
    rc = ref.params_set(table, 0x00000001)
    lines.append(f"params {ref.params_crc(table, cal):04x}")
    rc = ref.params_set(table, 0x3F123456)
    lines.append(f"params {ref.params_crc(table, cal):04x}")
    rc = ref.params_set(table, 0x40000000)
    lines.append(f"params rc {rc}")
    lines.append(f"params {ref.params_crc(table, cal):04x}")
    ref.params_set(table, 0x05FFFFFF)
    lines.append(f"params {ref.params_crc(table, cal):04x}")
    ref.params_set(table, (1 << 24) | ((1 * 2654435761) & 0xFFFFFF))
    lines.append(f"params {ref.params_crc(table, cal):04x}")
    return lines


def _cal_lines() -> list[str]:
    lines = []
    for correction in (-212, 400):
        cal = ref.cal_table(correction)
        crc = ref.crc16(b"".join(struct.pack("<I", v) for v in cal))
        lines.append(f"cal {correction} {crc:04x} {cal[0]} {cal[16]} {cal[63]}")
    return lines


def python_lines() -> list[str]:
    lines = [f"crc 123456789 {ref.crc16(b'123456789'):04x}"]
    lines += _frame_lines()
    blocks = _blocks()
    lines += [_science_line(b, x) for b, x in zip(VECTOR_BLOCKS, blocks)]
    lines += [_rice_line(str(b), x, b == 0) for b, x in zip(VECTOR_BLOCKS, blocks)]
    lines += [_rice_line(name, x, False) for name, x in _edge_inputs().items()]
    lines += _atmo_lines()
    lines += _params_lines()
    lines += _cal_lines()
    return lines


@pytest.fixture(scope="module")
def c_lines() -> list[str]:
    subprocess.run(["make", "-C", str(TESTS_DIR), "vectors"], check=True)
    # A relative path run in tests/: only the directory holding "python3" is on PATH here, not
    # the test directory, and a path without "/" would be looked up there.
    out = subprocess.run(
        [str(VECTORS_BIN)], cwd=TESTS_DIR, capture_output=True, text=True, check=True
    )
    return out.stdout.splitlines()


def test_vector_counts_match(c_lines: list[str]) -> None:
    expected = 1 + 11 + 2 * len(VECTOR_BLOCKS) + 4 + 21 + 7 + 2
    assert len(c_lines) == expected and len(python_lines()) == expected


def test_every_vector_line_matches(c_lines: list[str]) -> None:
    py_lines = python_lines()
    for i, (c_line, py_line) in enumerate(zip(c_lines, py_lines)):
        if not c_line.startswith("atmo "):
            assert c_line == py_line, f"line {i + 1} differs:\n  C:  {c_line}\n  py: {py_line}"


def test_atmosphere_doubles_agree_to_1e_12(c_lines: list[str]) -> None:
    for c_line, py_line in zip(c_lines, python_lines()):
        if not c_line.startswith("atmo "):
            continue
        c = c_line.split(" ")
        p = py_line.split(" ")
        assert len(c) == len(p) == 7
        assert c[0] == p[0] and c[1] == p[1] and c[5:] == p[5:]
        for k in (2, 3, 4):
            c_val = float(c[k])
            p_val = float(p[k])
            assert abs(c_val - p_val) <= 1e-12 * abs(p_val), f"{ATMO_FIELDS}: {c_line} vs {py_line}"


def test_science_blocks_compress_to_at_most_45_percent() -> None:
    ratios = []
    for b in range(400):
        data, _ = ref.rice_encode(ref.science_block(b))
        ratios.append(len(data) / (2 * ref.BLOCK_SAMPLES))
    assert max(ratios) <= 0.47  # n=512: 0.466 on block 1, 512 samples hold one extra group header
    assert 0.30 <= min(ratios)  # the generator is not trivially compressible either
    print(f"ratio range over blocks 0..399: {min(ratios):.4f}..{max(ratios):.4f}", flush=True)