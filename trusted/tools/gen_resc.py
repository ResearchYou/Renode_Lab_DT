#!/usr/bin/env python3
"""Write the Renode script of one uv03 smoke run.

Modes:
  one   one STM32F4 controller (SMOKE_MODE=1), one SignalHead, 16 s default;
  five  four controllers (same SMOKE_MODE=2 ELF, ids from straps) + one centre
        (SMOKE_MODE=3) on one UART hub, 60 or 90 virtual s.
Wiring A is the named-GPIO-property form (button -> gpioPortC@0 ...), B is the
reversed gpio port map, C is the separate-line form.  --hub logger adds
BusLogger.cs as a fifth hub peer; builtin uses only per-node radio files.
"""
from __future__ import annotations

import argparse
import math
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

LAMP_PINS = 8
LAMP_PORT = "gpioPortB"
IN_PORT = "gpioPortC"
CLOCK_HZ = 168_000_000
QUANTUM_US = 100


def _duration(seconds: float) -> str:
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    micros = round((seconds - whole) * 1_000_000)
    if micros >= 1_000_000:
        secs += 1
        micros = 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


def _end_marker(planned_s: float) -> list[str]:
    marker = f"LABKIT-END {secrets.token_hex(8)} t={planned_s:.6f}"
    write = ("import os; from Antmicro.Renode.Core import EmulationManager; "
             f"path = os.environ.get('LABKIT_END_FILE'); f = open(path or os.devnull, 'a'); f.write('{marker} at=' + "
             "str(EmulationManager.Instance.CurrentEmulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds) "
             "+ chr(10)); f.close()")
    return [f'python "{write}"', f'echo "{marker}"']


def signal_head_lines(name: str, wiring: str) -> list[str]:
    base = f"{name}: Miscellaneous.SignalHead @ sysbus 0x50000000"
    if wiring == "A":
        return [f'machine LoadPlatformDescriptionFromString "{base} {{ button -> {IN_PORT}@0; fault -> {IN_PORT}@1; strap0 -> {IN_PORT}@2; strap1 -> {IN_PORT}@3 }}"']
    if wiring == "B":
        return [f'machine LoadPlatformDescriptionFromString "{base}"',
                f'machine LoadPlatformDescriptionFromString "{IN_PORT}: {{ 0 -> {name}@0; 1 -> {name}@1; 2 -> {name}@2; 3 -> {name}@3 }}"']
    if wiring == "C":
        return [f'machine LoadPlatformDescriptionFromString "{base} {{ button -> {IN_PORT} 0; fault -> {IN_PORT} 1; strap0 -> {IN_PORT} 2; strap1 -> {IN_PORT} 3 }}"']
    raise ValueError("wiring")


def lamp_map_line(name: str) -> str:
    pairs = "; ".join(f"{p} -> {name}@{p}" for p in range(LAMP_PINS))
    return f'machine LoadPlatformDescriptionFromString "{LAMP_PORT}: {{ {pairs} }}"'


def write_plan(path: Path, *, strap: int, bounce_seed: int, presses_us=(),
               fault_assert_us=(), fault_clear_us=()) -> None:
    lines = ["SIGNALHEAD 1", f"strap {strap}", f"bounce_seed {bounce_seed}"]
    for t in presses_us:
        lines.append(f"btn_press_us {int(t)}")
    for t in fault_assert_us:
        lines.append(f"fault_assert_us {int(t)}")
    for t in fault_clear_us:
        lines.append(f"fault_clear_us {int(t)}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write(*, mode: str, out: Path, seconds: float, elf_one: Path | None = None,
          elf_ctl: Path | None = None, elf_centre: Path | None = None,
          wiring: str = "A", hub: str = "builtin", ppm: tuple[int, int, int, int] = (180, -220, 270, -300),
          quantum_us: int = QUANTUM_US, serial: bool = True, advance: bool = True,
          reverse: bool = False, idle_last: bool = False,
          late_settings: bool = False) -> Path:
    out = Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    lines: list[str] = []
    if hub == "logger":
        lines.append(f"include @{ROOT / 'trusted/renode/BusLogger.cs'}")
    if mode == "five_csharp":
        lines.append(f"include @{ROOT / 'trusted/renode/CentreModel.cs'}")
    lines.append(f"include @{ROOT / 'trusted/renode/SignalHead.cs'}")
    lines.append("logLevel 3")
    if serial:
        lines.append("emulation SetGlobalSerialExecution true")
    lines.append(f'emulation SetGlobalQuantum "00:00:00.{quantum_us:06d}"')

    if mode == "one":
        if elf_one is None:
            raise ValueError("--elf-one required in one mode")
        plan = out / "plan0.txt"
        presses = [11_000_000 + i * 150_000 for i in range(20)]
        asserts = [11_050_000 + i * 150_000 for i in range(20)]
        clears = [t + 20_000 for t in asserts]
        write_plan(plan, strap=3, bounce_seed=17, presses_us=presses,
                   fault_assert_us=asserts, fault_clear_us=clears)
        lines += [
            'mach create "n0"',
            "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
            f"sysbus.nvic Frequency {CLOCK_HZ}",
        ]
        lines += signal_head_lines("sh0", wiring)
        lines.append(lamp_map_line("sh0"))
        lines += [
            f"sysbus LoadELF @{Path(elf_one).resolve()}",
            f'sysbus.usart2 CreateFileBackend @{out / "console0.log"} true',
            f'sysbus.usart3 CreateFileBackend @{out / "n0.radio"} true',
            f'sysbus.sh0 LogPath "{out / "lamps0.log"}"',
            f'sysbus.sh0 IoLogPath "{out / "io0.log"}"',
            f'sysbus.sh0 Plan "{plan}"',
        ]
        if hub == "logger":
            lines += [
                'machine LoadPlatformDescriptionFromString "buslog: Miscellaneous.BusLogger @ sysbus 0x50000100"',
                f'sysbus.buslog LogPath "{out / "bus.log"}"',
            ]
        lines.append('emulation CreateUARTHub "rs485"')
        lines.append('mach set "n0"')
        lines.append("connector Connect sysbus.usart3 rs485")
        if advance:
            lines.append("emulation SetGlobalAdvanceImmediately true")
        lines.append(f'emulation RunFor "{_duration(seconds)}"')
        lines += _end_marker(seconds)
        lines.append("quit")
    elif mode in ("five", "five_csharp"):
        if elf_ctl is None or (mode == "five" and elf_centre is None):
            raise ValueError("--elf-ctl and (for five) --elf-centre required")
        names = ["c0", "c1", "c2", "c3"]
        order = list(enumerate(names))
        for i, name in (order[::-1] if reverse else order):
            plan = out / f"plan{i}.txt"
            write_plan(plan, strap=i, bounce_seed=1 + i)
            hz = round(CLOCK_HZ * (1 + ppm[i] * 1e-6))
            lines += [
                f'mach create "{name}"',
                "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
                f"sysbus.nvic Frequency {hz}",
            ]
            lines += signal_head_lines(f"sh{i}", wiring)
            lines.append(lamp_map_line(f"sh{i}"))
            if hub == "logger" and i == 0:
                lines.append('machine LoadPlatformDescriptionFromString "buslog: Miscellaneous.BusLogger @ sysbus 0x50000100"')
                lines.append(f'sysbus.buslog LogPath "{out / "bus.log"}"')
            if mode == "five_csharp" and i == 0:
                lines.append('machine LoadPlatformDescriptionFromString "centre_model: Miscellaneous.CentreModel @ sysbus 0x50000100"')
                lines.append(f'sysbus.centre_model LogPath "{out / "centre.log"}"')
                lines.append(f'sysbus.centre_model BusLogPath "{out / "bus.log"}"')
            lines += [
                f"sysbus LoadELF @{Path(elf_ctl).resolve()}",
                f'sysbus.usart2 CreateFileBackend @{out / f"console{i}.log"} true',
                f'sysbus.usart3 CreateFileBackend @{out / f"{name}.radio"} true',
                f'sysbus.sh{i} LogPath "{out / f"lamps{i}.log"}"',
                f'sysbus.sh{i} IoLogPath "{out / f"io{i}.log"}"',
                f'sysbus.sh{i} Plan "{plan}"',
            ]
        if idle_last:
            # a fifth machine that executes nothing, created after the controllers
            lines += [
                'mach create "idle"',
                "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
                "sysbus.cpu IsHalted true",
            ]
        if mode == "five":
            lines += [
                'mach create "centre"',
                "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
                f"sysbus.nvic Frequency {CLOCK_HZ}",
                f"sysbus LoadELF @{Path(elf_centre).resolve()}",
                f'sysbus.usart2 CreateFileBackend @{out / "centre.log"} true',
                f'sysbus.usart3 CreateFileBackend @{out / "centre.radio"} true',
            ]
        lines.append('emulation CreateUARTHub "rs485"')
        for name in names:
            lines.append(f'mach set "{name}"')
            lines.append("connector Connect sysbus.usart3 rs485")
        if mode == "five":
            lines.append('mach set "centre"')
            lines.append("connector Connect sysbus.usart3 rs485")
        if hub == "logger":
            lines += ['mach set "c0"', "connector Connect sysbus.buslog rs485"]
        if mode == "five_csharp":
            lines += ['mach set "c0"', "connector Connect sysbus.centre_model rs485", "sysbus.centre_model Start 1"]
        if advance:
            lines.append("emulation SetGlobalAdvanceImmediately true")
        lines.append(f'emulation RunFor "{_duration(seconds)}"')
        lines += _end_marker(seconds)
        lines.append("quit")
    elif mode == "centre_only":
        # tiny hub preflight with the centre alone: checks BusLogger compiles/receives
        if elf_centre is None:
            raise ValueError("--elf-centre required")
        lines += [
            'mach create "centre"',
            "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
            f"sysbus.nvic Frequency {CLOCK_HZ}",
        ]
        if hub == "logger":
            lines += [
                'machine LoadPlatformDescriptionFromString "buslog: Miscellaneous.BusLogger @ sysbus 0x50000100"',
                f'sysbus.buslog LogPath "{out / "bus.log"}"',
            ]
        lines += [
            f"sysbus LoadELF @{Path(elf_centre).resolve()}",
            f'sysbus.usart2 CreateFileBackend @{out / "centre.log"} true',
            f'sysbus.usart3 CreateFileBackend @{out / "centre.radio"} true',
            'emulation CreateUARTHub "rs485"',
            'mach set "centre"',
            "connector Connect sysbus.usart3 rs485",
        ]
        if hub == "logger":
            lines.append("connector Connect sysbus.buslog rs485")
        lines += [
            *(["emulation SetGlobalAdvanceImmediately true"] if advance else []),
            f'emulation RunFor "{_duration(seconds)}"',
            *_end_marker(seconds),
            "quit",
        ]
    else:
        raise ValueError(mode)

    if late_settings:
        # the two emulation settings after every machine exists, just before the run
        early = [x for x in lines if x.startswith(("emulation SetGlobalSerialExecution",
                                                   "emulation SetGlobalQuantum"))]
        lines = [x for x in lines if x not in early]
        run_at = next(i for i, x in enumerate(lines) if x.startswith("emulation RunFor"))
        lines[run_at:run_at] = early
    path = out / "run.resc"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=("one", "five", "five_csharp", "centre_only"), required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--elf-one", type=Path)
    ap.add_argument("--elf-ctl", type=Path)
    ap.add_argument("--elf-centre", type=Path)
    ap.add_argument("--wiring", choices=("A", "B", "C"), default="A")
    ap.add_argument("--hub", choices=("builtin", "logger"), default="builtin")
    ap.add_argument("--quantum-us", type=int, default=QUANTUM_US)
    ap.add_argument("--no-serial", action="store_true")
    ap.add_argument("--no-advance", action="store_true")
    ap.add_argument("--reverse", action="store_true", help="create c3 first, c0 last")
    ap.add_argument("--idle-last", action="store_true")
    ap.add_argument("--late-settings", action="store_true")
    args = ap.parse_args(argv)
    secs = args.seconds if args.seconds is not None else (16.0 if args.mode == "one" else (0.8 if args.mode == "centre_only" else 60.0))
    print(write(mode=args.mode, out=args.out, seconds=secs, elf_one=args.elf_one,
                elf_ctl=args.elf_ctl, elf_centre=args.elf_centre, wiring=args.wiring,
                hub=args.hub, quantum_us=args.quantum_us, serial=not args.no_serial,
                advance=not args.no_advance, reverse=args.reverse, idle_last=args.idle_last,
                late_settings=args.late_settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())