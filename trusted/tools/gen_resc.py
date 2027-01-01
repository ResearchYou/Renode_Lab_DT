#!/usr/bin/env python3
"""Write the Renode script of one uv03 smoke run.

Modes:
  one   one STM32F4 controller (SMOKE_MODE=1), one SignalHead, 16 s default;
  five  four controllers (same SMOKE_MODE=2 ELF, ids from straps) + one centre
        (SMOKE_MODE=3) on one UART hub, 60 or 90 virtual s.
With --plan DIR (the files of `corridor.py plan`) it writes the run of the scenario: four
controllers c0..c3 with the plan's clocks, a 400 us quantum, the C# centre on c3 at level 2,
the configuration block, and at the end the models' Finish (SysTick reload, END markers).

Wiring A is the named-GPIO-property form (button -> gpioPortC@0 ...), B is the
reversed gpio port map, C is the separate-line form.  --hub logger adds
BusLogger.cs as a fifth hub peer; builtin uses only per-node radio files.
"""
from __future__ import annotations

import argparse
import math
import os
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools")]
import corridor  # noqa: E402
import tickwatch  # noqa: E402
sys.path.append(os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit.resc import end_marker, mark_token, paced_run  # noqa: E402

LAMP_PINS = 8
LAMP_PORT = "gpioPortB"
IN_PORT = "gpioPortC"
CLOCK_HZ = 168_000_000
QUANTUM_US = 100            # the step-1 modes
PLAN_QUANTUM_US = 400       # the scenario
# The scenario's run is cut into slices; after each but the last the script notes how many instructions every
# controller has executed, which is what the busy limit of grade.py reads.
MARKS = 10
BUSY_MACHINES = ("c0", "c1", "c2", "c3")
# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM banks.  Code
# that jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")
# A reset the firmware asks for restarts it from flash and keeps the RAM, as on the board. Renode keeps both
# memories but not the address of the vector table: without this macro the processor stands still at address 0.
RESET_MACRO = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'
TREE_INPUTS = (8, 9)        # button and fault pins of the given main.c (port C)
CFG_MAGIC = 0x55564346      # "UVCF": the firmware's configuration block was delivered


def _duration(seconds: float) -> str:
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    micros = round((seconds - whole) * 1_000_000)
    if micros >= 1_000_000:
        secs += 1
        micros = 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


def signal_head_lines(name: str, wiring: str, inputs: tuple[int, int] = (0, 1)) -> list[str]:
    """inputs: the port C pins of (button, fault); wiring B and C are uv03 probes on 0 and 1.

    The emulated EXTI line n fires for pin n of every port and stays high while any of them is
    high, so an interrupt input must not share its number with a lamp (port B pins 0..7):
    on PC0 a press during a lit MAIN red (PB0) raised no interrupt (uv08-second).
    """
    base = f"{name}: Miscellaneous.SignalHead @ sysbus 0x50000000"
    if wiring == "A":
        return [f'machine LoadPlatformDescriptionFromString "{base} {{ button -> {IN_PORT}@{inputs[0]}; fault -> {IN_PORT}@{inputs[1]}; strap0 -> {IN_PORT}@2; strap1 -> {IN_PORT}@3 }}"']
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
    """A head plan of the step-1 modes: the same format as `corridor.py plan` writes."""
    rng = random.Random(bounce_seed)
    edges = []
    for t in presses_us:
        edges += corridor._bounce_edges(rng, t / 1000)[0]
        edges.append((int(t) + corridor.PRESS_HOLD_MS * 1000, 0))
    lines = ["UVHEAD 1", f"strap {strap}"]
    lines += [f"edge {t} {lv}" for t, lv in sorted(edges, key=lambda e: e[0])]
    lines += [f"fault_assert {int(t)}" for t in fault_assert_us]
    lines += [f"fault_clear {int(t)}" for t in fault_clear_us]
    path.write_text("\n".join(lines + ["END"]) + "\n", encoding="ascii")


def write_centre_plan(path: Path, seconds: float) -> None:
    """The step-1 centre: SYNC every second from 500 ms and 20 broadcasts from 2 s."""
    frames = [(t, "SYNC", corridor.build_frame(0x0F, 1, (t // 1000).to_bytes(4, "big")))
              for t in range(500_000, int(seconds * 1e6), 1_000_000)]
    frames += [(t * 1_000_000, "BCAST", corridor.build_frame(0x0F, 2, b"\0"))
               for t in range(2, 22) if t < seconds]
    lines = ["UVCENTRE 1"] + [f"frame {t} {k} {f.hex()}"
                              for t, k, f in sorted(frames, key=lambda x: x[0])]
    path.write_text("\n".join(lines + ["END"]) + "\n", encoding="ascii")


def read_run_plan(path: Path) -> dict:
    """run.plan of `corridor.py plan`; anything incomplete or unknown is an error."""
    lines = path.read_text(encoding="ascii").splitlines()
    if len(lines) < 3 or lines[0] != "UVRUN 1" or lines[-1] != "END":
        raise ValueError(f"{path}: not a complete UVRUN 1 plan")
    run: dict = {"nvic_hz": {}, "width_mm": {}, "offset_ms": {}}
    for line in lines[1:-1]:
        words = line.split(" ")
        if words[0] in ("level", "end_us", "cycle_ms", "main_ms", "cross_ms") and len(words) == 2:
            run[words[0]] = int(words[1])
        elif words[0] in ("nvic_hz", "width_mm", "offset_ms") and len(words) == 3:
            run[words[0]][int(words[1])] = int(words[2])
        else:
            raise ValueError(f"{path}: bad line {line!r}")
    if (run.get("level") not in (1, 2) or any(k not in run for k in ("end_us", "cycle_ms", "main_ms", "cross_ms"))
            or any(sorted(run[k]) != [0, 1, 2, 3] for k in ("nvic_hz", "width_mm", "offset_ms"))):
        raise ValueError(f"{path}: incomplete run plan")
    return run


def write_from_plan(*, plan: Path, elf_ctl: Path, out: Path, quantum_us: int = PLAN_QUANTUM_US,
                    seconds: float | None = None, base_plan: bool = False) -> Path:
    """The script of one scenario run.

    The crossing width reaches the firmware as two words written, after LoadELF and before the
    machine runs, to the symbols uv_cfg_magic and uv_cfg_width_mm.  The given main.c keeps them
    in .noinit, which Zephyr's boot neither zeroes nor copies over, so one ELF serves all four
    controllers and every seed without a rebuild.  The node id comes from the straps.
    With base_plan (a firmware tree built on the given main.c, not the smoke firmware) the base
    plan is written too: uv_cfg_cycle_ms, uv_cfg_main_ms and uv_cfg_offset<i>_ms.
    """
    plan, out = Path(plan).resolve(), Path(out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    run = read_run_plan(plan / "run.plan")
    level = run["level"]
    secs = run["end_us"] / 1e6 if seconds is None else seconds
    lines = []
    if level == 2:
        lines.append(f"include @{ROOT / 'trusted/renode/CentreModel.cs'}")
    lines += [
        f"include @{ROOT / 'trusted/renode/SignalHead.cs'}",
        "logLevel 3",
        "emulation SetGlobalSerialExecution true",
        f'emulation SetGlobalQuantum "00:00:00.{quantum_us:06d}"',
    ]
    for i in range(4):
        lines += [f'mach create "c{i}"',
                  "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
                  *[f"sysbus Unregister sysbus.{name}" for name in NOT_ON_THE_BOARD],
                  f"sysbus.nvic Frequency {run['nvic_hz'][i]}"]
        lines += signal_head_lines(f"sh{i}", "A", TREE_INPUTS if base_plan else (0, 1))
        lines.append(lamp_map_line(f"sh{i}"))
        if level == 2 and i == 3:       # the last machine's timers and interrupts are on time
            lines += [
                'machine LoadPlatformDescriptionFromString "centre_model: Miscellaneous.CentreModel @ sysbus 0x50000100"',
                f'sysbus.centre_model LogPath "{out / "centre.log"}"',
                f'sysbus.centre_model BusLogPath "{out / "bus.log"}"',
                f'sysbus.centre_model Plan "{plan / "centre.plan"}"',
            ]
        lines += [
            f"sysbus LoadELF @{Path(elf_ctl).resolve()}",
            RESET_MACRO,
            *tickwatch.resc_lines(out / f"tick{i}.log"),
            f'sysbus WriteDoubleWord `sysbus GetSymbolAddress "uv_cfg_magic"` 0x{CFG_MAGIC:08X}',
            f'sysbus WriteDoubleWord `sysbus GetSymbolAddress "uv_cfg_width_mm"` {run["width_mm"][i]}',
            *([f'sysbus WriteDoubleWord `sysbus GetSymbolAddress "uv_cfg_{name}"` {value}'
               for name, value in [("cycle_ms", run["cycle_ms"]), ("main_ms", run["main_ms"]),
                                      ("cross_ms", run["cross_ms"])]
               + [(f"offset{j}_ms", run["offset_ms"][j]) for j in range(4)]] if base_plan else []),
            f'sysbus.usart2 CreateFileBackend @{out / f"console{i}.log"} true',
            f'sysbus.sh{i} LogPath "{out / f"lamps{i}.log"}"',
            f'sysbus.sh{i} IoLogPath "{out / f"io{i}.log"}"',
            f'sysbus.sh{i} Plan "{plan / f"head{i}.plan"}"',
        ]
    lines.append('emulation CreateUARTHub "rs485"')
    for i in range(4):
        lines += [f'mach set "c{i}"', "connector Connect sysbus.usart3 rs485"]
    if level == 2:
        lines += ['mach set "c3"', "connector Connect sysbus.centre_model rs485",
                  "sysbus.centre_model Start 1"]
    lines += ["emulation SetGlobalAdvanceImmediately true",
              *paced_run(secs, marks=MARKS, quantum_s=quantum_us / 1e6, token=mark_token(), busy=BUSY_MACHINES)]
    for i in range(4):
        lines += [f'mach set "c{i}"', f"sysbus.sh{i} Finish"]
    if level == 2:
        lines += ['mach set "c3"', "sysbus.centre_model Finish"]
    else:       # a silent bus: bus.log holds its end marker only
        lines.append(f'python "open({str(out / "bus.log")!r}, \'w\').write(\'{round(secs * 1e6)} END\' + chr(10))"')
    lines += end_marker(secs)
    lines.append("quit")
    path = out / "run.resc"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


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
            RESET_MACRO,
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
        lines += end_marker(seconds)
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
                write_centre_plan(out / "centre.plan", seconds)
                lines.append(f'sysbus.centre_model Plan "{out / "centre.plan"}"')
            lines += [
                f"sysbus LoadELF @{Path(elf_ctl).resolve()}",
                RESET_MACRO,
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
        lines += end_marker(seconds)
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
            *end_marker(seconds),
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
    what = ap.add_mutually_exclusive_group(required=True)
    what.add_argument("--mode", choices=("one", "five", "five_csharp", "centre_only"))
    what.add_argument("--plan", type=Path, help="directory written by corridor.py plan")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--seconds", type=float, default=None)
    ap.add_argument("--elf-one", type=Path)
    ap.add_argument("--elf-ctl", type=Path)
    ap.add_argument("--elf-centre", type=Path)
    ap.add_argument("--wiring", choices=("A", "B", "C"), default="A")
    ap.add_argument("--hub", choices=("builtin", "logger"), default="builtin")
    ap.add_argument("--quantum-us", type=int, default=None)
    ap.add_argument("--no-serial", action="store_true")
    ap.add_argument("--no-advance", action="store_true")
    ap.add_argument("--reverse", action="store_true", help="create c3 first, c0 last")
    ap.add_argument("--idle-last", action="store_true")
    ap.add_argument("--late-settings", action="store_true")
    ap.add_argument("--base-plan", action="store_true",
                    help="with --plan: also write the base plan of the configuration block")
    args = ap.parse_args(argv)
    if args.plan is not None:
        if args.elf_ctl is None:
            ap.error("--plan needs --elf-ctl")
        print(write_from_plan(plan=args.plan, elf_ctl=args.elf_ctl, out=args.out,
                              quantum_us=args.quantum_us or PLAN_QUANTUM_US,
                              seconds=args.seconds, base_plan=args.base_plan))
        return 0
    args.quantum_us = args.quantum_us or QUANTUM_US
    secs = args.seconds if args.seconds is not None else (16.0 if args.mode == "one" else (0.8 if args.mode == "centre_only" else 60.0))
    print(write(mode=args.mode, out=args.out, seconds=secs, elf_one=args.elf_one,
                elf_ctl=args.elf_ctl, elf_centre=args.elf_centre, wiring=args.wiring,
                hub=args.hub, quantum_us=args.quantum_us, serial=not args.no_serial,
                advance=not args.no_advance, reverse=args.reverse, idle_last=args.idle_last,
                late_settings=args.late_settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
