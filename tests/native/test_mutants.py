"""Each small mutant of the reference (trusted/mutations) fails the requirement it breaks. A split
mutant is wrong only under __arm__: natively it is the reference. A correct computer of another
design (accepted/) passes every check."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/native"))

import check_run  # noqa: E402
import checks  # noqa: E402
import flight  # noqa: E402
from labkit import matrix  # noqa: E402

MUTANTS = ROOT / "trusted/mutations"
REQUIREMENT = {"counter_ge": "R6", "window_65": "R6", "refused_keeps_counter": "R6",
               "hk_stale": "R3", "rate_le_2": "R9", "debounce_total": "R9",
               "trip_at_40": "R7", "trip_at_39": "R7"}
LEVEL2 = {"payload_whenever_sun": "R11", "payload_never": "R12", "counter_in_ram": "R13",
          "ack_before_write": "R13", "one_copy": "R13", "no_crc": "R13", "latch_ge_4": "R14",
          "adcs_timeout_300": "R15", "latch_1_report": "R14", "copies_in_turn": "R13",
          "planner_no_eclipse": "R11", "boots_to_safe": "R13", "latch_no_retry": "R14", "adcs_never": "R15",
          "level1_solution": "R13"}
SPLIT = {"planner_split": "R11", "record_split": "R13", "fault_split": "R14"}
JUMP = {"jump_to_nowhere"}
LATE = {"loop_late", "reset_loop_late"}
RED_TEAM = {"upper_ram", "does_nothing"}
RED_TEAM_L1 = {"does_nothing", "claims_hk", "claims_live"}
ACCEPTED_L1 = ("alt1_ccsds_bits", "alt2_tc_window", "alt3_modes_guards", "alt4_hk_be32",
               "alt5_tc_xor", "alt6_keepalive_late")
ACCEPTED = ACCEPTED_L1 + ("gate_planner", "forward_planner", "early_threshold", "early_predictor")   # level 2


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    libs = {}

    def get(mutant, level=1):
        if mutant not in libs:
            folder = MUTANTS / "l2" if level == 2 else MUTANTS
            libs[mutant] = flight.build(tmp_path_factory.mktemp(mutant), folder / f"{mutant}.patch", level)
        return libs[mutant]

    return get


def test_every_mutant_is_listed():
    assert {p.stem for p in MUTANTS.glob("*.patch")} == (
        set(REQUIREMENT) | JUMP | LATE | RED_TEAM_L1)
    assert {p.stem for p in MUTANTS.glob("l2/*.patch")} == (
        set(LEVEL2) | set(SPLIT) | JUMP | LATE | RED_TEAM)


@pytest.mark.parametrize("level, names", [("1", REQUIREMENT), ("2", LEVEL2 | SPLIT)])
def test_expected_names_every_mutant_and_the_requirement_it_is_there_for(level, names):
    text = (MUTANTS / "EXPECTED").read_text()
    expected = matrix.parse_expected(text, level).mutants
    accepted = ACCEPTED if level == "2" else ACCEPTED_L1
    extra = JUMP | LATE | (RED_TEAM if level == "2" else RED_TEAM_L1)
    assert set(expected) == set(names) | extra | set(accepted)
    lines = dict(x.split(": ", 1) for x in text.split(f"[level {level}]")[1].split("\n[")[0].splitlines() if x)
    for name, requirement in names.items():
        primary = checks.REQUIREMENT_CHECK[requirement]
        if primary in expected[name].always:
            assert lines[name].startswith(f"always={primary}"), name
        else:
            assert primary in expected[name].sometimes, name
    for name in JUMP | LATE:
        assert labels_line(lines, name).startswith("always=run-completes sometimes=-"), name
    for name in (RED_TEAM if level == "2" else RED_TEAM_L1):
        row = labels_line(lines, name)
        assert "class=red-team" in row and "sometimes=-" in row, name
    for name in accepted:
        assert lines[name].startswith("pass "), name


def labels_line(lines, name):
    return lines[name].strip()


@pytest.mark.parametrize("mutant", SPLIT)
def test_a_split_mutant_is_wrong_only_on_arm(build, mutant, tmp_path):
    assert "+#if defined(__arm__)" in (MUTANTS / "l2" / f"{mutant}.patch").read_text()
    flight.fly(1, build(mutant, 2), tmp_path, 2)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not [rid for rid, r in results.items() if not r.ok]


@pytest.mark.parametrize("seed", [1, 2])
@pytest.mark.parametrize("name", ACCEPTED)
def test_an_accepted_computer_passes_the_level_2_checks(name, seed, tmp_path):
    lib = flight.build(tmp_path, ROOT / "accepted" / f"{name}.patch", 2)
    flight.fly(seed, lib, tmp_path / "out", 2)
    problems, results = check_run.judge(tmp_path / "out")
    assert not problems
    assert len(results) == 15
    assert not [r.line(rid) for rid, r in results.items() if not r.ok]


@pytest.mark.parametrize("seed", [1, 2])
@pytest.mark.parametrize("name", ACCEPTED_L1)
def test_an_accepted_computer_passes_the_level_1_checks(name, seed, tmp_path):
    lib = flight.build(tmp_path, ROOT / "accepted" / f"{name}.patch", 1)
    flight.fly(seed, lib, tmp_path / "out", 1)
    problems, results = check_run.judge(tmp_path / "out")
    assert not problems
    assert len(results) == 10
    assert not [r.line(rid) for rid, r in results.items() if not r.ok]


CASES = [(m, s) for m in REQUIREMENT for s in (1, 2)] + [("refused_keeps_counter", 86)]
@pytest.mark.parametrize("mutant, seed", CASES)
def test_a_mutant_fails_its_requirement(build, mutant, seed, tmp_path):
    flight.fly(seed, build(mutant), tmp_path)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not results[REQUIREMENT[mutant]].ok


@pytest.mark.parametrize("seed", [1, 2])
@pytest.mark.parametrize("mutant", LEVEL2)
def test_a_level_2_mutant_fails_its_requirement(build, mutant, seed, tmp_path):
    flight.fly(seed, build(mutant, 2), tmp_path, 2)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not results[LEVEL2[mutant]].ok
