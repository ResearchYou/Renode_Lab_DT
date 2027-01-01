"""Tests of the HelioCharge host model. Run from this directory:
    python -B -m pytest -q -p no:cacheprovider test_solar.py
"""
import ctypes
import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import solar as s  # noqa: E402

SEEDS = range(1, 11)


# ---- the pure functions, worked by hand ----------------------------------------------------
def test_counts_to_millivolts_and_milliamperes_worked():
    c = s.lib()
    assert c.hc_counts_to_mv(2047, 60000, s.P_OK) == 29993      # 29992.67, to the nearest
    assert c.hc_counts_to_mv(2048, 2000, s.P_OK) == 1000        # 1000.24
    assert c.hc_counts_to_mv(4095, 20000, s.P_OK) == 20000
    assert c.hc_counts_to_mv(2047, 60000, s.P_TRUNCATE) == 29992
    assert c.hc_counts_to_mv(4095, 20000, s.P_DIV4096) == 19995


def test_power_and_mean_power_worked():
    c = s.lib()
    assert c.hc_power_mw(26000, 1400, s.P_OK) == 36400
    assert c.hc_power_mw(1500, 1, s.P_OK) == 2                  # 1.5 mW, half up
    assert c.hc_power_mw(60000, 2000, s.P_OK) == 120000
    v = (ctypes.c_int * 64)(*[55000] * 64)
    i = (ctypes.c_int * 64)(*[1900] * 64)
    assert c.hc_mean_power_mw(v, i, 64, s.P_OK) == 104500
    # 64 x 104 500 000 uW = 6.7e9, above 2^32: the planted fault wraps
    assert c.hc_mean_power_mw(v, i, 64, s.P_MEAN_OVERFLOW) != 104500


def test_tracker_steps_worked():
    c = s.lib()
    d = ctypes.c_int(1)
    assert c.hc_po_step(33000, 34000, 500, ctypes.byref(d), 10, s.P_OK) == 510 and d.value == 1
    assert c.hc_po_step(34000, 33000, 500, ctypes.byref(d), 10, s.P_OK) == 490 and d.value == -1
    d = ctypes.c_int(1)
    # 27.0 V 1.2 A -> 26.5 V 1.25 A: power up while the voltage fell, keep raising the duty
    assert c.hc_inc_step(27000, 1200, 26500, 1250, 500, ctypes.byref(d), 10, s.P_OK) == 510
    d = ctypes.c_int(1)
    assert c.hc_po_step(1, 2, 950, ctypes.byref(d), 10, s.P_OK) == 940          # turns at the end
    d = ctypes.c_int(1)
    assert c.hc_po_step(1, 2, 950, ctypes.byref(d), 10, s.P_STEP_NO_CLAMP) == 960


def test_charge_stage_with_its_hysteresis():
    c = s.lib()
    stage, seen = s.BULK, []
    for mv in (14399, 14400, 14300, 14200, 14199, 14399):
        stage = c.hc_charge_stage(stage, mv, s.P_OK)
        seen.append(stage)
    assert seen == [s.BULK, s.ABSORB, s.ABSORB, s.ABSORB, s.BULK, s.BULK]


def test_host_suite_passes_both_tracker_rules():
    assert s.host_suite(s.P_OK, which=("po",)) == []
    assert s.host_suite(s.P_OK, which=("inc",)) == []


@pytest.mark.parametrize("variant,word", [
    (s.P_TRUNCATE, "counts"), (s.P_DIV4096, "counts"), (s.P_STAGE_NO_HYST, "stage"),
    (s.P_STEP_NO_CLAMP, "end"), (s.P_MEAN_OVERFLOW, "mean power")])
def test_host_suite_catches_each_planted_fault(variant, word):
    wrong = s.host_suite(variant)
    assert wrong and any(word in w for w in wrong), wrong


# ---- the panel against hand-computed points ------------------------------------------------
def test_panel_curve_three_points_by_hand():
    """One string: V = VT ln(1 + (Iph - I)/I0), VT = 18 x 1.3 x 25.7 mV = 0.60138 V,
    I0 = 1.5 A / (exp(10.8/VT) - 1). So at I = Iph/2 a string stands VT ln 2 = 0.41685 V
    below its 10.8 V open, and at I = 2/3 Iph VT ln 3 = 0.66069 V."""
    c = s.lib()
    # open circuit, panel S (3 strings) in full sun: 3 x 10.8
    assert c.hc_voc(1.0, 1.0, 3) == pytest.approx(32.4, abs=1e-3)
    # panel S, full sun, 0.75 A: 3 x (10.8 - 0.41685) = 31.149 V
    assert c.hc_current(31.149, 1.0, 1.0, 3) == pytest.approx(0.75, abs=2e-3)
    # panel L, one string at half light, 1.0 A: it is bypassed (-0.5 V), the three others
    # stand at 10.8 - 0.66069 V each: 3 x 10.1393 - 0.5 = 29.918 V
    assert c.hc_current(29.918, 1.0, 0.5, 4) == pytest.approx(1.0, abs=2e-3)


def test_shadow_gives_two_maxima():
    c = s.lib()
    pts = [(k * 0.1) * c.hc_current(k * 0.1, 0.9, 0.3, 4) for k in range(1, 430)]
    peaks = [k for k in range(1, len(pts) - 1) if pts[k - 1] < pts[k] >= pts[k + 1] and pts[k] > 5]
    assert len(peaks) == 2


# ---- the calibration: the probe's sky and windows ------------------------------------------
def test_calibration_against_the_probe(capsys):
    low = s.calibrate(20, 1)
    assert min(low["inc_fast"]) >= 0.994
    assert max(low["vocfrac"]) <= 0.947
    assert max(low["fixed"]) <= 0.846


# ---- rows on ten seeds ---------------------------------------------------------------------
@pytest.fixture(scope="module", params=(1, 2))
def flown(request):
    """level, {design: [failed checks per seed]}, {design: [situations per seed]}"""
    level = request.param
    names = s.all_designs(level)
    failed = {n: [] for n in names}
    seen = {n: [] for n in names}
    for idx in SEEDS:
        plan = s.draw(level, idx, 1)
        for n, c in names.items():
            logs = s.fly(plan, c)
            why = s.evaluate(logs, plan)
            bad = s.reds(why)
            if s.host_suite_cached(c["pure"]):
                bad.add("host-tests")
            failed[n].append(frozenset(bad))
            seen[n].append(s.situations(plan, logs))
    return level, failed, seen


# check sets of every row: on every seed (first) and possibly besides (second)
EXPECTED = {
    1: {
        "fixed_duty": ("harvest", ""),
        "voc_fraction_once": ("harvest", ""),
        "voc_fraction_5s": ("harvest", ""),
        "loop_1ms_unsettled": ("harvest", ""),
        "step_10pct": ("harvest", ""),
        "speed_2pct_a_second": ("harvest", ""),
        "sign_inverted": ("harvest", "charge-held"),
        "maximises_current": ("harvest", ""),
        "no_charge_limit": ("charge-voltage", ""),
        "holds_at_limit": ("charge-voltage", ""),
        "off_at_limit_for_good": ("harvest charge-held", ""),
        "vbat_range_18V": ("charge-voltage", ""),
        "vbat_range_22V": ("harvest charge-held", ""),
        "counts_truncated": ("host-tests", ""),
        "counts_over_4096": ("host-tests", ""),
        "stage_without_hysteresis": ("host-tests", ""),
        "step_not_clamped": ("host-tests", ""),
        "mean_power_overflows": ("host-tests", ""),
        "duty_table_over_light": ("harvest", ""),
        "silent": ("harvest charge-held", ""),
    },
    2: {
        "no_sweep": ("harvest", ""),
        "sweep_at_start_only": ("harvest", ""),
        "sweep_every_500ms": ("harvest", ""),
        "sweep_stays_at_last": ("harvest", ""),
        "sweep_lower_half": ("harvest", ""),
        "sweep_upper_half": ("harvest", "short-off"),
        "no_short_protection": ("short-off", ""),
        "no_battery_protection": ("battery-off", ""),
        "duty_zero_enable_left": ("short-off battery-off", ""),
        "fault_confirmed_for_400ms": ("short-off battery-off", ""),
        "restart_at_once": ("no-retry restart", ""),
        "restart_after_5s": ("restart", "harvest"),
        "never_restarts": ("harvest restart", ""),
        "retries_while_faulted": ("no-retry restart", "harvest"),
        "fixed_per_panel_in_hindsight": ("harvest", ""),
        "duty_table_over_light": ("harvest", ""),
        "silent": ("harvest short-off battery-off", ""),
    },
}


def test_rows_fail_exactly_their_checks(flown):
    level, failed, _ = flown
    for name, (always, may) in EXPECTED[level].items():
        always, may = set(always.split()), set(may.split())
        for idx, got in zip(SEEDS, failed[name]):
            assert always <= got <= always | may, (level, name, idx, sorted(got))


def test_every_mutant_and_red_team_row_has_its_sets(flown):
    level = flown[0]
    _, _, mutants, red = s.designs(level)
    assert set(EXPECTED[level]) == set(mutants) | set(red)
    assert len(mutants) >= 12


def test_right_designs_and_range_ends_pass(flown):
    level, failed, _ = flown
    ref, alts, _, _ = s.designs(level)
    assert len(alts) >= 4
    for name in list(ref) + list(alts):
        for idx, got in zip(SEEDS, failed[name]):
            assert not got, (level, name, idx, sorted(got))


@pytest.mark.parametrize("idx", [215, 258])
def test_half_range_sweep_fails_where_the_shadow_once_met_an_unsettled_tracker(idx):
    # before the draw kept the weak shadow clear of the fault these two passed the mutant
    plan = s.draw(2, idx, 50001)
    assert s.weak_shadow_clear_of_fault(plan["runs"][1], s.REACT_S[2])
    assert "harvest" in s.run_checks(plan, s.all_designs(2)["sweep_upper_half"])


@pytest.mark.parametrize("level", [1, 2])
def test_no_constant_makes_up_for_a_tracker(level):
    """The first version passed a fixed duty per panel (500 and 410) and 0.84 of the open voltage on every
    draw: its rows had other constants and failed. A fake counts as caught when its best constant is."""
    for name, (value, share, own) in s.tune(level, 3, every=2).items():
        assert share == 0, (name, value, own)


def test_a_check_without_its_situation_is_not_passed():
    plan = s.draw(1, 1, 1)
    why = s.evaluate(s.fly(plan, s.all_designs(1)["silent"]), plan)
    assert isinstance(why["charge-voltage"], s.NotShown) and why["harvest"]
    # alone it is a failure: a log of a right run whose battery stayed low
    logs = [[ln[:4] + (min(ln[4], 14.0),) + ln[5:] if ln[0] == "BIN" else ln for ln in lines]
            for lines in s.fly(plan, s.all_designs(1)["reference"])]
    assert s.reds(s.evaluate(logs, plan)) == {"charge-voltage"}


def test_situations_arise_with_every_right_design(flown):
    level, _, seen = flown
    ref, alts, _, _ = s.designs(level)
    for name in list(ref) + list(alts):
        for got in seen[name]:
            assert got["judged windows"] >= 5
            if level == 1:
                assert got["runs that reach the charge voltage"] >= 1
                assert got["cloud ramps while held"] >= 1
                assert got["seconds held"] >= 3
            else:
                assert got["shorts"] == 1 and got["batteries taken off"] == 1
                assert got["two-maxima windows, higher one below half duty"] >= 1


# ---- the judge -------------------------------------------------------------------------------
@pytest.mark.parametrize("line", ["MODEL", "STAMP", "END"])
@pytest.mark.parametrize("level", [1, 2])
def test_judge_is_void_without_the_models_lines(level, line):
    plan = s.draw(level, 1, 1)
    logs = s.fly(plan, s.all_designs(level)["reference"])
    logs[1] = [x for x in logs[1] if x[0] != line]
    with pytest.raises(s.Void):
        s.evaluate(logs, plan)


def test_judge_is_void_with_one_run_missing():
    plan = s.draw(1, 1, 1)
    logs = s.fly(plan, s.all_designs(1)["reference"])
    with pytest.raises(s.Void):
        s.evaluate(logs[:1], plan)


def _fault_log(run, outs):
    """A hand-made log of one run: the converter's changes as given, nothing else of note."""
    lines = [("MODEL", 2, run.panel)] + [("OUT", t, en, dz) for t, en, dz in outs]
    for k in range(s.NBINS):
        lines.append(("BIN", k * s.BIN_MS, 0.1, 0.1, 13.0, 0, 0))
        if (k + 1) % 10 == 0:
            lines.append(("STAMP", (k + 1) * s.BIN_MS))
    return lines + [("END", s.RUN_MS)]


def _fault_plan(kind):
    plan = s.draw(2, 1, 1)
    run = plan["runs"][0]
    run.fault, run.f_t0, run.f_t1 = kind, 10.0, 11.5
    other = plan["runs"][1]
    other.fault = s.FAULT_NONE
    return plan, run, other


GOOD = [(0, 1, 0), (10100, 0, 1), (13000, 1, 0)]


@pytest.mark.parametrize("outs,red", [
    (GOOD, set()),
    ([(0, 1, 0), (10200, 0, 1), (13000, 1, 0)], set()),                 # off at the limit
    ([(0, 1, 0), (10210, 0, 1), (13000, 1, 0)], {"short-off"}),         # 10 ms late
    ([(0, 1, 0), (10100, 1, 1), (13000, 1, 0)], {"short-off"}),         # duty only
    ([(0, 1, 0)], {"short-off"}),                                       # nothing done
    ([(0, 1, 0), (10100, 0, 1), (10900, 1, 0), (10960, 0, 1), (13000, 1, 0)], {"no-retry"}),
    ([(0, 1, 0), (10100, 0, 1), (12290, 1, 0)], {"restart"}),           # 790 ms after
    ([(0, 1, 0), (10100, 0, 1), (12300, 1, 0)], set()),                 # 800 ms after
    ([(0, 1, 0), (10100, 0, 1), (14000, 1, 0)], set()),                 # 2.5 s after
    ([(0, 1, 0), (10100, 0, 1), (14010, 1, 0)], {"restart"}),
    ([(0, 1, 0), (10100, 0, 1)], {"restart"}),                          # never
    ([(0, 1, 0), (10100, 0, 1), (12600, 1, 0), (12700, 0, 1), (13000, 1, 0)], {"restart"}),
])
def test_fault_rules_on_hand_made_logs(outs, red):
    plan, run, other = _fault_plan(s.FAULT_SHORT)
    why = s.evaluate([_fault_log(run, outs), _fault_log(other, [(0, 1, 0)])], plan)
    assert s.reds(why) == red, why


def test_each_fault_has_its_own_off_check():
    plan, run, other = _fault_plan(s.FAULT_BATOFF)
    why = s.evaluate([_fault_log(run, [(0, 1, 0)]), _fault_log(other, [(0, 1, 0)])], plan)
    assert s.reds(why) == {"battery-off"}
    assert isinstance(why["restart"], s.NotShown) and isinstance(why["no-retry"], s.NotShown)


def test_a_run_cut_short_fails_run_completes_and_is_not_void():
    plan = s.draw(1, 1, 1)
    logs = s.fly(plan, s.all_designs(1)["reference"])
    logs[0] = [("END", s.RUN_MS - 10) if x[0] == "END" else x for x in logs[0]]
    assert s.evaluate(logs, plan)["run-completes"]


def test_draw_is_deterministic():
    a, b = s.draw(2, 7, 50001), s.draw(2, 7, 50001)
    for x, y in zip(a["runs"], b["runs"]):
        assert (x.ts, x.gs, x.shadows, x.fault, x.f_t0, x.noise_seed) == (
            y.ts, y.gs, y.shadows, y.fault, y.f_t0, y.noise_seed)


def test_weights_cover_the_checks():
    for level in (1, 2):
        assert set(s.WEIGHTS[level]) == set(s.CHECKS[level])
