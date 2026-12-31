"""judge.py: calibration on stage.fly, flown logs judged, a truncated log is void, and the
rotor replay of D2 on the flown logs (reference both levels, no_ramp)."""
import gzip
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import stage  # noqa: E402
import gen_plan  # noqa: E402
import judge  # noqa: E402

DATA = Path(__file__).parent / "data"


def plan_of(level, seed):
    return gen_plan.parse(gen_plan.text(stage.draw(level, seed)))


def flown(name):
    with gzip.open(DATA / name, "rt", encoding="ascii") as f:
        return f.read().splitlines()


def test_calibration_reference_passes_both_levels_seed_1():
    for level in (1, 2):
        plan = plan_of(level, 1)
        lines = stage.fly(plan, stage.policies(level)["reference"])
        why, bad, verdict = judge.judge(lines, plan)
        assert verdict == "pass", (level, bad)


def test_calibration_silent_fails_every_check_but_run_completes():
    for level in (1, 2):
        plan = plan_of(level, 1)
        lines = stage.fly(plan, stage.policies(level)["silent"])
        why, bad, verdict = judge.judge(lines, plan)
        assert verdict == "fail"
        assert set(bad) == set(stage.CHECKS[level]) - {"run-completes"}


def test_flown_reference_log_passes():
    lines = flown("l1s1-ref.stage.log.gz")
    why, bad, verdict = judge.judge(lines, plan_of(1, 1))
    assert verdict == "pass", bad
    assert lines[0] == "0 MODEL slidestage 1 level=1 seed=1"
    assert lines[-1].endswith(" END")


def test_flown_second_level_reference_log_passes():
    lines = flown("l2s1-ref.stage.log.gz")
    why, bad, verdict = judge.judge(lines, plan_of(2, 1))
    assert verdict == "pass", bad
    assert lines[0] == "0 MODEL slidestage 1 level=2 seed=1"
    assert any(" SLIP " in x for x in lines) and sum(" STOP " in x for x in lines) == 3


def test_flown_silent_log_fails_every_check_but_run_completes():
    lines = flown("l1s1-silent.stage.log.gz")
    why, bad, verdict = judge.judge(lines, plan_of(1, 1))
    assert verdict == "fail"
    assert set(bad) == set(stage.CHECKS[1]) - {"run-completes"}


def test_flown_wrong_row_fails_its_checks():
    lines = flown("l1s1-noramp.stage.log.gz")
    why, bad, verdict = judge.judge(lines, plan_of(1, 1))
    assert verdict == "fail"
    assert {"no-loss", "position", "reported"} <= set(bad)
    assert "pause" not in bad and "enable" not in bad


def test_a_log_cut_before_end_is_void():
    lines = flown("l1s1-ref.stage.log.gz")
    for cut in (lines[:100], lines[:-1]):
        why, bad, verdict = judge.judge(cut, plan_of(1, 1))
        assert verdict == "void"


def _replay_lost(lines, plan):
    st = stage.Stage(plan, lambda t, kind, data: None)
    for line in lines:
        parts = line.split()
        if len(parts) < 2:
            continue
        try:
            t = int(parts[0])
        except ValueError:
            continue
        f = {}
        for x in parts[2:]:
            if "=" in x:
                k, v = x.split("=", 1)
                f[k] = v
        kind = parts[1]
        if kind == "EN":
            st.t = t
            st.set_enable(f["axis"], f["val"] == "1")
        elif kind == "STEP" or (kind == "LOST" and "back" not in f):   # a lost pulse has no STEP line
            st.t = t
            st.step_pulse(f["axis"], f.get("en", "1") == "1", int(f["dir"]))
    return [x for x in st.log if x.split(" ", 2)[1:2] == ["LOST"]]


def _lost_lines(lines):
    return [x for x in lines if x.split(" ", 2)[1:2] == ["LOST"]]


def test_rotor_replay_equal_lost_lines_on_three_flown_logs():
    for name, level in (("l1s1-ref.stage.log.gz", 1), ("l2s1-ref.stage.log.gz", 2),
                        ("l1s1-noramp.stage.log.gz", 1)):
        lines = flown(name)
        plan = plan_of(level, 1)
        assert _replay_lost(lines, plan) == _lost_lines(lines)
    assert _lost_lines(flown("l1s1-noramp.stage.log.gz"))
    assert not _lost_lines(flown("l1s1-ref.stage.log.gz"))
    assert not _lost_lines(flown("l2s1-ref.stage.log.gz"))
