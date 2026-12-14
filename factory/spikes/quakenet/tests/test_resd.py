"""RESD writer tests: the plan's 57-byte vector and a write/read round trip.

Usage::

    python3 -m pytest -q tests
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import resd  # noqa: E402

# One sample (500000, -250000, 1000000) micro-g at channel 0, start 0, period 10 ms: 57 bytes.
# The plan prints data_size 0x24 (36) there, but 16 + 12 = 0x1c (28) is what the bytes hold;
# the image csv2resd.py writes 0x1c too (probe/resd/run.sh compare).
VECTOR = bytes.fromhex(
    "52 45 53 44 01 00 00 00  02 02 00 00 00 1c 00 00 00 00 00 00 00"
    "00 00 00 00 00 00 00 00  80 96 98 00 00 00 00 00  00 00 00 00 00 00 00 00"
    "20 a1 07 00  70 2f fc ff  40 42 0f 00".replace(" ", "")
)
SAMPLE = (500_000, -250_000, 1_000_000)


def test_the_constant_file_is_the_plan_vector() -> None:
    assert resd.encode([SAMPLE]) == VECTOR
    assert len(VECTOR) == 57


def test_the_vector_reads_back_as_its_sample() -> None:
    (block,) = resd.parse(VECTOR)
    assert block.channel == 0
    assert block.start_time_ns == 0
    assert block.period_ns == 10_000_000
    assert block.samples_ug == [SAMPLE]


def test_a_written_file_round_trips(tmp_path: Path) -> None:
    samples = [(k * 1000, -k * 2000, 1_000_000) for k in range(5)]
    path = resd.write_acceleration(tmp_path / "r.resd", samples, period_ns=5_000_000)
    (block,) = resd.read_acceleration(path)
    assert block.samples_ug == samples
    assert block.period_ns == 5_000_000


@pytest.mark.parametrize(
    "bad",
    [b"", b"RES", b"NOPE" + VECTOR[4:], VECTOR[:4] + b"\x02" + VECTOR[5:], VECTOR[:40]],
)
def test_malformed_files_are_rejected(bad: bytes) -> None:
    with pytest.raises(ValueError):
        resd.parse(bad)


def test_a_non_positive_period_is_rejected() -> None:
    with pytest.raises(ValueError):
        resd.encode([SAMPLE], period_ns=0)