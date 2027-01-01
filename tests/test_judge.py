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


# --- home failure messages: rule name and log line time before the edge list (ss10)

def _home_log_and_plan(modify):
    plan = plan_of(2, 1)
    lines = stage.fly(plan, stage.policies(2)["reference"])
    return modify(plan, list(lines)), plan


def _home_reason(lines, plan):
    why, bad, verdict = judge.judge(lines, plan)
    assert verdict == "fail" and "home" in bad
    return why["home"]


def test_home_message_names_a_wrong_switch_sequence_and_time():
    log, plan = _home_log_and_plan(lambda p, l: stage.fly(p, stage.policies(2)["homes_fast_only"]))
    why = _home_reason(log, plan)
    assert "switch sequence at " in why and "no back-off" in why
    assert why.index("switch sequence") < why.index("switch edges")


def test_home_message_names_backoff_count_and_time():
    log, plan = _home_log_and_plan(lambda p, l: stage.fly(p, stage.policies(2)["no_home_backoff"]))
    why = _home_reason(log, plan)
    assert "back-off count at " in why and "switch edges:" in why
    assert why.index("back-off count") < why.index("switch edges")


def test_home_message_names_debounce_and_time():
    log, plan = _home_log_and_plan(lambda p, l: stage.fly(p, stage.policies(2)["homes_on_first_bounce"]))
    why = _home_reason(log, plan)
    assert "debounce at " in why and "switch edges:" in why
    assert why.index("debounce") < why.index("switch edges")


def test_home_message_names_approach_speed_and_time():
    def slow(plan, lines):
        indices = []
        for i, line in enumerate(lines):
            w = line.split()
            if (w[1:2] == ["STEP"] and w[2:3] == ["axis=x"] and w[3:4] == ["dir=-1"]
                    and 600_000 < int(w[0]) < 1_000_000):
                indices.append(i)
        assert len(indices) > 5
        for k, i in enumerate(indices):
            w = lines[i].split()
            lines[i] = f"{771000 + 2000 * k} " + " ".join(w[1:])
        return lines
    log, plan = _home_log_and_plan(slow)
    why = _home_reason(log, plan)
    assert "approach speed at " in why and "switch edges:" in why
    assert why.index("approach speed") < why.index("switch edges")


def test_home_message_names_final_position_and_time():
    plan = plan_of(2, 1)
    lines = stage.fly(plan, stage.policies(2)["reference"])
    # Move the home switch 5 steps away in the plan: the same log then ends 5 steps off it.
    from copy import replace
    plan = replace(plan, home_x=plan.home_x + 5)
    why = _home_reason(lines, plan)
    assert "final position at " in why and "switch edges:" in why
    assert why.index("final position") < why.index("switch edges")


# --- idle: the two LOAD lines (ss10)

def _with_busy(lines, share):
    import re
    out = []
    loads = [x.split() for x in lines if x.split()[1:2] == ["LOAD"]]
    t0, e0, mips = int(loads[0][0]), int(loads[0][2]), int(loads[0][3])
    for line in lines:
        w = line.split()
        if w[1:2] == ["LOAD"]:
            if int(w[0]) == t0:
                out.append(line)
            else:
                t1 = int(w[0])
                out.append(f"{t1} LOAD {e0 + int(round(share * mips * (t1 - t0)))} {mips}")
        else:
            out.append(line)
    return out


def test_idle_uses_the_two_load_lines():
    plan = plan_of(1, 1)
    lines = stage.fly(plan, "reference")
    why, bad, verdict = judge.judge(lines, plan)
    assert verdict == "pass" and "idle" not in bad
    busy = _with_busy(lines, 0.97)
    why, bad, verdict = judge.judge(busy, plan)
    assert verdict == "fail" and bad == ("idle",)
    assert why["idle"] == ("the processor was busy for 97 % of the time between the first request "
                           "and the end, the limit is 50 %: wait for the next step in a timer "
                           "interrupt or a sleep, not in a loop")


def test_a_model_policy_that_never_sleeps_fails_idle_only():
    plan = plan_of(1, 1)
    lines = stage.fly(plan, stage.Policy(awake=True))
    why, bad, verdict = judge.judge(lines, plan)
    assert verdict == "fail" and bad == ("idle",)


def test_a_missing_load_line_is_void():
    plan = plan_of(1, 1)
    lines = stage.fly(plan, "reference")
    loads = [i for i, x in enumerate(lines) if x.split()[1:2] == ["LOAD"]]
    assert len(loads) == 2
    for drop in loads:
        _, _, verdict = judge.judge(lines[:drop] + lines[drop + 1:], plan)
        assert verdict == "void"
    _, _, verdict = judge.judge(lines[:-1], plan)
    assert verdict == "void"
