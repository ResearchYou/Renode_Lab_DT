"""The host twin of the HALO command path and science timing."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import halo_twin  # noqa: E402

REPO = Path(__file__).resolve().parents[3]


def test_plan_blocks_match_the_bc_plan() -> None:
    blocks = halo_twin.plan_science_blocks()
    assert len(blocks) == 258
    assert [b for b, _ in blocks] == list(range(258))
    assert dict(blocks)[0] == 500_000
    assert dict(blocks)[7] == 1_900_000
    assert dict(blocks)[61] == 3_060_000
    assert dict(blocks)[111] == 4_060_000
    assert dict(blocks)[236] == 8_560_000
    assert dict(blocks)[257] == 8_980_000


def test_phase_shifts_cal_commands_and_not_science() -> None:
    assert halo_twin.plan_cal_commands(1, 0) == [(161, 3_000_000), (162, 3_500_000),
                                                 (163, 4_000_000)]
    assert halo_twin.plan_cal_commands(1, 8750)[0] == (161, 3_008_750)
    assert halo_twin.plan_cal_commands(2, 8750)[-1] == (173, 8_508_750)
    assert halo_twin.total_cmds(1) == 164 and halo_twin.total_cmds(2) == 176


def test_ack_slow_loses_three_blocks_at_8750_and_none_at_1250() -> None:
    at_1250 = halo_twin.predict(REPO, "ack_slow", 1, 1250)
    assert at_1250["failed"] == ["uplink"]
    assert at_1250["checks"]["science"][0] is True
    at_8750 = halo_twin.predict(REPO, "ack_slow", 1, 8750)
    assert at_8750["failed"] == ["science", "uplink"]
    assert "missing blocks 61, 86, 111" in at_8750["checks"]["science"][1]


def test_ack_slow_level_2_also_loses_block_236() -> None:
    assert halo_twin.predict(REPO, "ack_slow", 2, 1250)["failed"] == ["uplink"]
    at_8750 = halo_twin.predict(REPO, "ack_slow", 2, 8750)
    assert "missing blocks 61, 86, 111, 236" in at_8750["checks"]["science"][1]


def test_reference_passes_the_modelled_checks() -> None:
    assert halo_twin.command_sleeps(REPO, "reference") == {}
    assert halo_twin.predict(REPO, "reference", 2, 8750)["failed"] == []
    assert halo_twin.command_sleeps(REPO, "ack_slow") == {"CAL": 55_000}


def test_an_in_irq_tree_is_refused() -> None:
    with pytest.raises(ValueError, match="interrupt"):
        halo_twin.command_sleeps(REPO, "starter")
