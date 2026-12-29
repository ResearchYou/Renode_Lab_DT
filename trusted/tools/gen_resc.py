#!/usr/bin/env python3
"""Write the Renode script of one TimeCage run: one STM32F4, one OvenBench."""
from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUANTUM_S = 0.0001


def seconds_of(plan: Path) -> float:
    for line in plan.read_text(encoding="ascii").splitlines():
        if line.startswith("end_us "):
            return int(line.split()[1]) / 1e6
    raise ValueError(f"{plan}: no end_us")


def script(*, elf: Path, plan: Path, out: Path, logging: bool = True, marks: int = 0) -> str:
    secs = seconds_of(plan) + 0.01
    lines = [
        f"include @{ROOT / 'trusted/renode/OvenBench.cs'}",
        "logLevel 3",
        "emulation SetGlobalSerialExecution true",
        'mach create "oven"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "oven: Miscellaneous.OvenBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus LoadELF @{elf}",
        f"sysbus.usart2 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.oven LogPath "{out / "oven.log"}"',
        f'sysbus.oven StatsPath "{out / "stats.txt"}"',
        f"sysbus.oven Logging {'true' if logging else 'false'}",
        f'sysbus.oven Plan "{plan}"',
        "emulation SetGlobalAdvanceImmediately true",
    ]
    if marks:
        from labkit.resc import mark_token, paced_run
        lines.append(f'emulation SetGlobalQuantum "00:00:{QUANTUM_S:09.6f}"')
        lines += paced_run(secs, marks=marks, quantum_s=QUANTUM_S, token=mark_token())
    else:
        lines.append(f'emulation RunFor "00:00:{secs:09.6f}"')
    lines += [
        "sysbus.oven Finish",
        "quit",
    ]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-logging", action="store_true")
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "run.resc").write_text(script(elf=args.elf.resolve(), plan=args.plan.resolve(),
                                              out=args.out.resolve(),
                                              logging=not args.no_logging), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
