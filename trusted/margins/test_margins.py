"""margins.py finds the worst value by asking the check, and leaves the limits as they were."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools" / "tests")]
import margins  # noqa: E402
from test_halo_check import base, frames  # noqa: E402


def worst(lines: list[str], check: str, name: str, step: float = 1) -> float | None:
    log = margins.halo_check.parse_log(frames(lines))
    return margins.smallest_passing(log, 2, check, name, step, 0)


def test_the_worst_value_is_the_one_in_the_log() -> None:
    before = {name: getattr(margins.halo_check, name) for _, name, *_ in margins.LIMITS}
    assert worst(base(lat_us=731), "hk-deadline", "DEADLINE_US") == 731
    assert worst(base(lat_us=731), "hk-latency", "LATENCY_MAX_US") == 731
    assert worst(base(), "science", "SCI_LATENCY_US") == 10_000
    size = worst(base(), "science", "SCI_SIZE_BOUND", 0.0001)
    assert size is not None and 0.4199 < size < 0.4201
    assert {name: getattr(margins.halo_check, name) for name in before} == before


def test_a_run_that_fails_the_check_gives_no_margin() -> None:
    assert worst(base(lat_us=2500), "hk-deadline", "DEADLINE_US") is None


def test_every_check_is_measured_or_named() -> None:
    measured = {check for check, *_ in margins.LIMITS}
    ids = {check[0] for check in margins.halo_check.CHECKS}
    assert measured | set(margins.NOT_NUMERIC) >= ids and not measured & set(margins.NOT_NUMERIC)
