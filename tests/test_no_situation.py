"""A check that found none of its situations must not pass (ss06).

silent, the level 1 solution at level 2 and the mutants that never took a step fail
with a plain sentence that says what the firmware did not do (or why nothing could
be judged), never with a pass.
"""
import gzip
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_plan  # noqa: E402
import judge  # noqa: E402
import stage  # noqa: E402

DATA = Path(__file__).parent / "data"


def plan_of(level, seed=1):
    return gen_plan.parse(gen_plan.text(stage.draw(level, seed)))


def flown(name):
    with gzip.open(DATA / name, "rt", encoding="ascii") as handle:
        return handle.read().splitlines()


@pytest.mark.parametrize("level", (1, 2))
def test_silent_fails_every_run_check_but_completion_and_says_so(level):
    plan = plan_of(level)
    why, bad, verdict = judge.judge(stage.fly(plan, "silent"), plan)
    assert verdict == "fail"
    assert set(bad) == set(stage.CHECKS[level]) - {"run-completes"}
    assert why["answers"].endswith("was never answered; the stage gave up at 36.100000 s")
    for check in set(bad) - {"answers"}:
        assert why[check] == "not reached: the stage gave up at 36.100000 s, a request was never answered"


def test_level1_solution_at_level2_fails_the_checks_it_judged_nothing_for():
    plan = plan_of(2)
    why, bad, verdict = judge.judge(flown("l2s1-start2.stage.log.gz"), plan)
    assert verdict == "fail"
    assert set(bad) == {"answers", "position", "reported", "soft-limit", "pause",
                        "deadline", "home", "path", "stop", "slip"}
    assert set(stage.CHECKS[2]) - set(bad) == {"no-loss", "enable", "idle", "run-completes"}
    assert why["answers"] == "request 1 (home, asked at 0.200000 s) was never answered"
    assert why["home"] == "request 1 (home, asked at 0.200000 s) was never answered"
    assert why["position"] == ("request 2 (move, asked at 12.201000 s): "
                               "the home before it was never answered")
    assert why["reported"] == "no answer could be judged: the home before it was never answered"
    assert why["soft-limit"] == ("no soft-limit decision could be judged: "
                                 "the home before it was never answered")
    assert why["pause"] == "no reversal could be judged: the home before it was never answered"
    assert why["deadline"] == "no move could be judged: the home before it was never answered"
    assert why["path"] == "no line move could be judged: the home before it was never answered"
    assert why["stop"] == "no stop request could be judged: the home before it was never answered"
    assert why["slip"] == "no slip move could be judged: the home before it was never answered"


@pytest.mark.parametrize("level, name, failed, sentences", (
    (1, "always_refused",
     {"answers", "position", "no-loss", "enable", "pause"},
     {"no-loss": "no step could be judged: the firmware never moved an axis",
      "enable": "no step could be judged: the firmware never pulsed STEP",
      "pause": "no reversal could be judged: the firmware never turned an axis round"}),
    (1, "pulses_without_enable",
     {"enable", "pause", "position"},
     {"pause": "no reversal could be judged: the firmware never turned an axis round"}),
    (2, "always_refused",
     {"answers", "enable", "home", "no-loss", "path", "pause", "position", "slip", "stop"},
     {"no-loss": "no step could be judged: the firmware never moved an axis",
      "enable": "no step could be judged: the firmware never pulsed STEP",
      "pause": "no reversal could be judged: the firmware never turned an axis round"}),
    (2, "pulses_without_enable",
     {"answers", "enable", "home", "path", "pause", "position", "reported", "slip"},
     {"pause": "no reversal could be judged: the firmware never turned an axis round"}),
))
def test_a_mutant_that_took_no_step_gains_the_missing_situation(level, name, failed, sentences):
    plan = plan_of(level)
    why, bad, verdict = judge.judge(stage.fly(plan, name), plan)
    assert verdict == "fail"
    assert set(bad) == failed
    for check, sentence in sentences.items():
        assert why[check] == sentence
