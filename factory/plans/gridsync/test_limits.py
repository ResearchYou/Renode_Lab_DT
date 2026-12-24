"""The limits of SPEC.md section 3 hold for the simple servo and fail the wrong ones."""
import random

import pytest
from limits import LIMITS, queue_plan, run

SEEDS = range(60)


def broken(seed, level, **kw):
    r = run(seed, level, **kw)
    return {n for n, lim, lvl, _ in LIMITS if lvl <= level and r[n] >= lim}


@pytest.mark.parametrize("level", [1, 2])
def test_simple_servo_meets_every_limit(level):
    assert [s for s in SEEDS if broken(s, level)] == []


def test_congestion_delays_at_most_two_of_any_eight():
    for s in SEEDS:
        q = [x > 0 for x in queue_plan(random.Random(s), 400, lambda i: True)]
        assert max(sum(q[i:i + 8]) for i in range(len(q) - 7)) == 2


@pytest.mark.parametrize("level,mutant", [
    (1, "no_delay"), (1, "no_correction"), (1, "no_integral"), (1, "freeze_after_lock"),
    (2, "no_asymmetry"), (2, "no_filter"), (2, "holdover_rate_zero")])
def test_wrong_solution_breaks_a_limit_on_every_seed(level, mutant):
    assert [s for s in SEEDS if not broken(s, level, mut=mutant)] == []
