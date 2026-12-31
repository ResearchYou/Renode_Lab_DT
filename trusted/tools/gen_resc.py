#!/usr/bin/env python3
"""The Renode script of a run: one STM32F4 at 16 MIPS and its codec."""

from __future__ import annotations

from pathlib import Path

from gv_plan import SECONDS, Plan
from labkit.resc import Resc

BOARD = "platforms/boards/stm32f4_discovery-kit.repl"
CODEC = "codec: Miscellaneous.GaraCodec @ sysbus 0x50000000 { IRQ -> nvic@62 }"
MIPS = 16                   # the statement's 16 million instructions a second
# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM banks. Code
# that jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")
NVIC_HZ = 168_000_000       # what Zephyr's board file sets up; SysTick counts it
# Pace marks let completion.judge see how far a budget stop had come (RUNTIME.md section 10).
# MARKS is even, so the fourth mark lies on half of the plan.
QUANTUM_S = 0.0001
MARKS = 8


def write_run(elf: Path, model: Path, work: Path, plan: Plan, *, advance_immediately: bool = True) -> Path:
    """Write work/run.resc; capture.s16 must be in `work`, where dac.s16, events.log and uart.log will be."""
    script = Resc()
    script.include(str(model))
    script.mach_create("cabinet")
    script.platform(BOARD)
    for bank in NOT_ON_THE_BOARD:
        script.raw(f"sysbus Unregister sysbus.{bank}")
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
    script.quantum(QUANTUM_S)
    # The codec stops at the end of the recording; a little longer, so that its last burst is reached.
    script.run_for(SECONDS[plan.level] + 0.02, marks=MARKS, busy=("cabinet",))
    script.finish()
    return script.write(work / "run.resc")
