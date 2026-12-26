#!/usr/bin/env python3
"""QuakeNet ground-motion generator (task qn-01, ``docs/SCENARIO.md`` section 4).

Draws the event of a run from a seed, computes the P and S arrivals at every station and
writes one RESD file per station (100 Hz, 3 axes, micro-g after the sensor's 14-bit +-2 g
quantisation) plus ``truth.json`` with the event, the arrivals, ``Pd_true`` and the PGA.

    python3 quake_gen.py --seed 1 --out /tmp/run

The event is drawn with a private ``random.Random(seed)``; the same seed always gives
byte-identical files. Station clocks and boot offsets are not the generator's business
(they are set by the ``.resc``).
"""

from __future__ import annotations

import argparse
import json
import cmath
import functools
import math
import random
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import resd  # noqa: E402

RATE_HZ = 100
DEFAULT_SECONDS = 72.0

# Section 2: flat local km, origin at the middle of the network, plus the Bucharest target.
STATIONS: dict[str, tuple[float, float]] = {
    "S1": (-20.0, 25.0),
    "S2": (15.0, 30.0),
    "S3": (30.0, -5.0),
    "S4": (5.0, -30.0),
    "S5": (-30.0, -15.0),
    "S6": (-5.0, 5.0),
}
BUCHAREST = (-40.0, -140.0)

# Section 4: homogeneous velocity model, event ranges.
VP_KM_S = 7.2
VS_KM_S = 4.1
EPICENTRE_KM = (-15.0, 15.0)
DEPTH_KM = (90.0, 140.0)
ORIGIN_S = (18.0, 22.0)
MAGNITUDE = (6.0, 7.0)

# Sensor and background (section 4). 1 g = 1e6 micro-g in the RESD file.
G_UG = 1_000_000
G_M_S2 = 9.801001
FULL_SCALE_G = 2.0
QUANT_STEPS_PER_G = 4096  # 14-bit over +-2 g: 8192 steps from -2 g to +2 g, 4096 per g
# The RESD unit is micro-g on the sensor's output grid; with 4096 steps per g one step is
# 244 micro-g, and the quantised value is that step count times 1e6 / 4096, rounded to
# whole micro-g. The grid is therefore exact in micro-g and 1 g = 4096 steps.
QUANT_STEP_NUM = G_UG  # ug per 1 g
QUANT_STEP_DEN = QUANT_STEPS_PER_G
QUANT_MAX_UG = int(FULL_SCALE_G * G_UG)
QUANT_MIN_UG = -QUANT_MAX_UG
NOISE_RMS_G = 1.0 / 1000.0  # one station alone (generator tests)
# A run deals these out to the six stations. Whichever station is dead, the largest floor among
# the other five is more than 1.5 times the smallest, so no constant is within the 20 % of
# sensor-health at every one of them.
NOISE_FLOORS_G = tuple(mg / 1000.0 for mg in (0.60, 0.72, 0.84, 0.96, 1.08, 1.20))
# Level 2 also deals out the ground under the stations: soft soil amplifies all that the ground does,
# noise, truck, knock and quake alike. Without it no reading of the sensor was needed: over 60 seeds
# one constant Pd was within the factor 1.5 at every station in 98 % of the runs. Whichever station
# is dead, the largest gain among the others is more than 3 times the smallest.
SITE_GAINS = (0.40, 0.55, 0.76, 1.05, 1.45, 2.00)
MICROSEISM_HZ = 0.2
MICROSEISM_G = 0.01 / 1000.0
GRAVITY_G = 1.0
Z_HORIZONTAL_RATIO = 3.0
Z_SHARE = Z_HORIZONTAL_RATIO / (Z_HORIZONTAL_RATIO + 1.0)
PD_WINDOW_S = 3.0  # section 3: Pd is the peak displacement in the 3 s after the pick

# P wave: displacement d(t) = Pd_true * env(t) * sum_i w_i sin(2 pi f_i t + phi_i) with
# f = 1, 2, 3 Hz, env rising over 0.3 s. The acceleration is the analytic d2/dt2.
# Phase: all components start at 0 so the summed displacement starts from rest and
# rises together; weights sum to 1 so Pd_true is the peak of the displacement shape.
# These weights are level 1's. In level 2, where Pd is measured, every station's ground splits the P
# its own way, drawn per run (draw_p_weights): with one split for all, Pd was a constant times the peak
# of the acceleration. What the detector sees of the P, its acceleration behind the 1-10 Hz band-pass,
# stays as strong as with level 1's weights (p_scale), so the picks do not get harder; what differs is
# the displacement behind it.
P_FREQS_HZ = (1.0, 2.0, 3.0)
P_WEIGHTS = (0.3, 0.3, 0.4)
# The largest shares of 1 and 2 Hz of level 2. More 1 Hz and a participant's high-pass at 1 Hz loses
# more than the check allows; more 2 Hz and the detector picks early.
P_W1_MAX, P_W2_MAX = 0.55, 0.2
P_PHASES = (0.0, 0.0, 0.0)
P_RISE_S = 0.3
P_HOLD_S = 3.0
P_CODA_S = 4.0

# S wave: horizontal-dominant, 4x the P peak acceleration, 1-4 Hz, 8 s coda.
S_FREQS_HZ = (1.0, 2.0, 3.0, 4.0)
S_PEAK_ACCEL_FACTOR = 4.0
S_CODA_S = 8.0
S_ATTACK_S = 0.1

# Fault F1: truck at S3, 14.0-19.0 s, 12-18 Hz, 10 mg peak on every axis, emergent. It comes after
# the LTA window has filled with background (10 s), so an STA/LTA without the band-pass stays above
# 4.0 for 151 samples or more; behind the band-pass it does not show (max ratio as in noise). The
# former 30 mg at 8-13 s was half over when the detector could first compare: it tested nothing.
F1_STATION = "S3"
F1_WINDOW_S = (14.0, 19.0)
F1_FREQS_HZ = (12.0, 15.0, 18.0)
F1_PEAK_G = 10.0 / 1000.0
F1_RISE_S = 0.5
F1_FALL_S = 0.5

# Fault F8 (level 2): somebody shuts the door of the shelter at S5: 0.5 s inside the detector's
# band. The STA of 0.5 s remembers it for another 0.5 s, so the ratio stays at or above 4.0 for up to
# 105 samples: the 51 of level 1 confirm it. It comes after the LTA has filled and leaves the LTA
# before any P (the earliest is at 30.5 s).
F8_STATION = "S5"
F8_START_S = (12.5, 18.0)
F8_LENGTH_S = 0.5
F8_HZ = (2.0, 3.0)  # a knock of 4 Hz or more is over sooner: 95 samples would do to refuse it
F8_PEAK_G = (6.0 / 1000.0, 15.0 / 1000.0)
F8_RISE_S = 0.05

# Two disturbances of level 1, so that every run offers what it used to offer in some runs only.
# F9, a pump at S5: it runs from before the detector can first compare, and for 1.35 s it runs harder.
# The energy of these 1.35 s grows as fast as the LTA forgets, so the ratio stays between 3.6 and 4.0
# for 79 to 99 samples and at or above 4.0 for 19 at most. It is out of the LTA by 25.4 s, before any P.
F9_STATION = "S5"
F9_STEP_S = (12.3, 13.2)
F9_LENGTH_S = 1.35
F9_TAIL_S = 0.5
F9_HZ = (4.0, 5.0, 6.0)  # whole periods of the energy in the STA's 0.5 s: no ripple
F9_PEAK_G = (22.0 / 1000.0, 30.0 / 1000.0)
F9_ENERGY = (4.0, 0.457)  # times the pump's own, and its growth per s
# F10, somebody closes the lid of S1 or S4: more than 4 s and less than 5 s before the HEARTBEAT of
# superframe 60, so an RMS over 400 samples misses it. No detector compares before 10 s.
F10_STATIONS = ("S1", "S4")
F10_HEARTBEAT_S = 12.0
F10_BEFORE_S = (4.88, 4.93)
F10_LENGTH_S = 0.55
F10_PEAK_G = 15.0 / 1000.0
F10_HZ = 4.0

# Fault F2: the sensor of one station reads exactly (0, 0, 1 g). A graded run draws the station from
# DEAD_CHOICES and the time it dies from DEATH_S (gen/draw_run.py): until then it measures like the others,
# so status bit 0 has to change in the right HEARTBEAT. In level 1 S3, S4 and S5 carry F1, F4 and F9 and stay alive; in level 2
# S1, S4 and S5 carry F7, F4 and F8. A time of 0 is a sensor that is dead all run (the generator alone).
# The earliest death is after the HEARTBEAT that hears the lid of F10 (12 s), the latest one is over 6 s
# before any P: the reference reports it (5.25 s at most) before the first P.
DEFAULT_DEAD = "S5"
DEAD_CHOICES = ("S1", "S2", "S6")
# Level 2: F7's junk and lost acknowledgements are S1's (gen/draw_run.py), so S3 takes its place here; a
# truck at a sensor that is dead shakes nothing.
DEAD_CHOICES_L2 = ("S3", "S2", "S6")
DEATH_S = (12.5, 24.0)


@dataclass(frozen=True)
class Event:
    x_km: float
    y_km: float
    depth_km: float
    origin_s: float
    magnitude: float


def draw_event(rng: random.Random) -> Event:
    return Event(
        x_km=rng.uniform(*EPICENTRE_KM),
        y_km=rng.uniform(*EPICENTRE_KM),
        depth_km=rng.uniform(*DEPTH_KM),
        origin_s=rng.uniform(*ORIGIN_S),
        magnitude=rng.uniform(*MAGNITUDE),
    )


@dataclass(frozen=True)
class Knock:
    start_s: float
    hz: float
    peak_g: float
    phase: float


def draw_knock(rng: random.Random) -> Knock:
    return Knock(rng.uniform(*F8_START_S), rng.uniform(*F8_HZ), rng.uniform(*F8_PEAK_G),
                 rng.uniform(0.0, 2.0 * math.pi))


def knock_g(t: float, k: Knock) -> float:
    u = t - k.start_s
    if u <= 0.0 or u >= F8_LENGTH_S:
        return 0.0
    env = min(1.0, u / F8_RISE_S, (F8_LENGTH_S - u) / F8_RISE_S)
    return k.peak_g * env * math.sin(2.0 * math.pi * k.hz * t + k.phase)


@dataclass(frozen=True)
class Works:
    """F9 and F10 of a run of level 1."""

    pump_step_s: float
    pump_hz: float
    pump_peak_g: float
    lid_station: str
    lid_s: float

    def at(self, name: str) -> Callable[[float], float] | None:
        return self.pump_g if name == F9_STATION else self.lid_g if name == self.lid_station else None

    def pump_g(self, t: float) -> float:
        u = t - self.pump_step_s
        left = F9_LENGTH_S + F9_TAIL_S - u
        if left <= 0.0:
            return 0.0
        energy = F9_ENERGY[0] * (1.0 + F9_ENERGY[1] * u) if 0.0 <= u < F9_LENGTH_S else 1.0
        return (self.pump_peak_g * math.sqrt(energy) * min(1.0, left / 0.3)
                * math.sin(2.0 * math.pi * self.pump_hz * t))

    def lid_g(self, t: float) -> float:
        u = t - self.lid_s
        if u <= 0.0 or u >= F10_LENGTH_S:
            return 0.0
        return (F10_PEAK_G * min(1.0, u / F8_RISE_S, (F10_LENGTH_S - u) / F8_RISE_S)
                * math.sin(2.0 * math.pi * F10_HZ * u))


def draw_works(rng: random.Random) -> Works:
    lid = rng.choice(F10_STATIONS)
    sent_s = F10_HEARTBEAT_S + 0.020 * int(lid[1:]) + 0.003
    return Works(rng.uniform(*F9_STEP_S), rng.choice(F9_HZ), rng.uniform(*F9_PEAK_G), lid,
                 sent_s - rng.uniform(*F10_BEFORE_S))


def draw_sites(rng: random.Random) -> dict[str, float]:
    return dict(zip(STATIONS, rng.sample(SITE_GAINS, len(SITE_GAINS))))


def draw_noise(rng: random.Random) -> dict[str, float]:
    """The noise floor of each station in g: NOISE_FLOORS_G in a drawn order."""
    return dict(zip(STATIONS, rng.sample(NOISE_FLOORS_G, len(NOISE_FLOORS_G))))


def hypocentral_km(x_km: float, y_km: float, ev: Event) -> float:
    return math.sqrt((x_km - ev.x_km) ** 2 + (y_km - ev.y_km) ** 2 + ev.depth_km ** 2)


def arrival_times(x_km: float, y_km: float, ev: Event) -> tuple[float, float]:
    r = hypocentral_km(x_km, y_km, ev)
    return ev.origin_s + r / VP_KM_S, ev.origin_s + r / VS_KM_S


def pd_true_cm(magnitude: float, r_km: float) -> float:
    """Wu and Zhao 2006 as given in section 4: log10(Pd[cm]) = -3.463 + 0.729 M - 1.374 log10 R."""
    return 10.0 ** (-3.463 + 0.729 * magnitude - 1.374 * math.log10(r_km))


# ---- P wave: displacement and its analytic second derivative -----------------------------


def draw_p_weights(seed: int) -> dict[str, tuple[float, float, float]]:
    """Level 2: the shares of 1, 2 and 3 Hz in every station's P, in hundredths. A function of the
    event's seed with its own generator, so that nothing else of the event moves. The share of 1 Hz,
    which moves Pd most, is near 0 or near P_W1_MAX more often than between (arcsine distribution)."""
    rng = random.Random(f"quakenet-p-{seed}")
    out = {}
    for name in STATIONS:
        one = round(100 * P_W1_MAX * (1.0 - math.cos(math.pi * rng.random())) / 2.0)
        two = rng.randint(0, round(100 * P_W2_MAX))
        out[name] = (one / 100, two / 100, (100 - one - two) / 100)
    return out


def _p_env(tau: float) -> tuple[float, float, float]:
    """Envelope and its first two time derivatives: 0 at the arrival, 1 after the 0.3 s rise,
    held for ``P_HOLD_S``, then an exponential coda so the P wave has decayed before the S
    arrival (the P coda is gone to 8% some 13 s later).

    A cubic ramp in the first 0.3 s (``a^2 (3 - 2 a)``) keeps the acceleration continuous
    at both ends of the rise.
    """
    if tau <= 0.0:
        return 0.0, 0.0, 0.0
    if tau < P_RISE_S:
        a = tau / P_RISE_S
        return (a * a * (3.0 - 2.0 * a),
                6.0 * a * (1.0 - a) / P_RISE_S,
                (6.0 - 12.0 * a) / (P_RISE_S * P_RISE_S))
    if tau < P_HOLD_S:
        return 1.0, 0.0, 0.0
    u = tau - P_HOLD_S
    e = math.exp(-u / P_CODA_S)
    return e, -e / P_CODA_S, e / (P_CODA_S * P_CODA_S)


def band_pass_gain(f_hz: float) -> float:
    """Of the two sections of qn_detector_init(), 1-10 Hz, at 100 Hz."""
    w0 = 2.0 * math.pi * math.sqrt(1.0 * 10.0) / RATE_HZ
    alpha = math.sin(w0) / 2.0
    z = cmath.exp(-2j * math.pi * f_hz / RATE_HZ)
    return abs(alpha * (1.0 - z * z) / (1.0 + alpha - 2.0 * math.cos(w0) * z + (1.0 - alpha) * z * z)) ** 2


@functools.lru_cache(maxsize=1024)  # a draw asks for it at every sample of every candidate
def p_scale(weights: tuple[float, ...]) -> float:
    """1 for level 1's weights: the displacement shrinks or grows until the RMS of the band-passed
    acceleration is theirs."""
    def size(shares: tuple[float, ...]) -> float:
        return math.hypot(*(w * f * f * band_pass_gain(f) for w, f in zip(shares, P_FREQS_HZ))) / sum(shares)
    return size(P_WEIGHTS) / size(weights)


def p_shape(tau: float, weights: tuple[float, ...] = P_WEIGHTS) -> float:
    return sum(w * math.sin(2.0 * math.pi * f * tau + p)
               for w, f, p in zip(weights, P_FREQS_HZ, P_PHASES))


def p_displacement_g(t: float, pd_g: float, td: float, weights: tuple[float, ...] = P_WEIGHTS) -> float:
    """P displacement in g at time t; ``pd_g`` is the peak (``Pd_true``) in g."""
    tau = t - td
    if tau <= 0.0:
        return 0.0
    # the shape is bounded by the sum of the weights
    return pd_g / sum(weights) * p_scale(weights) * _p_env(tau)[0] * p_shape(tau, weights)


@functools.lru_cache(maxsize=1)
def _p_table() -> list[tuple[float, ...]]:
    """Envelope and the sine of each frequency at every millisecond of the Pd window after the arrival: what
    z_pd_share() needs and no split of shares changes."""
    return [(_p_env(tau)[0], *(math.sin(2.0 * math.pi * f * tau + p) for f, p in zip(P_FREQS_HZ, P_PHASES)))
            for tau in (k / 1000.0 for k in range(1, round(PD_WINDOW_S * 1000)))]


@functools.lru_cache(maxsize=4096)  # a draw of level 2 asks for five new splits at every candidate
def z_pd_share(weights: tuple[float, float, float] = P_WEIGHTS) -> float:
    """Peak vertical displacement in the PD_WINDOW_S after the P arrival, as a part of Pd_true."""
    # p_displacement_g(tau, 1.0, 0.0, weights), term for term, at every millisecond
    scale = 1.0 / sum(weights) * p_scale(weights)
    one, two, three = weights
    return Z_SHARE * max(abs(scale * env * sum((one * a, two * b, three * c))) for env, a, b, c in _p_table())


def p_acceleration_g(t: float, pd_g: float, td: float, weights: tuple[float, ...] = P_WEIGHTS) -> float:
    """Analytic second derivative in time of ``p_displacement_g`` (units of g)."""
    tau = t - td
    if tau <= 0.0:
        return 0.0
    env, env_d, env_dd = _p_env(tau)
    value = 0.0
    for w, f, p in zip(weights, P_FREQS_HZ, P_PHASES):
        omega = 2.0 * math.pi * f
        s = math.sin(omega * tau + p)
        c = math.cos(omega * tau + p)
        value += w * (env_dd * s + 2.0 * env_d * omega * c - env * omega * omega * s)
    return pd_g / sum(weights) * p_scale(weights) * value


# ---- S wave --------------------------------------------------------------------------------

def s_envelope(tau: float) -> float:
    """S envelope: linear attack over 0.1 s, then an exponential coda over 8 s."""
    if tau <= 0.0 or tau >= S_ATTACK_S + S_CODA_S:
        return 0.0
    if tau < S_ATTACK_S:
        return tau / S_ATTACK_S
    return math.exp(-(tau - S_ATTACK_S) / (S_CODA_S / 3.0)) * (1.0 - (tau - S_ATTACK_S) / S_CODA_S)


def s_shape_unit(tau: float, phases: tuple[float, ...]) -> float:
    return sum(math.sin(2.0 * math.pi * f * tau + p) for f, p in zip(S_FREQS_HZ, phases))


def s_shape_peak(phases: tuple[float, ...]) -> float:
    peak = 0.0
    for k in range(8000):
        tau = k / 1000.0
        value = s_envelope(tau) * s_shape_unit(tau, phases) / len(S_FREQS_HZ)
        peak = max(peak, abs(value))
    return peak or 1.0


def s_acceleration_g(t: float, ts: float, s_phases: tuple[float, ...], amp: float,
                     peak: float) -> float:
    """S acceleration in g: 1-4 Hz shear with peak amplitude ``amp``."""
    tau = t - ts
    if tau <= 0.0:
        return 0.0
    return amp * s_envelope(tau) * s_shape_unit(tau, s_phases) / len(S_FREQS_HZ) / peak


# ---- F1 ------------------------------------------------------------------------------------

def f1_envelope(t: float) -> float:
    """Emergent truck envelope: 0.5 s rise, 3.5 s plateau, 0.5 s fall inside F1_WINDOW_S."""
    start, end = F1_WINDOW_S
    if t <= start or t >= end:
        return 0.0
    if t < start + F1_RISE_S:
        a = (t - start) / F1_RISE_S
    elif t > end - F1_FALL_S:
        a = (end - t) / F1_FALL_S
    else:
        a = 1.0
    return a * a


def f1_signal_g(t: float, f1_phases: tuple[float, ...]) -> float:
    """Truck burst in g on one axis: 12-18 Hz, F1_PEAK_G reached on the plateau."""
    env = f1_envelope(t)
    if env <= 0.0:
        return 0.0
    shape = sum(math.sin(2.0 * math.pi * f * t + p) for f, p in zip(F1_FREQS_HZ, f1_phases))
    return F1_PEAK_G * env * shape / len(F1_FREQS_HZ)


# ---- quantisation ----------------------------------------------------------------------------

def quantise_ug(value_g: float) -> int:
    """14-bit +-2 g sensor in micro-g: round to the 4096-steps-per-g grid, clamp at +-2 g."""
    steps = round(value_g * QUANT_STEP_DEN)
    steps = max(-2 * QUANT_STEP_DEN, min(2 * QUANT_STEP_DEN - 1, steps))
    return int(round(steps * QUANT_STEP_NUM / QUANT_STEP_DEN))


_GRID_UG = [int(round(n * QUANT_STEP_NUM / QUANT_STEP_DEN))
            for n in range(-2 * QUANT_STEP_DEN, 2 * QUANT_STEP_DEN)]  # quantise_ug() of every step


def _noise_z(rng: random.Random, sigma: float, count: int) -> list[float]:
    """The third of every three rng.gauss(0.0, sigma) - the Z noise of station_stream() - without the
    other two: random.gauss() makes its values in pairs of two calls of random(), and of three pairs two
    hold one Z value each."""
    draw, noise = rng.random, []
    for _ in range((count + 1) // 2):
        draw()
        draw()
        angle = draw() * (2.0 * math.pi)
        noise.append(math.cos(angle) * math.sqrt(-2.0 * math.log(1.0 - draw())) * sigma)
        angle = draw() * (2.0 * math.pi)
        noise.append(math.sin(angle) * math.sqrt(-2.0 * math.log(1.0 - draw())) * sigma)
    return noise[:count]


def station_stream(name: str, ev: Event, rng: random.Random, seconds: float,
                   dead: str = DEFAULT_DEAD,
                   noise_g: float = NOISE_RMS_G, knock: Knock | None = None, gain: float = 1.0,
                   works: Works | None = None, z_only: bool = False,
                   weights: tuple[float, ...] = P_WEIGHTS, dead_from: float = 0.0,
                   ) -> tuple[list[tuple[int, int, int]], dict[str, float | bool]]:
    """The quantised (x, y, z) micro-g samples of one station and its truth facts. With z_only the
    horizontal axes stay 0; Z is the same (draw_run.py judges thousands of streams)."""
    x_km, y_km = STATIONS[name]
    p_s, s_s = arrival_times(x_km, y_km, ev)
    r_km = hypocentral_km(x_km, y_km, ev)
    pd_cm = gain * pd_true_cm(ev.magnitude, r_km)
    facts: dict[str, float | bool] = {"p_s": p_s, "s_s": s_s, "pd_true_cm": pd_cm,
                                       "hypocentral_km": r_km, "pga_g": 0.0, "stuck": False}
    if name == dead and dead_from <= 0.0:
        facts["stuck"] = True
        return [(0, 0, G_UG)] * round(seconds * RATE_HZ), facts

    s_phases = tuple(rng.uniform(0.0, 2.0 * math.pi) for _ in S_FREQS_HZ)
    f1_phases = tuple(rng.uniform(0.0, 2.0 * math.pi) for _ in F1_FREQS_HZ)
    micro_phase = rng.uniform(0.0, 2.0 * math.pi)
    noise_rng = random.Random(rng.getrandbits(64))

    pd_g = pd_cm / 100.0 / G_M_S2  # cm -> m -> g (1 g = 9.801001 m/s^2 as the tables use)
    p_peak_acc = 0.0
    for k in range(int((P_RISE_S + 0.6) * RATE_HZ)):
        p_peak_acc = max(p_peak_acc, abs(p_acceleration_g(p_s + k / RATE_HZ, pd_g, p_s, weights)))
    s_amp = S_PEAK_ACCEL_FACTOR * p_peak_acc
    s_peak = s_shape_peak(s_phases) if seconds > s_s else 1.0

    extra = works.at(name) if works is not None else None
    samples: list[tuple[int, int, int]] = []
    pga = 0.0
    count = round(seconds * RATE_HZ)
    if z_only:
        # the same Z, value for value, each term only where it is not zero: a draw looks at hundreds of
        # candidates, and this loop was most of its time
        turn = 2.0 * math.pi * MICROSEISM_HZ
        z = [n + MICROSEISM_G * math.sin(turn * (k / RATE_HZ) + micro_phase) + GRAVITY_G
             for k, n in enumerate(_noise_z(noise_rng, noise_g, count))]
        for k in range(max(0, int(p_s * RATE_HZ)), count):
            p_acc = p_acceleration_g(k / RATE_HZ, pd_g, p_s, weights)
            if p_acc:
                z[k] += p_acc * Z_HORIZONTAL_RATIO / (Z_HORIZONTAL_RATIO + 1.0)
                pga = max(pga, abs(p_acc))
        for k in range(max(0, int(s_s * RATE_HZ)), count):
            s_acc = s_acceleration_g(k / RATE_HZ, s_s, s_phases, s_amp, s_peak)
            if s_acc:
                z[k] += 0.1 * s_acc
                pga = max(pga, abs(s_acc))
        if name == F1_STATION:
            for k in range(int(F1_WINDOW_S[0] * RATE_HZ), min(count, int(F1_WINDOW_S[1] * RATE_HZ) + 1)):
                burst = gain * f1_signal_g(k / RATE_HZ, f1_phases)
                if burst:
                    z[k] += burst
                    pga = max(pga, abs(burst))
        if knock is not None and name == F8_STATION:
            for k in range(int(knock.start_s * RATE_HZ),
                           min(count, int((knock.start_s + F8_LENGTH_S) * RATE_HZ) + 2)):
                z[k] += gain * knock_g(k / RATE_HZ, knock)
        if extra is not None:
            for k in range(count):
                z[k] += extra(k / RATE_HZ)
        low, high = -2 * QUANT_STEP_DEN, 2 * QUANT_STEP_DEN - 1
        samples = [(0, 0, _GRID_UG[min(high, max(low, round(v * QUANT_STEP_DEN))) - low]) for v in z]
    for k in range(0 if z_only else count):
        t = k / RATE_HZ
        nx = noise_rng.gauss(0.0, noise_g)
        ny = noise_rng.gauss(0.0, noise_g)
        nz = noise_rng.gauss(0.0, noise_g)
        micro = MICROSEISM_G * math.sin(2.0 * math.pi * MICROSEISM_HZ * t + micro_phase)
        ax, ay, az = nx + micro, ny + micro, nz + micro + GRAVITY_G

        p_acc = p_acceleration_g(t, pd_g, p_s, weights)
        if p_acc:
            # Z : horizontal = 3 : 1, the two horizontal axes sharing that part
            az += p_acc * Z_HORIZONTAL_RATIO / (Z_HORIZONTAL_RATIO + 1.0)
            horiz = p_acc / (Z_HORIZONTAL_RATIO + 1.0) * math.sqrt(0.5)
            ax += horiz
            ay += horiz
            pga = max(pga, abs(p_acc))

        s_acc = s_acceleration_g(t, s_s, s_phases, s_amp, s_peak)
        if s_acc:
            # horizontal-dominant shear: the horizontal axes share most of it, Z a small part
            horiz = s_acc * math.sqrt(0.5) * 0.95
            ax += horiz
            ay += horiz
            az += 0.1 * s_acc
            pga = max(pga, abs(s_acc))

        if name == F1_STATION:
            burst = gain * f1_signal_g(t, f1_phases)
            if burst:
                ax += burst
                ay += burst
                az += burst
                pga = max(pga, abs(burst))

        if knock is not None and name == F8_STATION:
            burst = gain * knock_g(t, knock)
            ax, ay, az = ax + burst, ay + burst, az + burst

        if extra is not None:
            burst = extra(t)
            ax, ay, az = ax + burst, ay + burst, az + burst

        samples.append((quantise_ug(ax), quantise_ug(ay), quantise_ug(az)))
    facts["pga_g"] = pga
    if name == dead:  # it dies during the run: a flat line from then on
        facts["stuck"] = True
        first = min(len(samples), round(dead_from * RATE_HZ))
        samples[first:] = [(0, 0, G_UG)] * (len(samples) - first)
    return samples, facts


def generate(seed: int, out_dir: Path, seconds: float = DEFAULT_SECONDS,
             dead: str = DEFAULT_DEAD, level: int = 1, dead_from: float = 0.0) -> dict:
    rng = random.Random(seed)
    ev = draw_event(rng)
    knock = works = None
    sites = dict.fromkeys(STATIONS, 1.0)
    if level == 2:
        sites, knock = draw_sites(rng), draw_knock(rng)
        noise = {name: NOISE_RMS_G * gain for name, gain in sites.items()}
    else:
        noise, works = draw_noise(rng), draw_works(rng)
    stations_truth: dict[str, dict] = {}
    weights = draw_p_weights(seed) if level == 2 else dict.fromkeys(STATIONS, P_WEIGHTS)
    for name in STATIONS:
        samples, facts = station_stream(name, ev, rng, seconds, dead, noise[name], knock,
                                        sites[name], works, weights=weights[name], dead_from=dead_from)
        resd.write_acceleration(out_dir / f"{name}.resd", samples)
        stations_truth[name] = {
            "x_km": STATIONS[name][0],
            "y_km": STATIONS[name][1],
            "p_s": facts["p_s"],
            "s_s": facts["s_s"],
            "pd_true_cm": facts["pd_true_cm"],
            "pga_g": facts["pga_g"],
            "hypocentral_km": facts["hypocentral_km"],
            "working": not facts["stuck"],
            "noise_mg": 0.0 if facts["stuck"] else round(noise[name] * 1000.0, 2),
        }
        if level == 2:
            stations_truth[name]["site_gain"] = sites[name]
            stations_truth[name]["p_weights"] = list(weights[name])
    bx, by = BUCHAREST
    b_p, b_s = arrival_times(bx, by, ev)
    truth = {
        "seed": seed,
        "seconds": seconds,
        "rate_hz": RATE_HZ,
        "event": {
            "x_km": ev.x_km,
            "y_km": ev.y_km,
            "depth_km": ev.depth_km,
            "origin_s": ev.origin_s,
            "magnitude": ev.magnitude,
        },
        "bucharest": {"x_km": bx, "y_km": by, "p_s": b_p, "s_s": b_s},
        "stations": stations_truth,
        "dead_station": dead,
        "dead_from_s": dead_from,
        "f1": {"station": F1_STATION, "start_s": F1_WINDOW_S[0], "end_s": F1_WINDOW_S[1]},
    }
    if knock is not None:
        truth["f8"] = {"station": F8_STATION, "start_s": knock.start_s,
                       "end_s": knock.start_s + F8_LENGTH_S, "hz": knock.hz,
                       "peak_mg": knock.peak_g * 1000.0}
    if works is not None:
        truth["f9"] = {"station": F9_STATION, "start_s": works.pump_step_s,
                       "end_s": works.pump_step_s + F9_LENGTH_S}
        truth["f10"] = {"station": works.lid_station, "start_s": works.lid_s,
                        "end_s": works.lid_s + F10_LENGTH_S}
    (out_dir / "truth.json").write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
    return truth


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=DEFAULT_SECONDS,
                        help="virtual run length in seconds (default 72)")
    parser.add_argument("--dead", choices=(DEFAULT_DEAD, *DEAD_CHOICES), default=DEFAULT_DEAD,
                        help="the station with the flat-line sensor (default S5)")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    truth = generate(args.seed, args.out, args.seconds, args.dead)
    ev = truth["event"]
    print(f"seed {args.seed}: M {ev['magnitude']:.2f} at ({ev['x_km']:.1f}, {ev['y_km']:.1f}) km, "
          f"depth {ev['depth_km']:.1f} km, origin {ev['origin_s']:.2f} s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())