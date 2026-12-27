"""tc10: the mode-return condition, the stuck-cut texts and the declared baseline."""
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model")]
import cage  # noqa: E402
import table  # noqa: E402

LEVEL1_SOLUTION = cage.Policy(name="level1", budget="none", ovr="none", window="off", command="ignore", miss="none")


def judge(seed, level, pol=cage.Policy()):
    plan = cage.draw(seed, level)
    reasons = {}
    verdicts, _ = cage.evaluate(cage.simulate(plan, pol), plan, reasons)
    return verdicts, reasons


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_a_firmware_that_never_ran_the_emergency_table_fails_mode_return(seed):
    verdicts, reasons = judge(seed, 2, LEVEL1_SOLUTION)
    assert verdicts["mode-return"] == "fail"
    assert any("never ran a release on it" in text for text in reasons["mode-return"])


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
@pytest.mark.parametrize("level", [2, 3])
def test_the_reference_still_passes_mode_return(seed, level):
    assert judge(seed, level)[0]["mode-return"] == "pass"


def _texts(seed, pol):
    return " | ".join(judge(seed, 3, pol)[1].get("stuck-cut", []))


def test_a_stuck_release_that_never_ran_says_so():
    texts = " | ".join(_texts(seed, cage.Policy(name="never", after_stuck="never")) for seed in range(1, 9))
    assert "never returns: it never ran" in texts
    assert "0.0 ticks of work used" not in texts


def test_a_stuck_release_that_was_never_cut_says_so_with_the_ticks():
    texts = _texts(1, cage.Policy(name="count", mech="count"))
    assert "not cut before the run ended" in texts and "ticks of work used" in texts


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_declared_baseline_is_the_one_of_scenario_yaml(level):
    declared = yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="utf-8"))["baseline"]
    assert sorted(declared[level]) == sorted(table.BASELINE[level])
