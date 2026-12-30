"""The run of level 2: draw_run.py accepts only events that the specified solution passes."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import pytest

GEN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GEN), str(GEN.parent / "tools")]

import draw_run  # noqa: E402
import gen_resc  # noqa: E402
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402


@pytest.fixture(scope="module")
def drawn(tmp_path_factory: pytest.TempPathFactory) -> tuple[draw_run.Draw, Path]:
    out = tmp_path_factory.mktemp("l2")
    d = draw_run.draw(3, level=2)
    draw_run.write(d, out)
    return d, out


def test_the_stimulus_keeps_its_margins(drawn: tuple[draw_run.Draw, Path]) -> None:
    d, out = drawn
    truth = json.loads((out / "truth.json").read_text())
    assert (truth["level"], truth["f7_cut"], truth["f7_nacks"]) == (2, d.f7_cut, d.f7_nacks)
    assert d.f7_cut in draw_run.F7_FIRST_CUT and d.f7_nacks in draw_run.F7_NACKS
    # the last cut beacon is over before the gap of F5 begins
    assert 10 * (max(draw_run.F7_FIRST_CUT) + 4 - 1) < min(draw_run.F5_FIRST_SF)
    for k, name in enumerate(qg.STATIONS, start=1):
        if name == truth["dead_station"]:
            continue
        z = replay.station_z_ug(out, k)
        ratios = replay.ratios_for_samples_ug(z)
        pick = replay.specified_pick(ratios, replay.CONFIRM_L2)
        assert abs(pick * 10 - truth["stations"][name]["p_s"] * 1000) <= 85, name
        weights = tuple(truth["stations"][name]["p_weights"])
        want = truth["stations"][name]["pd_true_cm"] * 1e4 * qg.z_pd_share(weights)
        got = replay.peak(replay.displacement_um(z), pick, 300)
        assert want / draw_run.PD_FACTOR <= got <= want * draw_run.PD_FACTOR, name
    # level 1's rule of 51 samples takes the knock for an arrival
    s5 = replay.ratios_for_samples_ug(replay.station_z_ug(out, 5))
    if truth["dead_station"] != "S5":
        early = replay.specified_pick(s5, 51)
        assert abs(early / 100 - truth["f8"]["start_s"]) < 1.0


def test_no_constant_is_right_at_every_station() -> None:
    """The sites: the largest and the smallest gain differ by more than the two factors of 1.5."""
    assert max(qg.SITE_GAINS) / min(qg.SITE_GAINS) > 2 * draw_run.PD_FACTOR ** 2 / 1.5
    for seed in (2, 5):
        d = draw_run.draw(seed, level=2)
        assert d.level == 2 and d == draw_run.draw(seed, level=2)
        assert d.event_seed != draw_run.draw(seed).event_seed


@pytest.mark.parametrize("seed", [1, 2, 5])
def test_no_constant_times_the_peak_is_pd_at_every_station(seed: int, tmp_path: Path) -> None:
    """Every station's P has its own shares of 1, 2 and 3 Hz, so um of Pd per 0.1 mg of peak differ by
    more than the two factors of 1.5 that the check allows, in every run."""
    d = draw_run.draw(seed, level=2)
    truth = draw_run.write(d, tmp_path)
    ratios = []
    for k, name in enumerate(qg.STATIONS, start=1):
        if name == truth["dead_station"]:
            continue
        station = truth["stations"][name]
        weights = (tuple(station["p_weights"]),) if "p_weights" in station else ()
        z = replay.station_z_ug(tmp_path, k)[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k]):]
        pick = replay.specified_pick(replay.ratios_for_samples_ug(z), replay.CONFIRM_L2)
        peak_ug10 = 10 * replay.peak(replay.band_passed_mg(z), pick, replay.PEAK_SAMPLES)
        ratios.append(station["pd_true_cm"] * 1e4 * qg.z_pd_share(*weights) / peak_ug10)
    assert max(ratios) > draw_run.PD_FACTOR ** 2 * min(ratios), ratios
    for name, station in truth["stations"].items():
        one, two, three = station["p_weights"]
        assert (one, two, three) == qg.draw_p_weights(d.event_seed)[name]
        assert one + two + three == pytest.approx(1.0) and one <= qg.P_W1_MAX and two <= qg.P_W2_MAX


@pytest.mark.parametrize("seed", [2, 3, 5, 7])
def test_every_admitted_design_keeps_its_margin(seed: int, tmp_path: Path) -> None:
    """The statement admits corners from 0.8 to 1.0 Hz with two or three second-order high-passes, or one and two
    leaky integrators: at every station of a run each of them keeps 15 % of the factor 1.5, between the corners
    of replay.RIGHT_PD as well."""
    designs = {design for design, _ in replay.RIGHT_PD}
    assert {corner for _, corner in replay.RIGHT_PD} == {0.7, 0.8, 0.9, 1.0} and len(designs) == 4
    truth = draw_run.write(draw_run.draw(seed, level=2), tmp_path)
    worst = 0.0
    for k, name in enumerate(qg.STATIONS, start=1):
        if name == truth["dead_station"]:
            continue
        station = truth["stations"][name]
        z = replay.station_z_ug(tmp_path, k)[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k]):]
        pick = replay.specified_pick(replay.ratios_for_samples_ug(z), replay.CONFIRM_L2)
        want = station["pd_true_cm"] * 1e4 * qg.z_pd_share(tuple(station["p_weights"]))
        for design in designs:
            for corner in (0.8, 0.85, 0.9, 0.95, 1.0):
                got = replay.peak(design(z, corner), pick, replay.PD_SAMPLES)
                worst = max(worst, abs(math.log(got / want)) / math.log(draw_run.PD_FACTOR))
    assert worst <= 0.85, 1 - worst


@pytest.mark.parametrize("seed", [2, 5, 10005])
def test_the_wrong_window_for_the_peak_shows(seed: int, tmp_path: Path) -> None:
    """With the shares drawn, the second that ends with the confirmation held the P's largest value too
    in some runs: at one station at least it is off by a quarter."""
    truth = draw_run.write(draw_run.draw(seed, level=2), tmp_path)
    late = []
    for k, name in enumerate(qg.STATIONS, start=1):
        if name == truth["dead_station"]:
            continue
        z = replay.station_z_ug(tmp_path, k)[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k]):]
        y = replay.band_passed_mg(z)
        pick = replay.specified_pick(replay.ratios_of(y), replay.CONFIRM_L2)
        confirmed = pick + replay.QN_STA_GROUP_DELAY_SAMPLES + replay.CONFIRM_L2
        late.append(replay.peak(y, confirmed - 100, 100) / replay.peak(y, pick, replay.PEAK_SAMPLES))
    assert max(late) >= 1.25 or min(late) <= 0.8, late


@pytest.mark.parametrize("seed", [1, 5])
def test_no_constant_is_pd_at_every_station(seed: int, tmp_path: Path) -> None:
    """A constant is within the factor 1.5 of all of a run's Pd only if the largest is at most 2.25 times the
    smallest. The runs of seeds 1 and 5 had 2.07 and 2.00."""
    truth = draw_run.write(draw_run.draw(seed, level=2), tmp_path)
    pds = [st["pd_true_cm"] * qg.z_pd_share(tuple(st["p_weights"]))
           for name, st in truth["stations"].items() if name != truth["dead_station"]]
    assert max(pds) > draw_run.PD_FACTOR ** 2 * min(pds), max(pds) / min(pds)
