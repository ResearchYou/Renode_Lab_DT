#!/usr/bin/env python3
"""Per-plan-window HK latency summary for the HALO bus-controller evidence log.

Prints one line per plan window (docs/SCENARIO.md section 5):

    win=<name> frames=<a>-<b> hk=<n> late=<n> missing=<n> p99_ms=<x> max_ms=<x>

`hk` counts the HK lines of frames in the window, `late` the HK lines over 2.0 ms, `missing`
the SYNC frames of the window with no HK line. Frames come from the `sync` lines, latency
from the `lat=` field of the `hk` lines (microseconds).

usage:
    hk_windows.py /tmp/halo/evidence-clean.log
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

DEADLINE_US = 2000
HALO_EV_RE = re.compile(r"^HALO_EV t=(\d+) (\S+)(.*)$")
KV_RE = re.compile(r"(\w+)=([^\s]+)")

# (name, [(first_frame, last_frame), ...]) in section 5 order.
WINDOWS: list[tuple[str, list[tuple[int, int]]]] = [
    ("nominal", [(50, 199)]),
    ("science1", [(200, 299), (410, 599)]),
    ("cal-3.0", [(300, 309)]),
    ("cal-3.5", [(350, 359)]),
    ("cal-4.0", [(400, 409)]),
    ("script", [(641, 650)]),
    ("after-script", [(651, 699)]),
    ("dump-7.0", [(700, 799)]),
    ("science2", [(800, 949)]),
    ("end", [(950, 999)]),
]


def parse_log(text: str) -> tuple[dict[int, int], dict[int, list[int]]]:
    """Return (sync frame -> t_us, hk frame -> latencies in us)."""
    sync: dict[int, int] = {}
    hk: dict[int, list[int]] = {}
    for line in text.splitlines():
        m = HALO_EV_RE.match(line)
        if m is None:
            continue
        kind = m.group(2)
        kv = {k: v for k, v in KV_RE.findall(m.group(3))}
        try:
            frame = int(kv.get("frame", ""))
        except ValueError:
            continue
        if kind == "sync":
            sync[frame] = int(m.group(1))
        elif kind == "hk":
            try:
                lat = int(kv.get("lat", ""))
            except ValueError:
                continue
            hk.setdefault(frame, []).append(lat)
    return sync, hk


def in_ranges(frame: int, ranges: list[tuple[int, int]]) -> bool:
    return any(lo <= frame <= hi for lo, hi in ranges)


def _p99(values: list[int]) -> int:
    """Nearest-rank 99th percentile, as tools/halo_check.py computes it."""
    ordered = sorted(values)
    n = len(ordered)
    return ordered[-(-99 * n // 100) - 1]


def window_stats(name: str, ranges: list[tuple[int, int]], sync: dict[int, int],
                 hk: dict[int, list[int]]) -> dict[str, Any]:
    lats: list[int] = []
    hk_frames = 0
    for frame in sorted(hk):
        if in_ranges(frame, ranges):
            hk_frames += len(hk[frame])
            lats.extend(hk[frame])
    missing = sum(1 for frame in sync if in_ranges(frame, ranges) and frame not in hk)
    late = sum(1 for lat in lats if lat > DEADLINE_US)
    p99 = _p99(lats) if lats else 0
    max_lat = max(lats) if lats else 0
    frames = ",".join(f"{lo}-{hi}" for lo, hi in ranges)
    return {
        "name": name,
        "frames": frames,
        "hk": hk_frames,
        "late": late,
        "missing": missing,
        "p99_ms": p99 / 1000.0,
        "max_ms": max_lat / 1000.0,
    }


def format_line(st: dict[str, Any]) -> str:
    return (f"win={st['name']} frames={st['frames']} hk={st['hk']} late={st['late']} "
            f"missing={st['missing']} p99_ms={st['p99_ms']:.1f} max_ms={st['max_ms']:.1f}")


def windows(text: str, level: int = 2) -> list[dict[str, Any]]:
    sync, hk = parse_log(text)
    # Level 1 has no DUMP_LOG in its plan, so its report must not list the dump window.
    selected = [w for w in WINDOWS if not (level == 1 and w[0] == "dump-7.0")]
    return [window_stats(name, ranges, sync, hk) for name, ranges in selected]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("log", type=Path, help="bus controller evidence log")
    args = ap.parse_args()
    text = args.log.read_text(encoding="utf-8", errors="replace")
    for st in windows(text):
        print(format_line(st))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())