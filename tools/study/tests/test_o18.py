"""o18 analysis helpers: the relative distance beyond a limit and counted failures."""

import math

import o18_board
import validate


def test_distance_is_percent_beyond_limit_high_low_and_symmetric():
    high = validate.Rule("high", 0.625, "m", high=0.5)
    low = validate.Rule("low", 94.0, "%", low=99.0)
    sym = validate.Rule("sym", -0.25, "m", low=-0.2, high=0.2)
    assert math.isclose(o18_board.distance(high)[0], 0.25)
    assert math.isclose(o18_board.distance(low)[0], 5.0 / 99.0)
    assert math.isclose(o18_board.distance(sym)[0], 0.25)


def test_distance_marks_counts_and_missing_values_counted():
    count = validate.Rule("FAILSAFE_LAND writes before the fault", 1.0, "", high=0)
    missing = validate.Rule("landing", None, "s", high=60.0, missing="not reached")
    assert o18_board.distance(count)[0] is None
    assert "[counted]" in o18_board.distance(count)[1]
    assert o18_board.distance(missing)[0] is None
    assert "missing" in o18_board.distance(missing)[1]