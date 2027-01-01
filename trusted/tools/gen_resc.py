#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4 and the InterlockingPlant model.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR

The memories the board does not have (Renode's fsmcBank1, rom1, rom2) are unregistered right
after the platform is loaded, and a reset of the processor starts again from flash (D4).
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "trusted/renode/InterlockingPlant.cs"
if not MODEL.is_file():
    MODEL = ROOT / "harness/renode/InterlockingPlant.cs"
RUN_US = 122_000_000         # the model's 120 s cap and 2 s
QUANTUM = "00:00:00.000100"
# model output -> pin of port E: the six track circuits, then each point's two detections
INPUTS = ("TcAW", "TcT1", "TcM", "TcL", "TcT2", "TcAE", "P1N", "P1R", "P2N", "P2R")
OUTPUTS = 10                 # port D: P1 drive, P1 direction, P2 drive, P2 direction, six greens


def span(us):
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def script(*, elf, plan, out):
    inputs = "; ".join(f"{n} -> gpioPortE@{i}" for i, n in enumerate(INPUTS))
    outputs = "; ".join(f"{i} -> plant@{i}" for i in range(OUTPUTS))
    return "\n".join([
        f"include @{MODEL}",
        "logLevel 3",
        'mach create "raillock"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "plant: Miscellaneous.InterlockingPlant @ sysbus '
        f'0x50000000 {{ {inputs} }}"',
        f'machine LoadPlatformDescriptionFromString "gpioPortD: {{ {outputs} }}"',
        f"sysbus LoadELF @{elf}",
        'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"',
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.plant LogPath "{out / "rail.log"}"',
        f'sysbus.plant Plan "{plan}"',
        f'emulation SetGlobalQuantum "{QUANTUM}"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "{span(RUN_US)}"',
        "sysbus.plant Finish",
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
