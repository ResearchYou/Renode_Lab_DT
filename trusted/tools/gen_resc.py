#!/usr/bin/env python3
"""Write the Renode .resc of one plant run: gen_resc.py SEED SECONDS ELF OUTDIR."""

import sys
from pathlib import Path


def main(argv):
    if len(argv) != 5:
        raise SystemExit("usage: gen_resc.py SEED SECONDS ELF OUTDIR")
    seed = int(argv[1])
    seconds = int(argv[2])
    elf = Path(argv[3]).resolve()
    outdir = Path(argv[4])
    if outdir.suffix == ".resc":
        resc = outdir
        outdir = resc.parent
    else:
        resc = outdir / "run.resc"
    outdir.mkdir(parents=True, exist_ok=True)

    trusted = Path(__file__).resolve().parent.parent
    plant_cs = trusted / "renode" / "QuadPlant.cs"

    lines = [
        f"include @{plant_cs}",
        'mach create "quad"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "hub: Miscellaneous.QuadPlant @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus.hub Seed {seed}",
        "sysbus.hub Line 62",
        "sysbus.hub LogPath @/tmp/run/plant.csv",
        "sysbus.hub EventsPath @/tmp/run/events.log",
        f"sysbus.hub RunSeconds {seconds}",
        f"sysbus LoadELF @{elf}",
        "sysbus.hub Start 1",
        "sysbus.usart2 CreateFileBackend @/tmp/out/uart.txt true",
        f'emulation RunFor "00:00:{seconds:02d}.000000"',
        "quit",
    ]
    resc.write_text("\n".join(lines) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))