#!/usr/bin/env python3
"""Write the Renode script for one UART-bus spike experiment.

    gen_resc.py --machines 6 --experiment 1 --quantum-us 100 --seconds 5 \\
        --elf build/zephyr/zephyr.elf --out-dir /tmp/spike/burst-q100

Creates ``out-dir/spike.resc``: machines ``n0..n<n-1>`` on the STM32F4 kit, the
role word written after the ELF load, every ``usart3`` on one UART hub, every
``usart2`` on its own log file, the global quantum, the run time and ``quit``.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from labkit.resc import Resc

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
ROLE_EXP_SHIFT = 8
LOG_RELEVANT_EXP = 3  # slave-to-master replies happen only in the reply experiment


def role_word(machine_id: int, experiment: int) -> int:
    """Role word: node id in bits 0-7, experiment number in bits 8-15."""
    return (machine_id & 0xFF) | ((experiment & 0xFF) << ROLE_EXP_SHIFT)


def build_script(machines: int, experiment: int, quantum_us: float, seconds: float, elf: Path,
                 out_dir: Path) -> Resc:
    script = Resc()
    script.comment(f"experiment {experiment}, {machines} machines, quantum {quantum_us} us, {seconds} s")
    for index in range(machines):
        name = f"n{index}"
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role_word(index, experiment)}")
        script.uart_file("usart2", str(out_dir / f"n{index}.log"))
        if experiment == LOG_RELEVANT_EXP:
            script.log_file(str(out_dir / f"n{index}.renode.log"))
    script.uart_hub("bus", [(f"n{index}", "usart3") for index in range(machines)])
    script.quantum(quantum_us / 1_000_000)
    script.run_for(seconds)
    script.quit()
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--machines", type=int, required=True)
    parser.add_argument("--experiment", type=int, required=True, choices=range(1, 5))
    parser.add_argument("--quantum-us", type=float, required=True)
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    if args.machines < 1:
        parser.error("--machines must be at least 1")
    if args.quantum_us <= 0:
        parser.error("--quantum-us must be positive")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")
    if not args.elf.is_file():
        parser.error(f"no ELF at {args.elf}")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    path = build_script(args.machines, args.experiment, args.quantum_us, args.seconds,
                        args.elf.resolve(), args.out_dir.resolve()).write(args.out_dir / "spike.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())