#!/usr/bin/env python3
"""Build a sample results.json and report.html for a fake water-plant scenario.

    python3 examples/make_sample.py /tmp/sample
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))  # kit root, for `import labkit`

from labkit import Results  # noqa: E402

CHECKS = [
    ("plc-boot", "PLC boots and answers Modbus", "functional", 1, True, True,
     "PLC answered 1/1 poll", "", []),
    ("crc", "Frames carry a valid CRC-16", "functional", 2, True, True,
     "120/120 frames", "", ["frame 0 crc=0x1a2b ok", "frame 119 crc=0x51e0 ok"]),
    ("register-map", "Holding registers follow the map", "functional", 2, True, False,
     "5 of 8 registers differ", "Check the register offsets in ide/problem/problem.md.",
     ["0x0000 expected 42 got 0", "0x0003 expected 1001 got 0"]),
    ("poll-period", "Poll period stays under 110 ms", "timing", 1, True, True,
     "mean 100.2 ms", "", []),
    ("bus-recovery", "Bus resumes after a stuck frame", "robustness", 1, True, True,
     "recovered after 1.4 s", "", []),
    ("watchdog", "Watchdog resets a hung PLC", "safety", 1, False, True,
     "no reset in 30 s", "Feed the watchdog from the poll loop.", []),
    ("flash-budget", "Firmware fits in 96 KiB", "efficiency", 1, True, True,
     "71 KiB", "", []),
]

METRICS = [
    ("poll_period_ms", 100.2, "ms", "timing", "<= 110"),
    ("frames_valid", 120, "", "functional", "120"),
    ("recovery_seconds", 1.4, "s", "robustness", "<= 3"),
    ("flash_kib", 71, "KiB", "efficiency", "<= 96"),
]


def tank_level(t: float) -> float:
    return 50.0 + 35.0 * math.sin(t / 6.0) * math.exp(-t / 40.0)


def build(out_dir: Path) -> Results:
    results = Results("stm32-modbus-water-plant", "Water plant", variant="reference")
    results.build(True, seconds=12.3, log_path=out_dir / "build.log")
    for check_id, title, group, weight, required, passed, detail, hint, evidence in CHECKS:
        results.check(check_id, title, passed, group=group, weight=weight, required=required,
                      detail=detail, hint=hint, evidence=evidence)
    for name, value, unit, group, target in METRICS:
        results.metric(name, value, unit=unit, group=group, target=target)
    results.run_info(virtual_seconds=10.0, wall_seconds=31.2, renode_exit=0)
    results.series(
        "pump", "Pump command", [(i * 0.5, 1.0 if 2.0 <= i * 0.5 <= 6.0 else 0.0) for i in range(21)],
        x_label="virtual time (s)", y_label="on/off", step=True,
    )
    results.series(
        "tank", "Tank level", [(i * 0.25, tank_level(i * 0.25)) for i in range(41)],
        x_label="virtual time (s)", y_label="cm",
        bands=[{"from": 40, "to": 60, "label": "target"}],
    )
    for i in range(30):
        level = "info" if i % 10 else "warn"
        results.event(i * 0.3, "plc" if i % 2 else "hmi", f"sensor sample {i}", level)
    results.log("PLC UART", out_dir / "plc-uart.log")
    results.log("Modbus trace", out_dir / "missing-trace.log")
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a sample labkit report into OUT_DIR.")
    parser.add_argument("out_dir", type=Path)
    out_dir = parser.parse_args().out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "build.log").write_text("--- 0> sensor.c.obj\n--- 1> main.c.obj\n", encoding="utf-8")
    (out_dir / "plc-uart.log").write_text(
        "".join(f"[{i:05d}] PLC_POLL seq={i} period_ms=100.2\n" for i in range(200)), encoding="utf-8")
    return build(out_dir).write(out_dir / "output")


if __name__ == "__main__":
    raise SystemExit(main())