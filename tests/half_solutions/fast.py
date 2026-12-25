"""The same draws and verdicts in a fifth of the time, for the thousand draws of fly.py.

Three costs repeat: draw_run.py generates the noise of hundreds of refused events sample by sample,
replays the detector on it in Python, and check_core.py computes the RMS of the same samples again for every tree. Here numpy computes the noise from the
same Mersenne Twister state, C runs the detector, and the RMS is remembered per draw. X, Y and the PGA are left 0: no station here reads them and no check.
test_fly.py compares both with the originals."""

from __future__ import annotations

import atexit
import bisect
import ctypes
import functools
import math
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sim"))

import run_sim as sim  # noqa: E402

qg = sim.draw_run.qg
replay = sim.replay
ORIGINAL = {"station_stream": qg.station_stream, "station_z_ug": replay.station_z_ug,
            "deviation_rms_ug": replay.deviation_rms_ug, "band_passed_mg": replay.band_passed_mg,
            "ratios_of": replay.ratios_of, "judge_station": sim.draw_run.judge_station,
            "z_pd_share": qg.z_pd_share}


_DIR = tempfile.mkdtemp(prefix="qn-fast-")
atexit.register(shutil.rmtree, _DIR, True)
subprocess.run(["cc", "-O2", "-ffp-contract=off", "-shared", "-fPIC", "-o", f"{_DIR}/fast.so",
                str(Path(__file__).with_name("fast.c"))], check=True)
_C = ctypes.CDLL(f"{_DIR}/fast.so")


def _doubles(values: Any) -> ctypes.Array:
    return (ctypes.c_double * len(values))(*values)


def _bandpass() -> list[float]:
    w0 = 2.0 * math.pi * math.sqrt(1.0 * 10.0) / replay.QN_RATE_HZ
    alpha = math.sin(w0) / 2.0
    a0 = 1.0 + alpha
    return [alpha / a0, 0.0, -alpha / a0, -2.0 * math.cos(w0) / a0, (1.0 - alpha) / a0]


def band_passed_mg(samples_ug: list[int]) -> list[float]:
    c = _doubles(_bandpass())
    x = _doubles([z / 1000.0 for z in samples_ug])
    for _ in range(2):
        _C.biquad(c, x, x, len(x))
    return list(x)


def ratios_of(band_passed: list[float]) -> list[float]:
    y = _doubles(band_passed)
    _C.ratios(y, y, len(y))
    return list(y)


def gauss_z(seed: int, sigma: float, count: int) -> np.ndarray:
    """Every third value of random.Random(seed).gauss(0, sigma): x, y, z, x, ..."""
    state = random.Random(seed).getstate()[1]
    rs = np.random.RandomState()
    rs.set_state(("MT19937", np.array(state[:-1], dtype=np.uint32), state[-1]))
    u = rs.random_sample(2 * ((3 * count + 1) // 2)).reshape(-1, 2)
    angle, radius = u[:, 0] * (2.0 * math.pi), np.sqrt(-2.0 * np.log(1.0 - u[:, 1]))
    both = np.empty(len(u) * 2)
    both[0::2], both[1::2] = np.cos(angle) * radius, np.sin(angle) * radius
    return (0.0 + both * sigma)[2::3][:count]


def _s_wave(tau: np.ndarray, phases: list[float]) -> np.ndarray:
    after = tau - qg.S_ATTACK_S
    env = np.where(after < 0.0, tau / qg.S_ATTACK_S,
                   np.exp(-after / (qg.S_CODA_S / 3.0)) * (1.0 - after / qg.S_CODA_S))
    env[(tau <= 0.0) | (after >= qg.S_CODA_S)] = 0.0
    return env * sum(np.sin(2.0 * math.pi * f * tau + p) for f, p in zip(qg.S_FREQS_HZ, phases)) / len(phases)


def station_stream(name: str, ev: Any, rng: random.Random, seconds: float, dead: str = qg.DEFAULT_DEAD,
                   noise_g: float = qg.NOISE_RMS_G, knock: Any = None, gain: float = 1.0, works: Any = None,
                   z_only: bool = False, weights: tuple = qg.P_WEIGHTS, dead_from: float = 0.0) -> tuple[list, dict]:
    p_s, s_s = qg.arrival_times(*qg.STATIONS[name], ev)
    if name == dead and dead_from <= 0.0:
        return ORIGINAL["station_stream"](name, ev, rng, seconds, dead, noise_g, knock, gain, works, z_only,
                                          weights)
    pd_cm = gain * qg.pd_true_cm(ev.magnitude, qg.hypocentral_km(*qg.STATIONS[name], ev))
    s_phases = [rng.uniform(0.0, 2.0 * math.pi) for _ in qg.S_FREQS_HZ]
    f1 = tuple(rng.uniform(0.0, 2.0 * math.pi) for _ in qg.F1_FREQS_HZ)
    micro = rng.uniform(0.0, 2.0 * math.pi)
    count = round(seconds * qg.RATE_HZ)
    t = np.arange(count) / qg.RATE_HZ
    z = (gauss_z(rng.getrandbits(64), noise_g, count)
         + qg.MICROSEISM_G * np.sin(2.0 * math.pi * qg.MICROSEISM_HZ * t + micro) + qg.GRAVITY_G)
    pd_g = pd_cm / 100.0 / qg.G_M_S2
    for k in range(max(0, int(p_s * qg.RATE_HZ)), count):
        z[k] += qg.p_acceleration_g(k / qg.RATE_HZ, pd_g, p_s, weights) * qg.Z_SHARE
    if seconds > s_s:
        top = max(abs(qg.p_acceleration_g(p_s + k / qg.RATE_HZ, pd_g, p_s, weights))
                  for k in range(int((qg.P_RISE_S + 0.6) * qg.RATE_HZ)))
        peak = np.abs(_s_wave(np.arange(8000) / 1000.0, s_phases)).max()
        z += 0.1 * qg.S_PEAK_ACCEL_FACTOR * top * _s_wave(t - s_s, s_phases) / peak
    extra = works.at(name) if works is not None else None
    if name == qg.F1_STATION:
        for k in range(1400, min(count, 1901)):
            z[k] += gain * qg.f1_signal_g(k / qg.RATE_HZ, f1)
    if knock is not None and name == qg.F8_STATION:
        for k in range(1250, min(count, 1851)):
            z[k] += gain * qg.knock_g(k / qg.RATE_HZ, knock)
    if extra is not None:
        for k in range(min(count, 1600)):
            z[k] += extra(k / qg.RATE_HZ)
    steps = np.clip(np.rint(z * qg.QUANT_STEP_DEN), -2 * qg.QUANT_STEP_DEN, 2 * qg.QUANT_STEP_DEN - 1)
    ug = np.rint(steps * qg.QUANT_STEP_NUM / qg.QUANT_STEP_DEN).astype(int).tolist()
    if name == dead:  # it dies during the run
        first = min(count, round(dead_from * qg.RATE_HZ))
        ug[first:] = [qg.G_UG] * (count - first)
    return [(0, 0, v) for v in ug], {
        "p_s": p_s, "s_s": s_s, "pd_true_cm": pd_cm, "pga_g": 0.0, "stuck": name == dead,
        "hypocentral_km": qg.hypocentral_km(*qg.STATIONS[name], ev)}


def judge_station(station: int, z_ug: list[int], p_s: float, ppm: int) -> tuple[str, float, int, bool]:
    """draw_run.judge_station(), with its loops in C."""
    d, gen_resc = sim.draw_run, sim.gen_resc
    x = _doubles([z / 1000.0 for z in z_ug[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station]):]])
    n = len(x)
    c = _doubles(_bandpass())
    for _ in range(2):
        _C.biquad(c, x, x, n)
    _C.ratios(x, x, n)
    before = bisect.bisect_left(range(n), p_s, key=lambda k: d.sample_net_s(station, k, ppm))
    longest = ctypes.c_int()
    crossing = _C.first_run(x, n, replay.QN_STA_SAMPLES + 1, before, ctypes.byref(longest))
    if crossing < 0:
        return "accuracy", float("inf"), 0, False
    err_ms = (d.sample_net_s(station, crossing - replay.QN_STA_GROUP_DELAY_SAMPLES, ppm) - p_s) * 1000.0
    near = np.frombuffer(x) * replay.QN_TRIGGER_RATIO / d.NEAR_RATIO
    late = _C.first_run(near.ctypes.data_as(ctypes.c_void_p), n, replay.QN_STA_SAMPLES + 1, 0, ctypes.byref(ctypes.c_int()))
    fails = late < 0 or abs((d.sample_net_s(station, late - replay.QN_STA_GROUP_DELAY_SAMPLES, ppm) - p_s) * 1000.0) > d.NEAR_MS
    return ("accuracy" if abs(err_ms) > d.QUALIFY_MS else ""), err_ms, longest.value, fails


_memory: dict[tuple, Any] = {}


def forget() -> None:
    _memory.clear()


def _remember(key: tuple, make: Any) -> Any:
    if key not in _memory:
        _memory[key] = make()
    return _memory[key]


def install() -> None:
    """The memory holds one draw: forget() between two."""
    qg.station_stream = station_stream
    replay.station_z_ug = lambda where, k: _remember(("z", k), lambda: ORIGINAL["station_z_ug"](where, k))
    replay.deviation_rms_ug = lambda z, last, n: _remember(
        ("rms", id(z), last, n), lambda: ORIGINAL["deviation_rms_ug"](z, last, n))
    replay.band_passed_mg, replay.ratios_of = band_passed_mg, ratios_of
    sim.draw_run.judge_station = judge_station
    qg.z_pd_share = functools.lru_cache(maxsize=4096)(ORIGINAL["z_pd_share"])
