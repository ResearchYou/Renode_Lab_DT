"""tc10: the mode-return condition, the stuck-cut texts and the declared baseline."""
import shutil
import subprocess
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


NOT_IN_THE_MODEL = {1: {"busy_wait", "analysis_loop", "rta_floor_on_target", "poll_yield", "poll_sleep",
                        "jump_to_nowhere"},
                    2: {"busy_wait", "window_trips_one_early_on_target", "poll_yield", "poll_sleep", "jump_to_nowhere"},
                    3: {"busy_wait", "job_never_yields_l3", "tick_charge_plus_one_tick", "poll_yield", "poll_sleep",
                        "jump_to_nowhere"}}


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_patches_carry_the_models_names_and_apply(level, tmp_path):
    rows = {1: cage.MUTANTS_L1, 2: cage.MUTANTS_L2, 3: cage.MUTANTS_L3}[level]
    patches = sorted((ROOT / f"trusted/mutations/l{level}").glob("*.patch"))
    assert {p.stem for p in patches} == {pol.name for pol, _, _ in rows} | NOT_IN_THE_MODEL[level]
    for patch in patches:
        tree = tmp_path / patch.stem
        shutil.copytree(ROOT / f"reference/firmware-l{level}/src", tree / "src")
        subprocess.run(["git", "apply", str(patch)], cwd=tree, check=True)


@pytest.mark.parametrize("level,name", [(1, "rta_floor_on_target"), (2, "window_trips_one_early_on_target")])
def test_an_on_target_fault_is_under_arm_only(level, name):
    """What the host suite compiles is the reference's code."""
    added = (ROOT / f"trusted/mutations/l{level}/{name}.patch").read_text().split("@@", 2)[2]
    lines = [x for x in added.splitlines() if x.startswith("+")]
    assert [x[1:] for x in lines if x[1:].startswith("#")] == ["#ifdef __arm__", "#else", "#endif"]
    assert len(lines) == 4 and lines[0] == "+#ifdef __arm__" and lines[2] == "+#else"
    assert not [x for x in added.splitlines() if x.startswith("-")]


@pytest.mark.parametrize("level", [1, 2])
def test_every_accepted_alternative_of_the_model_has_a_scheduler(level):
    files = {p.stem.removeprefix("sched_") for p in (ROOT / f"reference/alternatives-l{level}").glob("*.c")}
    assert files == {pol.name for pol, levels, _ in cage.ALTERNATIVES if level in levels}


def test_the_bench_flushes_spins_before_a_release_begins_and_floods_without_recursion():
    """The C# bench runs only in the image (flown: tc10-c rows); its two orderings are held here."""
    text = (ROOT / "trusted/renode/OvenBench.cs").read_text(encoding="utf-8")
    begin = text.split("private void Begin(")[1].split("private void Answer(")[0]
    assert begin.index("FlushSpins();") < begin.index("job.N = n;")
    flood = text.split("private void Flood(")[1].split("private void Line(")[0]
    assert "Line(t" not in flood and flood.index("flooded = true;") < flood.index("Write(")
