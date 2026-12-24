"""The event of a graded run: draw_run.py accepts only events the specified detector passes."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

GEN = Path(__file__).resolve().parents[1]
ROOT = GEN.parents[1]
sys.path[:0] = [str(GEN), str(GEN.parent / "tools")]

import draw_run  # noqa: E402
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402
import resd  # noqa: E402

SEEDS = (2, 3, 5)


@pytest.fixture(scope="module")
def draws() -> dict[int, draw_run.Draw]:
    return {seed: draw_run.draw(seed) for seed in SEEDS}


def test_a_seed_names_one_run_and_seeds_differ(draws: dict[int, draw_run.Draw]) -> None:
    assert draw_run.draw(SEEDS[0]) == draws[SEEDS[0]]
    assert len({d.event_seed for d in draws.values()}) == len(SEEDS)


def test_every_working_station_keeps_a_quarter_of_the_limit(
        draws: dict[int, draw_run.Draw]) -> None:
    for d in draws.values():
        assert d.dead in qg.DEAD_CHOICES and set(d.replay_err_ms) == set(qg.STATIONS) - {d.dead}
        assert max(abs(e) for e in d.replay_err_ms.values()) <= 0.75 * draw_run.PICK_LIMIT_MS


def test_every_run_offers_a_noise_excursion_to_refuse(draws: dict[int, draw_run.Draw]) -> None:
    for d in draws.values():
        assert draw_run.MIN_EXCURSION <= d.longest_excursion <= replay.QN_STA_SAMPLES


def test_the_longest_holdover_ends_in_a_heartbeat_superframe() -> None:
    for first in draw_run.F5_FIRST_SF:
        assert (first + draw_run.F5_SKIPS - 1) % 10 == 0
        # over before the earliest P: origin 18 s, 90 km at 7.2 km/s
        assert (first + draw_run.F5_SKIPS) * 0.2 + 2.0 < 18.0 + 90.0 / 7.2


def test_written_files_and_truth_agree(draws: dict[int, draw_run.Draw], tmp_path: Path) -> None:
    d = draws[SEEDS[1]]
    truth = draw_run.write(d, tmp_path)
    assert truth["dead_station"] == d.dead and not truth["stations"][d.dead]["working"]
    block = resd.read_acceleration(tmp_path / f"{d.dead}.resd")[0]
    assert set(block.samples_ug) == {(0, 0, 1_000_000)}
    assert truth["f5_origin_ms"] + 3000 == truth["f5_first_sf"] * 200


def test_replay_and_reference_detector_pick_the_same_sample(
        draws: dict[int, draw_run.Draw], tmp_path: Path) -> None:
    """draw_run judges with replay.py: it must be the detector of quakenet.c."""
    sys.path.insert(0, str(ROOT / "tests/margins"))
    import sweep  # noqa: PLC0415

    if not (ROOT / "reference/station").is_dir():
        pytest.skip("the reference is not in this tree")
    try:
        exe = sweep.build(ROOT / "reference/station", tmp_path)
    except (OSError, subprocess.CalledProcessError):
        pytest.skip("no host C compiler")
    draw_run.write(draws[SEEDS[0]], tmp_path)
    for name in qg.STATIONS:
        z = [s[2] for s in resd.read_acceleration(tmp_path / f"{name}.resd")[0].samples_ug]
        want = replay.specified_pick(replay.ratios_for_samples_ug(z))
        got = sweep.picks_of(exe, z)
        assert (got[0] if got else None) == want
