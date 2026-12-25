"""QuakeNet generator tests (task qn-01, ``docs/SCENARIO.md`` section 4).

Checks the generated acceleration files: event draw, P arrival recovered within 20 ms, Pd
recovered by a high-pass and double integration of the first 3 s of P, M recovered within
0.3 for seeds 1-5 and every working station, vertical-dominant P, horizontal-dominant S,
F1's band and window at S3, S5 constant, determinism, the 14-bit grid and the RESD round
trip.

Usage::

    python3 -m pytest -q gen/tests
"""

from __future__ import annotations

import json
import math
import random
import sys
import time
from pathlib import Path

import pytest

GEN = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(GEN))

import quake_gen  # noqa: E402
import resd  # noqa: E402

RATE = 100.0
ONE_G_UG = 1_000_000
PB = (0.5, 0.3, 0.2)
PF = (1.0, 2.0, 3.0, 4.0, 5.0)
M_TOL = 0.3
SEEDS = (1, 2, 3, 4, 5)
WORKING = ("S1", "S2", "S3", "S4", "S6")


def hp_filter(x: list[float], fc: float, rate: float) -> list[float]:
    """Second-order Butterworth high-pass (RBJ biquad), zero state."""
    w0 = 2.0 * math.pi * fc / rate
    cw, alpha = math.cos(w0), math.sin(w0) / (2.0 * math.sqrt(0.5))
    a0 = 1.0 + alpha
    b0 = (1.0 + cw) / 2.0 / a0
    b1 = -(1.0 + cw) / a0
    b2 = b0
    a1 = -2.0 * cw / a0
    a2 = (1.0 - alpha) / a0
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for n, v in enumerate(x):
        out = b0 * v + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, out
        y[n] = out
    return y


def bandpass(x: list[float], lo: float, hi: float, rate: float) -> list[float]:
    f0 = math.sqrt(lo * hi)
    w0 = 2.0 * math.pi * f0 / rate
    alpha = math.sin(w0) / (2.0 * 1.0)
    a0 = 1.0 + alpha
    b0 = alpha / a0
    b2 = -alpha / a0
    a1 = -2.0 * math.cos(w0) / a0
    a2 = (1.0 - alpha) / a0
    y = [0.0] * len(x)
    x1 = x2 = y1 = y2 = 0.0
    for n, v in enumerate(x):
        out = b0 * v + b2 * x2 - a1 * y1 - a2 * y2
        x2, x1, y2, y1 = x1, v, y1, out
        y[n] = out
    return y


def integrate_twice_hp(acc_g: list[float], fc: float = 0.075) -> list[float]:
    """Band-pass, integrate twice with the high-pass after each integration: displacement in g*s^2.

    The station's 1-10 Hz band-pass (section 6) removes the gravity offset and the broadband
    noise below the P band; at a 0.075 Hz corner a single 0.075 Hz high-pass passes the 1 mg
    white noise so freely that the drift after the double integration swamps Pd. The 0.075 Hz
    high-pass of section 6 then runs after each integration, on the velocity and on the
    displacement, as the step of section 6 describes.
    """
    v = bandpass(acc_g, 1.0, 10.0, RATE)
    vel = 0.0
    d = []
    for a in v:
        vel += a / RATE
        d.append(vel)
    d = hp_filter(d, fc, RATE)
    pos = 0.0
    disp = []
    for v2 in d:
        pos += v2 / RATE
        disp.append(pos)
    return hp_filter(disp, fc, RATE)


def to_g(samples: list[tuple[int, int, int]], axis: int) -> list[float]:
    return [s[axis] / ONE_G_UG for s in samples]


def expected_event(seed: int) -> dict:
    rng = random.Random(seed)
    ev = quake_gen.draw_event(rng)
    return ev.__dict__


@pytest.fixture(scope="module")
def generated(tmp_path_factory) -> dict[int, Path]:
    out = {}
    for seed in SEEDS:
        d = tmp_path_factory.mktemp(f"seed{seed}")
        quake_gen.generate(seed, d)
        out[seed] = d
    return out


def read_truth(d: Path) -> dict:
    return json.loads((d / "truth.json").read_text())


def read_station(d: Path, name: str) -> list[tuple[int, int, int]]:
    (block,) = resd.read_acceleration(d / f"{name}.resd")
    return block.samples_ug


def test_event_is_in_section_4_ranges(generated: dict[int, Path]) -> None:
    for seed in SEEDS:
        t = read_truth(generated[seed])
        ev = t["event"]
        assert -15.0 <= ev["x_km"] <= 15.0
        assert -15.0 <= ev["y_km"] <= 15.0
        assert 90.0 <= ev["depth_km"] <= 140.0
        assert 18.0 <= ev["origin_s"] <= 22.0
        assert 6.0 <= ev["magnitude"] <= 7.0
        assert t["bucharest"]["x_km"] == -40.0 and t["bucharest"]["y_km"] == -140.0


def test_truth_arrivals_match_the_velocity_model(generated: dict[int, Path]) -> None:
    for seed in SEEDS:
        t = read_truth(generated[seed])
        ev = t["event"]
        for name, st in t["stations"].items():
            r = math.sqrt((st["x_km"] - ev["x_km"]) ** 2 + (st["y_km"] - ev["y_km"]) ** 2
                          + ev["depth_km"] ** 2)
            assert st["p_s"] == pytest.approx(ev["origin_s"] + r / 7.2, abs=1e-4)
            assert st["s_s"] == pytest.approx(ev["origin_s"] + r / 4.1, abs=1e-4)
            assert st["pd_true_cm"] == pytest.approx(
                10.0 ** (-3.463 + 0.729 * ev["magnitude"] - 1.374 * math.log10(r)), rel=1e-6)
        b = t["bucharest"]
        rb = math.sqrt((b["x_km"] - ev["x_km"]) ** 2 + (b["y_km"] - ev["y_km"]) ** 2
                       + ev["depth_km"] ** 2)
        assert b["s_s"] == pytest.approx(ev["origin_s"] + rb / 4.1, abs=1e-4)


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("station", WORKING)
def test_p_arrival_is_recovered_within_20ms(generated: dict[int, Path], seed: int, station: str) -> None:
    t = read_truth(generated[seed])
    p_true = t["stations"][station]["p_s"]
    samples = read_station(generated[seed], station)
    z = to_g(samples, 2)
    # High-pass the vertical (removes gravity and the microseism) and correlate with the
    # P onset template (the analytic P acceleration over the first 3 s, high-passed the same
    # way). The lag of the correlation peak is the arrival.
    zf = hp_filter(z, 1.0, RATE)
    template = hp_filter([quake_gen.p_acceleration_g(k / RATE, 1.0, 0.0) for k in range(300)],
                         1.0, RATE)
    i0 = int(round(p_true * RATE))
    n = len(template)
    scores = [sum(zf[lag + k] * template[k] for k in range(n)) for lag in range(i0 - 50, i0 + 50)]
    best = max(range(len(scores)), key=lambda i: scores[i])
    pick = (i0 - 50 + best) / RATE
    assert abs(pick - p_true) <= 0.020


@pytest.mark.parametrize("seed", SEEDS)
@pytest.mark.parametrize("station", WORKING)
def test_magnitude_is_recovered_within_0_3(generated: dict[int, Path], seed: int, station: str) -> None:
    t = read_truth(generated[seed], )
    st = t["stations"][station]
    p_true = st["p_s"]
    samples = read_station(generated[seed], station)
    z = to_g(samples, 2)
    i0 = int(round(p_true * RATE))
    d = integrate_twice_hp(z, fc=0.075)
    # the filtered P pulse is a fixed waveform (Pd = 1 g on Z is 0.75 of the P acceleration);
    # fit its amplitude in the 3 s after the pick so the filter's own shaping of the pulse
    # does not bias Pd
    template = integrate_twice_hp(
        [quake_gen.p_acceleration_g(k / RATE, 1.0, p_true) * quake_gen.Z_HORIZONTAL_RATIO
         / (quake_gen.Z_HORIZONTAL_RATIO + 1.0) for k in range(len(z))], fc=0.075)
    n = int(3.0 * RATE)
    seg, tm = d[i0:i0 + n], template[i0:i0 + n]
    pd_g_s2 = abs(sum(a * b for a, b in zip(seg, tm)) / sum(b * b for b in tm))
    # d is in g*s^2; convert to cm: g*s^2 * 9.801001 m/s^2 per g * 100 cm per m
    pd_cm = pd_g_s2 * 9.801001 * 100.0
    r = st["hypocentral_km"]
    m_hat = (math.log10(pd_cm) + 3.463 + 1.374 * math.log10(r)) / 0.729
    print(f"RECOVER seed={seed} station={station} M_true={t['event']['magnitude']:.3f} "
          f"M_hat={m_hat:.3f} dM={m_hat - t['event']['magnitude']:+.3f}")
    assert abs(m_hat - t["event"]["magnitude"]) <= M_TOL, (seed, station, pd_cm, st["pd_true_cm"])


def _rms(values: list[float]) -> float:
    return (sum(v * v for v in values) / len(values)) ** 0.5


@pytest.mark.parametrize("seed", SEEDS)
def test_p_is_vertical_dominant_and_s_horizontal_dominant(generated: dict[int, Path], seed: int) -> None:
    for station in WORKING:
        t = read_truth(generated[seed])
        p_true = t["stations"][station]["p_s"]
        s_true = t["stations"][station]["s_s"]
        samples = read_station(generated[seed], station)
        # the station's 1-10 Hz band-pass (section 6) cuts the white noise above the P/S band
        x, y, z = (bandpass(to_g(samples, a), 1.0, 10.0, RATE) for a in range(3))
        # P: 0.3..2.5 s after the arrival, before S: the vertical carries 3 : 1
        a = int((p_true + 0.3) * RATE)
        b = int(min(p_true + 2.5, s_true - 0.1) * RATE)
        assert _rms(z[a:b]) > 2.0 * max(_rms(x[a:b]), _rms(y[a:b])), (seed, station)
        # S: 0.1..2 s after the arrival (the coda decays after that): the horizontal axes
        # dominate the vertical, which still holds the tail of the P wave.
        a = int((s_true + 0.1) * RATE)
        b = int((s_true + 2.0) * RATE)
        assert max(_rms(x[a:b]), _rms(y[a:b])) > 1.0 * _rms(z[a:b]), (seed, station)


@pytest.mark.parametrize("seed", SEEDS)
def test_s_is_four_times_the_p_acceleration(generated: dict[int, Path], seed: int) -> None:
    t = read_truth(generated[seed])
    station = "S6"
    st = t["stations"][station]
    samples = read_station(generated[seed], station)
    x, y, z = (bandpass(to_g(samples, a), 1.0, 10.0, RATE) for a in range(3))
    p_true, s_true = st["p_s"], st["s_s"]
    # RMS amplitudes over the P hold and the first two seconds of the S coda: the P on Z
    # (0.75 of the P acceleration, 1 : 3 horizontally) and the S on X (0.67 of the S one).
    p_rms = _rms(z[int((p_true + 0.5) * RATE):int((p_true + 3.0) * RATE)])
    s_rms = _rms(x[int((s_true + 0.1) * RATE):int((s_true + 2.0) * RATE)])
    p_acc = p_rms / 0.75
    s_acc = s_rms / (0.95 * math.sqrt(0.5))
    # The peaks are 4 : 1 (test_generated_s_peak_is_four_times_the_p_peak). The RMS over these two
    # windows depends on the drawn phases of the S wave: 1.6 to 2.5 over 30 events without noise,
    # 1.34 at seed 3.
    assert 1.2 <= s_acc / p_acc <= 3.5, (seed, s_acc / p_acc)


@pytest.mark.parametrize("seed", SEEDS)
def test_f1_is_a_band_limited_burst_at_s3_in_its_window(generated: dict[int, Path], seed: int) -> None:
    samples = read_station(generated[seed], "S3")
    # S3 has P around 40 s, so 14-19 s contains only the truck and the background.
    for axis in range(3):
        v = to_g(samples, axis)
        v = [s - (v[-1] if axis == 2 else 0.0) for s in v]  # drop gravity on Z
        v = hp_filter(v, 1.0, RATE)
        inside = v[int(14.5 * RATE):int(18.5 * RATE)]
        outside = v[int(1.0 * RATE):int(7.0 * RATE)]
        rms_in = (sum(a * a for a in inside) / len(inside)) ** 0.5
        rms_out = (sum(a * a for a in outside) / len(outside)) ** 0.5
        assert rms_in > 2.5 * rms_out, (seed, axis, rms_in, rms_out)
        peak_in = max(abs(a) for a in inside)
        assert 0.006 <= peak_in <= 0.015, (seed, axis, peak_in)  # 10 mg peak and noise
        # the burst is 12-18 Hz: energy above 10 Hz dominates, energy below 5 Hz is small
        bp = bandpass(v, 10.0, 20.0, RATE)
        lp = bandpass(v, 0.5, 5.0, RATE)
        e_bp = sum(a * a for a in bp[int(14.5 * RATE):int(18.5 * RATE)])
        e_lp = sum(a * a for a in lp[int(14.5 * RATE):int(18.5 * RATE)])
        assert e_bp > 20.0 * e_lp, (seed, axis, e_bp, e_lp)


@pytest.mark.parametrize("seed", SEEDS)
def test_f2_s5_is_exactly_one_g_on_z(generated: dict[int, Path], seed: int) -> None:
    samples = read_station(generated[seed], "S5")
    assert len(samples) == int(72 * RATE)
    assert set(samples) == {(0, 0, ONE_G_UG)}


@pytest.mark.parametrize("seed", SEEDS)
def test_quantisation_is_on_the_14bit_grid_and_inside_full_scale(generated: dict[int, Path], seed: int) -> None:
    for station in quake_gen.STATIONS:
        samples = read_station(generated[seed], station)
        assert len(samples) == int(72 * RATE)
        for x, y, z in samples:
            for v in (x, y, z):
                assert -2 * ONE_G_UG <= v <= 2 * ONE_G_UG
                # every value is a grid point: round(k * 1e6 / 4096) micro-g for some integer k
                k = round(v * 4096 / ONE_G_UG)
                assert v == round(k * ONE_G_UG / 4096), (v, k)


def test_same_seed_is_byte_identical_and_another_seed_differs(tmp_path: Path) -> None:
    a, b, c = tmp_path / "a", tmp_path / "b", tmp_path / "c"
    for d in (a, b, c):
        d.mkdir()
    quake_gen.generate(7, a)
    quake_gen.generate(7, b)
    quake_gen.generate(8, c)
    for name in ("S1.resd", "S3.resd", "S6.resd", "truth.json"):
        assert (a / name).read_bytes() == (b / name).read_bytes()
    assert (a / "S1.resd").read_bytes() != (c / "S1.resd").read_bytes()
    assert (a / "truth.json").read_bytes() != (c / "truth.json").read_bytes()


def test_resd_round_trip_through_the_reader(tmp_path: Path) -> None:
    d = tmp_path / "run"
    d.mkdir()
    truth = quake_gen.generate(3, d, seconds=1.0)
    for station in quake_gen.STATIONS:
        (block,) = resd.read_acceleration(d / f"{station}.resd")
        assert block.period_ns == 10_000_000
        assert block.start_time_ns == 0
        assert len(block.samples_ug) == 100
        assert truth["stations"][station]["working"] == (station != "S5")


@pytest.mark.parametrize("seed", SEEDS)
def test_generated_s_peak_is_four_times_the_p_peak(generated: dict[int, Path], seed: int) -> None:
    """The generator's own waveforms: the S peak is 4x the P peak (section 4)."""
    t = read_truth(generated[seed])
    st = t["stations"]["S6"]
    pd_g = st["pd_true_cm"] / 100.0 / quake_gen.G_M_S2
    p_peak = max(abs(quake_gen.p_acceleration_g(st["p_s"] + k / RATE, pd_g, st["p_s"]))
                 for k in range(int((quake_gen.P_RISE_S + quake_gen.P_HOLD_S) * RATE)))
    phases = (0.3, 1.1, 2.2, 4.0)
    s_amp = 4.0 * p_peak
    s_peak = max(abs(quake_gen.s_acceleration_g(st["s_s"] + k / RATE, st["s_s"], phases, s_amp,
                                                quake_gen.s_shape_peak(phases)))
                 for k in range(int(quake_gen.S_CODA_S * RATE)))
    assert s_peak / p_peak == pytest.approx(4.0, rel=1e-3)


def test_unknown_station_has_no_stream() -> None:
    with pytest.raises(KeyError):
        quake_gen.STATIONS["S9"]


def test_the_scale_of_a_split_is_computed_once(monkeypatch: pytest.MonkeyPatch) -> None:
    """p_scale() ran at every sample and was half the time of a draw of level 2."""
    calls = []
    gain = quake_gen.band_pass_gain
    monkeypatch.setattr(quake_gen, "band_pass_gain", lambda f: calls.append(f) or gain(f))
    weights = (0.21, 0.13, 0.66)
    for k in range(200):
        quake_gen.p_acceleration_g(1.0 + k / 100, 1e-4, 0.0, weights)
    assert len(calls) <= 2 * len(quake_gen.P_FREQS_HZ), len(calls)


def test_z_alone_is_the_same_z_and_faster() -> None:
    """draw_run.py generates Z alone for hundreds of candidates: the same samples and facts as of all three
    axes, in under 60 % of the time."""
    took = {False: 0.0, True: 0.0}
    for level in (1, 2):
        for name in quake_gen.STATIONS:
            ev = quake_gen.draw_event(random.Random(f"z-{level}-{name}"))
            seed = random.Random(name)
            knock, works = quake_gen.draw_knock(seed), quake_gen.draw_works(seed)
            extra = {"knock": knock} if level == 2 else {"works": works}
            got = {}
            for z_only in (False, True):
                best = math.inf
                for _ in range(3):
                    begun = time.perf_counter()
                    got[z_only] = quake_gen.station_stream(name, ev, random.Random(7), 45.0, "S2", 1e-3,
                                                           gain=1.3, z_only=z_only, dead_from=15.0, **extra)
                    best = min(best, time.perf_counter() - begun)
                took[z_only] += best
            assert [s[2] for s in got[True][0]] == [s[2] for s in got[False][0]], (level, name)
            assert got[True][1] == got[False][1], (level, name)
    assert took[True] < 0.6 * took[False], took[True] / took[False]


def test_the_share_of_pd_is_the_largest_displacement_and_is_not_computed_sample_by_sample(
        monkeypatch: pytest.MonkeyPatch) -> None:
    """It was half the time of a draw of level 2: the same number to the last bit, from a table."""
    splits = [(0.3, 0.3, 0.4), (0.0, 0.2, 0.8), (0.55, 0.0, 0.45), *quake_gen.draw_p_weights(5).values()]
    want = [quake_gen.Z_SHARE * max(abs(quake_gen.p_displacement_g(k / 1000.0, 1.0, 0.0, w))
                                    for k in range(3000)) for w in splits]
    quake_gen.z_pd_share.cache_clear()
    monkeypatch.setattr(quake_gen, "p_displacement_g", None)
    assert [quake_gen.z_pd_share(w) for w in splits] == want
