#!/usr/bin/env python3
"""Fallback bus.log from the trusted centre's console log and raw USART3 radio bytes.

Used only when BusLogger.cs is not accepted by the hub preflight.  The centre is trusted;
its CENTRE lines carry k_cycle_get_32() stamps and the raw radio file is the bytes USART3
transmitted on the hub.  Frame timestamps are cycle stamps converted at 168 MHz.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

LINE = re.compile(r"^CENTRE (SYNC|BCAST) n=(\d+) at=(\d+) cyc0=(\d+) cyc1=(\d+)$")


def crc16_ok(b: bytes) -> bool:
    if len(b) < 5:
        return False
    n = b[2]
    if len(b) != 3 + n + 2:
        return False
    c = 0xFFFF
    for x in b[:3 + n]:
        c ^= x << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return int.from_bytes(b[3 + n:], "big") == c


def split_frames(data: bytes) -> list[bytes]:
    out = []
    i = 0
    while i + 3 <= len(data):
        n = data[i + 2]
        L = 3 + n + 2
        if i + L > len(data):
            raise ValueError(f"cut frame at byte {i}: need {L}")
        out.append(data[i:i + L])
        i += L
    if i != len(data):
        raise ValueError(f"trailing {len(data) - i} bytes")
    return out


def make(centre_log: Path, radio: Path, out: Path) -> int:
    stamps = []
    for line in centre_log.read_text(encoding="utf-8", errors="replace").splitlines():
        m = LINE.match(line.strip())
        if m:
            stamps.append((m.group(1), int(m.group(4)), int(m.group(5))))
    frames = split_frames(radio.read_bytes())
    if len(frames) != len(stamps):
        raise ValueError(f"{len(frames)} frames in radio, {len(stamps)} CENTRE lines")
    lines = []
    prev = None
    total = 0
    for (kind, cyc0, cyc1), f in zip(stamps, frames):
        # k_cycle_get_32 wraps every 2^32 cycles (25.56 s at 168 MHz): unwrap.
        if prev is not None:
            delta = (cyc1 - prev) & 0xFFFFFFFF
        else:
            delta = cyc1
        total += delta
        prev = cyc1
        t_us = int(round(total / 168.0))
        lines.append(f"{t_us} centre {f.hex()} crc_ok={1 if crc16_ok(f) else 0}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run_dir", type=Path)
    args = ap.parse_args()
    out = args.run_dir / "bus.log"
    if not out.exists():
        n = make(args.run_dir / "centre.log", args.run_dir / "centre.radio", out)
        print(f"BUSLOG fallback {out} lines={n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())