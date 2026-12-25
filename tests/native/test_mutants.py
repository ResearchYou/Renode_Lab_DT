"""Each one-line mutant of the reference (trusted/mutations) fails the requirement it breaks."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/native"))

import check_run  # noqa: E402
import flight  # noqa: E402

MUTANTS = ROOT / "trusted/mutations"
REQUIREMENT = {"counter_ge": "R6", "window_65": "R6", "refused_keeps_counter": "R6",
               "rate_le_2": "R9", "debounce_total": "R9", "trip_at_40": "R7"}


@pytest.fixture(scope="module")
def build(tmp_path_factory):
    libs = {}

    def get(mutant):
        if mutant not in libs:
            libs[mutant] = flight.build(tmp_path_factory.mktemp(mutant), MUTANTS / f"{mutant}.patch")
        return libs[mutant]

    return get


def test_every_mutant_is_listed():
    assert {p.stem for p in MUTANTS.glob("*.patch")} == set(REQUIREMENT)


CASES = [(m, s) for m in REQUIREMENT for s in (1, 2)] + [("refused_keeps_counter", 86)]
@pytest.mark.parametrize("mutant, seed", CASES)
def test_a_mutant_fails_its_requirement(build, mutant, seed, tmp_path):
    flight.fly(seed, build(mutant), tmp_path)
    problems, results = check_run.judge(tmp_path)
    assert not problems
    assert not results[REQUIREMENT[mutant]].ok
