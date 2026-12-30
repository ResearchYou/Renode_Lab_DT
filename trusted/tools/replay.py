#!/usr/bin/env python3
"""Replay the specified QuakeNet STA/LTA detector on the generator's station samples.

Used by check_core.py to add evidence to a failing ``no-false-pick`` or ``pick-accuracy``
check (task qn07). The replay runs on the RESD files written by ``trusted/gen/quake_gen.py``
only; it never reads participant output. It repeats the reference detector exactly:

  - Z is converted to mg (micro-g / 1000), then passed through the two cascaded 1-10 Hz
    RBJ band-pass biquads from qn_detector_init();
  - STA is the mean of the last QN_STA_SAMPLES (50) squared samples, LTA the mean of the
    last QN_LTA_SAMPLES (1000); the ratio is compared only after 1000 samples and when
    lta > 1e-4 mg^2;
  - a pending trigger starts at the first sample with ratio >= QN_TRIGGER_RATIO (4.0)
    while armed; it is confirmed after the ratio stays at or above 4.0 through the next
    QN_STA_SAMPLES (50) samples (d.n - 1 - pending_n >= 50, 51 samples including the
    crossing); any sample below 4.0 before that clears pending;
  - the pick time is the first crossing minus QN_STA_GROUP_DELAY_SAMPLES (25) samples, so
    the trigger sample of a PICK at pick_t_us is at pick_t_us + 25 * 10 ms.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

_TRUSTED = Path(__file__).resolve().parent.parent
_GEN = _TRUSTED / "gen"
if str(_GEN) not in sys.path:
    sys.path.insert(0, str(_GEN))

from resd import read_acceleration  # noqa: E402

QN_RATE_HZ = 100
QN_STA_SAMPLES = 50
QN_LTA_SAMPLES = 1000
QN_TRIGGER_RATIO = 4.0
QN_REARM_RATIO = 1.5
# mg^2. No ratio below this mean square: once a dead sensor has emptied the window, the running sums hold their
# rounding residue only, and the ratio of two residues is anything. Noise is above 0.05.
QN_LTA_FLOOR = 1e-4
QN_STA_GROUP_DELAY_SAMPLES = 25
TRIGGER_DELAY_US = QN_STA_GROUP_DELAY_SAMPLES * (1_000_000 // QN_RATE_HZ)
# Level 2. The ratio of a 0.5 s burst stays at or above 4.0 for up to 105 samples, that of a P for 145
# or more: the reference confirms in between. The corner of its displacement's high-pass: the P has
# 1 to 3 Hz, and below that the twice integrated noise of a MEMS sensor is larger than the signal.
CONFIRM_L2 = 140
PD_CORNER_HZ = 0.8
PD_SAMPLES = 300
PEAK_SAMPLES = 100
G_M_S2 = 9.80665
SEARCH_SAMPLES = 100  # +-1 s around the PICK's trigger sample


@dataclass(frozen=True)
class ReplayEvidence:
    station: int
    trigger_index: int
    trigger_time_us: int
    ratio: float
    consecutive_samples: int
    p_arrival_s: float | None
    pick_t_us: int

    def line(self) -> str:
        p = "unknown" if self.p_arrival_s is None else f"{self.p_arrival_s:.3f}s"
        return (f"evidence: S{self.station} pick_t={self.pick_t_us / 1e6:.3f}s "
                f"trigger_t={self.trigger_time_us / 1e6:.3f}s "
                f"ratio_at_trigger={self.ratio:.2f} "
                f"consecutive_ge_4.0={self.consecutive_samples} samples "
                f"p_arrival={p}")


def band_passed_mg(samples_ug: list[int]) -> list[float]:
    """Z behind the two band-pass sections of qn_detector_init(), in mg."""
    f0 = math.sqrt(1.0 * 10.0)
    w0 = 2.0 * math.pi * f0 / QN_RATE_HZ
    alpha = math.sin(w0) / 2.0
    a0 = 1.0 + alpha
    b0 = alpha / a0
    b1 = 0.0
    b2 = -alpha / a0
    a1 = -2.0 * math.cos(w0) / a0
    a2 = (1.0 - alpha) / a0

    z1 = z2 = z1_2 = z2_2 = 0.0
    out: list[float] = []
    for z_ug in samples_ug:
        x = z_ug / 1000.0
        y = b0 * x + z1
        z1 = b1 * x - a1 * y + z2
        z2 = b2 * x - a2 * y
        y2 = b0 * y + z1_2
        z1_2 = b1 * y - a1 * y2 + z2_2
        z2_2 = b2 * y - a2 * y2
        out.append(y2)
    return out


def ratios_for_samples_ug(samples_ug: list[int]) -> list[float]:
    """Return the detector ratio at every sample index (0.0 before the LTA fills)."""
    return ratios_of(band_passed_mg(samples_ug))


def ratios_of(band_passed: list[float]) -> list[float]:
    sta_energy = [0.0] * QN_STA_SAMPLES
    lta_energy = [0.0] * QN_LTA_SAMPLES
    sta_head = lta_head = 0
    sta_sum = lta_sum = 0.0
    ratios: list[float] = []

    for k, y2 in enumerate(band_passed):
        e = y2 * y2
        sta_sum += e - sta_energy[sta_head]
        sta_energy[sta_head] = e
        sta_head = (sta_head + 1) % QN_STA_SAMPLES
        lta_sum += e - lta_energy[lta_head]
        lta_energy[lta_head] = e
        lta_head = (lta_head + 1) % QN_LTA_SAMPLES
        if k + 1 < QN_LTA_SAMPLES or lta_sum <= QN_LTA_FLOOR * QN_LTA_SAMPLES:
            ratios.append(0.0)
        else:
            ratios.append((sta_sum / QN_STA_SAMPLES) / (lta_sum / QN_LTA_SAMPLES))
    return ratios


def specified_pick(ratios: list[float], confirm: int = QN_STA_SAMPLES + 1) -> int | None:
    """Sample index of the specified detector's first PICK, or None.

    The rule of the statement of level 1 (TODO 3; level 2 leaves the number of samples to the
    participant, its reference confirms with CONFIRM_L2): the ratio reaches 4.0 at sample c and stays there for
    the next QN_STA_SAMPLES samples; the pick is c - QN_STA_GROUP_DELAY_SAMPLES."""
    run = 0
    for i, ratio in enumerate(ratios):
        run = run + 1 if ratio >= QN_TRIGGER_RATIO else 0
        if run == confirm:
            return i - confirm + 1 - QN_STA_GROUP_DELAY_SAMPLES
    return None


def specified_picks(ratios: list[float], confirm: int = QN_STA_SAMPLES + 1) -> list[int]:
    """Every pick the specified detector returns on one ratio trace (qn_detector_step's state
    machine: armed, pending confirmation, triggered until the ratio falls below 1.5)."""
    picks: list[int] = []
    armed, triggered, pending = True, False, False
    pending_n = 0
    for i, ratio in enumerate(ratios):
        if i < QN_LTA_SAMPLES - 1:
            continue
        if not triggered:
            if pending:
                if ratio < QN_TRIGGER_RATIO:
                    pending = False
                elif i - pending_n >= confirm - 1:
                    triggered = True
                    armed = False
                    pending = False
                    picks.append(pending_n - QN_STA_GROUP_DELAY_SAMPLES)
            elif armed and ratio >= QN_TRIGGER_RATIO:
                pending = True
                pending_n = i
        elif ratio < QN_REARM_RATIO:
            triggered = False
            armed = True
    return picks


def displacement_um(samples_ug: list[int], corner_hz: float = PD_CORNER_HZ) -> list[float]:
    """Vertical displacement: high-pass, integrate, high-pass, integrate, high-pass."""
    w0 = 2.0 * math.pi * corner_hz / QN_RATE_HZ
    alpha = math.sin(w0) * math.sqrt(0.5)
    a0 = 1.0 + alpha
    b0 = (1.0 + math.cos(w0)) / 2.0 / a0
    a1, a2 = -2.0 * math.cos(w0) / a0, (1.0 - alpha) / a0
    values = [z * G_M_S2 for z in samples_ug]  # ug -> um/s2
    for stage in range(3):
        z1 = z2 = total = 0.0
        for i, x in enumerate(values):
            if stage:
                total += x / QN_RATE_HZ
                x = total
            y = b0 * x + z1
            z1 = -2.0 * b0 * x - a1 * y + z2
            z2 = b0 * x - a2 * y
            values[i] = y
    return values


def displacement_leaky_um(samples_ug: list[int], corner_hz: float) -> list[float]:
    """Another right design of the same displacement: a fourth-order Butterworth high-pass on the
    acceleration, then two leaky integrators with the same corner. draw_run.py and the host suite ask
    both designs of every event, so that neither depends on the draw."""
    w0 = 2.0 * math.pi * corner_hz / QN_RATE_HZ
    values = [z * G_M_S2 for z in samples_ug]
    for q in (0.5 / math.cos(math.pi / 8), 0.5 / math.cos(3 * math.pi / 8)):
        alpha = math.sin(w0) / (2.0 * q)
        a0 = 1.0 + alpha
        b0 = (1.0 + math.cos(w0)) / 2.0 / a0
        a1, a2 = -2.0 * math.cos(w0) / a0, (1.0 - alpha) / a0
        z1 = z2 = 0.0
        for i, x in enumerate(values):
            y = b0 * x + z1
            z1 = -2.0 * b0 * x - a1 * y + z2
            z2 = b0 * x - a2 * y
            values[i] = y
    leak = math.exp(-w0)
    for _ in range(2):
        total = 0.0
        for i, x in enumerate(values):
            total = leak * total + x / QN_RATE_HZ
            values[i] = total
    return values


def displacement_two_um(samples_ug: list[int], corner_hz: float, leaky: bool = False) -> list[float]:
    """The least high-pass the statement of level 2 admits, fourth order in all: two second-order ones and
    plain integrations (where they stand in the chain changes nothing), or, ``leaky``, one and two leaky
    integrators with the same corner."""
    w0 = 2.0 * math.pi * corner_hz / QN_RATE_HZ
    alpha = math.sin(w0) * math.sqrt(0.5)
    a0 = 1.0 + alpha
    b0 = (1.0 + math.cos(w0)) / 2.0 / a0
    a1, a2 = -2.0 * math.cos(w0) / a0, (1.0 - alpha) / a0
    leak = math.exp(-w0) if leaky else 1.0
    values = [z * G_M_S2 for z in samples_ug]
    for stage in range(2):
        z1 = z2 = total = 0.0
        for i, x in enumerate(values):
            if stage == 0 or not leaky:
                y = b0 * x + z1
                z1 = -2.0 * b0 * x - a1 * y + z2
                z2 = b0 * x - a2 * y
                x = y
            total = leak * total + x / QN_RATE_HZ
            values[i] = total
    return values


def displacement_two_leaky_um(samples_ug: list[int], corner_hz: float) -> list[float]:
    return displacement_two_um(samples_ug, corner_hz, leaky=True)


# Every design and corner of Pd that each drawn run and each case of the host suite has to be fair to. The
# statement of level 2 admits 0.8 to 1.0 Hz and fourth to sixth order; the higher orders also stand 0.7 Hz.
# The ones that refuse most come first.
RIGHT_PD = (
    (displacement_two_um, 0.8), (displacement_two_leaky_um, 0.8), (displacement_two_um, 1.0),
    (displacement_two_leaky_um, 1.0), (displacement_two_um, 0.9), (displacement_two_leaky_um, 0.9),
    (displacement_um, 0.7), (displacement_leaky_um, 0.7), (displacement_um, 1.0), (displacement_leaky_um, 1.0),
    (displacement_um, 0.8), (displacement_leaky_um, 0.8), (displacement_um, 0.9), (displacement_leaky_um, 0.9),
)


def peak(values: list[float], first: int, count: int) -> float:
    return max(map(abs, values[max(0, first):max(0, first) + count]), default=0.0)


def evidence_from_ratios(ratios: list[float], station: int, expected_index: int,
                         period_us: int = 10_000, p_arrival_s: float | None = None,
                         pick_t_us: int | None = None) -> ReplayEvidence:
    """Locate the >= 4.0 excursion nearest ``expected_index`` and report its start run."""
    if not ratios:
        raise ValueError("empty ratio trace")
    expected_index = max(0, min(expected_index, len(ratios) - 1))
    runs: list[tuple[int, int]] = []
    start: int | None = None
    for i, r in enumerate(ratios):
        if r >= QN_TRIGGER_RATIO:
            if start is None:
                start = i
        elif start is not None:
            runs.append((start, i - 1))
            start = None
    if start is not None:
        runs.append((start, len(ratios) - 1))

    trigger = expected_index
    best = None
    for a, b in runs:
        dist = abs(a - expected_index)
        if dist <= SEARCH_SAMPLES and (best is None or dist < best[0]):
            best = (dist, a, b)
    if best is not None:
        trigger = best[1]
    consecutive = 0
    for i in range(trigger, len(ratios)):
        if ratios[i] >= QN_TRIGGER_RATIO:
            consecutive += 1
        else:
            break
    trigger_time_us = trigger * period_us
    if pick_t_us is None:
        pick_t_us = max(0, trigger_time_us - TRIGGER_DELAY_US)
    return ReplayEvidence(
        station=station,
        trigger_index=trigger,
        trigger_time_us=trigger_time_us,
        ratio=ratios[trigger],
        consecutive_samples=consecutive,
        p_arrival_s=p_arrival_s,
        pick_t_us=pick_t_us,
    )


def station_z_ug(samples_dir: str | Path, station: int) -> list[int] | None:
    """Z of the station's generated stream; index i is the ground motion at i * 10 ms."""
    path = Path(samples_dir) / f"S{station}.resd"
    if not path.is_file():
        return None
    blocks = read_acceleration(path)
    return [z for _x, _y, z in blocks[0].samples_ug] if blocks else None


def deviation_rms_ug(z_ug: list[int], last: int, window: int) -> float:
    """RMS about the mean of the ``window`` samples ending at index ``last``."""
    part = z_ug[max(0, last + 1 - window):last + 1]
    mean = sum(part) / len(part)
    return math.sqrt(sum((z - mean) ** 2 for z in part) / len(part))


def replay_pick(samples_dir: str | Path, station: int, pick_t_us: int,
                p_arrival_s: float | None = None) -> ReplayEvidence | None:
    """Replay the detector on generator samples around the PICK's trigger sample."""
    path = Path(samples_dir) / f"S{station}.resd"
    if not path.is_file():
        return None
    blocks = read_acceleration(path)
    if not blocks:
        return None
    block = blocks[0]
    period_us = max(1, block.period_ns // 1000)
    z_ug = [z for _x, _y, z in block.samples_ug]
    ratios = ratios_for_samples_ug(z_ug)
    expected_index = round((pick_t_us + TRIGGER_DELAY_US) / period_us)
    return evidence_from_ratios(ratios, station, expected_index, period_us=period_us,
                                p_arrival_s=p_arrival_s, pick_t_us=pick_t_us)
