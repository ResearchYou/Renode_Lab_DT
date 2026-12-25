"""The run of level 2: draw_run.py accepts only events that the specified solution passes."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

GEN = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(GEN), str(GEN.parent / "tools")]

import draw_run  # noqa: E402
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
        want = truth["stations"][name]["pd_true_cm"] * 1e4 * qg.z_pd_share()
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
