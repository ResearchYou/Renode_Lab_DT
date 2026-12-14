#!/usr/bin/env python3
"""Write the spike's RESD files.

``const`` feeds the 1 g constant used to check the sample unit; ``pattern`` is the Q2 stream
(X: 1 Hz sine of 100 mg, Y: sample counter in mg, Z: 1000 mg with a 50 mg step at 5 s).

Usage::

    python3 gen_resd.py --kind const --seconds 10 --out const.resd
    python3 gen_resd.py --kind pattern --seconds 10 --out pattern.resd
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import resd

RATE_HZ = 100
UG_PER_MG = 1000
CONST_SAMPLE_UG = (500_000, -250_000, 1_000_000)
SINE_MG = 100.0
BASELINE_Z_MG = 1000.0
STEP_Z_MG = 50.0
STEP_AT_S = 5.0
# The sensor runs in 12-bit low-power mode, which truncates to 4 mg steps (see FINDINGS.md), so
# the counter counts 4 mg per sample and wraps every 400 samples: step counts 4, 8, ... 1596 mg.
COUNTER_STEP_MG = 4
COUNTER_MOD = 400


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


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kind", choices=["const", "pattern"], required=True)
    parser.add_argument("--seconds", type=float, default=10.0)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    samples = const_samples(args.seconds) if args.kind == "const" else pattern_samples(args.seconds)
    resd.write_acceleration(args.out, samples)
    print(f"{args.out}: {len(samples)} samples, kind {args.kind}")
    return 0


if __name__ == "__main__":
    sys.exit(main())