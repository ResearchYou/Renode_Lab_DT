"""The Python twin against budget.py's battery trace, for the smoke schedule of seeds 1..10."""

import pytest

import budget
from cs_plan import ADCS, BASE, DT, HEATER, PAYLOAD, SPEED, T_ECL, T_SUN, draw
from cs_twin import fly

SEEDS = range(1, 11)


def budget_trace(d, planner):
    """The per-report true SoC of budget.fly (copied loop over budget.py's own draw/constants).

    budget.fly returns only summaries; the loop below is its body verbatim plus the trace list,
    and the test checks that its summaries equal budget.fly(d, planner)'s.
    """
    soc, t, mode, pay, on_time = d["soc0"], 0.0, "NOMINAL0", False, 0.0
    low, trips, latched_until, latch_at = 100.0, 0, -1.0, 3.0
    t_safe = t_exit = t_pay = None
    bottom = 100.0
    end = d["t0"] + 2 * (T_SUN + T_ECL)
    trace = []
    while t < end:
        phase = (t - d["t0"]) % (T_SUN + T_ECL)
        sun = t >= d["t0"] and phase < T_SUN
        rep = round((soc + d["bias"]) * 2) / 2
        if mode != "SAFE" and rep < 40.0:
            trips += mode == "NOMINAL"
            mode = "SAFE"
            t_safe = t_safe or t
        if mode == "SAFE" and rep >= 55.0:
            mode = "NOMINAL"
            t_exit = t_exit or t
        want = mode == "NOMINAL" and sun and t > latched_until and planner(rep, sun, T_SUN - phase, pay)
        pay = want
        watts = BASE + (ADCS if mode != "SAFE" else 0) + (0 if sun else HEATER) \
            + (PAYLOAD if pay else 0)
        if pay:
            on_time += DT
            t_pay = t_pay or t
            if on_time > latch_at:
                soc -= 2.4 * 0.5 * SPEED / d["cap"] * 100
                latched_until, latch_at = t + 2.0, 1e9
        trace.append(soc)
        net = (d["p_sun"] if sun else 0.0) - watts * d["load"]
        soc = min(100.0, soc + net * DT * SPEED / d["cap"] * 100)
        bottom = min(bottom, soc)
        if mode == "NOMINAL":
            low = min(low, soc)
        t += DT
    summary = dict(low=low, trips=trips, pay=on_time, t_safe=t_safe, t_exit=t_exit, t_pay=t_pay,
                   bottom=bottom)
    assert summary == budget.fly(d, planner)
    return trace


def check_trace(seed, level):
    d = budget.draw(seed)
    planner = lambda *a: False          # the smoke schedule never switches the payload on
    trace = budget_trace(d, planner)
    plan = draw(seed, level)
    rows = fly(plan, plan.smoke_frames, phase_ms=0)      # budget.py has no start phase
    n = min(len(rows), len(trace))
    worst = 0.0
    for k in range(n):
        expected = trace[k]
        worst = max(worst, abs(rows[k].soc - expected))
        assert abs(rows[k].soc - expected) <= 0.1, f"seed {seed} t={k * 100} ms: {rows[k].soc} vs {expected}"
    return worst


@pytest.mark.parametrize("seed", list(SEEDS))
def test_twin_battery_trace_equals_budget_seeds_1_to_10(seed):
    assert check_trace(seed, 2) <= 0.1


@pytest.mark.parametrize("seed", list(SEEDS))
def test_twin_battery_trace_equals_budget_level1_seeds_1_to_10(seed):
    assert check_trace(seed, 1) <= 0.1


def test_twin_starts_at_boot_soc_and_follows_the_drawn_sun():
    plan = draw(1, 2)
    rows = fly(plan, plan.smoke_frames, phase_ms=0)
    assert len(rows) == 1045 and rows[0].t_ms == 10 and abs(rows[0].soc - plan.soc0) < 1e-9
    assert not rows[0].sun
    first_sun = next(r for r in rows if r.sun)
    assert abs(first_sun.t_ms - plan.t0_ms) <= 100
    assert rows[len(rows) - 1].t_ms == 104400


def test_twin_switch_frames_apply_from_their_time():
    plan = draw(1, 1)
    rows = fly(plan, [(0, 0), (1000, 7)], phase_ms=0)
    assert rows[0].switches == 0 and rows[9].switches == 0
    assert rows[10].adcs and rows[10].heater and rows[10].payload
    assert rows[10].payload_w == 3.2


def test_twin_body_rate_decays_with_half_life_while_adcs_is_on():
    plan = draw(1, 1)
    rows = fly(plan, [(0, 1)])
    half = int(round(plan.half_life * 10))
    expected = plan.rate0 * (2.0 ** (-(half * 0.1) / plan.half_life))
    assert abs(rows[half].rate_dps - expected) < 1e-6
    assert abs(rows[half].rate_dps - plan.rate0 / 2) < 0.15
    assert all(rows[i + 1].rate_dps <= rows[i].rate_dps for i in range(20))


def test_twin_steps_at_the_drawn_report_phase():
    """Reports come at phase + k * 100 ms: sun and switches count from the first report after them."""
    plan = next(p for p in (draw(s, 1) for s in range(1, 100)) if p.phases["eps_ms"] >= 60)
    p = plan.phases["eps_ms"]
    rows = {r.t_ms: r for r in fly(plan, [(1000 + p - 43, 1)])}
    last = (plan.end_ms - 1 - p) // 100 * 100 + p
    assert len(rows) == (last - p) // 100 + 1 and min(rows) == p and max(rows) == last
    assert not rows[900 + p].adcs and rows[1000 + p].adcs
    first_sun = next(t for t in sorted(rows) if t >= plan.t0_ms)
    assert not rows[first_sun - 100].sun and rows[first_sun].sun


def test_twin_replays_a_log_in_the_order_of_its_lines():
    plan = draw(1, 1)
    frames = [{"t_ms": 203, "bits": 1, "after_reports": 3}, {"t_ms": 303, "bits": 0, "after_reports": 3}]
    rows = fly(plan, frames, report_ms=[10, 103, 203, 303])
    assert [r.adcs for r in rows] == [False, False, False, False]
    assert fly(plan, frames[:1], report_ms=[10, 103, 203, 303])[3].adcs
