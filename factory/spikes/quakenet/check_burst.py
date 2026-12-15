#!/usr/bin/env python3
"""Check mode 1/6/7 logs against the burst RESD file: exact values, in order, once each.

The burst pattern (``gen_resd.py``) writes the sample index k % 8 into the top three bits of
X (1024 LSB14 each, above the +-404 sine and zigzag), so every printed line carries its own
sample index whatever the print latency. The script recovers that index from X, checks that it
equals the line's k modulo 8 in a counting sequence (0, 1, 2, ...; a gap or a repeat breaks
it), and checks X, Y and Z against the file (printed values are micro-m/s^2, the file is in
micro-g; the sensor path adds one 12-bit truncation of up to 4 LSB14 on Y and Z).

Usage::

    python3 check_burst.py --kind burst --seconds 12 /tmp/q/results/q3/run1/n0.log
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

import gen_resd

UG_PER_LSB14 = gen_resd.UG_PER_LSB14
UMM_PER_UG = gen_resd.MS2_PER_G  # micro-m/s^2 per micro-g
LINE = re.compile(r"^A k=(-?\d+) t=(\d+) x=(-?\d+) y=(-?\d+) z=(-?\d+)$")


def to_lsb14(value_umm: int) -> int:
    """Printed micro-m/s^2 to 14-bit sensor steps."""
    return round(value_umm / UMM_PER_UG / UG_PER_LSB14)


def check(path: Path, xs: list[int], ys: list[int], zs: list[int]) -> dict[str, object]:
    lines = [LINE.match(raw.strip()) for raw in path.read_text(errors="replace").splitlines()]
    lines = [m for m in lines if m]
    out: dict[str, object] = {"lines": len(lines), "index_errors": 0, "value_errors": 0,
                              "gaps": 0, "repeats": 0, "first": None, "last": None}
    expected = 0
    for m in lines:
        k = int(m.group(1))
        x, y, z = to_lsb14(int(m.group(3))), to_lsb14(int(m.group(4))), to_lsb14(int(m.group(5)))
        # the index bits: nearest multiple of INDEX_SPAN, modulo INDEX_MOD
        index = round(x / gen_resd.INDEX_SPAN) % gen_resd.INDEX_MOD
        if index != k % gen_resd.INDEX_MOD:
            out["index_errors"] = int(out["index_errors"]) + 1  # type: ignore[arg-type]
        if k != expected:
            if out["first"] is not None or k != 0:
                if k == expected - 1 or k < expected:
                    out["repeats"] = int(out["repeats"]) + 1  # type: ignore[arg-type]
                else:
                    out["gaps"] = int(out["gaps"]) + 1  # type: ignore[arg-type]
        expected = k + 1
        if out["first"] is None:
            out["first"] = k
        out["last"] = k
        if not (0 <= k < len(xs)) or abs(x - xs[k]) > 4 or abs(y - ys[k]) > 4 or abs(z - zs[k]) > 4:
            out["value_errors"] = int(out["value_errors"]) + 1  # type: ignore[arg-type]
    out["in_order_once"] = out["index_errors"] == 0 and out["gaps"] == 0 and out["repeats"] == 0
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kind", default="burst")
    parser.add_argument("--seconds", type=float, default=12.0)
    parser.add_argument("logs", nargs="+", type=Path)
    args = parser.parse_args()
    samples = gen_resd.burst_samples(args.seconds)
    # the file is in micro-g; one 14-bit step is UG_PER_LSB14 micro-g
    xs = [round(x / UG_PER_LSB14) for x, _, _ in samples]
    ys = [round(y / UG_PER_LSB14) for _, y, _ in samples]
    zs = [round(z / UG_PER_LSB14) for _, _, z in samples]
    status = 0
    for log in args.logs:
        res = check(log, xs, ys, zs)
        print(f"BURST {log}: {res}")
        if not res["in_order_once"] or res["value_errors"]:
            status = 1
    return status


if __name__ == "__main__":
    sys.exit(main())