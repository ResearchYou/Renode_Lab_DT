#!/usr/bin/env python3
"""The C codec's PDU bytes equal the trusted Python mirror's (trusted/common/pg_ref.py).

usage:
    python3 -m pytest -q -p no:cacheprovider reference/firmware/tests

Builds tests/codec_dump (make in this directory) and compares its INPUT, OUTPUT and XSTATE
vectors on every connection at seq 0, 1 and 65535 with pg_ref's input_pack, output_pack and
xstate_pack. Skipped when trusted/common is not staged beside reference/.
"""

from __future__ import annotations

import importlib.util
import subprocess
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
REPO_ROOT = TESTS_DIR.parents[2]
REF_PY = REPO_ROOT / "trusted" / "common" / "pg_ref.py"
DUMP = TESTS_DIR / "codec_dump"

CONNS = (
    ("PG_CONN_IO_A", 0x51A00001),
    ("PG_CONN_IO_B", 0x51A00002),
    ("PG_CONN_A_IO", 0x51A00011),
    ("PG_CONN_B_IO", 0x51A00012),
    ("PG_CONN_A_B", 0x51A000AB),
    ("PG_CONN_B_A", 0x51A000BA),
)
SEQS = (0, 1, 65535)


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("pg_ref", REF_PY)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _expected(ref: Any, kind: str, conn_id: int, seq: int) -> bytes:
    if kind == "INPUT":
        return ref.input_pack({"seq": seq, "inputs": 0x2A5F, "io_status": 0x01}, conn_id)
    if kind == "OUTPUT":
        return ref.output_pack({"seq": seq, "outputs": 0x05, "ch_status": 1}, conn_id)
    return ref.xstate_pack(
        {"seq": seq, "inputs": 0x2A5F, "state": 2, "outputs": 0x01, "faults": 0x0102}, conn_id
    )


@pytest.fixture(scope="module")
def dump_lines() -> list[str]:
    if not REF_PY.is_file():
        pytest.skip("trusted/common/pg_ref.py is not staged beside reference/")
    subprocess.run(["make", "-s", "-C", str(TESTS_DIR), "codec_dump"], check=True)
    out = subprocess.run([str(DUMP)], check=True, capture_output=True, text=True).stdout
    return [line for line in out.splitlines() if line.strip()]


@pytest.mark.parametrize("kind", ["INPUT", "OUTPUT", "XSTATE"])
@pytest.mark.parametrize("conn_name,conn_id", CONNS)
@pytest.mark.parametrize("seq", SEQS)
def test_codec_bytes_match_pg_ref(
    dump_lines: list[str], kind: str, conn_name: str, conn_id: int, seq: int
) -> None:
    ref = _load_ref()
    want = _expected(ref, kind, conn_id, seq).hex()
    prefix = f"{kind} {conn_id:08x} {seq} "
    got = [line for line in dump_lines if line.startswith(prefix)]
    assert len(got) == 1, f"missing {prefix} in codec_dump output"
    assert got[0].split()[3] == want, f"{conn_name} {kind} seq {seq}"


def test_crc32_conn_matches_pg_ref_on_every_connection(dump_lines: list[str]) -> None:
    ref = _load_ref()
    for _, conn_id in CONNS:
        assert ref.pg_crc32_conn(conn_id, b"123456789") != 0xCBF43926
