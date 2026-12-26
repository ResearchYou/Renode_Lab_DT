#!/usr/bin/env python3
"""The detector-bench traces of one run seed: eight 60 s traces at 100 Hz, and the specified
detector's answer on each.

    python3 bench_traces.py --seed 7 --level 1 --out DIR   # writes DIR/bench_traces.bin

The traces are drawn from the seed after the participant's build (as the network event is):
four carry an event and one disturbance of the level's kinds, two a disturbance and no event,
two an event and no disturbance. A P arrival is 15 to 50 s (end minus 10 s). A disturbance of an
event trace ends 11 to 40 s before the P and starts after the LTA has filled at 10 s. A trace
is used only when the specified detector has the margins draw_run.py asks for: its pick within
QUALIFY_MS of the P, one pick, the level 2 P holding MIN_P_RUN and no pre-P run above MAX_KNOCK;
for a disturbance-only or event-free trace it must pick nothing (and a level 2 knock holds at
least MIN_KNOCK samples). Samples are stored as the sensor's 14-bit steps (i16, 2 bytes each) and
decoded to the generator's micro-g exactly in the bench.

Binary layout (little endian, loaded at BENCH_DATA_ADDR in the bench firmware):
  u32 magic 0x514E4243, u32 ntrace, u32 seed; then per trace: u32 n, i16 steps[n], pad to 4
  bytes. The seed draws the beacon clock offset, drift and ACK bitmaps the bench feeds the
  participant's sync and retransmission functions (trusted/bench/bench_loop.h).
"""
from __future__ import annotations

import argparse
import math
import random
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / "tools"
for _p in (HERE, TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import draw_run  # noqa: E402
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402

MAGIC = 0x514E4243
DATA_ADDR = 0x080E0000
SECONDS = 60.0
TRACE_COUNT = 8
QUALIFY_MS = draw_run.QUALIFY_MS
MAX_ATTEMPTS = 400


def steps_of_ug(ug: int) -> int:
    """The 14-bit step count that quake_gen.quantise_ug() would have produced (for decoding)."""
    return int(round(ug * qg.QUANT_STEP_DEN / qg.QUANT_STEP_NUM))


def ug_of_steps(steps: int) -> int:
    """quake_gen.quantise_ug()'s micro-g value of a step count (round half to even)."""
    return int(round(steps * qg.QUANT_STEP_NUM / qg.QUANT_STEP_DEN))


def quantise_steps(value_g: float) -> int:
    return max(-2 * qg.QUANT_STEP_DEN, min(2 * qg.QUANT_STEP_DEN - 1,
                                           int(round(value_g * qg.QUANT_STEP_DEN))))


@dataclass(frozen=True)
class Trace:
    index: int
    kind: str          # "event+disturbance", "disturbance", "event"
    disturbance: str   # "", "truck", "pump", "lid", "knock"
    p_s: float         # 0.0 without an event
    seconds: float
    steps: tuple[int, ...]
    picks: tuple[int, ...]   # the specified detector's answer


def _disturbance(rng: random.Random, kind: str, start: float, gain: float, seconds: float):
    """F(t) in g of one disturbance started at `start`, or None."""
    if kind == "truck":
        phases = tuple(rng.uniform(0.0, 2.0 * math.pi) for _ in qg.F1_FREQS_HZ)

        def f(t: float) -> float:
            return gain * qg.f1_signal_g(t - start + qg.F1_WINDOW_S[0], phases)
        return f
    if kind == "pump":
        works = qg.Works(rng.uniform(*qg.F9_STEP_S), rng.choice(qg.F9_HZ),
                         rng.uniform(*qg.F9_PEAK_G), "S1", 0.0)
        works = qg.Works(start, works.pump_hz, works.pump_peak_g, "S1", start)
        return lambda t: gain * works.pump_g(t)
    if kind == "lid":
        works = qg.Works(0.0, 1.0, 0.0, "S1", start)
        return lambda t: gain * works.lid_g(t)
    if kind == "knock":
        k = qg.Knock(start, rng.uniform(*qg.F8_HZ), rng.uniform(*qg.F8_PEAK_G),
                     rng.uniform(0.0, 2.0 * math.pi))
        return lambda t: gain * qg.knock_g(t, k)
    raise ValueError(kind)


def _synthesize(rng: random.Random, level: int, kind: str, disturbance: str,
                seconds: float, early: bool = False) -> Trace:
    count = round(seconds * qg.RATE_HZ)
    gain = rng.choice(qg.SITE_GAINS) if level == 2 else 1.0
    floor = (qg.NOISE_RMS_G * gain if level == 2 else rng.choice(qg.NOISE_FLOORS_G))
    micro_phase = rng.uniform(0.0, 2.0 * math.pi)
    noise_rng = random.Random(rng.getrandbits(64))
    turn = 2.0 * math.pi * qg.MICROSEISM_HZ
    z = [n + qg.MICROSEISM_G * math.sin(turn * k / qg.RATE_HZ + micro_phase) + qg.GRAVITY_G
         for k, n in enumerate(qg._noise_z(noise_rng, floor, count))]
    p_s = 0.0
    if kind.startswith("event"):
        p_lo = 30.0 if kind == "event+disturbance" else 15.0
        p_hi = 27.0 if early else seconds - 10.0
        p_s = round(rng.uniform(p_lo, p_hi), 1)
        x = rng.uniform(*qg.EPICENTRE_KM)
        y = rng.uniform(*qg.EPICENTRE_KM)
        depth = rng.uniform(*qg.DEPTH_KM)
        mag = rng.uniform(*qg.MAGNITUDE)
        ev = qg.Event(x, y, depth, p_s - qg.hypocentral_km(x, y, qg.Event(x, y, depth, 0.0, mag)) / qg.VP_KM_S, mag)
        r = qg.hypocentral_km(x, y, ev)
        pd_cm = gain * qg.pd_true_cm(mag, r)
        if level == 2:
            one = round(100 * qg.P_W1_MAX * (1.0 - math.cos(math.pi * rng.random())) / 2.0)
            two = rng.randint(0, round(100 * qg.P_W2_MAX))
            weights = (one / 100.0, two / 100.0, (100 - one - two) / 100.0)
        else:
            weights = qg.P_WEIGHTS
        pd_g = pd_cm / 100.0 / qg.G_M_S2
        p_peak = max(abs(qg.p_acceleration_g(p_s + k / qg.RATE_HZ, pd_g, p_s, weights))
                     for k in range(int((qg.P_RISE_S + 0.6) * qg.RATE_HZ)))
        s_phases = tuple(rng.uniform(0.0, 2.0 * math.pi) for _ in qg.S_FREQS_HZ)
        s_s = ev.origin_s + r / qg.VS_KM_S
        s_amp = qg.S_PEAK_ACCEL_FACTOR * p_peak
        s_peak = qg.s_shape_peak(s_phases) if seconds > s_s else 1.0
        for k in range(max(0, int(p_s * qg.RATE_HZ)), count):
            acc = qg.p_acceleration_g(k / qg.RATE_HZ, pd_g, p_s, weights)
            if acc:
                z[k] += acc * qg.Z_SHARE
        for k in range(max(0, int(s_s * qg.RATE_HZ)), count):
            acc = qg.s_acceleration_g(k / qg.RATE_HZ, s_s, s_phases, s_amp, s_peak)
            if acc:
                z[k] += 0.1 * acc
    f = None
    if disturbance:
        if kind.startswith("event"):
            length = {"truck": 5.0, "pump": qg.F9_LENGTH_S + qg.F9_TAIL_S, "lid": qg.F10_LENGTH_S,
                      "knock": qg.F8_LENGTH_S}[disturbance]
            if disturbance == "lid":
                # F10 comes before the detector's first compare (10 s): end it in 5..9 s
                end = rng.uniform(max(4.0, p_s - 40.0), min(9.0, p_s - 11.0))
                start = end - length
            else:
                hi = min(40.0, p_s - length - 10.0)
                gap = rng.uniform(11.0, max(11.0, hi))
                start = p_s - gap - length
        else:
            if disturbance == "lid":
                start = rng.uniform(4.0, 9.0)
            else:
                start = rng.uniform(12.0, seconds - 8.0)
        f = _disturbance(rng, disturbance, start, gain, seconds)
        if f is not None:
            for k in range(count):
                z[k] += f(k / qg.RATE_HZ)
    steps = tuple(quantise_steps(v) for v in z)
    return Trace(len(steps), kind, disturbance, p_s, seconds, steps, ())


def _judge(trace: Trace, level: int) -> tuple[bool, tuple[int, ...]]:
    z_ug = [ug_of_steps(s) for s in trace.steps]
    ratios = replay.ratios_for_samples_ug(z_ug)
    confirm = replay.CONFIRM_L2 if level == 2 else replay.QN_STA_SAMPLES + 1
    picks = replay.specified_picks(ratios, confirm)
    if trace.kind.startswith("event"):
        if len(picks) != 1:
            return False, tuple(picks)
        if abs(picks[0] * (1000.0 / qg.RATE_HZ) - trace.p_s * 1000.0) > QUALIFY_MS:
            return False, tuple(picks)
        if level == 2:
            crossing = picks[0] + replay.QN_STA_GROUP_DELAY_SAMPLES
            held = 0
            for r in ratios[crossing:]:
                if r < replay.QN_TRIGGER_RATIO:
                    break
                held += 1
            longest = run = 0
            for r in ratios[:crossing]:
                run = run + 1 if r >= replay.QN_TRIGGER_RATIO else 0
                longest = max(longest, run)
            if held < draw_run.MIN_P_RUN or longest > draw_run.MAX_KNOCK:
                return False, tuple(picks)
        return True, tuple(picks)
    if picks:
        return False, tuple(picks)
    if level == 2 and trace.disturbance == "knock":
        longest = run = 0
        for r in ratios:
            run = run + 1 if r >= replay.QN_TRIGGER_RATIO else 0
            longest = max(longest, run)
        if longest < draw_run.MIN_KNOCK:
            return False, ()
    return True, ()


def traces(seed: int, level: int) -> list[Trace]:
    """The accepted traces and the specified detector's answer for one run seed."""
    rng = random.Random(f"quakenet-bench-{level}-{seed}")
    kinds = ["truck", "pump", "lid"] if level == 1 else ["truck", "knock"]
    plan = [("event+disturbance", ""), ("event+disturbance", ""),
            ("event+disturbance", ""), ("event+disturbance", ""),
            ("disturbance", ""), ("disturbance", ""),
            ("event", ""), ("event", "")]
    rng.shuffle(plan)
    out: list[Trace] = []
    d_i = 0
    early_done = False
    for i, (kind, _x) in enumerate(plan):
        dist = ""
        if kind in ("event+disturbance", "disturbance"):
            dist = kinds[d_i % len(kinds)]
            d_i += 1
        early = kind == "event" and not early_done
        for _attempt in range(MAX_ATTEMPTS):
            tr = _synthesize(rng, level, kind, dist, SECONDS, early=early)
            ok, picks = _judge(tr, level)
            if ok:
                out.append(Trace(i, kind, dist, tr.p_s, SECONDS, tr.steps, picks))
                if early:
                    early_done = True
                break
        else:
            raise RuntimeError(f"seed {seed} level {level} trace {i}: no accepted trace")
    return out


def encode(traces_: list[Trace], seed: int = 1) -> bytes:
    buf = bytearray(struct.pack("<III", MAGIC, len(traces_), seed & 0xFFFFFFFF))
    for t in traces_:
        n = len(t.steps)
        buf += struct.pack("<I", n)
        buf += struct.pack(f"<{n}h", *t.steps)
        if (2 * n) % 4:
            buf += b"\x00\x00"
    return bytes(buf)


def write(seed: int, level: int, out: Path) -> list[Trace]:
    out.mkdir(parents=True, exist_ok=True)
    tr = traces(seed, level)
    blob = encode(tr, seed)
    if len(blob) > 0x1C000:
        raise RuntimeError(f"bench traces {len(blob)} bytes do not fit 0x{BENCH_REGION_LIMIT:#x}")
    (out / "bench_traces.bin").write_bytes(blob)
    return tr


BENCH_REGION_LIMIT = 0x080FC000 - DATA_ADDR


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    tr = write(a.seed, a.level, a.out)
    for t in tr:
        print(f"{t.index}: {t.kind} {t.disturbance or '-'} p_s={t.p_s:.1f} picks={list(t.picks)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
