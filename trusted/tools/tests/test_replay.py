"""Replay of the specified STA/LTA detector on generator samples (task qn07)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

import replay  # noqa: E402


def test_evidence_12_sample_excursion_and_real_onset() -> None:
    # A short noise excursion (12 samples at or above 4.0) followed by a real onset.
    ratios = [1.0] * 2400
    for i in range(1000, 1012):
        ratios[i] = 6.0
    for i in range(1600, 1700):
        ratios[i] = 9.0

    short = replay.evidence_from_ratios(
        ratios, station=1, expected_index=1000, p_arrival_s=36.98, pick_t_us=9_750_000
    )
    assert short.trigger_index == 1000
    assert short.ratio == 6.0
    assert short.consecutive_samples == 12
    assert short.p_arrival_s == 36.98
    line = short.line()
    assert "S1" in line and "ratio_at_trigger=6.00" in line
    assert "consecutive_ge_4.0=12" in line and "p_arrival=36.980s" in line

    real = replay.evidence_from_ratios(ratios, station=1, expected_index=1599,
                                       p_arrival_s=36.98)
    assert real.trigger_index == 1600
    assert real.ratio == 9.0
    assert real.consecutive_samples == 100


def test_evidence_nearest_run_within_search_window() -> None:
    ratios = [1.0] * 600
    for i in range(200, 212):
        ratios[i] = 5.0
    ev = replay.evidence_from_ratios(ratios, station=2, expected_index=205)
    assert ev.trigger_index == 200 and ev.consecutive_samples == 12
    # A run far outside the search window is not reported as the trigger excursion.
    far = replay.evidence_from_ratios(ratios, station=2, expected_index=500)
    assert far.trigger_index == 500 and far.consecutive_samples == 0


def test_replay_pick_reads_generated_resd_trace(tmp_path: Path) -> None:
    from resd import write_acceleration

    rate = 100
    samples_ug = []
    x = 12345
    for k in range(20 * rate):
        t = k / rate
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        noise = ((x >> 16) % 2001 - 1000) / 1000.0  # +-1 mg background
        z = 0.2 * noise
        if t >= 12.0:
            z += 20.0 * math.sin(2.0 * math.pi * 3.0 * (t - 12.0))
        samples_ug.append((0, 0, int(round(z * 1000.0))))
    write_acceleration(tmp_path / "S1.resd", samples_ug)
    # pick time 12 s - 25 samples group delay = 11.75 s
    ev = replay.replay_pick(tmp_path, 1, 11_750_000, p_arrival_s=12.0)
    assert ev is not None
    assert ev.ratio >= 4.0
    assert ev.consecutive_samples > 30
    assert abs(ev.trigger_time_us / 1e6 - 12.0) < 0.3
    assert ev.p_arrival_s == 12.0