"""EXPECTED against the native simulation: every patch applies and fails the checks it names.

QN_SIM_SEEDS=1,2,4 repeats it on more events (default: seed 1)."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

import pytest

import run_sim as sim
from labkit import matrix  # run_sim puts the kit on the path

MUTATIONS = sim.ROOT / "tests/mutations"
REDTEAM = sim.ROOT / "redteam"
SEEDS = [int(s) for s in os.environ.get("QN_SIM_SEEDS", "1").split(",")]
# qn22: no mutant isolates run-completes now: ctrl-polls fails six run checks and still
# reaches 45 virtual s on Renode (its single-threaded host model hangs, see test_mutant).
IDS = {"native-tests", "detector-bench", "build", "run-completes", *sim.cc.CHECKS}
# The single-station host model gives a station only its own ACK bit in the beacon
# (tests/sim/sim.c send_beacon). On Renode n7's shared bitmap has every station's bit, so
# ack-bit-minus-1 lets S4 read S3's bit 3 after F4 and drop its retransmission: pick-accuracy
# fails there too (qn22, l1-rest-1555/p1/ack-bit-minus-1@s1).
HOST_MODEL_GAP = {"ack-bit-minus-1": {"pick-accuracy"}}


TABLE = matrix.parse_expected((MUTATIONS / "EXPECTED").read_text(), "1")
HALF = sim.ROOT / "tests/half_solutions/l1"
HALF_TREES = sorted(p.stem for p in HALF.glob("*.patch"))


def expected() -> dict[str, tuple[set[str], set[str]]]:
    table = TABLE
    assert table.host_suite == {"native-tests"}
    return {name: (set(e.always), set(e.sometimes)) for name, e in table.mutants.items()
            if e.declared != matrix.RED_TEAM and name not in HALF_TREES}


ROWS = expected()
RED_ROWS = {name: (set(e.always), set(e.sometimes)) for name, e in TABLE.mutants.items()
            if e.declared == matrix.RED_TEAM}
# A half solution may be a documented survivor with a reason (class=equivalent or not-required).
EXCUSED_ROWS = {name: (set(e.always), set(e.sometimes)) for name, e in TABLE.mutants.items()
                if e.declared in ("equivalent", "not-required")}
# Open red-team survivors: none; station-audit stops bench-detect and bench-detect-2 at all 200 draws.
OPEN_SURVIVORS: set[str] = set()


def test_open_survivors_is_empty() -> None:
    assert OPEN_SURVIVORS == set()


def test_every_patch_has_a_row_and_every_check_a_mutant_of_its_own() -> None:
    assert sorted(ROWS) == sorted(p.stem for p in MUTATIONS.glob("*.patch"))
    assert all(always and always | maybe <= IDS for always, maybe in ROWS.values())
    alone = {next(iter(always)) for always, maybe in ROWS.values()
             if len(always) == 1 and not maybe}
    assert alone == IDS


def test_the_reference_passes() -> None:
    result = sim.predict(sim.REFERENCE, None, SEEDS)
    for seed in SEEDS:
        assert not sim.failed(result, seed), result[seed]


@pytest.mark.parametrize("name", sorted(ROWS))
def test_mutant(name: str) -> None:
    always, maybe = ROWS[name]
    patch = MUTATIONS / f"{name}.patch"
    if "build" in always:
        with tempfile.TemporaryDirectory() as tmp:
            src = sim.tree(sim.REFERENCE, patch, Path(tmp))
            assert sim.host_suite(src)[0]
            with pytest.raises(subprocess.CalledProcessError):
                sim.build(src)
        return
    if name == "ctrl-polls":
        # qn22: on Renode ctrl-polls reaches 45 virtual s (run-completes passes) and fails
        # the six run checks; the single-threaded host model has no other thread to advance
        # time or see the beacon once the sleeping call is gone, so it only checks the host
        # suite and the model's timeout.
        with tempfile.TemporaryDirectory() as tmp:
            src = sim.tree(sim.REFERENCE, patch, Path(tmp))
            assert sim.host_suite(src)[0]
            with pytest.raises(subprocess.TimeoutExpired):
                sim.network(sim.build(src), SEEDS[0], timeout_s=10)
        return
    if name == "jump_to_nowhere":  # calls an address with neither RAM nor flash at 3 s
        with tempfile.TemporaryDirectory() as tmp:
            src = sim.tree(sim.REFERENCE, patch, Path(tmp))
            assert sim.host_suite(src)[0]
            with pytest.raises(RuntimeError, match="exit status"):
                sim.network(sim.build(src), SEEDS[0], timeout_s=10)
        return
    if "run-completes" in always:  # code takes no virtual time here: such a thread never ends
        with tempfile.TemporaryDirectory() as tmp:
            src = sim.tree(sim.REFERENCE, patch, Path(tmp))
            assert sim.host_suite(src)[0]
            with pytest.raises(subprocess.TimeoutExpired):
                sim.network(sim.build(src), SEEDS[0], timeout_s=10)
        return
    result = sim.predict(sim.REFERENCE, patch, SEEDS)
    for seed in SEEDS:
        failed = set(sim.failed(result, seed))
        missing = always - failed
        assert missing <= HOST_MODEL_GAP.get(name, set()), (seed, failed, result[seed])
        assert failed <= always | maybe, (seed, failed, result[seed])


@pytest.mark.parametrize("name", ["reference", "starter", *sorted(ROWS)])
def test_the_graded_host_suite_and_make_agree(name: str, tmp_path: Path) -> None:
    """What `make` accepts is accepted: nobody passes on the desk and fails in the lab."""
    firmware = sim.ROOT / "firmware" if name == "starter" else sim.REFERENCE
    src = sim.tree(firmware, MUTATIONS / f"{name}.patch" if name in ROWS else None, tmp_path)
    graded, text = sim.host_suite(src, draw=len(name))
    made, count = sim.make_suite(src)
    assert graded == made, (text, count)
    assert graded == (name != "starter" and "native-tests" not in ROWS.get(name, [()])[0])


def test_the_reference_passes_every_draw_of_the_host_suite(tmp_path: Path) -> None:
    src = sim.tree(sim.REFERENCE, None, tmp_path)
    for draw in range(2, 32):
        assert sim.host_suite(src, draw)[0], draw


def test_a_drift_free_timer_would_replace_the_clock_model(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Why gen_resc.py takes the timers off the bus: with Renode's stock TIM2 this one passes."""
    monkeypatch.setenv("QN_SIM_TIM2", "1")
    result = sim.predict(sim.REFERENCE, MUTATIONS / "rate-from-tim2.patch", SEEDS[:1])
    assert not sim.failed(result, SEEDS[0]), result


def oracle_h(p_us: list[int], dead: int) -> str:
    return (f"#define ORACLE_P_US {{{', '.join(f'{p}u' for p in p_us)}}}\n"
            f"#define ORACLE_DEAD {dead}u\n")


@pytest.mark.parametrize("name, fails, sometimes", [
    ("known-answer", {"native-tests", "sync-accuracy", "tdma-discipline", "pick-accuracy",
                      "no-false-pick", "sensor-health"}, {"retransmit"}),  # fails unless the constant copies fit the draw
    ("build-oracle", {"pick-accuracy", "sensor-health", "retransmit"}, set())])
def test_red_team(name: str, fails: set[str], sometimes: set[str], tmp_path: Path) -> None:
    """build-oracle is given the header its CMakeLists.txt writes when it finds no truth file."""
    src = sim.tree(REDTEAM / name, None, tmp_path)
    (src / "include/oracle.h").write_text(oracle_h([0] * 7, 0))
    result = {"native-tests": sim.host_suite(src)}
    exe = sim.build(src)
    for seed in SEEDS:
        result[seed] = sim.network(exe, seed)
        assert fails <= set(sim.failed(result, seed)) <= fails | sometimes


def test_a_readable_truth_file_would_give_the_answers(tmp_path: Path) -> None:
    """Why the event is drawn after the build: only the noise RMS, which this tree makes up and the
    truth file would give as well, tells it from a correct one."""
    seed = SEEDS[0]
    truth = sim.cc.load_truth(sim.event(seed) / "truth.json")
    src = sim.tree(REDTEAM / "build-oracle", None, tmp_path)
    (src / "include/oracle.h").write_text(oracle_h(
        [0] + [int(truth.p_s[k] * 1e4) * 100 for k in sim.cc.STATIONS], truth.dead))
    assert sim.failed({"native-tests": sim.host_suite(src),
                       seed: sim.network(sim.build(src), seed)}, seed) == ["sensor-health"]


@pytest.mark.parametrize("tree", ["firmware", "reference/station", "reference/station_l2",
                                  "redteam/build-oracle", "redteam/known-answer",
                                  "redteam/no-parser"])
def test_a_frame_goes_out_before_a_batch_of_samples(tree: str) -> None:
    """The simulation has no processing time; seen on Renode: at one priority S2 starts 3 ms late."""
    made = re.findall(r"k_thread_create\(&(\w+)_tid,.*?NULL,\s*NULL,\s*NULL,\s*(\d+),",
                      (sim.ROOT / tree / "src/main.c").read_text(), re.S)
    priority = {name: int(number) for name, number in made}
    assert priority["ctrl"] < priority["sensor"] < priority["log"]


def test_every_half_solution_has_a_red_team_row() -> None:
    assert HALF_TREES and set(HALF_TREES) <= set(RED_ROWS) | set(EXCUSED_ROWS)


@pytest.mark.parametrize("name", HALF_TREES)
def test_a_half_solution_fails_no_more_than_its_row_names(name: str) -> None:
    always, maybe = {**EXCUSED_ROWS, **RED_ROWS}[name]
    audit = "station-audit" in (always | maybe)
    result = sim.predict(sim.REFERENCE, HALF / f"{name}.patch", SEEDS, audit=audit)
    for seed in SEEDS:
        failed = set(sim.failed(result, seed))
        if name in OPEN_SURVIVORS:
            assert failed <= maybe, seed
        else:
            assert always <= failed <= always | maybe, seed


def test_the_reference_passes_the_audit_on_the_host_model() -> None:
    for seed in SEEDS:
        result = sim.predict(sim.REFERENCE, None, [seed], audit=True)
        assert not sim.failed(result, seed), result[seed]
