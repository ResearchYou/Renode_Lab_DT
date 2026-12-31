#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one PumpBench."""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RANGES = {"ThreadCaller": "sw_call_site", "IsrCaller": "sw_fault_isr", "PanicFn": "sw_panic_here",
          "PanicCaller": "sw_panic_call"}


def nm_path() -> str:
    found = shutil.which("arm-zephyr-eabi-nm")
    if not found:
        found = str(next(Path("/opt").rglob("arm-zephyr-eabi-nm")))
    return found


def symbols(elf: Path) -> dict:
    """name -> (address, size) of the sized symbols."""
    out = {}
    text = subprocess.run([nm_path(), "-S", str(elf)], check=True, capture_output=True, text=True)
    for row in text.stdout.splitlines():
        p = row.split()
        if len(p) == 4:
            out[p[3]] = (int(p[0], 16) & ~1, int(p[1], 16))
    return out


def seconds_of(plan: Path) -> float:
    """Every life's t_f and watchdog, and a margin."""
    w_us, total = 0, 0
    for row in plan.read_text(encoding="ascii").splitlines():
        p = row.split()
        if p[0] == "w_us":
            w_us = int(p[1])
        elif p[0] == "life":
            kv = dict(x.split("=") for x in p[2:])
            total += int(kv["t_f"]) + int(kv.get("w_us", w_us))
    return total / 1e6 + 0.1


def script(*, elf: Path, plan: Path, out: Path, syms: dict) -> str:
    for name, size in (("fill128.bin", 128), ("fill64.bin", 64)):
        (out / name).write_bytes(b"\xa5" * (size * 1024))
    secs = seconds_of(plan)
    props = [f'sysbus.bench UdfSites "{",".join(f"{syms[f"sw_udf{i}"][0]:x}" for i in range(8))}"']
    for prop, sym in RANGES.items():
        at, size = syms[sym]
        props.append(f'sysbus.bench {prop} "{at:x},{at + size:x}"')
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/PumpBench.cs'}",
        "logLevel 3",
        'mach create "pump"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "# Renode's board file maps 256 MiB of writable, executable memory at 0x60000000\n"
        "# (fsmcBank1) and two ROM banks the board does not have. A jump to 0x60000001 must\n"
        "# abort at once, so they are taken away before the program runs.",
        "sysbus Unregister sysbus.fsmcBank1",
        "sysbus Unregister sysbus.rom1",
        "sysbus Unregister sysbus.rom2",
        'machine LoadPlatformDescriptionFromString "bench: Miscellaneous.PumpBench @ sysbus '
        '0x50000000 { JobIrq -> nvic@61; FaultIrq -> nvic@62; AckIrq -> nvic@63 }"',
        f'macro reset "sysbus LoadELF @{elf}; sysbus.nvic Frequency 168000000; '
        f'sysbus LoadBinary @{out / "fill128.bin"} 0x20000000; '
        f'sysbus LoadBinary @{out / "fill128.bin"} 0x20020000; '
        f'sysbus LoadBinary @{out / "fill64.bin"} 0x10000000"',
        "runMacro $reset",
        f"sysbus.usart2 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.bench LogPath "{out / "bench.log"}"',
        f'sysbus.bench DumpPath "{out / "store.txt"}"',
        *props,
        f'sysbus.bench Plan "{plan}"',
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "00:00:{secs:09.6f}"',
        "sysbus.bench Finish",
        "quit",
    ]) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    elf = a.elf.resolve()
    (a.out / "run.resc").write_text(script(elf=elf, plan=a.plan.resolve(), out=a.out.resolve(),
                                           syms=symbols(elf)), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
