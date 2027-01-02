#!/usr/bin/env python3
"""Write the Renode script for the two-machine HALO bus run.

n0 runs the fake flight computer (later the participant firmware), n1 the trusted bus
controller. Their USART3s share the halobus hub, their USART1s the halolink hub, and each
USART2 goes to its own log file under --out.

    gen_resc.py --fc-elf /tmp/b/fakefc/zephyr/zephyr.elf --bc-elf /tmp/b/bc/zephyr/zephyr.elf \
        --out /tmp/out --resc /tmp/out/halo.resc --seconds 10.6
"""

from __future__ import annotations

import argparse
import os
import shlex
import sys
from pathlib import Path

sys.path.append(os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit.resc import end_marker, mark_token, paced_run  # noqa: E402

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
NVIC_HZ = 168_000_000
FLASH_BASE = 0x08000000
# The run is cut into this many slices of whole quanta with a pace mark between them: at each mark the monitor
# notes how many instructions the flight computer has executed, so labkit can say when it stopped sleeping.
# The one place for both ways to fly (harness/run_eval.sh and run_bc.sh).
MARKS = 10
PARTICIPANT = "n0"
# Renode forgets the vector table at a reset: without this a reset of the chip would leave it at address 0.
# RAM stays, as on the board.
RESET_MACRO = (f'macro reset "sysbus.cpu VectorTableOffset 0x{FLASH_BASE:08x}; '
               f'sysbus.nvic Frequency {NVIC_HZ}"')
CONSOLE_UART = "usart2"
BUS_UART = "usart3"
LINK_UART = "usart1"
BUS_HUB = "halobus"
LINK_HUB = "halolink"
# Renode's F4 platform maps an external bank at 0x60000000 and two ROM banks the board does not
# have; a jump there would run zeros instead of aborting.  Remove them on both machines.
UNREGISTER = ("fsmcBank1", "rom1", "rom2")


def renode_time(seconds: float) -> str:
    """Format seconds as the hh:mm:ss.ffffff stamp RunFor takes."""
    micros = round(seconds * 1_000_000)
    hours, micros = divmod(micros, 3_600 * 1_000_000)
    minutes, micros = divmod(micros, 60 * 1_000_000)
    secs, micros = divmod(micros, 1_000_000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


def machine(name: str, elf: Path, console_log: Path | None, reset: bool = False) -> list[str]:
    lines = [
        f'mach create "{name}"',
        f"machine LoadPlatformDescription @{PLATFORM}",
        *[f"sysbus Unregister sysbus.{name}" for name in UNREGISTER],
        # Renode's SysTick runs at 72 MHz, Zephyr assumes 168 MHz: this restores Zephyr time.
        f"sysbus.nvic Frequency {NVIC_HZ}",
        f"sysbus LoadELF @{elf}",
    ]
    if reset:
        lines.append(RESET_MACRO)
    if console_log is not None:
        lines.append(f"sysbus.{CONSOLE_UART} CreateFileBackend @{console_log} true")
    return lines


def build_script(
    fc_elf: Path,
    bc_elf: Path,
    out: Path,
    quantum: float,
    seconds: float,
    log_level: int | None = None,
    fc_log: bool = True,
    extra_logs: bool = True,
) -> str:
    lines = []
    if log_level is not None:
        lines.append(f"logLevel {log_level}")
    lines += machine("n0", fc_elf, out / "fc-console.log" if fc_log else None, reset=True)
    lines += machine("n1", bc_elf, out / "bc-evidence.log" if extra_logs else None)
    for hub, uart in ((BUS_HUB, BUS_UART), (LINK_HUB, LINK_UART)):
        lines.append(f'emulation CreateUARTHub "{hub}"')
        for node in ("n0", "n1"):
            lines += [f'mach set "{node}"', f"connector Connect sysbus.{uart} {hub}"]
    lines += [
        "emulation SetGlobalSerialExecution true",
        f'emulation SetGlobalQuantum "{quantum}"',
        *paced_run(seconds, marks=MARKS, quantum_s=quantum, token=mark_token(), busy=(PARTICIPANT,)),
        # labkit's proof that virtual time got here: a file only the grader knows, and the console.
        *end_marker(seconds),
        "quit",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fc-elf", type=Path, required=True, help="fake FC (n0) ELF")
    ap.add_argument("--bc-elf", type=Path, required=True, help="bus controller (n1) ELF")
    ap.add_argument("--out", type=Path, required=True, help="directory for the console logs")
    ap.add_argument("--resc", type=Path, help="script to write (default: <out>/halo.resc)")
    ap.add_argument("--quantum", type=float, default=0.0001, help="global quantum in seconds")
    ap.add_argument("--seconds", type=float, default=10.6, help="virtual run length in seconds")
    ap.add_argument("--log-level", type=int, help="Renode log level (3 = errors only)")
    ap.add_argument("--no-fc-log", action="store_true", help="no file backend on the FC console")
    ap.add_argument("--min-logs", action="store_true", help="only the BC evidence log backend")
    args = ap.parse_args()

    resc = args.resc or args.out / "halo.resc"
    script = build_script(
        args.fc_elf,
        args.bc_elf,
        args.out,
        args.quantum,
        args.seconds,
        args.log_level,
        not args.no_fc_log,
        not args.min_logs,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    resc.write_text(script, encoding="utf-8")
    print(f"wrote {shlex.quote(str(resc))}: quantum {args.quantum}, {renode_time(args.seconds)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())