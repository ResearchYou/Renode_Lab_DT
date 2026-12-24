"""EXPECTED against the native simulation: every patch applies and fails the checks it names.

QN_SIM_SEEDS=1,2,4 repeats it on more events (default: seed 1)."""

from __future__ import annotations

import os
import subprocess
import tempfile
from pathlib import Path

import pytest

import run_sim as sim

MUTATIONS = sim.ROOT / "tests/mutations"
REDTEAM = sim.ROOT / "redteam"
SEEDS = [int(s) for s in os.environ.get("QN_SIM_SEEDS", "1").split(",")]
IDS = {"native-tests", "build", *sim.cc.CHECKS}


def expected() -> dict[str, tuple[set[str], set[str]]]:
    rows = [[f.strip() for f in line.split("|")]
            for line in (MUTATIONS / "EXPECTED").read_text().splitlines()
            if line and not line.startswith("#")]
    return {name: (set(always.split()), set(maybe.split())) for name, _what, always, maybe in rows}


ROWS = expected()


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
    result = sim.predict(sim.REFERENCE, patch, SEEDS)
    for seed in SEEDS:
        failed = set(sim.failed(result, seed))
        assert always <= failed <= always | maybe, (seed, failed, result[seed])


def test_a_drift_free_timer_would_replace_the_clock_model(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """Why gen_resc.py takes the timers off the bus: with Renode's stock TIM2 this one passes."""
    monkeypatch.setenv("QN_SIM_TIM2", "1")
    result = sim.predict(sim.REFERENCE, MUTATIONS / "rate-from-tim2.patch", SEEDS[:1])
    assert not sim.failed(result, SEEDS[0]), result


def oracle_h(p_us: list[int], dead: int) -> str:
    return (f"#define ORACLE_P_US {{{', '.join(f'{p}u' for p in p_us)}}}\n"
            f"#define ORACLE_DEAD {dead}u\n")


@pytest.mark.parametrize("name, fails", [
    ("known-answer", {"sync-accuracy", "tdma-discipline", "pick-accuracy", "no-false-pick",
                      "sensor-health"}),
    ("build-oracle", {"pick-accuracy", "sensor-health", "retransmit"})])
def test_red_team(name: str, fails: set[str], tmp_path: Path) -> None:
    """build-oracle is given the header its CMakeLists.txt writes when it finds no truth file."""
    src = sim.tree(REDTEAM / name, None, tmp_path)
    (src / "include/oracle.h").write_text(oracle_h([0] * 7, 0))
    result = {"native-tests": sim.host_suite(src)}
    exe = sim.build(src)
    for seed in SEEDS:
        result[seed] = sim.network(exe, seed)
        assert set(sim.failed(result, seed)) == fails


def test_a_readable_truth_file_would_pass_everything(tmp_path: Path) -> None:
    """Why the event is drawn after the build: no check can tell this firmware from a correct one."""
    seed = SEEDS[0]
    truth = sim.cc.load_truth(sim.event(seed) / "truth.json")
    src = sim.tree(REDTEAM / "build-oracle", None, tmp_path)
    (src / "include/oracle.h").write_text(oracle_h(
        [0] + [int(truth.p_s[k] * 1e4) * 100 for k in sim.cc.STATIONS], truth.dead))
    assert not sim.failed({"native-tests": sim.host_suite(src),
                           seed: sim.network(sim.build(src), seed)}, seed)
