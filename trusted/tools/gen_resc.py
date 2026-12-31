#!/usr/bin/env python3
"""Write the Renode script of one run: one STM32F4, one MeterPeer."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory/factory/kit"
sys.path.append(str(KIT))
from labkit.resc import end_marker, mark_token, paced_run  # noqa: E402

# The run is cut into slices; after each but the last the script notes how far it is and how many instructions
# the machine has executed (labkit reads both).
MARKS = 10
BUSY_MACHINES = ("meter",)
# Memory of Renode's stm32f4_discovery-kit.repl that the board does not have: 256 MiB at 0x60000000 and two
# writable ROM banks.  Code that jumps there would slide through zeros until the memory of the pod is used up.
UNREGISTER = ("fsmcBank1", "rom1", "rom2")


def seconds_of(plan: Path) -> float:
    for line in plan.read_text(encoding="ascii").splitlines():
        if line.startswith("end_us "):
            return int(line.split()[1]) / 1e6
    raise ValueError(f"{plan}: no end_us")


def script(*, elf: Path, plan: Path, out: Path) -> str:
    planned = seconds_of(plan)
    secs = planned + 0.01
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/MeterPeer.cs'}",
        "logLevel 3",
        'mach create "meter"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        *[f"sysbus Unregister sysbus.{name}" for name in UNREGISTER],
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
        *paced_run(secs, marks=MARKS, quantum_s=0.0001, token=mark_token(), busy=BUSY_MACHINES),
        "sysbus.peer Finish",
        *end_marker(planned),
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
