#!/usr/bin/env python3
"""Write the Renode script of one VoltChain chain-spike experiment.

    gen_resc.py --experiment e1 --quantum-us 100 --seconds 10 --elf build/zephyr/zephyr.elf --out-dir out/e1

Topology (SPEC section 2): CMU n1..n4 "up" = USART3, "down" = USART1, the BMU n0 "down" =
USART3; hubs chain01..chain34 join each down line to the next node's up line, `pdu` joins
USART1 of n0 and n5, `physics` joins UART4 of n1..n5. Only the machines of the experiment
are created and only the hubs whose both ends exist are wired.

Every machine: `sysbus.nvic Frequency 168000000` (else firmware time runs at 72/168 of
virtual time), the role word at 0x080FC000 (bits 0-7 node, 8-11 experiment; the firmware
derives who sends from the node), USART2 to `<out-dir>/n<i>.log`. Serial execution, the quantum,
and every duration through labkit's `Resc`, which writes "hh:mm:ss.ffffff" (a bare number is
seconds in Renode). E3 breaks n3's USART3 off `chain23` from 5.0 to 5.8 s between `RunFor`
segments (cz-uart-break2).

Review rewrite (the bms-sp2b version wrote a 100 s quantum, cleared every role word before
the measured phase and loaded the ELF through Python).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kit"))
from labkit.resc import Resc  # noqa: E402

PLATFORM = "platforms/boards/stm32f4_discovery-kit.repl"
ROLE_ADDRESS = 0x080FC000
EXPERIMENTS = {"e1": 1, "e2": 2, "e3": 3, "e4": 4}
SECONDS = {"e1": 10.0, "e2": 10.0, "e3": 8.0, "e4": 40.0}
MACHINES = {"e1": range(0, 5), "e2": range(1, 6), "e3": range(0, 5), "e4": range(0, 6)}
CHAIN_HUBS = [("chain01", 0, "usart3", 1, "usart3"), ("chain12", 1, "usart1", 2, "usart3"),
              ("chain23", 2, "usart1", 3, "usart3"), ("chain34", 3, "usart1", 4, "usart3"),
              ("pdu", 0, "usart1", 5, "usart1")]
PHYSICS = range(1, 6)
BREAK = (5.0, 5.8)


def role_word(experiment: str, node: int) -> int:
    return (EXPERIMENTS[experiment] << 8) | node


def build(experiment: str, quantum_us: int, seconds: float, elf: Path, out_dir: Path) -> Resc:
    nodes = list(MACHINES[experiment])
    script = Resc().comment(f"VoltChain chain spike {experiment}: n{nodes[0]}..n{nodes[-1]}, "
                            f"quantum {quantum_us} us, {seconds:g} virtual s")
    for node in nodes:
        script.mach_create(f"n{node}").platform(PLATFORM)
        script.raw("sysbus.nvic Frequency 168000000")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord {ROLE_ADDRESS:#010x} {role_word(experiment, node):#06x}")
        script.uart_file("usart2", str(out_dir / f"n{node}.log"))
    script.serial_execution().quantum(quantum_us / 1_000_000)
    for hub, a, line_a, b, line_b in CHAIN_HUBS:
        if a in nodes and b in nodes:
            script.uart_hub(hub, [(f"n{a}", line_a), (f"n{b}", line_b)])
    members = [(f"n{n}", "uart4") for n in PHYSICS if n in nodes]
    if len(members) > 1:
        script.uart_hub("physics", members)
    script.log_file(str(out_dir / "renode.log"))
    if experiment == "e3":
        script.run_for(BREAK[0]).raw('mach set "n3"').raw("connector Disconnect sysbus.usart3 chain23")
        script.run_for(BREAK[1] - BREAK[0]).raw('mach set "n3"').raw("connector Connect sysbus.usart3 chain23")
        script.run_for(seconds - BREAK[1])
    else:
        script.run_for(seconds)
    return script.quit()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--experiment", required=True, choices=sorted(EXPERIMENTS))
    parser.add_argument("--quantum-us", type=int, default=100)
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    if args.quantum_us < 1:
        parser.error("--quantum-us must be at least 1")
    seconds = args.seconds if args.seconds is not None else SECONDS[args.experiment]
    if args.experiment == "e3" and seconds <= BREAK[1]:
        parser.error(f"e3 needs more than {BREAK[1]} virtual s")
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    path = build(args.experiment, args.quantum_us, seconds, args.elf.resolve(), out_dir).write(
        out_dir / f"{args.experiment}.resc")
    print(f"{path}: {seconds:g} virtual s, quantum {args.quantum_us} us")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
