#!/usr/bin/env python3
"""Offline numbers behind garavoce/SPEC.md: the signal, the ideal chain and fixed-point variants.

    python3 sim.py [SEEDS]      (needs numpy and gcc: the two recursive loops are C)

Every variant is integer-exact where the firmware would be. The table this prints is the
source of the failure rates in SPEC.md section 3 and of the numeric rows of section 6.
"""
import ctypes
import os
import subprocess
import sys
import tempfile

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np  # noqa: E402

FS, N, TAPS = 16000, 128, 63
NOTCHES = [(50.0, 20.0), (150.0, 30.0), (250.0, 40.0)]  # centre and -3 dB width, Hz
NOISE_LIMIT, HUM_LIMIT, WHINE_LIMIT, RAMP_LIMIT = -80.0, -45.0, -45.0, -55.0  # dBFS, 0 dBFS = rms 32768
# segments in blocks of 128 samples (8 ms): name -> (first, last)
SEG = {"speech": (125, 500), "silence": (500, 750), "loud": (750, 1000), "quiet": (1000, 1500)}
BLOCKS = 1500

LOOPS = """
#include <stdint.h>
void ideal(double *v, long n, double b0, double b1, double a2) {
    double s1 = 0, s2 = 0;
    for (long i = 0; i < n; i++) {
        double o = b0 * v[i] + s1;
        s1 = b1 * v[i] - b1 * o + s2; s2 = b0 * v[i] - a2 * o; v[i] = o;
    }
}
void fixed(int64_t *v, long n, int64_t b0, int64_t b1, int64_t a2, int cbits, int fbits, int sat) {
    int64_t x1 = 0, x2 = 0, y1 = 0, y2 = 0, one = 1;
    for (long i = 0; i < n; i++) {
        int64_t y = ((b0 * (v[i] + x2) + b1 * x1) * (one << fbits) - b1 * y1 - a2 * y2
                     + (one << (cbits - 1))) >> cbits;
        int64_t o = (y + ((one << fbits) >> 1)) >> fbits;
        x2 = x1; x1 = v[i]; y2 = y1; y1 = y;
        if (sat) o = o > 32767 ? 32767 : o < -32768 ? -32768 : o;
        v[i] = o;
    }
}
"""


def _load():
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(["gcc", "-O2", "-shared", "-fPIC", "-xc", "-", "-o", d + "/loops.so"],
                       input=LOOPS.encode(), check=True)
        return ctypes.CDLL(d + "/loops.so")


C = _load()


def db(x):
    return 20 * np.log10(max(float(np.sqrt(np.mean(np.square(x)))), 1e-9) / 32768)


def fir_q15():
    n = np.arange(TAPS) - (TAPS - 1) / 2
    h = 2 * 4200 / FS * np.sinc(2 * 4200 / FS * n) * np.kaiser(TAPS, 6.0)
    return np.round(h / h.sum() * 32768).astype(np.int64)


def notch(f0, bw):
    t, c = np.tan(np.pi * bw / FS), np.cos(2 * np.pi * f0 / FS)
    b0 = 1 / (1 + t)
    return b0, -2 * c * b0, (1 - t) / (1 + t)  # b = b0, b1, b0; a = 1, b1, a2


def stimulus(seed, hum=True):
    r = np.random.default_rng(seed)
    n = np.arange(BLOCKS * N)
    t = n / FS
    p = {"grid": r.uniform(-0.2, 0.2) + 50, "whine": r.uniform(5000, 7000), "square": r.uniform(700, 1100)}
    talk = np.zeros(len(n))  # speech stand-in: noise in 300-3400 Hz with a 4 Hz syllable envelope
    spec = np.fft.rfft(r.standard_normal(len(n)))
    f = np.fft.rfftfreq(len(n), 1 / FS)
    spec[(f < 300) | (f > 3400)] = 0
    talk = np.fft.irfft(spec, len(n))
    talk *= (0.6 + 0.4 * np.sin(2 * np.pi * 4 * t + r.uniform(0, 6.28)))
    talk /= np.sqrt(np.mean(talk ** 2))
    x = np.zeros(len(n))
    pieces = {}
    for name, (a, b) in SEG.items():
        s = slice(a * N, b * N)
        if name in ("speech", "quiet"):
            level = {"speech": -20, "quiet": -30}[name]
            x[s] = 10 ** (level / 20) * talk[s] * 32768
            x[s] += 10 ** (-20 / 20) * np.sqrt(2) * 32768 * np.sin(2 * np.pi * p["whine"] * t[s])
            if hum:
                for h, lv in ((1, -20), (3, -26), (5, -30)):
                    x[s] += 10 ** (lv / 20) * np.sqrt(2) * 32768 * np.sin(2 * np.pi * p["grid"] * h * t[s] + h)
        if name == "loud":
            x[s] = 32767 * np.sign(np.sin(2 * np.pi * p["square"] * t[s] + 0.1))
        pieces[name] = s
    return np.clip(np.round(x), -32768, 32767).astype(np.int64), pieces, p


def gains(q12, seed, ramp=N, late=0):
    """Gain per sample: a new value every 125 blocks from 'loud' on, linear over the first `ramp`
    samples of the block (N in the requirement), `late` samples late."""
    g = np.full(BLOCKS * N, 4096.0)
    if not q12:
        return g
    r = np.random.default_rng(seed + 10000)
    old = 4096.0
    for b in range(750, BLOCKS):
        new = old
        if b % 125 == 0:  # at 9 and 10 s one extreme and then the other: the widest step is always offered
            choice = {1125: (1024, 8192), 1250: (1024, 8192)}.get(b, (1024, 2048, 4096, 8192))
            new = float(r.choice([v for v in choice if v != old]))
        g[b * N:(b + 1) * N] = old + (new - old) * np.clip((np.arange(1, N + 1) - late) / ramp, 0, 1)
        old = new
    return g


def ideal(x, level, g):
    y = np.convolve(x, fir_q15() / 32768)[: len(x)].astype(float)
    if level == 2:
        for f0, bw in NOTCHES:
            b0, b1, a2 = notch(f0, bw)
            C.ideal(y.ctypes.data_as(ctypes.c_void_p), ctypes.c_long(len(y)),
                    ctypes.c_double(b0), ctypes.c_double(b1), ctypes.c_double(a2))
        y = y * g / 4096
    return np.clip(y, -32768, 32767)


def fir_fixed(x, kind):
    h = fir_q15()
    if kind == "trunc_products":
        acc = sum(np.concatenate([np.zeros(k, int), (h[k] * x[: len(x) - k]) >> 15]) for k in range(TAPS))
    else:
        acc = np.convolve(x, h)[: len(x)]
        acc = (acc + (0 if kind == "trunc" else 1 << 14)) >> 15
    if kind == "wrap":
        return (acc + 32768) % 65536 - 32768
    if kind == "history_lost":
        y = np.empty(len(x), int)
        for b in range(0, len(x), N):
            y[b:b + N] = (np.convolve(x[b:b + N], h)[:N] + (1 << 14)) >> 15
        return np.clip(y, -32768, 32767)
    return acc if kind == "wide" else np.clip(acc, -32768, 32767)


def biquad_fixed(x, f0, bw, cbits, fbits, sat=False):
    """Direct form I, coefficients with cbits fraction bits, state y kept with fbits extra bits."""
    b0, b1, a2 = (int(round(c * (1 << cbits))) for c in notch(f0, bw))
    y = np.array(x, dtype=np.int64)
    C.fixed(y.ctypes.data_as(ctypes.c_void_p), ctypes.c_long(len(y)), ctypes.c_int64(b0), ctypes.c_int64(b1),
            ctypes.c_int64(a2), cbits, fbits, int(sat))
    return y


def chain(x, level, g, fir="round", cbits=30, fbits=12, early_sat=False):
    y = fir_fixed(x, "wide" if (level == 2 and fir == "round" and not early_sat) else fir)
    if level == 2:
        for f0, bw in NOTCHES:
            y = biquad_fixed(y, f0, bw, cbits, fbits, early_sat)
        y = np.floor(y * np.floor(g) / 4096 + 0.5).astype(int)
    return np.clip(y, -32768, 32767)


def tone(e, freqs):
    """rms in dBFS of the least-squares fit of the given tones to e"""
    t = np.arange(len(e)) / FS
    m = np.column_stack([fn(2 * np.pi * f * t) for f in freqs for fn in (np.sin, np.cos)])
    return db(m @ np.linalg.lstsq(m, e, rcond=None)[0])


def ramp_error(y, ref):
    """Worst error over the blocks in which the gain moves (quiet announcement only)."""
    return max(db((y - ref)[b * N:(b + 1) * N]) for b in range(1125, BLOCKS, 125))


def score(y, ref, pieces, p, level):
    r, diff = {}, y - ref
    for name, s in pieces.items():
        # 320 ms to settle (20 time constants of the 20 Hz notch); ramp blocks are judged by "ramp"
        e = [diff[b * N:(b + 1) * N] for b in range(s.start // N + 40, s.stop // N) if b % 125]
        r[name] = db(np.concatenate(e))
    s = slice(pieces["speech"].start + 40 * N, pieces["speech"].stop)
    r["whine"] = tone(y[s], [p["whine"]])
    if level == 2:
        r["hum"] = tone(y[s], [p["grid"] * h for h in (1, 3, 5)])
        r["ramp"] = ramp_error(y, ref)
    return r


VARIANTS = {
    1: {"reference (round, saturate)": {}, "correct: truncating": {"fir": "trunc"},
        "M truncates each product": {"fir": "trunc_products"}, "M wraps": {"fir": "wrap"},
        "M history lost at block edge": {"fir": "history_lost"}},
    2: {"reference (Q30, 12 guard bits)": {}, "correct: Q28, 11 guard bits": {"cbits": 28, "fbits": 11},
        "correct: Q30, 10 guard bits": {"fbits": 10},
        "M 8 guard bits": {"fbits": 8}, "M 6 guard bits": {"fbits": 6},
        "M Q14 coefficients": {"cbits": 14}, "M q15 state": {"fbits": 0},
        "M saturates between stages": {"early_sat": True},
        "accepted: ramp one sample late": {"ramp": (N, 1)}, "M gain steps": {"ramp": (1, 0)},
        "M ramp over 64 samples": {"ramp": (64, 0)}},
}


def main(seeds):
    for level, variants in VARIANTS.items():
        worst = {v: {} for v in variants}
        best = {v: {} for v in variants}
        for seed in range(seeds):
            x, pieces, p = stimulus(seed, hum=level == 2)
            g = gains(level == 2, seed)
            ref = ideal(x, level, g)
            for v, kw in variants.items():
                kw = dict(kw)
                gv = gains(True, seed, *kw.pop("ramp")) if "ramp" in kw else g
                for k, val in score(chain(x, level, gv, **kw), ref, pieces, p, level).items():
                    worst[v][k] = max(worst[v].get(k, -999), val)
                    best[v][k] = min(best[v].get(k, 999), val)
        print(f"level {level}, {seeds} seeds, dBFS, best..worst seed "
              f"(limits: error {NOISE_LIMIT:.0f}, hum {HUM_LIMIT:.0f}, whine {WHINE_LIMIT:.0f}, ramp {RAMP_LIMIT:.0f})")
        for v in variants:
            print(f"  {v:32s} " + "  ".join(f"{k} {best[v][k]:.1f}..{worst[v][k]:.1f}" for k in worst[v]))


if __name__ == "__main__":
    h = fir_q15()
    H = np.abs(np.fft.rfft(h / 32768, 16000))
    print(f"FIR: sum|h| = {np.abs(h).sum() / 32768:.3f}, passband 0-3400 Hz "
          f"{20*np.log10(H[:3401].min()):.2f}..{20*np.log10(H[:3401].max()):.2f} dB, 5-7 kHz <= {20*np.log10(H[5000:7001].max()):.1f} dB")
    main(int(sys.argv[1]) if len(sys.argv) > 1 else 3)
