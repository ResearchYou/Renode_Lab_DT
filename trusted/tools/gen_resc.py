#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, CargoBench and CN128 on spi1 (CS PA4).

    gen_resc.py --elf build/zephyr/zephyr.elf --plan plan.txt --out DIR

The reset macro is the cold restart of a cut, and of a reset the firmware asks for: before it
loads the program it fills everything a program can write like RAM and that lives through a
reset (SRAM and CCM with 0xA5, the processor's flash with FF), and it puts the RTC's backup
registers and the option control register back to their first values.  The memories the board does
not have are taken away.  The chip's array lives in the C# model and is not touched by it.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# the model ends the run itself (it halts the processor at END) and writes GIVEUP after this much
# virtual time (CargoBench.cs, RunLimitUs1 and 2); RunFor is that and 1 s
LIMIT_S = {1: 20, 2: 60}
# Renode's F4 platform file: sram is 256 KiB (the F407 has 128), the CCM is 64 KiB, flash 2 MiB
FILLS = (("fill_flash.bin", 0x08000000, 2048 * 1024, 0xFF),
         ("fill_sram.bin", 0x20000000, 256 * 1024, 0xA5),
         ("fill_ccm.bin", 0x10000000, 64 * 1024, 0xA5))
# not on the board, or the system memory of the chip: Zephyr needs none of them at boot
UNREGISTER = ("fsmcBank1", "rom1", "rom2")
# registers that keep what a program wrote (run cl03-p4): 20 words of RTC_BKPxR, and FLASH_OPTCR,
# which takes a value after its two keys and is locked again by bit 0
REGISTERS = tuple((0x40002850 + 4 * i, 0) for i in range(20)) + (
    (0x40023C08, 0x08192A3B), (0x40023C08, 0x4C5D6E7F), (0x40023C14, 0x0FFFAAED))


def level_of(plan):
    for line in Path(plan).read_text(encoding="ascii").splitlines():
        if line.startswith("level "):
            return int(line.split()[1])
    raise ValueError(f"{plan}: no level line")


def script(*, elf, plan, out, level):
    fills = "; ".join(f"sysbus LoadBinary @{out / name} 0x{base:08X}" for name, base, _, _ in FILLS)
    fills += "".join(f"; sysbus WriteDoubleWord 0x{at:08X} 0x{value:08X}" for at, value in REGISTERS)
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/CargoBench.cs'}",
        "logLevel 3",
        'mach create "cargo"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        'machine LoadPlatformDescriptionFromString "bench: Miscellaneous.CargoBench @ sysbus '
        '0x50000000 { IRQ -> nvic@62 }"',
        'machine LoadPlatformDescriptionFromString "cn128: Miscellaneous.CN128 @ spi1"',
        'machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> cn128@0 }"',
        *[f"sysbus Unregister sysbus.{name}" for name in UNREGISTER],
        f'macro reset "{fills}; sysbus LoadELF @{elf}; sysbus.nvic Frequency 168000000"',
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
        f'emulation RunFor "00:{(LIMIT_S[level] + 1) // 60:02d}:{(LIMIT_S[level] + 1) % 60:02d}.000000"',
        "quit",
    ]) + "\n"


def write_fills(out):
    """Write the three memory fills into ``out``; the commands that load them are in script()."""
    out = Path(out)
    for name, _, size, value in FILLS:
        (out / name).write_bytes(bytes([value]) * size)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out.resolve()
    write_fills(out)
    (out / "run.resc").write_text(script(elf=a.elf.resolve(), plan=a.plan.resolve(), out=out,
                                         level=level_of(a.plan)), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
