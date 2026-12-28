#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one MotorPlant.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def end_us(plan):
    for row in plan.read_text(encoding="ascii").splitlines():
        if row.startswith("end_us "):
            return int(row.split()[1])
    raise ValueError(f"no end_us in {plan}")


def span(us):
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def script(*, elf, plan, out):
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/MotorPlant.cs'}",
        "logLevel 3",
        'mach create "n0"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "plant: Miscellaneous.MotorPlant @ sysbus '
        '0x50000000 { HallA -> gpioPortB@5; HallB -> gpioPortB@6; HallC -> gpioPortB@7; '
        'Over -> gpioPortB@8 }"',
        f"sysbus LoadELF @{elf}",
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.plant LogPath "{out / "motor.log"}"',
        f'sysbus.plant Plan "{plan}"',
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "{span(end_us(plan) + 10_000)}"',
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