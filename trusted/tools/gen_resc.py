#!/usr/bin/env python3
"""Write the Renode script of one flight: gen_resc.py SEED SECONDS ELF RUN_DIR.

The plant's logs, the UART log and run.resc go to RUN_DIR. Renode holds virtual time back to real
time; QUAD_ADVANCE_IMMEDIATELY=1 in the grader's environment lifts that. It is off until a run
has shown that plant.csv stays the same (docs/MEASUREMENTS.md)."""

import os
import sys
from pathlib import Path

TRUSTED = Path(__file__).resolve().parent.parent


def script(seed, seconds, elf, run_dir):
    lines = [
        f"include @{TRUSTED / 'renode' / 'QuadPlant.cs'}",
        'mach create "quad"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus.hub Seed {seed}",
        "sysbus.hub Line 62",
        f"sysbus.hub LogPath @{run_dir / 'plant.csv'}",
        f"sysbus.hub EventsPath @{run_dir / 'events.log'}",
        f"sysbus.hub RunSeconds {seconds}",
        f"sysbus LoadELF @{elf}",
        "sysbus.hub Start 1",
        f"sysbus.usart2 CreateFileBackend @{run_dir / 'uart.txt'} true",
        f'emulation RunFor "00:00:{seconds:02d}.000000"',
        "quit",
    ]
    if os.environ.get("QUAD_ADVANCE_IMMEDIATELY", "0") == "1":
        lines.insert(-2, "emulation SetGlobalAdvanceImmediately true")
    return "\n".join(lines) + "\n"


def write(seed, seconds, elf, run_dir):
    run_dir = Path(run_dir).resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    path = run_dir / "run.resc"
    path.write_text(script(int(seed), int(seconds), Path(elf).resolve(), run_dir))
    return path


def main(argv):
    if len(argv) != 5:
        raise SystemExit("usage: gen_resc.py SEED SECONDS ELF RUN_DIR")
    print(write(*argv[1:]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
