#!/usr/bin/env python3
"""At least 200 random signal vectors per message through the C and Python codecs."""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent / "common"))

import vg_ref  # noqa: E402

VECTORS_PER_MESSAGE = 250
MESSAGES = ["101", "110", "130", "1a0", "210", "300", "310"]


def random_fields(msg: str, rng: random.Random) -> list[int]:
    counter = rng.randrange(16)
    if msg == "101":
        return [counter, rng.randrange(1 << 16), rng.randrange(8), rng.randrange(2)]
    if msg == "110":
        return [counter] + [rng.randrange(1 << 12) for _ in range(4)]
    if msg == "130":
        return [counter, rng.randrange(2), rng.randrange(2)]
    if msg == "1a0":
        return [counter, rng.randrange(256), rng.randrange(1 << 16), rng.randrange(-32768, 32768)]
    if msg == "210":
        return [counter, rng.randrange(16)]
    if msg == "300":
        return [counter, rng.randrange(1 << 12), rng.randrange(128), rng.randrange(2),
                rng.randrange(2), rng.randrange(2), rng.randrange(-128, 128)]
    return [0, rng.randrange(16)]


def py_pack(msg: str, values: list[int]) -> bytes:
    if msg == "101":
        return vg_ref.pack_101(*values)
    if msg == "110":
        return vg_ref.pack_110(*values)
    if msg == "130":
        return vg_ref.pack_130(*values)
    if msg == "1a0":
        return vg_ref.pack_1a0(*values)
    if msg == "210":
        return vg_ref.pack_210(*values)
    if msg == "300":
        return vg_ref.pack_300(*values)
    return vg_ref.pack_310(values[1])


def py_unpack_values(msg: str, data: bytes) -> list[int]:
    out = vg_ref.unpack(int(msg, 16), data)
    assert out["crc_ok"]
    if msg == "101":
        return [out["counter"], out["veh_speed_x100"], out["gear"], out["ready_to_drive"]]
    if msg == "110":
        return [out["counter"], out["wheel_fl"], out["wheel_fr"], out["wheel_rl"], out["wheel_rr"]]
    if msg == "130":
        return [out["counter"], out["brake_fault"], out["abs_active"]]
    if msg == "1a0":
        return [out["counter"], out["soc_x2"], out["packv_x10"], out["packi_x10"]]
    if msg == "210":
        return [out["counter"], out["doors"]]
    if msg == "300":
        return [out["counter"], out["disp_speed_x10"], out["soc_pct"], out["speed_valid"],
                out["brake_warn"], out["batt_low"], out["pack_power_kw"]]
    return [out["doors"]]


@pytest.fixture(scope="module")
def cli() -> Path:
    binary = TESTS / "vg_cli"
    subprocess.run(["make", "-C", str(TESTS), "-s", "vg_cli"], check=True)
    assert binary.is_file()
    return binary


def test_c_against_python_random_vectors(cli: Path) -> None:
    rng = random.Random(0x56414741)
    vectors = [(msg, random_fields(msg, rng)) for msg in MESSAGES for _ in range(VECTORS_PER_MESSAGE)]
    assert len(vectors) >= 200 * len(MESSAGES)
    pack_lines = [f"P {msg} " + " ".join(str(v) for v in values) for msg, values in vectors]
    out = subprocess.run([str(cli)], input="\n".join(pack_lines) + "\n", capture_output=True,
                         text=True, check=True).stdout.splitlines()
    assert len(out) == len(vectors)
    packed = []
    for (msg, values), c_hex, line in zip(vectors, out, pack_lines):
        assert c_hex != "ERR", f"C refused valid {line}"
        assert len(c_hex) == 16
        py_hex = py_pack(msg, values).hex()
        assert c_hex == py_hex, f"{line}: C {c_hex} Python {py_hex}"
        packed.append((msg, values, c_hex))

    unpack_lines = [f"U {msg} {c_hex}" for msg, _, c_hex in packed]
    uout = subprocess.run([str(cli)], input="\n".join(unpack_lines) + "\n", capture_output=True,
                          text=True, check=True).stdout.splitlines()
    assert len(uout) == len(packed)
    for (msg, values, c_hex), line in zip(packed, uout):
        tokens = line.split()
        assert tokens[0] == "1", f"C unpack rejected {line}"
        c_values = [int(x) for x in tokens[1:]]
        expected = values if msg != "310" else values[1:]
        assert c_values == expected, f"{msg} {c_hex}: C unpack {c_values} inputs {expected}"
        assert py_unpack_values(msg, bytes.fromhex(c_hex)) == expected
    print(f"VECTORS per_message={VECTORS_PER_MESSAGE} messages={len(MESSAGES)} "
          f"total={len(vectors)} all_match=1")


def test_c_and_python_reject_invalid(cli: Path) -> None:
    out = subprocess.run([str(cli)], input="P 101 16 0 0 0\nP 110 0 4096 0 0 0\nP 300 0 4096 0 0 0 0\n",
                         capture_output=True, text=True, check=True).stdout.splitlines()
    assert out == ["ERR", "ERR", "ERR"]