#!/usr/bin/env python3
"""Measure inter-node clock offsets from one trusted shift log set.

    measure_clock.py OUT_DIR

Same-bus pairs (both trusted nodes receive the same frame):
  0x210 at n0 and n1, 0x300 at n3 and n4 -> difference of t= stamps.
Sender/receiver pairs (one trusted node logs TX, another RX):
  n0 TX 0x101 -> n1 RX, n1 TX 0x110/0x130/0x1A0 -> n0 RX, n3 TX 0x310 -> n4 RX,
  n4 TX 0x101/0x130 during F3 -> n3 RX -> RX stamp minus TX stamp.
Prints min, median and maximum signed difference in microseconds and the largest
absolute difference.
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import statistics
from pathlib import Path
from typing import Any

LINE = re.compile(r"^N(\d) (\S+) (.*)$")
FIELD = re.compile(r"([A-Za-z0-9_]+)=(\S+)")
MATCH_WINDOW_US = 2000


def parse(path: Path) -> list[tuple[int, str, int, str]]:
    events = []
    if not path.is_file():
        return events
    for raw in path.read_text(errors="replace").splitlines():
        match = LINE.match(raw)
        if not match:
            continue
        node = int(match.group(1))
        kind = match.group(2)
        fields = dict(FIELD.findall(match.group(3)))
        if kind not in ("TX", "RX") or "t" not in fields or "id" not in fields:
            continue
        try:
            t_us = int(fields["t"])
            fid = int(fields["id"], 16)
        except ValueError:
            continue
        events.append((node, kind, t_us, f"{fid:03x}:{fields.get('data', '')}"))
    return events


def pair_streams(sender: list[tuple[int, str]], receiver: list[tuple[int, str]],
                 window_us: int, fid: int) -> list[int]:
    """Match identical (id,data) frames of one id, nearest timestamp, |diff| <= window."""
    prefix = f"{fid:03x}:"
    by_key: dict[str, list[int]] = {}
    for t_us, key in receiver:
        if key.startswith(prefix):
            by_key.setdefault(key, []).append(t_us)
    for times in by_key.values():
        times.sort()
    diffs = []
    for t_us, key in sender:
        if not key.startswith(prefix):
            continue
        times = by_key.get(key)
        if not times:
            continue
        pos = bisect.bisect_left(times, t_us)
        best = None
        for idx in (pos - 1, pos):
            if 0 <= idx < len(times):
                diff = times[idx] - t_us
                if abs(diff) <= window_us and (best is None or abs(diff) < abs(best)):
                    best = diff
        if best is not None:
            diffs.append(best)
    return diffs


def summary(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"count": 0}
    return {
        "count": len(values),
        "min_us": min(values),
        "median_us": statistics.median(values),
        "max_us": max(values),
        "max_abs_us": max(abs(v) for v in values),
    }


def measure(directory: Path) -> dict[str, Any]:
    events = {n: parse(directory / f"n{n}.log") for n in range(5)}
    tx = {n: [(t, k) for node, kind, t, k in events[n] if kind == "TX"] for n in range(5)}
    rx = {n: [(t, k) for node, kind, t, k in events[n] if kind == "RX"] for n in range(5)}

    def rx_id(node: int, fid: int) -> dict[str, list[int]]:
        out: dict[str, list[int]] = {}
        prefix = f"{fid:03x}:"
        for t_us, key in rx[node]:
            if key.startswith(prefix):
                out.setdefault(key, []).append(t_us)
        for times in out.values():
            times.sort()
        return out

    def same_bus(a: int, b: int, fid: int) -> list[int]:
        a_map = rx_id(a, fid)
        b_map = rx_id(b, fid)
        diffs = []
        for key, a_times in a_map.items():
            b_times = b_map.get(key)
            if not b_times:
                continue
            for t_a in a_times:
                pos = bisect.bisect_left(b_times, t_a)
                best = None
                for idx in (pos - 1, pos):
                    if 0 <= idx < len(b_times):
                        diff = b_times[idx] - t_a
                        if abs(diff) <= MATCH_WINDOW_US and (
                                best is None or abs(diff) < abs(best)):
                            best = diff
                if best is not None:
                    diffs.append(best)
        return diffs

    same_210 = same_bus(0, 1, 0x210)
    same_300 = same_bus(3, 4, 0x300)
    txrx_101 = pair_streams(tx[0], rx[1], MATCH_WINDOW_US, 0x101)
    txrx_110 = pair_streams(tx[1], rx[0], MATCH_WINDOW_US, 0x110)
    txrx_130 = pair_streams(tx[1], rx[0], MATCH_WINDOW_US, 0x130)
    txrx_1a0 = pair_streams(tx[1], rx[0], MATCH_WINDOW_US, 0x1A0)
    txrx_310 = pair_streams(tx[3], rx[4], MATCH_WINDOW_US, 0x310)
    txrx_f3_101 = pair_streams(tx[4], rx[3], MATCH_WINDOW_US, 0x101)
    txrx_f3_130 = pair_streams(tx[4], rx[3], MATCH_WINDOW_US, 0x130)
    all_diffs = (same_210 + same_300 + txrx_101 + txrx_110 + txrx_130 + txrx_1a0 +
                 txrx_310 + txrx_f3_101 + txrx_f3_130)
    return {
        "directory": str(directory),
        "same_bus_rx": {
            "0x210_n1_minus_n0": summary(same_210),
            "0x300_n4_minus_n3": summary(same_300),
        },
        "tx_rx": {
            "0x101_n0tx_n1rx": summary(txrx_101),
            "0x110_n1tx_n0rx": summary(txrx_110),
            "0x130_n1tx_n0rx": summary(txrx_130),
            "0x1A0_n1tx_n0rx": summary(txrx_1a0),
            "0x310_n3tx_n4rx": summary(txrx_310),
            "f3_0x101_n4tx_n3rx": summary(txrx_f3_101),
            "f3_0x130_n4tx_n3rx": summary(txrx_f3_130),
        },
        "all": summary(all_diffs),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    print(json.dumps(measure(args.directory), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())