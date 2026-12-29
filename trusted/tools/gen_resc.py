#!/usr/bin/env python3
"""The Renode script of a run: one STM32F4 at 16 MIPS and its codec."""

from __future__ import annotations

import os
from pathlib import Path

from gv_plan import SECONDS, Plan
from labkit.resc import Resc

BOARD = "platforms/boards/stm32f4_discovery-kit.repl"
CODEC = "codec: Miscellaneous.GaraCodec @ sysbus 0x50000000 { IRQ -> nvic@62 }"
MIPS = 16                   # the statement's 16 million instructions a second
NVIC_HZ = 168_000_000       # what Zephyr's board file sets up; SysTick counts it


def write_run(elf: Path, model: Path, work: Path, plan: Plan, *, advance_immediately: bool = True) -> Path:
    """Write work/run.resc; capture.s16 must be in `work`, where dac.s16, events.log and uart.log will be."""
    script = Resc()
    script.include(str(model))
    script.mach_create("cabinet")
    script.platform(BOARD)
    script.raw(f'machine LoadPlatformDescriptionFromString "{CODEC}"')
    script.raw(f"sysbus.nvic Frequency {NVIC_HZ}")
    script.raw(f"sysbus.cpu PerformanceInMips {MIPS}")
    script.load_elf(str(elf))
    script.uart_file("usart2", str(work / "uart.log"))
    script.raw(f'sysbus.codec Logs "{work}"')
    for name, rows in (("Gains", plan.gains), ("Losses", plan.losses)):
        if rows:
            script.raw(f'sysbus.codec {name} "{",".join(":".join(map(str, row)) for row in rows)}"')
    script.raw(f'sysbus.codec Capture "{work / "capture.s16"}"')
    script.raw("logLevel 3")
    script.serial_execution()
    if advance_immediately:
        # Without this Renode holds simulated time back to real time. docs/MEASUREMENTS.md has the proof
        # that the evidence is byte-identical.
        script.raw("emulation SetGlobalAdvanceImmediately true")
    # The codec stops at the end of the recording; a little longer, so that its last burst is reached.
    # SPIKE: GV_SPIKE_QUANTUM sets the sync quantum (seconds), GV_SPIKE_MARKS cuts the run into slices.
    if os.environ.get("GV_SPIKE_QUANTUM"):
        script.quantum(float(os.environ["GV_SPIKE_QUANTUM"]))
    script.run_for(SECONDS[plan.level] + 0.02, marks=int(os.environ.get("GV_SPIKE_MARKS", "0")))
    script.finish()
    return script.write(work / "run.resc")
