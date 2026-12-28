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
    for seed in range(1, 101):
        _, events, end = motor.draw(level, seed)
        cmds = [a for t, k, a, b in events if k == "cmd" and a]
        assert len({abs(a) for a in cmds}) >= 3 and min(cmds) < 0 < max(cmds)
        assert sum(k == "load" for _, k, _, _ in events) >= 3
        assert end <= 12_000_000
        if level == 2:
            assert sum(k == "jam" for _, k, _, _ in events) == 1
            hall = [(a, b) for _, k, a, b in events if k == "hall" and a]
            assert len(hall) == 1 and hall[0][0] in (1, 2, 4)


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
