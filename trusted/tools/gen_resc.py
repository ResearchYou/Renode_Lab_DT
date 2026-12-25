#!/usr/bin/env python3
"""The Renode script of a run: one nRF52840 with the participant's ELF and the trusted front."""

from __future__ import annotations

from pathlib import Path

from labkit.resc import Resc, ram_fill

PLATFORM = "platforms/cpus/nrf52840.repl"
FRONT = "vault: Miscellaneous.VaultFront @ sysbus 0x50030000 { IRQ -> nvic@45 }"
RAM = ((0x20000000, 256 * 1024),)
MIPS = 64  # 64 MHz, about one instruction per cycle


def write_run(elf: Path, model: Path, plan: Path, end_s: float, work: Path) -> Path:
    """Write the script into ``work`` and return it. The front logs to work/front.log."""
    script = Resc()
    script.include(str(model))
    script.mach_create("lock")
    script.platform(PLATFORM)
    script.raw(f'machine LoadPlatformDescriptionFromString "{FRONT}"')
    script.raw(f"sysbus.cpu PerformanceInMips {MIPS}")
    script.uart_file("uart0", str(work / "uart.log"))
    # The front cuts the power in the middle of a RunFor, so the RAM is destroyed in the reset macro.
    script.reset_macro(str(elf), *ram_fill(work, RAM))
    script.raw(f'sysbus.vault LogPath "{work / "front.log"}"')
    script.raw(f'sysbus.vault ScriptPath "{plan}"')
    script.raw("logLevel 3")
    script.raw("emulation SetGlobalAdvanceImmediately true")
    script.run_for(end_s + 0.05)  # a little longer, so that the last tick of the front is reached
    script.finish()
    return script.write(work / "run.resc")
