"""docs/margins.json: its own arithmetic, every check accounted for, a quarter to spare everywhere."""

from __future__ import annotations

import json
import sys

import margins_json as mj
import pytest

sys.path.insert(0, str(mj.ROOT / "trusted/tools/tests"))
import synth  # noqa: E402

FILE = mj.ROOT / "docs/margins.json"


def test_a_value_inside_the_allowed_range_is_not_off() -> None:
    assert mj.outside(5.0, [4.0, 6.0]) == 0.0
    assert mj.outside(12.0, [4.0, 6.0]) == 1.0 and mj.outside(3.0, [4.0, 6.0]) == 0.25


def test_a_heartbeat_before_the_report_is_due_is_no_limit_on_the_rms_of_the_dead() -> None:
    truth = synth.make_truth(dead=1, f5_first_sf=91, dead_from_s=17.0)
    hbs = mj.cc.heartbeats(mj.cc.parse_log_lines(synth.lines(truth)), 1)
    rows = list(mj.of_the_dead(hbs, truth))
    rms = [value for _c, what, *_, value in rows if what == "noise RMS of the dead sensor"]
    assert rms and max(rms) < mj.cc.RMS_FLAT_UG
    (late,) = [value for _c, what, *_, value in rows if what.startswith("status bit 0 still 1")]
    assert 0 < late < 0.75 * mj.cc.DEAD_SEEN_US / 1e6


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
