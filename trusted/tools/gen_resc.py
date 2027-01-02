#!/usr/bin/env python3
"""Write the Renode script of one flight: gen_resc.py SEED SECONDS ELF RUN_DIR.

The plant's logs, the UART log and run.resc go to RUN_DIR. Renode would hold virtual time back to
real time; the script lifts that, which halves the time and leaves every log the same byte for byte
(docs/MEASUREMENTS.md). QUAD_ADVANCE_IMMEDIATELY=0 in the grader's environment restores it."""

import os
import sys
from pathlib import Path

if "/opt/labkit" not in sys.path:
    sys.path.append("/opt/labkit")
from labkit.resc import Resc  # noqa: E402

TRUSTED = Path(__file__).resolve().parent.parent
# The flight is cut into ten slices; after each but the last the script notes how many instructions
# the machine has executed, from which labkit reads the busy share of its one processor.  The share
# is recorded only (validate.py); no busy limit is set for UnderDeck (docs/INSTRUCTOR.md).
MARKS = 10
QUANTUM_S = 0.0001  # Renode's default quantum, set explicitly because pace marks need it
BUSY_MACHINES = ("quad",)
# Renode loads the vector table's address with the ELF and forgets it at a reset: without this macro a chip that resets itself
# stands still at address 0. The plant, its clock and its logs go on.
RESET_MACRO = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'


def script(seed, seconds, elf, run_dir, baro_jump=False):
    lines = [
        f"include @{TRUSTED / 'renode' / 'QuadPlant.cs'}",
        'mach create "quad"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus.hub Seed {seed}",
        *(["sysbus.hub BaroJump 1"] if baro_jump else []),
        "sysbus.hub Line 62",
        f"sysbus.hub LogPath @{run_dir / 'plant.csv'}",
        f"sysbus.hub EventsPath @{run_dir / 'events.log'}",
        f"sysbus.hub RunSeconds {seconds}",
        f"sysbus LoadELF @{elf}",
        RESET_MACRO,
        "sysbus.hub Start 1",
        f"sysbus.usart2 CreateFileBackend @{run_dir / 'uart.txt'} true",
    ]
    resc = Resc()
    for line in lines:
        resc.raw(line)
    resc.quantum(QUANTUM_S)
    if os.environ.get("QUAD_ADVANCE_IMMEDIATELY", "1") != "0":
        resc.lift_realtime_hold()
    return resc.run_for(seconds, marks=MARKS, busy=BUSY_MACHINES).finish().text()  # finish: the end marker


def write(seed, seconds, elf, run_dir, baro_jump=False):
    run_dir = Path(run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "run.resc"
    path.write_text(script(int(seed), int(seconds), Path(elf).resolve(), run_dir, baro_jump))
    return path


def main(argv):
    if len(argv) != 5:
        raise SystemExit("usage: gen_resc.py SEED SECONDS ELF RUN_DIR")
    print(write(*argv[1:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
