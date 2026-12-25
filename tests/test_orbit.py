"""The orbit at 150:1 (SPEC section 8) and the events of SPEC section 4 replanned around it."""

import pytest

from cs_plan import (ORBIT_RATIO, ROWS, SPEED, T_ECL_MS, T_ORBIT_MS, T_SUN_MS, draw)
from cs_twin import SCRIPT1, SCRIPT2, Twin, report_times
from hostnode import run_node

SEEDS = range(1, 1001)


def test_a_95_minute_orbit_takes_38_bench_seconds():
    assert ORBIT_RATIO == 150 and SPEED == 150 / 3600
    assert (T_SUN_MS, T_ECL_MS, T_ORBIT_MS) == (23800, 14200, 38000)


@pytest.mark.parametrize("level", [1, 2])
def test_the_bus_node_flies_the_orbit_of_the_plan(level, tmp_path):
    plan = draw(1, level)
    log = run_node("bus", plan, [], tmp_path)
    events = {line.split("name=")[1]: int(line.split()[0]) for line in log if " EVT " in line}
    suns = [events[n] for n in ("sun_1", "eclipse_2", "sun_2", "eclipse_3") if n in events]
    at = [plan.t0_ms + x for x in (0, 23800, 38000, 61800)]
    assert suns == at[:len(suns)] and len(suns) == {1: 2, 2: 4}[level]
    assert events["level_1_end"] == plan.l1_end_ms
    assert int(log[-1].split()[0]) == plan.end_ms
    assert plan.end_ms == {1: plan.t0_ms + 33200, 2: 82000}[level]
    # ten seconds of sun with nothing switched on; at 100:1 the gain would be two thirds of this
    eps = [line for line in log if " EPS " in line]
    soc = [int(line.split("soc_mp=")[1].split()[0]) / 1000 for line in eps]
    a, b = (next(i for i, line in enumerate(eps) if int(line.split()[0]) >= plan.t0_ms + ms)
            for ms in (1000, 11000))
    assert soc[b] - soc[a] == pytest.approx(
        (plan.p_sun - 0.9 * plan.load) * 10 * SPEED / plan.cap * 100, rel=0.01)


def when_55_is_in_reach(plan):
    """A correct computer as far as the battery goes, up to the report of 54.5 %."""
    twin = Twin(plan)
    twin.switch(10, 3)
    safe = False
    for t in report_times(plan):
        report = twin.eps(t)
        safe = safe or report.soc_u8 < 80
        bits = (0 if safe else 1) | (0 if report.sun else 2)
        if bits != twin.switches:
            twin.switch(t, bits)
        if safe and report.soc_u8 >= 109:
            return t
    raise AssertionError(f"seed {plan.seed}: 54.5 % never reported")


def test_command_set_a_is_in_sun_and_over_before_54_5_percent_for_seeds_1_to_1000():
    for seed in SEEDS:
        plan = draw(seed, 1)
        a = [c.time_ms for c in plan.commands if c.row == "command_set_a"]
        assert [y - x for x, y in zip(a, a[1:])] == [600] * 12, seed
        # 500 ms to spare: a first eclipse that ends higher brings 54.5 % earlier
        assert plan.t0_ms < a[0] and a[-1] + 250 + 500 < when_55_is_in_reach(plan), seed


def test_the_events_keep_their_order_and_bench_lengths_for_seeds_1_to_1000():
    for seed in SEEDS:
        plan = draw(seed, 2)
        at = {e.name: e.t_ms for e in plan.events}
        sent = {c.name: c.time_ms for c in plan.commands}
        sun1, ecl2, sun2, ecl3 = (at[n] for n in ("sun_1", "eclipse_2", "sun_2", "eclipse_3"))
        set_b = [c.time_ms for c in plan.commands if c.row == "command_set_b"]
        rate2_ms = 100 * len(SCRIPT2)
        assert sent["noop"] < at["soc_40_stays"] + 500 and at["soc_39_5_safe"] < sun1, seed
        # NOMINAL from rate script 1 comes before eclipse 2, in the nominal flight
        assert at["mode_accept"] < at["rate_script_1"], seed
        assert at["rate_script_1"] + 100 * len(SCRIPT1) < ecl2, seed
        # rate script 2 starts with eclipse 2; command set B begins while it runs
        assert ecl2 <= at["rate_script_2"] < ecl2 + 1100, seed
        assert at["rate_script_2"] < set_b[0] < at["rate_script_2"] + rate2_ms, seed
        assert max(set_b[-1] + 250, at["rate_script_2"] + rate2_ms) < at["level_1_end"], seed
        # cut 1: after level 1 ends, all of it before sun 2 (350 ms of cut, 3.2 s to the last command)
        assert at["level_1_end"] < sent["cut1_cmd"] and sent["cut1_cmd"] + 350 + 3200 < sun2, seed
        assert sun2 + 5000 < at["adcs_gap"] < at["adcs_silence"] < ecl3, seed
        assert at["adcs_silence"] - at["adcs_gap"] == 3000, seed
        # cut 2 in eclipse 3, and the run ends more than 2 s after it
        assert ecl3 < sent["cut2_cmd"] and sent["cut2_cmd"] + 350 + 3200 + 250 < plan.end_ms, seed
        orbit = [at[n] for n in ("power_on", "sun_1", "eclipse_2", "sun_2", "eclipse_3", "end")]
        assert orbit == sorted(orbit), seed
    assert set(ROWS) == {e.row for e in draw(1, 2).events}
