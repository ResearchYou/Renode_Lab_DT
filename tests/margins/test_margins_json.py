"""docs/margins.json: its own arithmetic, every check accounted for, a quarter to spare everywhere."""

from __future__ import annotations

import json

import margins_json as mj
import pytest

FILE = mj.ROOT / "docs/margins.json"


def test_a_value_inside_the_allowed_range_is_not_off() -> None:
    assert mj.outside(5.0, [4.0, 6.0]) == 0.0
    assert mj.outside(12.0, [4.0, 6.0]) == 1.0 and mj.outside(3.0, [4.0, 6.0]) == 0.25


@pytest.mark.skipif(not FILE.is_file(), reason="no reference runs of this tree yet")
def test_the_file_covers_every_check_and_keeps_a_quarter() -> None:
    doc = json.loads(FILE.read_text())
    for row in doc["margins"]:
        assert row["margin"] == pytest.approx((row["limit"] - row["worst"]) / row["limit"], abs=1e-3)
        assert row["margin"] >= 0.25, row
        assert row["draws"] >= 4
    for level in (1, 2):
        numeric = {r["check"] for r in doc["margins"] if r["level"] == level}
        assert numeric | set(doc["not_numeric"]) >= set(mj.cc.checks_of(level))
    start = [r for r in doc["margins"] if r["check"] == "tdma-discipline"]
    assert {r["limit"] for r in start} == {mj.cc.START_MAX_US / 1e3}
