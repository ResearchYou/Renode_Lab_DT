#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one BusPeer.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path.append(str(KIT))
from labkit.resc import end_marker, mark_token, paced_run  # noqa: E402

# The scenario's run is cut into slices; after each but the last the script notes how many instructions the
# machine has executed.  The bus log's stamps, not the marks, time the run.
MARKS = 10
BUSY_MACHINES = ("n0",)
# Memory of Renode's stm32f4_discovery-kit.repl that the board does not have: 256 MiB at 0x60000000 and two
# writable ROM banks.  Code that jumps there would slide through zeros until the memory of the pod is used up.
UNREGISTER = ("fsmcBank1", "rom1", "rom2")
# A reset the firmware asks for restarts it from flash and keeps the RAM, as on the board. Renode keeps both
# memories but not the address of the vector table: without this macro the processor stands still at address 0.
# LoadELF here would clear the RAM (bn11rev-vtor1: 1019 resets in 0.2 s, about 20 ms of processor time each).
RESET_MACRO = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'


def end_us(plan):
    for row in plan.read_text(encoding="ascii").splitlines():
        if row.startswith("end "):
            return int(row.split()[1])
    raise ValueError(f"no end in {plan}")


def span(us):
    """RunFor's hh:mm:ss.ffffff."""
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def script(*, elf, plan, out):
    planned = end_us(plan)
    run = (planned + 10_000) / 1_000_000
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/BusPeer.cs'}",
        "logLevel 3",
        'mach create "n0"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        *[f"sysbus Unregister sysbus.{name}" for name in UNREGISTER],
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "bus: Miscellaneous.BusPeer @ sysbus 0x50000000"',
        f"sysbus LoadELF @{elf}",
        RESET_MACRO,
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.bus LogPath "{out / "bus.log"}"',
        f'sysbus.bus Plan "{plan}"',
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        *paced_run(run, marks=MARKS, quantum_s=0.0001, token=mark_token(), busy=BUSY_MACHINES),
        "sysbus.bus Finish",
        *end_marker(planned / 1_000_000),
        "quit",
    ]) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out.resolve()
    (out / "run.resc").write_text(script(elf=a.elf.resolve(), plan=a.plan.resolve(), out=out),
                                  encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
