"""The event of a graded run: draw_run.py accepts only events the specified detector passes."""

from __future__ import annotations

import random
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

SEEDS = (2, 7, 8)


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
    died = round(d.dead_from_s * qg.RATE_HZ)
    assert set(block.samples_ug[died:]) == {(0, 0, 1_000_000)} and truth["dead_from_s"] == d.dead_from_s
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


def test_the_truck_needs_the_band_pass() -> None:
    """F1 at S3: the specified detector stays quiet, one on the unfiltered Z would confirm."""
    for seed in range(4):
        rng = random.Random(seed)
        z = [s[2] for s in qg.station_stream("S3", qg.draw_event(rng), rng, 30.0)[0]]
        assert draw_run.replay.specified_pick(
            draw_run.replay.ratios_for_samples_ug(z)[:2900]) is None
        e = [(v / 1e3 - 1000.0) ** 2 for v in z]
        run = longest = 0
        for i in range(1000, 2900):
            high = sum(e[i - 49:i + 1]) / 50 >= 4.0 * sum(e[i - 999:i + 1]) / 1000
            run = run + 1 if high else 0
            longest = max(longest, run)
        assert longest > 100, seed


def test_a_pick_that_is_never_acknowledged_meets_a_heartbeat(
        draws: dict[int, draw_run.Draw]) -> None:
    assert draw_run.pick_meets_heartbeat(36.8) and not draw_run.pick_meets_heartbeat(36.0)
    for d in draws.values():
        ev = qg.draw_event(random.Random(d.event_seed))
        unacked = draw_run.never(d.pick_nacks, d.dead)
        assert any(sf % 10 == 0 for name in unacked
                   for sf in {int((qg.arrival_times(*qg.STATIONS[name], ev)[0] + x) / 0.2) + i
                              for x in draw_run.PICK_SENT_S for i in range(4)})


def test_no_constant_is_within_a_fifth_of_every_working_floor(
        draws: dict[int, draw_run.Draw], tmp_path: Path) -> None:
    for dead in qg.DEAD_CHOICES:
        for seed in range(40):
            floors = qg.draw_noise(random.Random(seed))
            assert sorted(floors.values()) == sorted(qg.NOISE_FLOORS_G)
            alive = [f for name, f in floors.items() if name != dead]
            assert 0.8 * max(alive) > 1.2 * min(alive)
    truth = draw_run.write(draws[SEEDS[2]], tmp_path)
    for name, st in truth["stations"].items():
        z = [s[2] for s in resd.read_acceleration(tmp_path / f"{name}.resd")[0].samples_ug]
        got = replay.deviation_rms_ug(z, 4400 if name == truth["dead_station"] else 2500, 500) / 1000.0
        assert abs(got - st["noise_mg"]) <= 0.1 * max(st["noise_mg"], 0.1), name


def test_every_run_draws_its_own_drifts(draws: dict[int, draw_run.Draw], tmp_path: Path) -> None:
    a, b = draws[SEEDS[0]], draws[SEEDS[1]]
    assert a.drift_ppm != b.drift_ppm
    for seed in range(300):
        drift = draw_run.draw_drift(random.Random(seed))
        assert set(drift) == set(qg.STATIONS)
        assert max(abs(v) for v in drift.values()) <= draw_run.DRIFT_MAX_PPM
        assert max(drift.values()) >= draw_run.DRIFT_FAST_PPM
    truth = draw_run.write(a, tmp_path)
    assert {name: st["drift_ppm"] for name, st in truth["stations"].items()} == a.drift_ppm
    # the clock model of a correct station takes the drift out; its sample times carry it
    assert draw_run.sample_net_s(2, 3999, 400) - draw_run.sample_net_s(2, 3999, -400) == pytest.approx(-0.032)


@pytest.mark.parametrize("level", [1, 2])
def test_a_seed_gives_the_same_truth_file_byte_for_byte(level: int, tmp_path: Path) -> None:
    files = []
    for name in ("a", "b"):
        (tmp_path / name).mkdir()
        draw_run.write(draw_run.draw(SEEDS[2], level=level), tmp_path / name)
        files.append((tmp_path / name / "truth.json").read_bytes())
    assert files[0] == files[1]


def test_the_lost_acks_are_drawn_for_every_station(draws: dict[int, draw_run.Draw], tmp_path: Path) -> None:
    assert draws[SEEDS[0]].pick_nacks != draws[SEEDS[1]].pick_nacks
    seen: dict[str, set[int]] = {name: set() for name in qg.STATIONS}
    for seed in range(300):
        nacks = draw_run.draw_nacks(random.Random(seed), "S2")
        assert draw_run.never(nacks, "S2")
        for name, n in nacks.items():
            seen[name].add(n)
    assert seen.pop("S4") == {1, 2, 3} and all(v == {0, 1, 2, 3} for v in seen.values())
    assert draw_run.write(draws[SEEDS[0]], tmp_path)["pick_nacks"] == draws[SEEDS[0]].pick_nacks


def test_a_sensor_dies_during_the_run(tmp_path: Path) -> None:
    """A station of three, at a drawn time: it measures noise until then, a flat line after, so status bit 0
    has to change in the right HEARTBEAT."""
    seen, times = set(), set()
    for seed in (1, 2, 3, 4, 7, 8):
        d = draw_run.draw(seed)
        seen.add(d.dead)
        times.add(d.dead_from_s)
        assert qg.DEATH_S[0] <= d.dead_from_s <= qg.DEATH_S[1], d
    assert len(qg.DEAD_CHOICES) > 2 and len(seen) > 2 and len(times) == 6, (seen, times)
    truth = draw_run.write(d, tmp_path)
    z = [s[2] for s in resd.read_acceleration(tmp_path / f"{d.dead}.resd")[0].samples_ug]
    died = round(truth["dead_from_s"] * 100)
    assert replay.deviation_rms_ug(z, died - 1, 500) > 400 and replay.deviation_rms_ug(z, died + 499, 500) == 0
    # the reference reports it, 5.25 s at most after, before the first P
    assert qg.DEATH_S[1] + 5.25 < 18.0 + 90.0 / 7.2 and truth["stations"][d.dead]["working"] is False


def test_an_event_whose_dying_station_would_pick_before_it_dies_is_refused() -> None:
    """Seed 10821's first event: S1's noise holds the ratio for 56 samples from 11.40 s and S1
    dies at 12.71 s. The draw must refuse it rather than let the station send a PICK from a
    sensor that no check of the run judges."""
    drift = {"S1": 130, "S2": -122, "S3": 271, "S4": -89, "S5": 482, "S6": 530}
    reason, errors, _longest = draw_run.judge_event(2725101804, "S1", 45.0, drift, ["S2"], 12.71)
    assert reason == "deadpick" and errors["S2"] < 75.0
    assert draw_run.draw(10821).event_seed != 2725101804


def test_level2_refuses_an_event_whose_dying_station_would_pick(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """The same rule at level 2 with its 140-sample confirmation."""
    import math

    d = draw_run.draw(10, level=2)  # an event that the draw takes
    event = (d.event_seed, d.dead, draw_run.RUN_SECONDS, d.drift_ppm,
             draw_run.never(d.pick_nacks, d.dead, d.f7_nacks), d.dead_from_s)
    burst = [int(round((20.0 if 12.0 <= k / 100.0 < 16.0 else 0.0)
                       * math.sin(2.0 * math.pi * 2.0 * k / 100.0) * 1000.0))
             for k in range(2120)]
    original = qg.station_stream

    def fake(name: str, ev: object, rng: object, seconds: float, dead: str = "S5",
             *args: object, **kwargs: object) -> tuple[list[tuple[int, int, int]], dict]:
        samples, facts = original(name, ev, rng, seconds, dead, *args, **kwargs)
        if name == dead and kwargs.get("dead_from", 0) > 0:
            return [(0, 0, z) for z in burst], facts
        return samples, facts

    assert draw_run.judge_event_l2(*event)[0] == ""
    monkeypatch.setattr(qg, "station_stream", fake)
    assert draw_run.judge_event_l2(*event)[0] == "deadpick"
