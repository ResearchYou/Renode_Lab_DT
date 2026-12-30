#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, CargoBench and CN128 on spi1 (CS PA4).

    gen_resc.py --elf build/zephyr/zephyr.elf --plan plan.txt --out DIR

The reset macro is the cold restart of a cut: it reloads the program and fills both RAM banks
with 0xA5.  The chip's array lives in the C# model and is not touched by it.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# the model ends the run itself (it halts the processor at END); this only bounds a run that
# never gets there
RUN_FOR = "00:00:20.000000"


def script(*, elf, plan, out):
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/CargoBench.cs'}",
        "logLevel 3",
        'mach create "cargo"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        'machine LoadPlatformDescriptionFromString "bench: Miscellaneous.CargoBench @ sysbus '
        '0x50000000 { IRQ -> nvic@62 }"',
        'machine LoadPlatformDescriptionFromString "cn128: Miscellaneous.CN128 @ spi1"',
        'machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> cn128@0 }"',
        f'macro reset "sysbus LoadELF @{elf}; sysbus.nvic Frequency 168000000; '
        f'sysbus LoadBinary @{out / "fill128.bin"} 0x20000000; '
        f'sysbus LoadBinary @{out / "fill64.bin"} 0x10000000"',
        "runMacro $reset",
        f"sysbus.usart2 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.bench LogPath "{out / "cargo.log"}"',
        f'sysbus.bench ChipLogPath "{out / "chip.log"}"',
        f'sysbus.bench ImagePath "{out / "image.bin"}"',
        f'sysbus.bench TracePath "{out / "trace.log"}"',
        f'sysbus.bench Plan "{plan}"',
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "{RUN_FOR}"',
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
    (out / "fill128.bin").write_bytes(b"\xa5" * (128 * 1024))
    (out / "fill64.bin").write_bytes(b"\xa5" * (64 * 1024))
    (out / "run.resc").write_text(script(elf=a.elf.resolve(), plan=a.plan.resolve(), out=out),
                                  encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
