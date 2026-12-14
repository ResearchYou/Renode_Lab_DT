"""Q2 RESD decoder tests: a known log, a skipped sample, a repeated sample, a byte wrap.

Timestamps use the plan's decoder (``k`` from ``t``) on a 100 Hz log of 1 g (``z=9801001``
micro-m/s^2, the quantised value); the wrapper cannot stall a line, so each mutation edits one
earlier timestamp instead.

Usage::

    python3 -m pytest -q tests
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import analyze  # noqa: E402

PERIOD_US = 10_000
RUN_END_US = 1_000_000
ONE_G_UMM = 9_801_001
BYTES = 256


def line(k: int, t_us: int) -> str:
    """One mode-1 line; the counter is folded into 8 bits so it wraps every 256 samples."""
    y = round((k % BYTES) * 4 * 9_801_001 / 1024)
    return f"A k={k} t={t_us} x=0 y={y} z={ONE_G_UMM}\n"


def run(length: int = 120, edits: dict[int, int] | None = None) -> str:
    """A whole fake mode-1 log, ``edits`` maps a line number to a replacement timestamp."""
    edits = edits or {}
    out = ["BOOT mode=1 t=2000\n"]
    for k in range(length):
        out.append(line(k, edits.get(k, 2000 + (k + 1) * PERIOD_US)))
    return "".join(out)


def decode(text: str) -> dict[str, list[int]]:
    """Run the plan's decoder over a log: ``k`` against the first line, no float division."""
    t0 = None
    out: dict[str, list[int]] = {"k": [], "t": [], "y": []}
    for kind, numbers in analyze.parse_log(text):
        if kind != "all":
            continue
        _, t_us, _, y_umm, _ = numbers
        t0 = t_us if t0 is None else t0
        out["t"].append(t_us)
        out["y"].append(y_umm)
        out["k"].append(analyze.sample_index(t_us, t0))
    return out


def skips(ks: list[int]) -> list[tuple[int, int]]:
    return [(a, b) for a, b in zip(ks, ks[1:]) if b > a + 1]


def repeats(ks: list[int]) -> list[int]:
    return [b for a, b in zip(ks, ks[1:]) if b == a]


def test_a_clean_log_loses_and_repeats_nothing() -> None:
    decoded = decode(run())
    assert not skips(decoded["k"])
    assert not repeats(decoded["k"])
    assert decoded["k"][0] == 0


def test_a_missing_line_skips_one_sample() -> None:
    """A sample that never arrives leaves a hole in the time series."""
    lines = [line(k, 2000 + (k + 1) * PERIOD_US) for k in range(100) if k != 40]
    assert skips(decode("".join(lines))["k"]) == [(39, 41)]


def test_a_duplicated_line_is_a_repeat() -> None:
    """A sample printed twice keeps its timestamp and shows up as the same number twice."""
    lines = [line(k, 2000 + (k + 1) * PERIOD_US) for k in range(100) for _ in (0, 1) if k == 40 or _ == 0]
    assert repeats(decode("".join(lines))["k"]) == [40]


def test_a_plus_180_ppm_slope_is_measured() -> None:
    """A receiver clock 180 ppm fast reaches 1 s after 0.99982 s: the fit must say about +180."""
    fast = [2000 + round((k + 1) * PERIOD_US * 1e6 / (1e6 - 180)) for k in range(400)]
    text = "".join(line(k, t) for k, t in enumerate(fast))
    pairs = [(k * PERIOD_US, t) for k, t in enumerate(fast)]
    fit = analyze.fit_pm(pairs)
    assert fit["ppm"] == pytest.approx(180, abs=1)
    assert fit["rms_residual_us"] is not None and fit["rms_residual_us"] < 0.5


def test_the_byte_counter_wraps_and_keeps_counting() -> None:
    decoded = decode(run(3 * BYTES))
    wrapped = [k for k, y in zip(decoded["k"][1:], decoded["y"][1:]) if y == 0]
    assert wrapped == [BYTES, 2 * BYTES]
    assert not skips(decoded["k"])


@pytest.mark.parametrize("length", [1, 2])
def test_short_logs_have_no_edges(length: int) -> None:
    decoded: dict[str, Any] = decode(run(length))
    assert not skips(decoded["k"])
    assert not repeats(decoded["k"])


def test_the_quantised_one_g_is_the_documented_value() -> None:
    """1000 mg truncates to 1024 steps of 0.9765625 mg: 1000 is not a whole step."""
    assert 1024 * 0.9765625 <= 1000 < 1025 * 0.9765625
    value = analyze.threshold_ug(1_000_000)
    assert analyze.quantized_match(float(value), 1_000_000)[0]
  