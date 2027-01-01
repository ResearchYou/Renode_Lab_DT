#!/usr/bin/env python3
"""The Renode script of a run: one nRF52840 with the participant's ELF and the trusted front."""

from __future__ import annotations

from pathlib import Path

from labkit.resc import Resc, mark_token, pace_mark, ram_fill

PLATFORM = "platforms/cpus/nrf52840.repl"
FRONT = "vault: Miscellaneous.VaultFront @ sysbus 0x50030000 { IRQ -> nvic@45 }"
RAM = ((0x20000000, 256 * 1024),)
MIPS = 64  # 64 MHz, about one instruction per cycle
QUANTUM_S = 0.0001  # 100 us; the run is cut on whole quanta
MARKS = 10  # ten marks, in ten slices of a tenth of the run, and one short first slice that a busy firmware reaches
BUSY_MACHINES = ("lock",)  # the only machine, with the participant's firmware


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
    script.quantum(QUANTUM_S)
    # The front cuts the power in the middle of a RunFor; the slices end on whole quanta, so the cut
    # falls where it would in one whole run. The marks carry the instructions of "lock" (labkit 1.10.0).
    # Ten marks at every tenth of the run; the first slice is 3 % so that a firmware that never sleeps
    # reaches a mark well before the processor budget (a full-busy second costs about 7.5 s of it).
    total = round((end_s + 0.05) / QUANTUM_S)
    first, second = round(total * 3 / 100), round(total * 7 / 100)
    rest = total - first - second
    base, extra = divmod(rest, 9)
    slices = [first, second] + [base] * 8 + [base + extra]
    assert len(slices) == MARKS + 1 and sum(slices) == total and all(part > 0 for part in slices)
    token = mark_token()
    for index, part in enumerate(slices):
        script.run_for(part * QUANTUM_S)  # a little longer overall, so that the last tick of the front is reached
        if index < MARKS:
            script.raw(pace_mark(token, busy=BUSY_MACHINES))
    script.finish()
    return script.write(work / "run.resc")
