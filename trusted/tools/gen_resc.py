#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4 and the StagePlant model.

    gen_resc.py --elf zephyr.elf --plan plan.txt --out DIR

The memories the board does not have (Renode's fsmcBank1, rom1, rom2) are unregistered right
after the platform is loaded (SPEC delta D4).
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# The staged tree has trusted/renode under ROOT; an image puts the harness at /workspace/harness.
MODEL = ROOT / "trusted/renode/StagePlant.cs"
if not MODEL.is_file():
    MODEL = ROOT / "harness/renode/StagePlant.cs"
RUN_US = 41_000_000          # the model's 40 s cap and 1 s
# Renode's stm32f4.repl runs every timer at 10 MHz. Zephyr sets the board to 168 MHz with APB1 / 4 and
# APB2 / 2, so the timers of APB1 count at 84 MHz and those of APB2 at 168 MHz (RM0090, clock tree).
TIMER_HZ = {n: 168_000_000 if n in (1, 8, 9, 10, 11) else 84_000_000 for n in range(1, 15)}
# An interrupt that falls together with another timer's can be served as late as the end of the quantum. At 100 us
# that made 616 and 436 us of two intervals of 526 us, and 436 us is faster than the rotor follows; at 20 us the
# worst was 16 us off (ss02x-q, 38000 pulses), for 44 % more wall time.
QUANTUM = "00:00:00.000020"


def span(us):
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def script(*, elf, plan, out):
    return "\n".join([
        f"include @{MODEL}",
        "logLevel 3",
        'mach create "stage"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        "sysbus.nvic Frequency 168000000",
        *(f"sysbus.timer{n} Frequency {hz}" for n, hz in TIMER_HZ.items()),
        'machine LoadPlatformDescriptionFromString "plant: Miscellaneous.StagePlant @ sysbus '
        '0x50000000 { IRQ -> nvic@62; HomeX -> gpioPortC@6; HomeY -> gpioPortC@7; Mark -> gpioPortC@8 }"',
        'machine LoadPlatformDescriptionFromString "gpioPortD: { 0 -> plant@0; 1 -> plant@1; 2 -> plant@2; 3 -> plant@3; 4 -> plant@4; 5 -> plant@5 }"',
        f"sysbus LoadELF @{elf}",
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.plant LogPath "{out / "stage.log"}"',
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
