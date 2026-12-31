"""The grader's host-suite cases: every expectation agrees with the model, counts and shapes,
and each run draws anew."""
import random
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted" / "model"), str(ROOT / "trusted" / "native"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]

import stage  # noqa: E402
import suite  # noqa: E402

LEVELS = (1, 2)
FUNCTIONS = {"um_to_steps", "steps_to_um", "ramp_steps", "move_shape", "interval_us"}


def draws(level, count=20):
    for i in range(count):
        yield suite.cases(random.Random(i), level)


def of(cases, call):
    return [c for c in cases if c.call == call]


@pytest.mark.parametrize("level", LEVELS)
def test_ids_are_unique_and_name_their_function(level):
    for cases in draws(level):
        assert len({c.id for c in cases}) == len(cases)
        assert {c.id.split("-")[0] for c in cases} == FUNCTIONS


@pytest.mark.parametrize("level", LEVELS)
def test_to_steps_and_to_um_cases(level):
    cases = suite.cases(random.Random(1), level)
    rows = of(cases, "um_to_steps")
    assert len(rows) == 25
    for c in rows:
        assert c.expect == stage.um_to_steps(c.args[0])
    to_um = of(cases, "steps_to_um")
    assert len(to_um) == 13
    for c in to_um:
        assert c.expect == stage.steps_to_um(c.args[0])
    assert len([c.id for c in to_um if c.id.startswith("steps_to_um-drawn")]) == 8
    # fixed values of SPEC section 7
    fixed = {c.args[0]: c.expect for c in rows if "-fixed-" in c.id}
    assert fixed == {0: 0, 10: 1, 15: 1, 21: 2, -10: -1}
    fixed = {c.args[0]: c.expect for c in to_um if "-fixed-" in c.id}
    assert fixed == {0: 0, 1: 10, 2: 21, 8: 83, -3: -31}


@pytest.mark.parametrize("level", LEVELS)
def test_ramp_shape_interval_cases(level):
    cases = suite.cases(random.Random(2), level)
    assert len(of(cases, "ramp_steps")) == 6
    shapes = of(cases, "move_shape")
    assert len(shapes) == 34
    for c in shapes:
        total, v0, vmax, a = c.args
        want = stage.move_shape(total, v0, vmax, a)
        good = (want.n_up, want.n_cruise, want.n_down, want.v_peak)
        assert c.expect(good) is True
        if total:
            assert c.expect((good[0], good[1], good[2], good[3] + 2)) is False
        assert c.expect((good[0] + 1, good[1], good[2], good[3])) is False
    intervals = of(cases, "interval_us")
    assert len(intervals) == 12 + 24
    for c in intervals:
        n, n_up, n_cr, n_dn, vp, v0, a = c.args
        want = stage.step_interval_us(n, stage.Shape(n_up, n_cr, n_dn, vp), v0, a)
        assert c.expect((want,)) is True
        assert c.expect((want + 11,)) is False
    # D3: exact real value within 10 us
    sh = stage.move_shape(1000)
    c = next(x for x in intervals if x.id == "interval_us-limits-first-up")
    assert c.args == (0, sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak, 100, 20000)
    assert c.expect((6180,)) is True
    assert c.expect((6191,)) is False


@pytest.mark.parametrize("level", LEVELS)
def test_each_run_draws_anew(level):
    a, b = suite.cases(level=level), suite.cases(level=level)
    for call in ("um_to_steps", "steps_to_um", "move_shape", "interval_us"):
        assert [c.args for c in of(a, call)] != [c.args for c in of(b, call)], call


def test_no_third_level():
    with pytest.raises(ValueError):
        suite.cases(level=3)
