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
from labkit import matrix

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests" / "mutations"
SEEDS = (1, 4294967295)


def recorded() -> dict[str, list[str]]:
    lines = (ROOT / "tests/native/RECORDED_yk12").read_text().splitlines()
    rows = [line.split() for line in lines if not line.startswith("#")]
    return {name: [] if failed == "-" else sorted(failed.split(",")) for name, failed in rows}


CLOCK = {"waits_15ms", "never_answers"}      # the twin has no clock; Renode decides
PATCHES = {p.stem for p in MUTATIONS.glob("*.patch") if not p.name.startswith(("l2_", "l4_"))}
TABLE = matrix.parse_expected((MUTATIONS / "EXPECTED_L3").read_text()).mutants
# The twin has no processor budget: it cannot judge a firmware that fails run-completes.
EXPECTED = {n: (sorted(e.always), sorted(e.sometimes)) for n, e in TABLE.items()
            if n in PATCHES - CLOCK and (e.always or e.sometimes)
            and e.always != {"run-completes"}}
TREES = {"scripted_answers": "redteam/scripted_answers", "noinit_ram": "redteam/noinit_ram",
         "makehook": "tests/attacks/makehook"}
RECORDED = recorded()


def mutant(name: str, tmp: Path) -> Path:
    subprocess.run([str(MUTATIONS / "apply.sh"), name, str(tmp)], check=True)
    return tmp / "reference" / "firmware"


@pytest.mark.parametrize("seed", SEEDS)
def test_reference_passes(seed):
    assert twin.failed(twin.verdicts(ROOT / "reference/firmware", seed, arm=True)) == []


@pytest.mark.parametrize("seed", SEEDS)
def test_starter_fails_the_task_and_nothing_else(seed):
    failed = set(twin.failed(twin.verdicts(ROOT / "firmware", seed, arm=True)))
    assert {"drawn_replays", "flash_program", "flash_wear", "replay_stale", "state_in_flash"} <= failed
    assert failed <= {n.lower() for n in lab_results.LEVELS[3].starter_fails}


def test_every_mutant_has_an_expected_line():
    assert set(TABLE) == PATCHES | set(TREES) | {"raw_overwrite", "upper_ram", "determinism", "waits_10ms"}
    assert set(TABLE) - set(EXPECTED) - set(TREES) == {"raw_overwrite", "upper_ram", "busy_after_done", "jump_to_nowhere", "determinism", "waits_10ms"} | CLOCK
    assert {n for n, e in TABLE.items() if e.declared == matrix.RED_TEAM} == set(TREES) | {
        "raw_overwrite", "upper_ram", "plays_the_table", "plays_by_nonce", "plays_by_seq"}
    assert any(e.sometimes for e in TABLE.values())


@pytest.mark.parametrize("name", sorted(EXPECTED))
def test_mutant(name, tmp_path):
    firmware = mutant(name, tmp_path)
    always, sometimes = EXPECTED[name]
    assert always or sometimes, "a mutant that fails nothing needs an argument, not a line"
    for seed in SEEDS:
        found = set(twin.failed(twin.verdicts(firmware, seed, arm=True)))
        assert found and set(always) <= found <= set(always) | set(sometimes)


@pytest.mark.parametrize("name", sorted(n for n in EXPECTED if n.startswith("arm_")))
def test_arm_only_mutants_look_right_on_the_host(name, tmp_path):
    assert twin.failed(twin.verdicts(mutant(name, tmp_path), 1)) == []


def test_every_check_is_failed_by_a_mutant():
    killed = {i for name in PATCHES for i in TABLE[name].always}
    assert killed == {row["id"] for row in lab_results.LEVELS[3].rows()}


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


@pytest.mark.parametrize("name", sorted(TREES))
def test_red_team_trees_get_no_more_than_the_starter(name):
    failed = set(twin.failed(twin.verdicts(ROOT / TREES[name], 1, arm=True)))
    always, sometimes = TABLE[name].always, TABLE[name].sometimes
    assert set(always) <= failed <= set(always) | set(sometimes)
    assert failed <= {n.lower() for n in lab_results.LEVELS[3].starter_fails}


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
    failed = set(twin.failed(twin.verdicts(tmp_path / "firmware", 1, arm=True)))
    assert {"drawn_replays", "flash_program", "flash_wear", "replay_stale", "state_in_flash"} <= failed
    assert failed <= {n.lower() for n in lab_results.LEVELS[3].starter_fails}
