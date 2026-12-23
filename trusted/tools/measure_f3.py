#!/usr/bin/env python3
"""Count F3 dongle TX lines and body/powertrain log lines during 12.0-14.0 s."""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

LINE = re.compile(r"^N(\d) (\S+) (.*)$")
FIELD = re.compile(r"([A-Za-z0-9_]+)=(\S+)")
START_US = 12_000_000
END_US = 14_000_000


def scan(path: Path) -> dict:
    out = {
        "lines": 0,
        "malformed": 0,
        "tx_in_window": {"101": 0, "130": 0},
        "rx_in_window": {"101": 0, "110": 0, "130": 0, "1a0": 0, "310": 0, "300": 0, "210": 0},
        "summary_101": 0,
        "summary_130": 0,
        "rx_frames": 0,
        "max_gap_130_us": 0,
    }
    if not path.is_file():
        return out
    last_130 = None
    for raw in path.read_text(errors="replace").splitlines():
        out["lines"] += 1
        if not raw.strip():
            continue
        m = LINE.match(raw)
        if not m:
            if raw.startswith("N"):
                out["malformed"] += 1
            continue
        kind = m.group(2)
        fields = dict(FIELD.findall(m.group(3)))
        try:
            t = int(fields["t"])
        except (KeyError, ValueError):
            continue
        if kind in ("TX", "RX"):
            try:
                fid = int(fields["id"], 16)
            except (KeyError, ValueError):
                continue
            if fid not in (0x101, 0x110, 0x130, 0x1A0, 0x310, 0x300, 0x210):
                continue
            if not START_US <= t < END_US:
                continue
            if kind == "TX":
                if fid in (0x101, 0x130):
                    out["tx_in_window"][f"{fid:03x}"] += 1
            else:
                out["rx_in_window"][f"{fid:03x}"] += 1
                out["rx_frames"] += 1
                if fid == 0x130:
                    if last_130 is not None:
                        out["max_gap_130_us"] = max(out["max_gap_130_us"], t - last_130)
                    last_130 = t
        elif kind == "F3SUM" and START_US <= t < END_US:
            try:
                fid = int(fields.get("id", "0"), 16)
                count = int(fields.get("count", "0"))
            except ValueError:
                continue
            if fid == 0x101:
                out["summary_101"] += count
            elif fid == 0x130:
                out["summary_130"] += count
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = {f"n{n}": scan(args.directory / f"n{n}.log") for n in range(5)}
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())