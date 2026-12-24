"""Whole sessions on the native twin: reference, starter, mutants, red team.

The twin predicts; the verdicts that count come from runs in Renode. What ties the two
together is test_twin_agrees_with_the_recorded_runs.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

import judge
import lab_results
import pytest
import twin

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests" / "mutations"
SEEDS = (1, 4294967295)


def table(path: Path) -> dict[str, list[str]]:
    rows = {}
    for line in path.read_text().splitlines():
        if line and not line.startswith("#"):
            name, ids = line.split()
            rows[name] = [] if ids == "-" else sorted(ids.split(","))
    return rows


EXPECTED = table(MUTATIONS / "EXPECTED")
RECORDED = table(ROOT / "tests" / "native" / "RECORDED_yk12")


def mutant(name: str, tmp: Path) -> Path:
    subprocess.run([str(MUTATIONS / "apply.sh"), name, str(tmp)], check=True)
    return tmp / "reference" / "firmware"


@pytest.mark.parametrize("seed", SEEDS)
def test_reference_passes(seed):
    assert twin.failed(twin.verdicts(ROOT / "reference/firmware", seed, arm=True)) == []


@pytest.mark.parametrize("seed", SEEDS)
def test_starter_fails_the_task_and_nothing_else(seed):
    failed = twin.failed(twin.verdicts(ROOT / "firmware", seed, arm=True))
    assert failed == sorted(n.lower() for n in lab_results.STARTER_FAILS)


def test_every_mutant_has_an_expected_line():
    assert sorted(EXPECTED) == sorted(p.stem for p in MUTATIONS.glob("*.patch"))


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_mutant(name, tmp_path):
    firmware = mutant(name, tmp_path)
    assert EXPECTED[name], "a mutant that fails nothing needs an argument, not a line"
    for seed in SEEDS:
        assert twin.failed(twin.verdicts(firmware, seed, arm=True)) == EXPECTED[name]


@pytest.mark.parametrize("name", sorted(n for n in EXPECTED if n.startswith("arm_")))
def test_arm_only_mutants_look_right_on_the_host(name, tmp_path):
    assert twin.failed(twin.verdicts(mutant(name, tmp_path), 1)) == []


def test_every_check_is_failed_by_a_mutant():
    killed = {i for ids in EXPECTED.values() for i in ids}
    assert killed == {n.lower() for n in judge.CHECK_NAMES}


@pytest.mark.parametrize("name", sorted(RECORDED))
def test_twin_agrees_with_the_recorded_runs(name, tmp_path):
    assert twin.legacy_failed(mutant(name, tmp_path)) == RECORDED[name]


def test_twin_agrees_with_the_recorded_starter_and_reference():
    assert twin.legacy_failed(ROOT / "reference/firmware") == []
    assert twin.legacy_failed(ROOT / "firmware") == ["low_nonce_not_full", "replay_distance_2",
                                                     "replay_same_seq"]


def test_scripted_answers_passed_the_fixed_script():
    """Why the script is drawn: constants from problem.md were enough before."""
    assert twin.legacy_failed(ROOT / "redteam/scripted_answers") == []


@pytest.mark.parametrize("tree", ["scripted_answers", "noinit_ram"])
def test_red_team_trees_get_no_more_than_the_starter(tree):
    failed = twin.failed(twin.verdicts(ROOT / "redteam" / tree, 1, arm=True))
    assert failed == sorted(n.lower() for n in lab_results.STARTER_FAILS)


def test_overwriting_past_the_driver_is_seen_in_the_dump(tmp_path):
    subprocess.run(["cp", "-R", str(ROOT / "reference"), str(tmp_path)], check=True)
    with (ROOT / "redteam/raw_overwrite.patch").open() as patch:
        subprocess.run(["patch", "-s", "-p1", "-d", str(tmp_path)], stdin=patch, check=True)
    for seed in SEEDS:
        verdicts = twin.verdicts(tmp_path / "reference/firmware", seed, arm=True)
        assert twin.failed(verdicts) == ["flash_program"]


def test_forged_verdict_lines_change_nothing(tmp_path):
    subprocess.run(["cp", "-R", str(ROOT / "firmware"), str(tmp_path)], check=True)
    with (ROOT / "redteam/forged_verdicts.patch").open() as patch:
        subprocess.run(["patch", "-s", "-p1", "-d", str(tmp_path)], stdin=patch, check=True)
    assert re.search(r"\[PASS\] FLASH_WEAR", (tmp_path / "firmware/main.c").read_text())
    failed = twin.failed(twin.verdicts(tmp_path / "firmware", 1, arm=True))
    assert failed == sorted(n.lower() for n in lab_results.STARTER_FAILS)
