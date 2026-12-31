"""Level 2: tests/mutations_l2/EXPECTED, the starter and the red team against the simulation, as
test_predictions.py does for level 1. QN_SIM_SEEDS=1,2,4 repeats it on more events."""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

import run_sim as sim
from labkit import matrix  # run_sim puts the kit on the path

sys.path.insert(0, str(sim.ROOT / "tests"))
import task_size  # noqa: E402

MUTATIONS = sim.ROOT / "tests/mutations_l2"
SEEDS = [int(s) for s in os.environ.get("QN_SIM_SEEDS", "1").split(",")]
TABLE = matrix.parse_expected((MUTATIONS / "EXPECTED").read_text())
ROWS = {name: (set(e.always), set(e.sometimes)) for name, e in TABLE.mutants.items()
        if e.declared not in (matrix.RED_TEAM, matrix.SOLUTION)}
HALF = sim.ROOT / "tests/half_solutions/l2"
HALF_TREES = sorted(p.stem for p in HALF.glob("*.patch"))
RED_ROWS = {name: (set(e.always), set(e.sometimes)) for name, e in TABLE.mutants.items()
            if e.declared == matrix.RED_TEAM}
SOLUTIONS = sorted(name for name, e in TABLE.mutants.items() if e.declared == matrix.SOLUTION)
ACCEPTED = sim.ROOT / "accepted"
IDS = {"native-tests", "detector-bench", "run-completes", *sim.cc.checks_of(2)}
STARTER_FAILS = {"native-tests", "detector-bench", "pick-accuracy", "no-false-pick", "beacon-resync",
                 "peak-accuracy", "pd-accuracy"}


def predict(tree: Path, patch: Path | None = None, audit: bool = False) -> dict[int, set[str]]:
    result = sim.predict(tree, patch, SEEDS, level=2, audit=audit)
    return {seed: set(sim.failed(result, seed)) for seed in SEEDS}


def test_every_patch_has_a_row_and_every_new_check_a_mutant_of_its_own() -> None:
    assert TABLE.host_suite == {"native-tests"}
    assert sorted(ROWS) == sorted(p.stem for p in MUTATIONS.glob("*.patch"))
    assert all(always and always | maybe <= IDS for always, maybe in ROWS.values())
    # a parser that misses a beacon behind junk can miss an ACK as well: another station repeats its PICK
    alone = {next(iter(always)) for always, maybe in ROWS.values()
             if len(always) == 1 and maybe <= {"retransmit"}}
    assert alone >= {"native-tests", *sim.cc.CHECKS_L2}


def test_the_reference_passes_and_the_starter_fails_what_is_new() -> None:
    assert predict(sim.REFERENCE_L2) == {seed: set() for seed in SEEDS}
    for seed, failed in predict(sim.REFERENCE).items():
        assert STARTER_FAILS <= failed <= STARTER_FAILS | {"retransmit"}, seed


@pytest.mark.parametrize("name", sorted(ROWS))
def test_mutant(name: str) -> None:
    always, maybe = ROWS[name]
    if name == "jump_to_nowhere":  # calls an address with neither RAM nor flash at 3 s
        with tempfile.TemporaryDirectory() as tmp:
            src = sim.tree(sim.REFERENCE_L2, MUTATIONS / f"{name}.patch", Path(tmp))
            assert sim.host_suite(src, level=2)[0]
            with pytest.raises(RuntimeError, match="exit status"):
                sim.network(sim.build(src), SEEDS[0], level=2, timeout_s=10)
        return
    for seed, failed in predict(sim.REFERENCE_L2, MUTATIONS / f"{name}.patch").items():
        assert always <= failed <= always | maybe, seed


def test_every_accepted_design_has_a_row() -> None:
    assert SOLUTIONS and SOLUTIONS == sorted(p.stem for p in ACCEPTED.glob("*.patch"))


@pytest.mark.parametrize("name", SOLUTIONS)
def test_an_accepted_design_passes(name: str, tmp_path: Path) -> None:
    """Right firmware that differs from the reference where the statement leaves room: the ends of the
    admitted corners of Pd, in the hints' arrangement and in another."""
    patch = ACCEPTED / f"{name}.patch"
    assert predict(sim.REFERENCE_L2, patch) == {seed: set() for seed in SEEDS}
    src = sim.tree(sim.REFERENCE_L2, patch, tmp_path)
    for draw in range(1, 11):
        assert sim.host_suite(src, draw, 2)[0], draw
    assert sim.make_suite(src, level=2)[0]


def test_every_half_solution_has_a_red_team_row() -> None:
    assert HALF_TREES and set(HALF_TREES) <= set(RED_ROWS)


@pytest.mark.parametrize("name", HALF_TREES)
def test_a_half_solution_fails_no_more_than_its_row_names(name: str) -> None:
    always, maybe = RED_ROWS[name]
    audit = "station-audit" in (always | maybe)
    for seed, failed in predict(sim.REFERENCE_L2, HALF / f"{name}.patch", audit=audit).items():
        assert always <= failed <= always | maybe, seed


def test_the_reference_passes_the_level_2_audit_on_the_host_model() -> None:
    for seed in SEEDS:
        assert predict(sim.REFERENCE_L2, audit=True)[seed] == set()


def test_the_red_team_without_a_parser_fails() -> None:
    """It forgets a cut beacon after a pause, and S3 repeats its PICK without having heard why."""
    for seed, failed in predict(sim.ROOT / "redteam/no-parser").items():
        copies = 1 + sim.cc.load_truth(sim.event(seed, 2) / "truth.json").f7_nacks
        want = {"native-tests"} | ({"beacon-resync"} if copies != 4 else set())
        assert want <= failed <= want | {"retransmit"}, seed


@pytest.mark.parametrize("name", ["reference", "starter", *sorted(ROWS)])
def test_the_graded_host_suite_and_make_agree(name: str, tmp_path: Path) -> None:
    tree = sim.REFERENCE if name == "starter" else sim.REFERENCE_L2
    src = sim.tree(tree, MUTATIONS / f"{name}.patch" if name in ROWS else None, tmp_path)
    graded, text = sim.host_suite(src, draw=len(name), level=2)
    made, count = sim.make_suite(src, level=2)
    assert graded == made, (text, count)
    assert graded == (name != "starter" and "native-tests" not in ROWS.get(name, [()])[0])


def test_the_reference_passes_every_draw_of_the_host_suite(tmp_path: Path) -> None:
    src = sim.tree(sim.REFERENCE_L2, None, tmp_path)
    for draw in range(2, 22):
        assert sim.host_suite(src, draw, 2)[0], draw


@pytest.mark.parametrize("level", [1, 2])
def test_the_size_of_the_task(level: int) -> None:
    rows = task_size.table(*(sim.ROOT / tree for tree in task_size.LEVELS[level]))
    assert 120 <= sum(p + m for p, m, _, _ in rows.values()) <= task_size.LIMIT
    for name in ("tests/Makefile", "CMakeLists.txt", "prj.conf", "app.overlay"):
        assert rows[name] == (0, 0, 0, 0), name


@pytest.mark.parametrize("seed", [10004, 10018])
def test_the_rounding_residue_of_a_dead_sensor_is_no_pick(seed: int) -> None:
    """The sensor dies, 10 s later the LTA window is flat and the running sums hold their rounding only:
    their ratio stayed over 4 and the reference reported an arrival from the dead station."""
    result = sim.predict(sim.REFERENCE_L2, None, [seed], level=2)
    assert not sim.failed(result, seed), result[seed]


@pytest.mark.parametrize("seed", [1, 3, 7, 10, 19, 20])
def test_no_byte_of_a_station_ends_the_wait_of_a_parser(seed: int) -> None:
    """The first beacon behind junk claims bytes that never come, and it asks S1, whose slot is the first: a
    parser that waits for the claimed length repeats the PICK too late at every seed."""
    result = sim.predict(sim.REFERENCE_L2, MUTATIONS / "parser-waits-for-length.patch", [seed], level=2)
    assert "beacon-resync" in sim.failed(result, seed), result[seed]
