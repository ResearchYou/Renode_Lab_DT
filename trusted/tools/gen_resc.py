#!/usr/bin/env python3
"""The platform file and the Renode script of a run: three nodes with one ELF, each with its GridClock."""

from __future__ import annotations

import re
from pathlib import Path

from gs_plan import MS, S, Plan
from labkit.resc import Resc

STOCK = "platforms/cpus/stm32f4.repl"
# These count exact simulated time, which is true time: a firmware that measured its clock against TIM2
# would not need a master. They stay as objects without an address, because rcc refers to the RTC.
TIMEKEEPERS = re.compile(r"^((?:timer\d+|rtc|iwdg)\s*: *Timers\.\w+ *@ *)sysbus +0x[0-9A-Fa-f]+", re.M)
TIMEKEEPER_COUNT = 16
GRIDCLOCK = "gridclock: Miscellaneous.GridClock @ sysbus 0x50000000 { IRQ -> nvic@62 }"
QUANTUM_S = 0.0005
# The run is cut into slices; after each but the last the script notes how many instructions every node
# has executed, which is what the busy limit of grade.py reads.
MARKS = 10
BUSY_MACHINES = ("pmu1", "pmu2", "pmu3")
# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM
# banks. Code that jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")


def platform(stock: str) -> str:
    """The stock STM32F4 without the peripherals that tell the true time."""
    text, count = TIMEKEEPERS.subn(r"\1none", stock)
    if count != TIMEKEEPER_COUNT:
        raise RuntimeError(f"{count} timekeepers found in {STOCK}, {TIMEKEEPER_COUNT} expected: it is another Renode")
    return text


def write_run(plans: list[Plan], elf: Path, model: Path, renode: Path, work: Path, *,
              advance_immediately: bool = False) -> Path:
    """Write platform, plans and script into `work`; returns the script. Logs go to work/<node>/."""
    (work / "node.repl").write_text(platform((renode / STOCK).read_text(encoding="utf-8")), encoding="utf-8")
    script = Resc()
    script.include(str(model))
    for plan in plans:
        name = f"pmu{plan.node + 1}"
        logs = work / name
        logs.mkdir()
        plan.write(logs / "plan.txt")
        script.mach_create(name)
        script.platform(str(work / "node.repl"))
        for bank in NOT_ON_THE_BOARD:
            script.raw(f"sysbus Unregister sysbus.{bank}")
        script.raw(f'machine LoadPlatformDescriptionFromString "{GRIDCLOCK}"')
        # SysTick has its own error, drawn: it cannot serve as a reference either.
        script.raw(f"sysbus.nvic Frequency {plan.nvic_hz}")
        script.load_elf(str(elf))
        # A reset of the chip starts the firmware from flash again. Without this line Renode would leave the
        # processor at address 0 and the node dead; the board starts again. The RAM keeps what it held.
        script.raw(f'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency {plan.nvic_hz}"')
        script.uart_file("usart2", str(logs / "uart.log"))
        script.raw(f'sysbus.gridclock Logs "{logs}"')
        script.raw(f'sysbus.gridclock Plan "{logs / "plan.txt"}"')
        script.raw("mach clear")
    script.raw("logLevel 3")
    script.serial_execution()
    script.quantum(QUANTUM_S)
    if advance_immediately:
        script.raw("emulation SetGlobalAdvanceImmediately true")
    # GridClock stops at the end of the plan; a little longer, so that its last tick is reached.
    script.run_for((plans[0].end + 20 * MS) / S, marks=MARKS, busy=BUSY_MACHINES)
    script.finish()
    return script.write(work / "run.resc")
