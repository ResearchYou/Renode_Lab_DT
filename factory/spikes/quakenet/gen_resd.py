#!/usr/bin/env python3
"""Write the spike's RESD files.

``const`` feeds the 1 g constant used to check the sample unit; ``pattern`` is the Q2 stream
(X: 1 Hz sine of 100 mg, Y: sample counter in mg, Z: 1000 mg with a 50 mg step at 5 s);
``burst`` is the same stream for the FIFO paths (qn-sp4, modes 6 and 7): a 14-bit X (sine of
400 LSB14 plus a 4 LSB zigzag) with the sample index (k % 8) added in the top 3 bits (1024
LSB14 each, inside +-1 g), and a Z step at 10 s for mode 7.

Usage::

    python3 gen_resd.py --kind const --seconds 10 --out const.resd
    python3 gen_resd.py --kind pattern --seconds 10 --out pattern.resd
    python3 gen_resd.py --kind burst --seconds 10 --out burst.resd
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import resd

RATE_HZ = 100
UG_PER_MG = 1000
MS2_PER_G = 9.801001
CONST_SAMPLE_UG = (500_000, -250_000, 1_000_000)
SINE_MG = 100.0
BASELINE_Z_MG = 1000.0
STEP_Z_MG = 50.0
STEP_AT_S = 5.0
# The sensor runs in 12-bit low-power mode, which truncates to 4 mg steps (see FINDINGS.md), so
# the counter counts 4 mg per sample and wraps every 400 samples: step counts 4, 8, ... 1596 mg.
COUNTER_STEP_MG = 4
COUNTER_MOD = 400
# burst: 1 g = 1e6 micro-g over 4096 14-bit steps (244 ug), the index bits (k % 8) go in the
# top of X (1024 steps each; the sine of 400 steps plus the 4-step zigzag stays inside one)
UG_PER_LSB14 = round(1e6 / 4096)
SINE_LSB14 = 400
ZIGZAG_STEPS = 4
INDEX_MOD = 8
INDEX_SPAN = 1024
Z_STEP_AT_S = 10.0


def const_samples(seconds: float) -> list[tuple[int, int, int]]:
    return [CONST_SAMPLE_UG] * round(seconds * RATE_HZ)


def pattern_samples(seconds: float) -> list[tuple[int, int, int]]:
    samples = []
    for k in range(round(seconds * RATE_HZ)):
        t = k / RATE_HZ
        x_mg = SINE_MG * math.sin(2 * math.pi * 1.0 * t)
        z_mg = BASELINE_Z_MG + (STEP_Z_MG if t >= STEP_AT_S else 0.0)
        y_mg = (k % COUNTER_MOD) * COUNTER_STEP_MG
        samples.append((round(x_mg * UG_PER_MG), y_mg * UG_PER_MG, round(z_mg * UG_PER_MG)))
    return samples


def burst_samples(seconds: float) -> list[tuple[int, int, int]]:
    samples = []
    for k in range(round(seconds * RATE_HZ)):
        t = k / RATE_HZ
        zigzag = ZIGZAG_STEPS if k % 2 == 0 else -ZIGZAG_STEPS
        index = k % INDEX_MOD
        x14 = round(SINE_LSB14 * math.sin(2 * math.pi * 1.0 * t)) + zigzag + index * INDEX_SPAN
        y = (k % COUNTER_MOD) * (COUNTER_STEP_MG * UG_PER_MG) + UG_PER_LSB14
        z = 1000 * UG_PER_MG + (50000 if t >= Z_STEP_AT_S else 0) + UG_PER_LSB14
        samples.append((x14 * UG_PER_LSB14, y, z))
    return samples


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kind", choices=["const", "pattern", "burst"], required=True)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    maker = {"const": const_samples, "pattern": pattern_samples, "burst": burst_samples}[args.kind]
    samples = maker(args.seconds)
    resd.write_acceleration(args.out, samples)
    print(f"{args.out}: {len(samples)} samples, kind {args.kind}")
    return 0


if __name__ == "__main__":
    sys.exit(main())