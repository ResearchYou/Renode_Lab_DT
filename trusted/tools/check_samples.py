#!/usr/bin/env python3
"""Compare samples printed by the smoke probe with the generator's RESD file for one station.

The probe prints one line per sample it reads from the memory-mapped QnAccel FIFO:

    A k=<index> t=<us> x=<micro-m/s^2> y=... z=...

The generator writes micro-g. QnAccel hands the micro-g value to firmware unchanged and the
spike node converts 1 g = 9.801001 m/s^2 as ``ug * 9801 / 1000`` (integer, truncated). This
script applies the same conversion to the RESD file and requires the count to be equal and
every value to be equal, in order. It prints::

    samples: PASS n=<printed>/<generated>
    samples: FAIL n=<printed>/<generated>

Usage::

    python3 tools/check_samples.py --resd run/S1.resd --log n1.log [--seconds 5]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gen"))

import resd  # noqa: E402

LINE = re.compile(r"^A k=(-?\d+) t=\d+ x=(-?\d+) y=(-?\d+) z=(-?\d+)$")
UMM_PER_UG_NUM = 9801
UMM_PER_UG_DEN = 1000


def umm_per_ug(ug: int) -> int:
    """The spike node's truncating conversion: ug * 9801 / 1000, micro-m/s^2."""
    product = ug * UMM_PER_UG_NUM
    return -((-product) // UMM_PER_UG_DEN) if product < 0 else product // UMM_PER_UG_DEN


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--resd", type=Path, required=True)
    parser.add_argument("--log", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=5.0)
    args = parser.parse_args()

    blocks = resd.read_acceleration(args.resd)
    generated = blocks[0].samples_ug[:round(args.seconds * 100.0)]
    printed: list[tuple[int, int, int]] = []
    for raw in args.log.read_text(errors="replace").splitlines():
        m = LINE.match(raw.strip())
        if m:
            printed.append((int(m.group(2)), int(m.group(3)), int(m.group(4))))

    ok = len(printed) == len(generated)
    if ok:
        for k, (px, py, pz) in enumerate(printed):
            gx, gy, gz = generated[k]
            if (px, py, pz) != (umm_per_ug(gx), umm_per_ug(gy), umm_per_ug(gz)):
                ok = False
                print(f"mismatch at k={k}: printed {(px, py, pz)} != "
                      f"{(umm_per_ug(gx), umm_per_ug(gy), umm_per_ug(gz))}")
                break
    print(f"samples: {'PASS' if ok else 'FAIL'} n={len(printed)}/{len(generated)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())