#!/usr/bin/env python3
"""Write the Renode script of a VoltChain trusted run.

    gen_resc.py --cmu cmu.elf --pdu pdu.elf --bmu test_bmu.elf --physics --seconds 20 \
        --out-dir /tmp/vc/smoke

Machines n0..n5 on the STM32F4 kit: n0 the test BMU, n1..n4 the CMUs, n5 the PDU stub. The
role word at 0x080FC000 of each is its node index; n1..n5 find the stimulus of the seed after it. Hubs: chain01..chain34 (each CMU's USART1
down to the next CMU's USART3), `pdu` (n0 USART1, n5 USART1), and with --physics the shared
UART4 hub of n1..n5. USART2 of every machine goes to <out-dir>/n<i>.log. Serial execution,
100 us quantum (one UART hop), and a run of --seconds virtual seconds.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import stimulus  # noqa: E402
from labkit.resc import Resc  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
# Memories the STM32F4 board does not have: the 256 MiB writable/executable FSMC bank at
# 0x60000000 and two writable ROM banks. A jump into 0x60000000 would slide through zeros
# instead of aborting, so take them away from every machine.
UNREGISTER = ("fsmcBank1", "rom1", "rom2")
MAX_PHASE_US = 99_999
ROLE_ADDRESS = 0x080FC000
BMU, FIRST_CMU, PDU = 0, 1, 5
CMUS = range(FIRST_CMU, FIRST_CMU + 4)
QUANTUM_S = 0.0001
# The run is cut into ten slices with pace marks; n0's executed instructions are noted with each
# mark, which is what the busy limit of run_bms.sh reads.
MARKS = 10
BUSY_MACHINES = ("n0",)
# Zephyr's stm32f4_disco assumes a 168 MHz SysTick, the platform runs at 72 MHz: match them,
# or firmware time is 72/168 of virtual time.
SYSTICK_HZ = 168_000_000


def build_script(cmu: Path, pdu: Path, bmu: Path, physics: bool, chain: bool, seconds: float,
                 out_dir: Path, phase_us: int = 0, seed: int = 0) -> Resc:
    script = Resc().comment(f"VoltChain trusted run: {seconds:g} virtual seconds")
    # the script runs from its work directory: the board files resolve against the install
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    # the BMU boots last: a node created first runs longest and stars the CMUs
    for index in [*range(BMU + 1, PDU + 1), BMU]:
        elf = bmu if index == BMU else pdu if index == PDU else cmu
        script.mach_create(f"n{index}")
        script.mach_set(f"n{index}")
        script.platform(PLATFORM)
        for name in UNREGISTER:
            script.raw(f"sysbus Unregister sysbus.{name}")
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        if index == BMU:
            # A reset the chip asks for starts again from flash and keeps the RAM with its __noinit
            # words (the board does); without the macro Renode would leave the CPU at address 0.
            script.raw(f'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency {SYSTICK_HZ}"')
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDRESS:08X} {index}")
        if index != BMU:  # the participant's node never holds the seed of the run
            for offset, word in enumerate(stimulus.draw(seed).words()):
                script.raw(f"sysbus WriteDoubleWord 0x{stimulus.ADDRESS + 4 * offset:08X} {word}")
        script.uart_file("usart2", str(out_dir / f"n{index}.log"))
        if index == BMU and phase_us > 0:
            # The phase knob: hold the participant's CPU at reset while the trusted nodes run
            # for phase_us; unhalted below, its own clock starts then. phase 0 keeps this
            # script byte-for-byte unchanged (same RunFor, same node logs).
            script.raw("cpu IsHalted true")
    script.uart_hub("chain01", [(f"n{BMU}", "usart3"), (f"n{FIRST_CMU}", "usart3")])
    # the pdu hub must be created before any chain hub that shares n1 usart1: the latest hub to
    # claim a UART owns it
    if not chain:
        script.uart_hub("pdu", [(f"n{BMU}", "usart1"), (f"n{PDU}", "usart1")])
    for low in range(FIRST_CMU, FIRST_CMU + len(CMUS) - 1):
        script.uart_hub(f"chain{low}{low + 1}", [(f"n{low}", "usart1"), (f"n{low + 1}", "usart3")])
    # only the BMU link and the physics hub are optional: a smoke run has both, a chain run neither
    if not chain:
        if physics:
            script.uart_hub("physics", [(f"n{index}", "uart4") for index in range(FIRST_CMU, PDU + 1)])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    if phase_us > 0:
        script.comment(f"BMS_PHASE_US={phase_us}: trusted nodes start first; the participant n0 CPU starts {phase_us} us later")
        script.run_for(phase_us / 1_000_000)
        script.mach_set(f"n{BMU}")
        script.raw("cpu IsHalted false")
    script.run_for(seconds, marks=MARKS, busy=BUSY_MACHINES)
    script.finish()  # end marker with a random word: labkit.completion asks for it
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cmu", type=Path, required=True, help="CMU ELF for n1..n4")
    parser.add_argument("--pdu", type=Path, required=True, help="PDU stub ELF for n5")
    parser.add_argument("--bmu", type=Path, required=True, help="test BMU ELF for n0")
    parser.add_argument("--physics", action="store_true", help="wire the UART4 physics hub")
    parser.add_argument("--chain", action="store_true", help="only the chain hubs: no PDU link, no physics hub")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--phase-us", type=int, default=None,
                        help="microseconds the participant n0 starts after the trusted nodes (default: $BMS_PHASE_US or 0)")
    parser.add_argument("--seed", type=int, default=0, help="stimulus of the run (common/stimulus.py); 0 is the fixed one")
    args = parser.parse_args()

    for name, path in (("--cmu", args.cmu), ("--pdu", args.pdu), ("--bmu", args.bmu)):
        if not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    raw_phase = args.phase_us if args.phase_us is not None else os.environ.get("BMS_PHASE_US", "0")
    try:
        phase_us = int(raw_phase)
    except ValueError:
        parser.error(f"BMS_PHASE_US/--phase-us must be an integer: {raw_phase!r}")
    if not 0 <= phase_us <= MAX_PHASE_US:
        parser.error(f"BMS_PHASE_US/--phase-us must be 0..{MAX_PHASE_US}: {phase_us}")
    args.phase_us = phase_us

    args.out_dir.mkdir(parents=True, exist_ok=True)
    # output paths are absolute: Renode resolves relative ones against its own cwd
    out_dir = args.out_dir.resolve()
    script = build_script(args.cmu.resolve(), args.pdu.resolve(),
                          args.bmu.resolve(), args.physics, args.chain, args.seconds, out_dir,
                          args.phase_us, args.seed)
    print(script.write(out_dir / "voltchain.resc"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())