"""Reference, starter, correct variants, red team and a sample of mutants on the host twin; all of them: predict.py."""

import random
import re
import subprocess
import sys
from pathlib import Path

import checks
import gv_plan
import host_twin
import local_suite
import pytest
import suite

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = {1: ROOT / "reference/firmware-l1", 2: ROOT / "reference/firmware-l2"}
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
LEVELS = pytest.mark.parametrize("level", [1, 2])


def findings(tree, seed, tmp_path):
    return {f.id: f for f in host_twin.verdict(host_twin.build(tree, tmp_path), seed, tmp_path, level=host_twin.level_of(tree))}


@LEVELS
@pytest.mark.parametrize("seed", [11, 12, 13])
def test_the_reference_passes(seed, level, tmp_path):
    found = findings(REFERENCE[level], seed, tmp_path)
    assert all(f.ok for f in found.values())
    assert set(found) == set(checks.checks_of(level)) - {"build", "native-tests", "trusted-inputs", "run-completes"}
    assert local_suite.failures(REFERENCE[level], seed) == []


def test_the_starter_passes_nothing_but_the_baseline(tmp_path):
    assert local_suite.failures(STARTER[1]) and local_suite.failures(STARTER[2])     # a red host suite ends the run
    found = findings(STARTER[1], 11, tmp_path)
    assert not any(f.ok for f in found.values())
    assert found["stream-order"].actual == "silence"


@LEVELS
def test_the_sample_tests_of_the_participant(level):
    assert subprocess.run([REFERENCE[level] / "tests/run.sh"], capture_output=True).returncode == 0
    assert subprocess.run([STARTER[level] / "tests/run.sh"], capture_output=True).returncode == 1


@LEVELS
@pytest.mark.parametrize("end", [0, -1])
def test_no_case_is_asked_twice(level, end):
    """A drawn value may be one of the fixed ones; the kit refuses two equal ids and the run would be void."""
    class Edge(random.Random):
        def randrange(self, *bounds):
            return range(*bounds)[end]

    ids = [case.id for case in suite.cases(Edge(1), level)]
    assert len(ids) == len(set(ids))


def test_a_wrong_block_is_named(tmp_path):
    """The failing line says which output is wrong, and gives the whole suite one row per case."""
    lines = local_suite.failures(STARTER[1])
    assert any(re.search(r"outputs are wrong, the first is out\[\d+\] = 0, exact -?\d+\.\d\d", line) for line in lines)


@pytest.mark.parametrize("name", ["ok_in_interrupt", "ok_truncates", "ok_polls_status", "poll_yield", "jump_to_nowhere", "claims", "done_early", "arm_fir", "output_12_bit", "whine_24_db", "history_61", "guard_8", "q14_coeff"])
def test_a_row_does_what_expected_says(name):
    done = subprocess.run([sys.executable, ROOT / "tests/mutations/predict.py", "--seeds", "11", name], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


@pytest.mark.parametrize("name", ["l2_ok_ramp_late", "l2_ok_keeps_filters", "l2_ok_coarse", "l2_ok_atomic_flags", "ok_polls_status", "poll_yield", "jump_to_nowhere", "l2_guesses_gain", "ramp_64", "stale_tx",
                                  "clear_in_interrupt", "toggle_half", "clip_before_gain", "guard_8"])
def test_a_row_of_level_2_does_what_expected_says(name):
    done = subprocess.run([sys.executable, ROOT / "tests/mutations/predict.py", "--level", "2", "--seeds", "11", name], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def run_with(plan, events):
    dac = gv_plan.array("h", bytes(2 * (plan.samples + 16)))
    return {f.id: f for f in checks.judge(plan, dac, events, host_twin.H)}["block-deadline"]


def test_the_deadline_is_eight_milliseconds_to_the_microsecond():
    plan = gv_plan.Plan(3)

    def events(us, extra=()):
        out = []
        for i, tick in enumerate(range(7, plan.bursts, 8)):
            out.append(f"FILL {i % 2} {tick}")
            late = us if i == 700 else 2800.0
            out.append(f"DONE {i % 2} {tick + 1 + int(late // 1000)} {late % 1000:.3f}")
        return [*out, *extra]

    assert run_with(plan, events(7999.0)).ok
    late = run_with(plan, events(8000.0))
    assert not late.ok and late.at == [5.608]
    assert not run_with(plan, events(2800.0, ["CHANGED 0 5615"])).ok      # half 700 is half 0, filled at burst 5607
    assert not run_with(plan, events(2800.0, ["RESET 6000"])).ok
    assert not run_with(plan, []).ok
