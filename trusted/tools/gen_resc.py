#!/usr/bin/env python3
"""Write plan.txt and run.resc of one TM24 smoke run.

    gen_resc.py --seed 1 --level 1 --elf firmware.elf --out OUTDIR

One STM32F4 machine (stm32f4_disco), quantum 100 us, serial execution, the TM24 C# model on
spi1 with chip select on PA4 and its level interrupt on NVIC line 62, the UART to
OUTDIR/uart.log, the model's log to OUTDIR/tm24.log, and the labkit end marker before quit.
The optional fault switches force a bad PROM CRC, the 0xFF boot window or the brown-out time.
"""
from __future__ import annotations

import argparse
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

try:
    from labkit.resc import Resc
except ImportError:
    for _p in ("/opt/labkit", str(Path.home() / "Renode_Lab_DT-factory/factory/kit")):
        if _p not in sys.path:
            sys.path.append(_p)
    from labkit.resc import Resc  # noqa: E402

import plan as tm_plan  # noqa: E402

QUANTUM_S = 0.0001
DEFAULT_SECONDS = {1: 10.0, 2: 30.0}


def _duration(seconds: float) -> str:
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    micros = round((seconds - whole) * 1_000_000)
    if micros >= 1_000_000:
        secs, micros = secs + 1, 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


def _end_marker(planned_s: float) -> list[str]:
    """The same two lines as labkit.resc.end_marker (the base image's labkit predates it)."""
    marker = f"LABKIT-END {secrets.token_hex(8)} t={planned_s:.6f}"
    write = ("import os; from Antmicro.Renode.Core import EmulationManager; "
             f"path = os.environ.get('LABKIT_END_FILE'); f = open(path or os.devnull, 'a'); f.write('{marker} at=' + "
             "str(EmulationManager.Instance.CurrentEmulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds) "
             "+ chr(10)); f.close()")
    return [f'python "{write}"', f'echo "{marker}"']


def write(seed: int, level: int, elf: str | Path, out: str | Path, *,
          seconds: float | None = None, force_prom_bad: bool = False,
          force_ff_ms: int | None = None, brownout_us: int | None = None,
          model: str | Path | None = None) -> Path:
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    d = tm_plan.draw(seed, level,
                     prom_bad=True if force_prom_bad else None,
                     ff_ms=force_ff_ms, brownout_us=brownout_us)
    plan_path = out / "plan.txt"
    tm_plan.write(d, plan_path, level=level)
    tm24_log = out / "tm24.log"
    uart_log = out / "uart.log"
    model_path = Path(model).resolve() if model is not None else ROOT / "trusted" / "renode" / "TM24.cs"
    planned = DEFAULT_SECONDS[level] if seconds is None else float(seconds)
    lines = [
        f"include @{model_path}",
        'mach create "n0"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        'machine LoadPlatformDescriptionFromString "tm24: Miscellaneous.TM24 @ spi1 { IRQ -> nvic@62 }"',
        'machine LoadPlatformDescriptionFromString "gpioPortA: { 4 -> tm24@0 }"',
        "sysbus.nvic Frequency 168000000",
        f"sysbus LoadELF @{Path(elf).resolve()}",
        f"sysbus.usart2 CreateFileBackend @{uart_log} true",
        f'sysbus.spi1.tm24 LogPath "{tm24_log}"',
        f'sysbus.spi1.tm24 Plan "{plan_path}"',
        f'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalSerialExecution true",
        # The base image's labkit predates Resc.lift_realtime_hold; the monitor command is the
        # same one the driver probe used (spike drv01-q5e/q7).
        "emulation SetGlobalAdvanceImmediately true",
        f'emulation RunFor "{_duration(planned)}"',
        *_end_marker(planned),
        "quit",
    ]
    resc = Resc()
    for line in lines:
        resc.raw(line)
    path = out / "run.resc"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Write plan.txt and run.resc of one TM24 run.")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seconds", type=float)
    ap.add_argument("--force-prom-bad", action="store_true")
    ap.add_argument("--force-ff-ms", type=int)
    ap.add_argument("--brownout-us", type=int)
    ap.add_argument("--model", type=Path)
    args = ap.parse_args(argv)
    path = write(args.seed, args.level, args.elf, args.out, seconds=args.seconds,
                 force_prom_bad=args.force_prom_bad, force_ff_ms=args.force_ff_ms,
                 brownout_us=args.brownout_us, model=args.model)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())