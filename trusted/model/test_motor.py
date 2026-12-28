"""Tests of motor.py, SteadyCut's host model."""
import pytest

import motor


@pytest.fixture(scope="module")
def ref():
    return {level: motor.simulate(level, 1) for level in (1, 2)}


def judge(level, log, seed=1):
    return motor.evaluate(log, motor.plan_text(level, seed), level)


def failed(res):
    return {c for c, v in res.items() if not v[0]}


@pytest.mark.parametrize("level", (1, 2))
def test_reference_passes(ref, level):
    assert failed(judge(level, ref[level])) == set()


def test_checks_of_a_level(ref):
    assert set(judge(1, ref[1])) == set(motor.CHECKS_1)
    assert set(judge(2, ref[2])) == set(motor.CHECKS_2)


@pytest.mark.parametrize("level", (1, 2))
def test_log_read_back(ref, level, tmp_path):
    path = tmp_path / "run.log"
    path.write_text("\n".join(motor.log_text(ref[level])) + "\n")
    assert failed(motor.evaluate(path.read_text().splitlines(), motor.plan_text(level, 1), level)) == set()


@pytest.mark.parametrize("level", (1, 2))
def test_idle_fails_every_check(level):
    assert failed(motor.idle_row(level)) == set(motor.CHECKS_1 if level == 1 else motor.CHECKS_2)


@pytest.mark.parametrize("level", (1, 2))
def test_the_draw_guarantees(level):
    """D2's two guarantees and every other checked property, read from the generated plan text,
    counted over 1000 seeds with each property's least count. D1: each of the two stops ends a
    running stretch (a nonzero command at least 700 ms before it, no stop between)."""
    least = {"stops": 99, "raised": 99, "speeds": 99, "loads": 99, "jam": 99, "hall": 99,
             "restart_cmds": 99, "fixed_raise": 99}
    for seed in range(1, 1001):
        events, end = motor.read_plan(motor.plan_text(level, seed))
        cmds = [(t, a) for t, k, a, b in events if k == "cmd"]
        stops = [t for t, a in cmds if a == 0]
        assert len(stops) >= 2
        assert any((b - a) % 100_000 == 50_000 for i, a in enumerate(stops) for b in stops[i + 1:])
        # D1: every stop ends a stretch in which the motor runs
        for stop in stops:
            earlier = [(t, a) for t, a in cmds if t < stop]
            assert earlier and earlier[-1][1] != 0 and stop - earlier[-1][0] >= 700_000
        # only the two stops, and the last stop leaves the stop check's window open
        assert len(stops) == 2 and end >= stops[-1] + 50_000
        least["stops"] = min(least["stops"], len(stops))
        nonzero = [a for t, a in cmds if a]
        assert min(nonzero) < 0 < max(nonzero)
        speeds = len({abs(a) for a in nonzero})
        assert speeds >= 3
        least["speeds"] = min(least["speeds"], speeds)
        raised, before = 0, 0
        for t, a in cmds:
            if a and (abs(a) > abs(before) or a * before <= 0):
                raised += 1
            if a:
                before = a
        assert raised >= 2
        least["raised"] = min(least["raised"], raised)
        loads = [(t, a) for t, k, a, b in events if k == "load"]
        assert len(loads) >= (3 if level == 1 else 4)
        least["loads"] = min(least["loads"], len(loads))
        assert end <= 12_000_000
        if level == 2:
            jam = [t for t, k, a, b in events if k == "jam"]
            release = [t for t, k, a, b in events if k == "release"]
            hall = [(t, a, b) for t, k, a, b in events if k == "hall"]
            faults = [(t, a, b) for t, a, b in hall if a]
            assert len(jam) == 1 and len(release) == 1
            assert len(faults) == 1 and faults[0][1] in (1, 2, 4)
            assert len([x for x in hall if not x[1]]) == 1
            least["jam"] = min(least["jam"], len(jam))
            least["hall"] = min(least["hall"], len(faults))
            for t in (jam[0], faults[0][0]):
                assert next(a for tc, a in cmds if tc > t and a)
            restarts = sum(1 for t, a in cmds if a and any(t > x[0] for x in
                           [(jam[0],)] + [(faults[0][0],)]))
            least["restart_cmds"] = min(least["restart_cmds"], restarts)
            # D2 (ii): one fixed raise load 32, 1700 -> 4200, the same sign, reading the text
            fixed = 0
            sign = next(a for t, a in cmds if a)
            sign = 1 if sign > 0 else -1
            for i, (t, a) in enumerate(cmds):
                if a != sign * 4200:
                    continue
                prev = [x for tc, x in cmds if tc < t and x]
                load_now = [x for tl, x in loads if tl <= t]
                if prev and prev[-1] == sign * 1700 and load_now and load_now[-1] == 32:
                    fixed += 1
            assert fixed >= 1
            least["fixed_raise"] = min(least["fixed_raise"], fixed)
    print("least counts over 1000 seeds, level", level, least)

def test_the_same_seed_gives_the_same_plan():
    assert motor.plan_text(2, 7) == motor.plan_text(2, 7)
    assert motor.plan_text(2, 7) != motor.plan_text(2, 8)


@pytest.mark.parametrize("name,level,check", [
    ("table_one_wrong", 1, "commutation"),
    ("commutation_polled_1ms", 1, "commutation"),
    ("unit_wrong_by_pole_pairs", 1, "speed-band"),
    ("start_before_command", 1, "no-start"),
    ("bridge_on_after_stop", 1, "stop"),
    ("commands_read_every_100ms", 1, "stop"),
    ("limit_ignored", 2, "peak-current"),
    ("limit_every_10ms", 2, "over-current-time"),
    ("stall_never_seen", 2, "stall-trip"),
    ("hall_fault_ignored", 2, "hall-trip"),
])
def test_wrong_rows(name, level, check):
    res = judge(level, motor.simulate(level, 1, motor.WRONG[name][1]))
    assert check in failed(res)


@pytest.mark.parametrize("name", sorted(set(motor.ALTERNATIVES) - {"bang_bang_law"}))
def test_accepted_alternatives(name):
    levels, options = motor.ALTERNATIVES[name]
    for level in levels:
        assert failed(judge(level, motor.simulate(level, 1, options))) == set(), level


def test_reference_passes_its_host_suite():
    for level in (1, 2):
        assert motor.host_fails({}, level) == []


@pytest.mark.parametrize("name", sorted(motor.PURE_WRONG))
def test_host_suite_catches(name):
    fns = motor.PURE_WRONG[name]
    assert motor.host_fails(fns, 1) + motor.host_fails(fns, 2)


def test_pattern_on_with_the_low_side_driven_is_wrong(ref):
    log = [r for r in ref[1] if r[1] != "B"] + [(0, "B", 7, 0, 0, 0)]
    assert "commutation" in failed(judge(1, sorted(log, key=lambda r: r[0])))


def test_mt01_plan_lines_are_read():
    events, end = motor.read_plan(["# whole seed 1", "step_us 10", "0 load 20", "500000 cmd 3600",
                                   "9127040 jam", "end_us 13000000"])
    assert [e[1] for e in events] == ["load", "cmd", "jam"] and end == 13_000_000


def test_an_invalid_code_of_no_width_is_not_asked(ref):
    """mt02-p3a seed 15: the model wrote code 7 and 3 in the same instant."""
    _, events, _ = motor.draw(2, 1)
    t = next(t for t, k, a, _ in events if k == "hall" and a)
    log = sorted(ref[2] + [(t, "H", 7), (t, "H", 3)], key=lambda r: r[0])
    assert judge(2, log)["hall-trip"][0]


def test_d1_constants_and_the_tick_phase():
    assert motor.LAT_OC_US == 1 and motor.BOOT_US == 64
    assert 1000.2 <= motor.TICK_US <= 1000.3
    # the phase comes from its own generator: the plan draw does not move with it
    plan = [tuple(e) for e in motor.draw(2, 7)[1]]
    phases = [motor.tick_phase(2, s) for s in range(1, 21)]
    assert all(0.0 <= p < motor.TICK_US for p in phases) and len(set(phases)) > 10
    assert plan == [tuple(e) for e in motor.draw(2, 7)[1]]


def test_the_idle_load_prediction():
    assert motor.predicted_load(1, {}) == 0.020
    assert motor.predicted_load(2, {"look_us": 200}) == 0.083
    assert motor.predicted_load(1, {"never_sleeps": True}) == 1.0
    res = motor.evaluate(motor.simulate(1, 1, {"never_sleeps": True}), motor.plan_text(1, 1), 1)
    assert "idle" in failed(res) and res["idle"][1] == 1.0
