#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one PanelPlant and its SPI display.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

try:
    from labkit.resc import mark_token, paced_run
except ImportError:
    import sys
    for _p in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
        if _p not in sys.path:
            sys.path.append(_p)
    from labkit.resc import mark_token, paced_run

QUANTUM_S = 0.0001
MARKS = 10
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
    planned_s = (end_us(plan) + 10_000) / 1_000_000
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/PanelPlant.cs'}",
        "logLevel 3",
        'mach create "n0"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "plant: Miscellaneous.PanelPlant @ sysbus '
        '0x50000000 { A -> gpioPortC@0; B -> gpioPortC@1; Silence -> gpioPortC@2; '
        'Ack -> gpioPortC@3; Push -> gpioPortC@4 }"',
        'machine LoadPlatformDescriptionFromString "display: Miscellaneous.PanelDisplay @ spi1"',
        'machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> display@0 }"',
        'machine LoadPlatformDescriptionFromString "gpioPortB: { 5 -> plant@0; 6 -> plant@1 }"',
        f"sysbus LoadELF @{elf}",
        RESET_MACRO,
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.plant LogPath "{out / "panel.log"}"',
        f'sysbus.plant Plan "{plan}"',
        f'emulation SetGlobalQuantum "{span(100)}"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        *paced_run(planned_s, marks=MARKS, quantum_s=QUANTUM_S, token=mark_token(), busy=("n0",)),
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
