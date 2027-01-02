#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4 and the SolarPlant model.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR

The memories the board does not have (Renode's fsmcBank1, rom1, rom2) are unregistered right
after the platform is loaded, and a reset of the processor starts again from flash (D8).

The platform is a text of its own beside the script (board.repl): the board's file with TIM4
clocked at 10 kHz.  Renode raises an event at every overflow of a running timer, and at the
board's frequency that was most of a run's processor time.  The plant reads the duty from the
registers the firmware writes, so only TIM4's counter and interrupts differ from the chip.
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MODEL = ROOT / "trusted/renode/SolarPlant.cs"
if not MODEL.is_file():
    MODEL = ROOT / "harness/renode/SolarPlant.cs"
RUN_US = 30_100_000          # 30 s of flight and 100 ms for the model to close its log
QUANTUM_US = 1000            # the kernel's tick; the logs are those of a 100 us quantum
TIMER4_HZ = 10_000
BOARD = "platforms/boards/stm32f4_discovery-kit.repl"


def board_repl():
    return f'using "{BOARD}"\n\ntimer4:\n    frequency: {TIMER4_HZ}\n'


def span(us):
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def script(*, elf, plan, out, quantum_us=QUANTUM_US):
    return "\n".join([
        f"include @{MODEL}",
        "logLevel 3",
        'mach create "helio"',
        f"machine LoadPlatformDescription @{out / 'board.repl'}",
        "machine LoadPlatformDescriptionFromString \"adc1: Analog.STM32_ADC @ sysbus 0x40012000 { IRQ -> nvic@18 }\"",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "plant: Miscellaneous.SolarPlant @ sysbus 0x50000000"',
        'machine LoadPlatformDescriptionFromString "gpioPortE: { 0 -> plant@0 }"',
        f"sysbus LoadELF @{elf}",
        'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"',
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.plant LogPath "{out / "solar.log"}"',
        f'sysbus.plant Plan "{plan}"',
        f'emulation SetGlobalQuantum "{span(quantum_us)}"',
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
    ap.add_argument("--quantum-us", type=int, default=QUANTUM_US)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out.resolve()
    (out / "board.repl").write_text(board_repl(), encoding="ascii")
    (out / "run.resc").write_text(script(elf=a.elf.resolve(), plan=a.plan.resolve(), out=out,
                                         quantum_us=a.quantum_us), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
