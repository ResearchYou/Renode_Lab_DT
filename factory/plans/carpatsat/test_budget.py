"""The energy limits of SPEC.md section 3 separate a planner with a reserve from wrong ones."""
from budget import FLOOR, SHARE, best, draw, eclipse_need, fly, gate, predictive

SEEDS = range(60)


def test_one_eclipse_in_nominal():
    # 2.8 W for 2130 s of orbit out of 9.2 Wh
    assert abs(eclipse_need() - 100 * 2.8 * 2130 / 3600 / 9.2) < 0.01


def test_planners_with_reserve_pass():
    for plan in (gate(3), gate(4), predictive(4)):
        for s in SEEDS:
            r = fly(draw(s), plan)
            assert r["low"] >= FLOOR and not r["trips"]
            assert r["pay"] >= SHARE * best(draw(s))


def test_wrong_planners_fail_on_every_seed():
    for s in SEEDS:
        assert fly(draw(s), lambda *a: True)["low"] < FLOOR
        assert fly(draw(s), lambda rep, *a: rep >= 55)["low"] < FLOOR
        assert fly(draw(s), lambda *a: False)["pay"] < SHARE * best(draw(s))


def test_safe_mode_is_reached_in_the_first_eclipse_and_the_battery_survives():
    for s in SEEDS:
        d = draw(s)
        r = fly(d, gate(4))
        assert 2.0 < r["t_safe"] < d["t0"] and r["bottom"] > 35.0
