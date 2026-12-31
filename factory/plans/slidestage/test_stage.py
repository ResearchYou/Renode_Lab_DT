"""Tests of the host model of SlideStage."""
import bisect
import itertools
import re

import pytest

import stage

SEEDS = tuple(range(1, 21))


# --- pure functions: known answers worked by hand --------------------------------------------
# One step is 83/8 = 10.375 um.
#   um_to_steps(10): 10*8/83 = 80/83 = 0.9639 -> 1 step
#   um_to_steps(15): 120/83 = 1.4458 -> 1 step
#   um_to_steps(21): 168/83 = 2.0241 -> 2 steps
#   um_to_steps(-10): -0.9639 -> -1 step
#   steps_to_um(1): 83/8 = 10.375 -> 10 um; (2): 20.75 -> 21; (8): 83; (-3): -31.125 -> -31
# Soft limit 25 000 um: 25 000*8/83 = 2409.638 -> 2410 steps; mark 6 000 um: 578.31 -> 578.
def test_um_and_steps_known_answers():
    assert stage.um_to_steps(0) == 0
    assert stage.um_to_steps(10) == 1
    assert stage.um_to_steps(15) == 1
    assert stage.um_to_steps(21) == 2
    assert stage.um_to_steps(-10) == -1
    assert stage.steps_to_um(1) == 10
    assert stage.steps_to_um(2) == 21
    assert stage.steps_to_um(8) == 83
    assert stage.steps_to_um(-3) == -31
    assert stage.SOFT_STEPS == 2410 and stage.MARK_STEPS == 578


# Calibration given in the brief: v0=200, vmax=2000, a=10 000 steps/s^2.
# Ramp up: (2000^2 - 200^2)/(2*10000) = 3 960 000 / 20 000 = 198 steps,
# time (2000 - 200)/10 000 = 0.18 s.  A 1000-step move: 198 up, 1000-396=604 cruise,
# 198 down; cruise 604/2000 = 0.302 s; total 0.18+0.302+0.18 = 0.662 s.
# A 200-step move: triangular; top speed sqrt(200^2 + 10 000*200) = sqrt(2 040 000) = 1428.3,
# after 100 steps; time 2*(1428.3-200)/10 000 = 0.2457 s.
def test_move_shape_calibration_known_answers():
    assert stage.ramp_steps(200, 2000, 10_000) == 198
    sh = stage.move_shape(1000, 200, 2000, 10_000)
    assert (sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak) == (198, 604, 198, 2000)
    t = sum(stage.move_intervals(1000, 200, 2000, 10_000))
    assert abs(t / 1_000_000 - 0.662) / 0.662 < 0.01
    sh2 = stage.move_shape(200, 200, 2000, 10_000)
    assert (sh2.n_up, sh2.n_cruise, sh2.n_down) == (100, 0, 100)
    assert abs(sh2.v_peak - 1428.3) / 1428.3 < 0.01
    t2 = sum(stage.move_intervals(200, 200, 2000, 10_000))
    assert abs(t2 / 1_000_000 - 0.2457) / 0.2457 < 0.01


# Our limits: v0=100, vmax=1900, a=20 000.
# Ramp steps (1900^2 - 100^2)/40 000 = 3 600 000/40 000 = 90.
# A 1000-step move: 90 up, 820 cruise (820/1900 = 0.43158 s), 90 down; ideal time
# 0.18 + 0.43158 = 0.61158 s = 611 579 us; deadline 1.5 x = 917 369 us.
# The first interval of an accelerating ramp is (sqrt(100^2+2*20000)-100)/20000
# = (223.6068 - 100)/20000 = 6.180 ms = 6180 us.  A one-step move is at start-stop
# speed: 1/100 s = 10 000 us.
def test_our_limits_known_answers():
    assert stage.ramp_steps(100, 1900, 20_000) == 90
    sh = stage.move_shape(1000)
    assert (sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak) == (90, 820, 90, 1900)
    assert stage.ideal_time_us(1000) == 611_579
    assert stage.move_deadline_us(1000) == 917_369
    assert stage.move_deadline_us(1000, True) == 917_369 + stage.PAUSE_US
    assert stage.move_deadline_us(0) == 1_000
    assert stage.move_intervals(1) == [10_000]
    assert stage.move_intervals(100)[0] == 6180
    assert stage.move_shape(180) == stage.Shape(90, 0, 90, 1900)
    assert stage.move_shape(300) == stage.Shape(90, 120, 90, 1900)


# --- every move length 0..2000 ends on the right step with no loss ---------------------------
def test_every_move_length_ends_on_the_right_step_with_no_loss():
    for d in range(0, 2001):
        um = stage.steps_to_um(d)
        assert stage.um_to_steps(um) == d
        plan = stage.Plan(1, 1, [stage.Op("move", x=um)], 0, 0, 0, 0, stage.MARK_STEPS)
        sim = stage.Sim(plan, stage.Policy())
        lines = sim.run()
        assert not any(" LOST " in ln for ln in lines), d
        assert sim.stage.true["x"] == d, (d, sim.stage.true)
        assert sim.fw.pos["x"] == d, (d, sim.fw.pos)


# --- rows ------------------------------------------------------------------------------------
# (checks that fail on every seed, checks that fail on some seeds); every other check passes.
ROWS = {
    1: {
        "no_ramp": ("no-loss position reported", "deadline"),
        "no_decel": ("no-loss position reported", ""),
        "accel_30_too_steep": ("no-loss position reported", "deadline"),
        "speed_20_over": ("no-loss position reported", "deadline"),
        "rounds_each_delta": ("position", ""),
        "off_by_one": ("deadline position", ""),
        "wrong_direction": ("deadline position", ""),
        "ignores_soft_limits": ("answers soft-limit", ""),
        "no_pause_on_reversal": ("pause", ""),
        "answers_before_last_step": ("position", ""),
        "creeps_at_start_stop": ("deadline", "answers"),
        "accel_25_always": ("deadline", ""),
        "reports_target": ("reported", ""),
        "pulses_without_enable": ("enable pause position", ""),
        "constant_example_table": ("deadline no-loss position reported", ""),
        "always_fault": ("answers soft-limit", ""),
        "always_refused": ("answers enable no-loss pause position", ""),
    },
    2: {
        "no_ramp": ("answers no-loss path position reported stop", ""),
        "no_decel": ("answers no-loss position reported stop", ""),
        "accel_30_too_steep": ("answers no-loss path position reported stop", ""),
        "speed_20_over": ("answers no-loss path position reported slip stop", ""),
        "rounds_each_delta": ("position", ""),
        "off_by_one": ("position", ""),
        "wrong_direction": ("answers deadline home path position reported slip", ""),
        "ignores_soft_limits": ("answers soft-limit", ""),
        "no_pause_on_reversal": ("pause", ""),
        "answers_before_last_step": ("answers no-loss position reported slip", ""),
        "creeps_at_start_stop": ("deadline reported stop", ""),
        "accel_25_always": ("deadline", ""),
        "homes_on_first_bounce": ("home", ""),
        "homes_fast_only": ("answers home reported stop", ""),
        "no_home_backoff": ("home", ""),
        "axes_one_after_another": ("deadline home path", ""),
        "wrong_line_ratio": ("no-loss path position reported", ""),
        "ignores_stop": ("stop", ""),
        "stops_instantly": ("no-loss reported", ""),
        "gentle_stop": ("position slip stop", ""),
        "ignores_slip": ("answers reported slip", ""),
        "reports_target": ("reported", ""),
        "pulses_without_enable": ("answers enable home path pause position reported slip", ""),
        "constant_example_table": ("deadline no-loss position reported", ""),
        "always_fault": ("answers soft-limit stop", ""),
        "always_refused": ("answers enable home no-loss path pause position slip stop", ""),
    },
}
CASES = [(level, name) for level in ROWS for name in ROWS[level]]


def test_rows_cover_every_mutant_and_red_team():
    for level in (1, 2):
        assert set(ROWS[level]) == set(stage.MUTANTS[level]) | set(stage.RED_TEAM[level])
        assert all(always for always, _ in ROWS[level].values())
    assert len(stage.MUTANTS[1]) >= 12 and len(stage.MUTANTS[2]) >= 14
    assert len(stage.ALTERNATIVES[1]) >= 3 and len(stage.ALTERNATIVES[2]) >= 3


@pytest.mark.parametrize("level,name", CASES)
def test_row_fails_its_checks(level, name):
    always, sometimes = (frozenset(x.split()) for x in ROWS[level][name])
    for seed in SEEDS:
        plan = stage.draw(level, seed)
        got = stage.failed(stage.fly(plan, name), plan)
        assert always <= got <= always | sometimes, (seed, name, got)


# --- accepted alternatives, the ends of the ranges, and two ends together ---------------------
@pytest.mark.parametrize("level", (1, 2))
def test_reference_and_alternatives_pass(level):
    for seed in SEEDS:
        plan = stage.draw(level, seed)
        for name in ["reference"] + list(stage.ALTERNATIVES[level]):
            assert not stage.failed(stage.fly(plan, name), plan), (seed, name)


def test_range_ends_and_two_ends_together_pass():
    # timer resolution 1 us and 10 us, all three roundings, interrupt and thread dispatch,
    # and half the acceleration: each end alone and the ends together (R-a)
    ends = list(itertools.product((1, 10), ("nearest", "ceil", "floor"),
                                  ("irq", "thread"), (100, 50)))
    for level in (1, 2):
        for res, quant, disp, acc in ends:
            pol = stage.Policy(res_us=res, quant=quant, dispatch=disp,
                               accel_scale=acc)
            for seed in SEEDS:
                plan = stage.draw(level, seed)
                got = stage.failed(stage.fly(plan, pol), plan)
                assert not got, (level, res, quant, disp, acc, seed, got)


@pytest.mark.parametrize("level", (1, 2))
def test_do_nothing_fails_every_check_but_completion(level):
    for seed in SEEDS:
        plan = stage.draw(level, seed)
        got = stage.failed(stage.fly(plan, "silent"), plan)
        assert got == frozenset(stage.CHECKS[level]) - {"run-completes"}, seed


# --- D3: enumeration of the rotor rule at every timer resolution 1..10 us --------------------
def _quant(iv, res, mode):
    if res <= 1:
        return max(1, iv)
    if mode == "ceil":
        q = (iv + res - 1) // res
    elif mode == "floor":
        q = iv // res
    else:
        q = (iv + res // 2) // res
    return max(res, q * res)


def _rotor_lost(intervals, res=1, mode="nearest"):
    """The model's rotor rule on a series of quantised step intervals (no logging)."""
    ts = [0.0]
    A = stage.A_PHYS
    for iv0 in intervals:
        dt = _quant(iv0, res, mode)
        t = ts[-1] + dt
        v = 1_000_000.0 / dt
        if v > stage.F_MAX_PHYS:
            return True
        if len(ts) == 1:
            if v > stage.V_START + 0.5 * A * dt / 1_000_000.0:
                return True
            ts.append(t)
            continue
        W = min(stage.W_TIME_US, (t - ts[0]) / 2.0)
        if W >= 50.0:
            ts.append(t)
            def pos(x):
                if x <= 0.0:
                    return 0.0
                if x >= ts[-1]:
                    return float(len(ts) - 1)
                i = bisect.bisect_right(ts, x) - 1
                return i + (x - ts[i]) / (ts[i + 1] - ts[i])
            p2 = float(len(ts) - 1)
            p1 = pos(t - W)
            p0 = pos(t - 2.0 * W)
            v2 = (p2 - p1) / W * 1_000_000.0
            v1 = (p1 - p0) / W * 1_000_000.0
            if abs(v2 - v1) / (W / 1_000_000.0) > A:
                return True
        else:
            ts.append(t)
    if len(ts) >= 2:
        dt = ts[-1] - ts[-2]
        v_end = 1_000_000.0 / dt - 0.5 * A * dt / 1_000_000.0
        if v_end > stage.F_START_PHYS:
            return True
    return False


def test_enumeration_no_profile_within_limits_loses_a_step():
    lengths = list(range(2, 201)) + list(range(220, 2001, 120))
    profiles = [
        (stage.V_START, stage.V_MAX, stage.ACCEL),
        (stage.V_START, stage.V_MAX, stage.ACCEL * 60 // 100),
        (50, stage.V_MAX, stage.ACCEL),
        (stage.V_START, 1300, stage.ACCEL),
        (stage.V_START, stage.V_MAX, 10_000),
    ]
    for v0, vmax, a in profiles:
        for d in lengths:
            ints = stage.move_intervals(d, v0, vmax, a)
            for res in range(1, 11):
                for mode in ("nearest", "ceil", "floor"):
                    assert not _rotor_lost(ints, res, mode), (v0, vmax, a, d, res, mode)


def test_enumeration_a_ramp_30_percent_too_steep_always_loses():
    lengths = list(range(2, 201)) + list(range(220, 2001, 120))
    a_steep = stage.ACCEL * 13 // 10
    for d in lengths:
        ints = stage.move_intervals(d, stage.V_START, stage.V_MAX, a_steep)
        for res in range(1, 11):
            for mode in ("nearest", "ceil", "floor"):
                assert _rotor_lost(ints, res, mode), (d, res, mode)


# --- the validator ---------------------------------------------------------------------------
@pytest.mark.parametrize("drop", ("MODEL", "END", "STAMP", "REQ", "SLIP", "STOP"))
@pytest.mark.parametrize("level", (1, 2))
def test_a_log_without_the_models_lines_is_void(level, drop):
    plan = stage.draw(level, 1)
    lines = stage.fly(plan, "reference")
    if drop in ("SLIP", "STOP") and level == 1:
        return
    k = next(i for i, s in enumerate(lines) if s.split()[1] == drop)
    with pytest.raises(stage.Void):
        stage.evaluate(lines[:k] + lines[k + 1:], plan)


def test_an_answer_the_firmware_owes_is_a_failure_not_void():
    plan = stage.draw(1, 1)
    lines = stage.fly(plan, "reference")
    k = next(i for i, s in enumerate(lines) if s.split()[1] == "ANS")
    got = stage.failed(lines[:k] + lines[k + 1:], plan)
    assert "answers" in got


def test_a_headless_log_is_void():
    plan = stage.draw(1, 1)
    with pytest.raises(stage.Void):
        stage.evaluate([], plan)


# --- the numbers behind the verdict ------------------------------------------------------------
L1_NUMBERS = {"deadline: move time us", "pause: before a reversal us"}
L2_NUMBERS = L1_NUMBERS | {
    "path: steps off the line", "stop: steps after STOP", "slip: steps after the slip",
    "home: fast approach steps/s", "home: back-off steps", "home: slow approach steps/s",
    "home: closed before the answer us", "home: steps from the switch",
    "home: steps between two homes"}


def _room(value, limit, sense):
    return (limit - value if sense == "max" else value - limit) / limit


@pytest.mark.parametrize("level,names", ((1, L1_NUMBERS), (2, L2_NUMBERS)))
def test_the_reference_keeps_a_quarter_of_every_limit(level, names):
    for seed in SEEDS:
        plan, numbers = stage.draw(level, seed), {}
        lines = stage.fly(plan, "reference")
        assert stage.evaluate(lines, plan, numbers) == stage.evaluate(lines, plan)
        assert set(numbers) == names
        for name, row in numbers.items():
            assert _room(*row) >= 0.25, (seed, name, row)


@pytest.mark.parametrize("level,mutant,name", (
    (1, "accel_25_always", "deadline: move time us"),
    (1, "no_pause_on_reversal", "pause: before a reversal us"),
    (2, "gentle_stop", "stop: steps after STOP"),
    (2, "gentle_stop", "slip: steps after the slip"),
    (2, "axes_one_after_another", "path: steps off the line"),
    (2, "no_home_backoff", "home: back-off steps"),
    (2, "homes_on_first_bounce", "home: closed before the answer us")))
def test_a_mutant_leaves_its_limit_by_a_quarter(level, mutant, name):
    for seed in SEEDS:
        plan, numbers = stage.draw(level, seed), {}
        stage.evaluate(stage.fly(plan, mutant), plan, numbers)
        assert _room(*numbers[name]) <= -0.25, (seed, numbers[name])


# --- what a failed check says ------------------------------------------------------------------
@pytest.mark.parametrize("level", (1, 2))
def test_every_reason_names_a_time_and_none_is_a_raw_number(level):
    """A student has to find the place in the log: each sentence has a time in seconds."""
    for seed in (1, 2, 3):
        plan = stage.draw(level, seed)
        for name in stage.policies(level):
            for check, why in stage.evaluate(stage.fly(plan, name), plan).items():
                if why is None or why.startswith("two homes of axis"):
                    continue
                if "could be judged:" in why:  # no situation of this check: no place in the log
                    assert why.split(": ", 1)[1].startswith(("the home before", "the firmware", "the stage")), why
                else:
                    assert re.search(r"\d+\.\d{6} s", why), (name, check, why)
                assert "[(" not in why and "limit None" not in why, (name, check, why)


def test_each_reason_for_a_lost_step_has_its_sentence():
    said = set()
    for level, name in ((1, "no_ramp"), (1, "speed_20_over"), (1, "constant_example_table"),
                        (2, "answers_before_last_step")):
        for seed in SEEDS[:5]:
            plan = stage.draw(level, seed)
            lines = stage.fly(plan, name)
            why = stage.evaluate(lines, plan)["no-loss"]
            first = next(s for s in lines if s.split()[1] == "LOST")
            said.add((re.search(r"reason=(\w+)", first)[1], why.split(": ", 1)[1].split(" (")[0]))
    assert sorted(reason for reason, _ in said) == ["accel", "speed", "start", "stop"], said
