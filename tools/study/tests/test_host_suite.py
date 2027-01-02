"""The host suite (trusted/native): right modules pass for any inputs, each wrong one is measured."""

import shutil
from pathlib import Path

import mutants

import pytest

ROOT = Path(__file__).resolve().parents[3]
REFERENCE = ROOT / "reference" / "firmware"


def red(rows):
    return {row["id"]: row["actual"] for row in rows if not row["ok"]}


@pytest.mark.parametrize("seed", [1, 2, 3, 2026])
def test_the_reference_passes_whatever_inputs_are_drawn(host_suite, seed):
    rows = host_suite(REFERENCE, seed)
    assert not red(rows) and len(rows) == 50


def test_level_2_adds_the_pressure_shift_and_levels_1_and_3_do_not(host_suite, tmp_path):
    assert not red(host_suite(REFERENCE, 1, level=2)) and len(host_suite(REFERENCE, 1, level=2)) == 52
    for level in (1, 3):
        rows = host_suite(REFERENCE, 1, level=level)
        assert not red(rows) and len(rows) == 50
    tree = Path(shutil.copytree(REFERENCE, tmp_path / "no_jump"))
    (tree / "src" / "health.c").write_text(mutants.strip_jump_check((REFERENCE / "src" / "health.c").read_text()))
    assert red(host_suite(tree, 1, level=2)) == {
        f"time from a barometer shift of 1.5 m {way} to the fault": "inf s" for way in ("up", "down")}
    assert not red(host_suite(tree, 1, level=1))


def test_a_simple_correct_filter_passes(host_suite, tmp_path):
    """A fixed-gain complementary filter is a right answer: the suite must not ask for the reference's."""
    tree = Path(shutil.copytree(REFERENCE, tmp_path / "tree"))
    shutil.copyfile(Path(__file__).parent / "fixtures" / "simple_fusion.c", tree / "src" / "fusion.c")
    for seed in (1, 2, 3):
        assert not red(host_suite(tree, seed))


@pytest.mark.parametrize("name,check,measured", [
    ("ramp_110", "largest pulse rise in 10 ms", "110 us"),
    ("failsafe_clamp_085", "failsafe speed command, largest distance from failsafe_vz limited to -0.8..-0.2", "0.05 m/s"),
    ("stuck_after_3", "A, A, A, A is harmless, A, A, A, A, A is a fault (0 none)", "1"),
    ("missing_after_045", "fault after 0.46 s without a sample (0 none)", "1"),
    ("range_4001_used", "rangefinder value 4001 is ignored", "4.151 m"),
    ("fault_not_latched", "missing fault is still set after a new sample (1 set)", "0"),
    ("failsafe_not_latched", "mode after baro_fault went back to 0 (3 FAILSAFE_LAND)", "2"),
    ("no_hold_mode", "mode after the takeoff (2 HOLD)", "1"),
])
def test_the_nearest_wrong_value_is_caught_and_shown(host_suite, mutant, name, check, measured):
    assert red(host_suite(mutant(name)))[check] == measured


def right_design(tmp_path, name):
    """The right fusion designs of step 1c that the rangefinder boundary must admit."""
    tree = Path(shutil.copytree(REFERENCE, tmp_path / name))
    fixtures = Path(__file__).parent / "fixtures"
    if name == "zero first covariance":  # the zero-covariance filter that ud20-l3 r01 had refused
        shutil.copyfile(fixtures / "zero_covariance_fusion.c", tree / "src" / "fusion.c")
        return tree, ()
    if name == "large first covariance":
        path = tree / "src" / "fusion.c"
        text = path.read_text()
        text = text.replace("#define INIT_Z_VAR (0.01f * 0.01f)", "#define INIT_Z_VAR (1.0f)")
        text = text.replace("#define INIT_VZ_VAR (0.01f * 0.01f)", "#define INIT_VZ_VAR (1.0f)")
        path.write_text(text)
        return tree, ()
    shutil.copyfile(fixtures / "simple_fusion.c", tree / "src" / "fusion.c")
    return tree, ("-DSIMPLE_KZ_RANGE=0.2f", "-DSIMPLE_KV_RANGE=0.0f")


@pytest.mark.parametrize("name", ["zero first covariance", "large first covariance", "complementary gain 0.2"])
def test_right_designs_pass_the_rangefinder_boundary_at_ten_seeds(host_suite, tmp_path, name):
    tree, cflags = right_design(tmp_path, name)
    for seed in range(1, 11):
        assert not red(host_suite(tree, seed, *cflags)), (name, seed)


def test_the_reference_passes_the_rangefinder_boundary_at_ten_seeds(host_suite):
    for seed in range(1, 11):
        assert not red(host_suite(REFERENCE, seed)), seed


@pytest.mark.parametrize("name,check", [
    ("range_49_used", "rangefinder value 49 is ignored"),
    ("range_50_ignored", "rangefinder value 50 is used"),
    ("range_4000_ignored", "rangefinder value 4000 is used"),
    ("range_4001_used", "rangefinder value 4001 is ignored"),
    ("range_invalid_used", "rangefinder value 0xFFFFFFFF is ignored"),
])
def test_each_wrong_rangefinder_boundary_fails_its_own_line_at_ten_seeds(host_suite, mutant, name, check):
    for seed in range(1, 11):
        rows = red(host_suite(mutant(name), seed))
        assert check in rows, (name, seed, rows)
        assert rows[check].endswith(" m"), (name, seed, rows[check])
        if name == "range_invalid_used":
            # It accepts every value above 50 mm (4001 included) and uses 0xFFFFFFFF as a distance.
            assert set(rows) == {
                check, "rangefinder value 4001 is ignored",
                "altitude error with the rangefinder in range (RMS)",
                "altitude error above 5.5 m on the barometer (RMS)"}, (seed, rows)
        else:
            assert set(rows) == {check}, (name, seed, rows)


@pytest.mark.parametrize("name", ["arm_no_antiwindup", "arm_stuck_never", "arm_bias_ignored"])
def test_code_that_is_right_on_the_host_only_passes_here(host_suite, mutant, name):
    """Why each of these areas needs a check on the emulated target as well (EXPECTED)."""
    assert not red(host_suite(mutant(name)))


def test_begin_flight_must_reset_the_integral(host_suite, mutant):
    assert "second flight after control_begin_flight, largest pulse difference from the first" in red(
        host_suite(mutant("begin_flight_keeps_integral")))


def test_an_answer_that_did_not_come_fails_its_checks():
    import suite
    from labkit.hostjudge import CaseResult, Verdict

    cases, checks = suite.build(1)
    rows = suite.measure(checks, Verdict([CaseResult(c.id, False, "it crashed") for c in cases]))
    assert len(rows) == len(checks) and all(not r["ok"] and "it crashed" in r["actual"] for r in rows)


def test_a_false_alarm_says_which_fault_when_and_what_was_fed(host_suite, tmp_path):
    tree = Path(shutil.copytree(REFERENCE, tmp_path / "eager_jump"))
    health = tree / "src" / "health.c"
    health.write_text(health.read_text().replace("#define JUMP_THRESHOLD 0.755f", "#define JUMP_THRESHOLD 0.05f"))
    rows = {row["id"]: row for row in host_suite(tree, 1)}
    quiet = rows["no fault in a 60 s barometer with drawn noise"]
    assert not quiet["ok"] and quiet["actual"].startswith("reported a jump fault at ")
    assert "a new value every 20 ms for 60 s" in quiet["actual"] and "no repeats and no pause" in quiet["actual"]
    assert "fix" not in quiet["actual"].lower() and "should" not in quiet["actual"].lower()
    slow = rows["no fault in the slow barometer pattern of four repeats"]
    assert not slow["ok"] and slow["actual"].startswith("reported a jump fault at ")
    assert "each value repeated four times" in slow["actual"]

    tree = Path(shutil.copytree(REFERENCE, tmp_path / "eager_stuck"))
    health = tree / "src" / "health.c"
    health.write_text(health.read_text().replace("s->same_count >= HEALTH_STUCK_SAMPLES", "s->same_count >= 2"))
    rows = {row["id"]: row for row in host_suite(tree, 1)}
    slow = rows["no fault in the slow barometer pattern of four repeats"]
    assert not slow["ok"] and slow["actual"].startswith("reported a stuck fault at ")
    assert "each value repeated four times" in slow["actual"]
