#!/usr/bin/env python3
"""Replay tm24.log's frames through the Python TM24 chip and compare with the C# chip.

The C# model sees a Renode frame at the virtual time of its CS falling edge: Renode's
ISPIPeripheral has no bus clock, so every byte of a frame is Transmit()ed at that same
microsecond (spike drv01-q5e: CS_EDGE 0 at 100 us, four BYTE lines at 100 us, CS_EDGE 1 at
100 us).  tm24.py spaces bytes by BYTE_US = 8 us, so the replay sets tm24.BYTE_US to 0.
Everything else is the Python chip of tm24.py unchanged: for each frame at the time the
firmware sent it, it compares every MISO byte the C# chip answered and every event line and
its virtual time.  The plan file holds the seed, level and forced faults of the C# run.

    oracle.py --log tm24.log --plan plan.txt [--json] [--end-us N]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import logparse  # noqa: E402
import plan as tm_plan  # noqa: E402
import tm24  # noqa: E402


def _byte_lines(lines: list[str]) -> list[int]:
    """The rx byte of every BYTE line, in order."""
    out = []
    for line in lines:
        m = logparse.LINE_RE.match(line)
        if m and m.group(2) == "BYTE":
            kv = logparse.parse_kv(m.group(3) or "")
            out.append(int(kv["rx"], 16))
    return out


def replay(log_text: str, plan_d: dict, level: int, end_us: int | None = None) -> dict:
    """Replay the log's frames through tm24.Chip and compare every line and MISO byte."""
    parsed = logparse.parse(log_text)
    old_byte_us = tm24.BYTE_US
    tm24.BYTE_US = 0
    try:
        chip = tm24.Chip(plan_d, level, log_enabled=True)
        for frame in parsed.frames:
            chip.frame(frame.start_us, bytes(frame.tx))
        if end_us is not None:
            chip.advance_to(end_us)
        expected_lines = list(chip.log_lines)
    finally:
        tm24.BYTE_US = old_byte_us

    actual_lines = parsed.lines
    first: dict | None = None
    compared = min(len(actual_lines), len(expected_lines))
    first_line = None
    for i in range(max(len(actual_lines), len(expected_lines))):
        actual = actual_lines[i] if i < len(actual_lines) else None
        expected = expected_lines[i] if i < len(expected_lines) else None
        if actual != expected:
            first_line = {
                "line": i + 1,
                "actual": actual,
                "expected": expected,
            }
            break

    actual_bytes = _byte_lines(actual_lines)
    expected_bytes = _byte_lines(expected_lines)
    byte_diff = None
    bytes_compared = min(len(actual_bytes), len(expected_bytes))
    for i in range(bytes_compared):
        if actual_bytes[i] != expected_bytes[i]:
            byte_diff = {
                "byte": i + 1,
                "actual": f"0x{actual_bytes[i]:02x}",
                "expected": f"0x{expected_bytes[i]:02x}",
            }
            break
    if byte_diff is None and len(actual_bytes) != len(expected_bytes):
        byte_diff = {
            "byte": bytes_compared + 1,
            "actual": f"0x{actual_bytes[bytes_compared]:02x}" if len(actual_bytes) > bytes_compared else None,
            "expected": f"0x{expected_bytes[bytes_compared]:02x}" if len(expected_bytes) > bytes_compared else None,
        }
    differences = 0
    for i in range(compared):
        if actual_lines[i] != expected_lines[i]:
            differences += 1
    differences += abs(len(actual_lines) - len(expected_lines))
    first = first_line
    if first is None and byte_diff is not None:
        first = {"byte_diff": byte_diff}
    return {
        "ok": first is None and byte_diff is None and len(actual_lines) == len(expected_lines),
        "frames": len(parsed.frames),
        "lines_actual": len(actual_lines),
        "lines_expected": len(expected_lines),
        "bytes_compared": max(bytes_compared, 1) if (actual_bytes or expected_bytes) else 0,
        "bytes_total_actual": len(actual_bytes),
        "bytes_total_expected": len(expected_bytes),
        "differences": differences,
        "first_difference": first,
        "byte_difference": byte_diff,
    }


def replay_file(log_path: str | Path, plan_path: str | Path, end_us: int | None = None) -> dict:
    d = tm_plan.load(plan_path)
    level = int(d.get("level", 2))
    return replay(Path(log_path).read_text(encoding="utf-8"), d, level, end_us)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Compare tm24.log with tm24.py replayed at its frames.")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--end-us", type=int)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    result = replay_file(args.log, args.plan, args.end_us)
    if args.json:
        print(json.dumps(result))
    else:
        print(f"ORACLE frames={result['frames']} bytes_compared={result['bytes_compared']} "
              f"differences={result['differences']} ok={result['ok']}")
        if result["first_difference"] is not None:
            print("FIRST_DIFFERENCE " + json.dumps(result["first_difference"]))
        if result["byte_difference"] is not None:
            print("BYTE_DIFFERENCE " + json.dumps(result["byte_difference"]))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())