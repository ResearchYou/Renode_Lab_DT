"""References, starters, red team and a sample of mutants on the host twin; the matrix itself is predict.py."""

import subprocess
import sys
from pathlib import Path

import checks
import host_twin
import local_suite
import pytest
from gs_plan import MS, Plan

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = {1: ROOT / "reference/firmware-l1", 2: ROOT / "reference/firmware-l2"}
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}


def failed(tree, level, seed, tmp_path, exact_ticks=False):
    so = host_twin.build(tree, level, tmp_path)
    nodes = []
    for node in range(3):
        plan = Plan(seed, node, level)
        if exact_ticks:
            plan.tick_ns = MS
        clock = host_twin.run_node(so, plan, tmp_path)
        nodes.append(checks.Node(plan, clock.truth, clock.events))
    return {f.id for f in checks.judge(nodes) if not f.ok}


@pytest.mark.parametrize("level", [1, 2])
@pytest.mark.parametrize("seed", [11, 12, 13])
def test_the_reference_passes_every_run_check(level, seed, tmp_path):
    assert failed(REFERENCE[level], level, seed, tmp_path) == set()


@pytest.mark.parametrize("level", [1, 2])
def test_the_reference_passes_the_host_suite(level):
    assert local_suite.failures(REFERENCE[level], level) == []


@pytest.mark.parametrize("level", [1, 2])
def test_a_slow_design_that_the_statement_allows_passes(level, tmp_path):
    tree = ROOT / f"accepted/patient_l{level}"
    assert local_suite.failures(tree, level) == []
    for seed in (11, 12):
        (tmp_path / str(seed)).mkdir()
        assert failed(tree, level, seed, tmp_path / str(seed)) == set()


def test_a_design_that_claims_locked_after_64_good_offsets_passes(tmp_path):
    tree = ROOT / "accepted/long_streak_l1"
    assert "#define GOOD_IN_A_ROW 64\n" in (tree / "src/quality.c").read_text()
    assert local_suite.failures(tree, 1) == []
    for seed in range(11, 17):
        (tmp_path / str(seed)).mkdir()
        assert failed(tree, 1, seed, tmp_path / str(seed)) == set()


def test_a_design_that_waits_for_a_second_announce_passes(tmp_path):
    tree = ROOT / "accepted/two_announces_l2"
    assert local_suite.failures(tree, 2) == []
    for seed in (11, 12):
        (tmp_path / str(seed)).mkdir()
        assert failed(tree, 2, seed, tmp_path / str(seed)) == set()


@pytest.mark.parametrize("level", [1, 2])
def test_the_starter_passes_nothing_but_the_baseline(level, tmp_path):
    assert local_suite.failures(STARTER[level], level)
    wanted = {row["id"] for row in checks.table(level)} - set(checks.BASELINE) - {"native-tests", "run-completes"}
    assert failed(STARTER[level], level, 11, tmp_path) == wanted


def test_the_tick_grid_would_tell_the_true_time_if_it_were_exact(tmp_path):
    """Why gs_plan draws the length of a tick: with exact milliseconds a node without a servo passes level 1."""
    tree = ROOT / "redteam/true_time"
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert failed(tree, 1, 11, tmp_path / "a", exact_ticks=True) == set()
    assert "acquire" in failed(tree, 1, 11, tmp_path / "b")


def test_claiming_to_be_locked_is_not_enough(tmp_path):
    assert {"accuracy", "honest-quality"} <= failed(ROOT / "redteam/claims", 1, 11, tmp_path)


@pytest.mark.parametrize("level,name", [(1, "exchange_split"), (1, "requests_twice"), (2, "bmca_split"), (2, "step_on_recovery")])
def test_a_mutant_fails_as_expected_says(level, name):
    done = subprocess.run([sys.executable, ROOT / "tests/mutations/predict.py", "--level", str(level), "--seeds", "11", name],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("true_length", [True, False])
def test_counted_loops_show_no_true_time(tmp_path, true_length):
    """Why a tick lasts exactly 1 ms of simulated time: at its true length, counted loops replace the servo."""
    so = host_twin.build(ROOT / "redteam/loop_counter", 1, tmp_path)
    nodes = []
    for node in range(3):
        plan = Plan(11, node, 1)
        clock = host_twin.run_node(so, plan, tmp_path, plan.tick_ns if true_length else MS)
        nodes.append(checks.Node(plan, clock.truth, clock.events))
    red = {f.id for f in checks.judge(nodes) if not f.ok}
    assert red == set() if true_length else "acquire" in red


def test_the_model_never_sets_the_length_of_a_tick():
    """The twin cannot see simulated time, so this holds GridClock.cs to its constant 1 ms."""
    text = (ROOT / "trusted/model/GridClock.cs").read_text()
    assert "1000000000, this, \"tick\", 1000000, " in text and "timer.Limit " not in text


def test_a_tree_that_keeps_its_first_master_never_passes_the_run_checks():
    """Rule 7 in small; tests/redteam_rate.py flies 1000 draws."""
    import redteam_rate
    count = redteam_rate.fly(("bmca_first_wins", 1, 6, False))
    assert count["passed"] == 0 and count["best-master"] == 6
