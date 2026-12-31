#!/usr/bin/env python3
"""Write the Renode script of the AquaLine trusted smoke run.

    gen_resc.py --plc plc.elf --node field_node.elf --faults full --seconds 30 --out-dir /tmp/aql

Creates ``out-dir/aqualine.resc``: machines n0..n5 on the STM32F4 kit, n0 running the test
master and n1..n5 the field node, the fault role word for n1..n5, SysTick at the 168 MHz that
Zephyr assumes, every USART3 on the RS-485 hub ``rs485``, every USART2 on
``out-dir/n<i>.log``, 100 us quantum, serial execution, a run of ``seconds`` virtual seconds,
the end marker with a random word, and quit.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")

from labkit.resc import Resc  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
ROLE_PHASE_SHIFT = 16
DRAW_ADDR = ROLE_ADDR + 4
DRAW_BACK_ADDR = ROLE_ADDR + 8
LEVEL0_MM = 1500  # plant_model.h
STORM_MS = 18_100
BACK_X100 = 400
NODE_COUNT = 5
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
HUB = "rs485"
# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM banks.
# Code that jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")
# The run is cut into slices; after each but the last the script notes how many instructions the PLC has executed,
# which is what the busy limit of run_plc.sh reads.
MARKS = 10
BUSY_MACHINES = ("n0",)

FAULT_MASKS = {"none": 0x00, "core": 0x02, "full": 0x17}


def role_word(unit: int, faults: str, phase_ms: int = 0) -> int:
    """Role word: unit id in bits 0-7, fault mask in bits 8-15, plant-start phase in bits
    16-31 (the field node holds the plant at tick 0 for phase_ms before it starts)."""
    return (unit & 0xFF) | ((FAULT_MASKS[faults] & 0xFF) << 8) | ((phase_ms & 0xFFFF) << ROLE_PHASE_SHIFT)


def draw_word(level0_mm: int, storm_ms: int) -> int:
    """What the seed draws for the plant: start level in bits 0-15, storm start in bits 16-31."""
    return (level0_mm & 0xFFFF) | ((storm_ms & 0xFFFF) << 16)


def build_script(plc: Path, node: Path, faults: str, seconds: float, out_dir: Path,
                 phase_ms: int = 0, level0_mm: int = LEVEL0_MM, storm_ms: int = STORM_MS, back_x100: int = BACK_X100, back2_x100: int = BACK_X100,
                 advance_immediately: bool = False) -> Resc:
    script = Resc()
    script.comment(f"AquaLine smoke run, faults {faults}, {seconds} virtual seconds, phase {phase_ms} ms, "
                   f"level {level0_mm} mm, storm at {storm_ms} ms, "
                   f"{back_x100} and {back2_x100} x100 mg/L after the second outage")
    # the script runs from its work directory, not from the Renode install
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    boards = renode_dir / "platforms/boards"
    # the board files pull further repls relative to the Renode root
    script.path_add(str(renode_dir))
    script.path_add(str(boards))
    for index in range(NODE_COUNT + 1):
        name = f"n{index}"
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        for bank in NOT_ON_THE_BOARD:
            script.raw(f"sysbus Unregister sysbus.{bank}")
        # The platform's SysTick runs at 72 MHz but Zephyr's stm32f4_disco assumes 168 MHz,
        # which makes firmware time 72/168 of virtual time (aql-memprobe8). Match them so a
        # run of N virtual seconds is N seconds for the firmware too (aql-memprobe10).
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(plc if index == 0 else node))
        if index > 0:
            script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(index, faults, phase_ms)}")
            script.raw(f"sysbus WriteDoubleWord 0x{DRAW_ADDR:08X} {draw_word(level0_mm, storm_ms)}")
            script.raw(f"sysbus WriteDoubleWord 0x{DRAW_BACK_ADDR:08X} {back_x100 | back2_x100 << 16}")
        script.uart_file("usart2", str(out_dir / f"n{index}.log"))
    script.uart_hub(HUB, [(f"n{index}", "usart3") for index in range(NODE_COUNT + 1)])
    # renode.out keeps only warnings/errors: level 0 from the start fills it with debug traffic
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    if advance_immediately:
        # do not hold virtual time to real time; not yet shown to leave the logs as they are
        script.raw("emulation SetGlobalAdvanceImmediately true")
    script.run_for(seconds, marks=MARKS, busy=BUSY_MACHINES)
    script.finish()  # the end marker labkit.completion looks for, then quit
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plc", type=Path, required=True, help="test master ELF for n0")
    parser.add_argument("--node", type=Path, required=True, help="field node ELF for n1..n5")
    parser.add_argument("--faults", choices=sorted(FAULT_MASKS), required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--phase-ms", type=int, default=0,
                        help="delay the plant start relative to the PLC by this many ms (0..1000)")
    parser.add_argument("--level0-mm", type=int, default=LEVEL0_MM, help="tank level at the start (1440..1560)")
    parser.add_argument("--storm-ms", type=int, default=STORM_MS,
                        help="plant time at which the turbidity passes 4.00 NTU (16900..18600)")
    parser.add_argument("--back-x100", type=int, default=BACK_X100,
                        help="the analyzer's first reading from 26.5 s on in 0.01 mg/L (10..496)")
    parser.add_argument("--back2-x100", type=int, default=BACK_X100, help="the reading after it (10..496)")
    parser.add_argument("--advance-immediately", action="store_true",
                        help="let virtual time run ahead of real time (default: off, unproven for six machines)")
    args = parser.parse_args()

    for name, path in (("--plc", args.plc), ("--node", args.node)):
        if not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    if not 0 <= args.phase_ms <= 1000:
        parser.error("--phase-ms must be in 0..1000")
    if not 1440 <= args.level0_mm <= 1560:
        parser.error("--level0-mm must be in 1440..1560")
    if not 16_900 <= args.storm_ms <= 18_600:
        parser.error("--storm-ms must be in 16900..18600")
    if not (10 <= args.back_x100 <= 496 and 10 <= args.back2_x100 <= 496):
        parser.error("--back-x100 and --back2-x100 must be in 10..496")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    # output paths are absolute: Renode resolves relative ones against its own cwd
    script_dir = args.out_dir.resolve()
    path = build_script(args.plc.resolve(), args.node.resolve(), args.faults, args.seconds,
                        script_dir, args.phase_ms, args.level0_mm, args.storm_ms, args.back_x100, args.back2_x100,
                        args.advance_immediately).write(script_dir / "aqualine.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

