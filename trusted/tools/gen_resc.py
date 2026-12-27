#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one MeterPeer."""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def seconds_of(plan: Path) -> float:
    for line in plan.read_text(encoding="ascii").splitlines():
        if line.startswith("end_us "):
            return int(line.split()[1]) / 1e6
    raise ValueError(f"{plan}: no end_us")


def script(*, elf: Path, plan: Path, out: Path) -> str:
    secs = seconds_of(plan) + 0.01
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/MeterPeer.cs'}",
        "logLevel 3",
        'mach create "meter"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString '
        '"peer: Miscellaneous.MeterPeer @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus LoadELF @{elf}",
        f"sysbus.uart4 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.peer LogPath "{out / "peer.log"}"',
        f'sysbus.peer Plan "{plan}"',
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "00:00:{secs:09.6f}"',
        "sysbus.peer Finish",
        "quit",
    ]) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "run.resc").write_text(script(elf=a.elf.resolve(), plan=a.plan.resolve(),
                                           out=a.out.resolve()), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
