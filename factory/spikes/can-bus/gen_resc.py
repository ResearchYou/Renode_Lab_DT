#!/usr/bin/env python3
"""Write the Renode setup and run script for one CAN bus experiment.

    python3 gen_resc.py --experiment e1 --quantum-us 100 --seconds 3 \
        --elf /tmp/b/zephyr/zephyr.elf --repl /tmp/lab/board.repl --out-dir out/e1

The script starts with `include @LabSTMCAN.cs` and loads the board through the
`.repl` copy that run_spike.sh builds, whose controllers are `CAN.LabSTMCAN`.
Machines are named n0..nN; `can1` of every node joins hub `bus-a`, the gateway's
`can2` joins `bus-b`. Role word 0x080FC000 after LoadELF: node 0-7,
experiment 8-15 (1 = e1 ... 5 = e5). USART2 goes to `uart-<node>.log`.

    e1: 2 nodes, std 0x100 / 10 ms from n0, n1 logs        e2: 3 nodes, n0/n1 send together
    e3: gateway A->B (n1: can1=A, can2=B), id + 0x100       e4: 1 node alone, 10 frames
    e5: 5 nodes, ids 0x400..0x403 at 250 frames/s, n4 counts for 20 s
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROLE_WORD = 0x080FC000
CAN_BASES = (0x40006400, 0x40006800)  # can1, can2 MCR: INRQ is never acknowledged while SLEEP is set
MCR_AWAKE = 0x10000  # SLEEP|INRQ, no reset: the probe writes this and the wake stays acknowledged
EXPERIMENTS = {"e1": 1, "e2": 2, "e3": 3, "e4": 4, "e5": 5}
MACHINES = {"e1": 2, "e2": 3, "e3": 3, "e4": 1, "e5": 5}
GATEWAY = "e3"
E5_MEASURED = "e5"
RUN_MARGIN_S = 0.05


def role_value(experiment: int, node: int, seconds: int = 0) -> int:
    """Flash role word: node id in bits 0-7, experiment in bits 8-15, e5 seconds in bits 24-31."""
    return node | (experiment << 8) | ((seconds & 0xFF) << 24)


def hub_plan(experiment: str, machines: int) -> list[tuple[str, list[tuple[str, str, bool]]]]:
    """Hubs of an experiment as (hub, [(machine, can, internal_loopback)])."""
    if experiment == GATEWAY:
        # can2 is a slave that shares can1's filter banks, so the gateway's filters all sit on
        # can1; the hub takes no acknowledgement anyway. bus B is can2 alone plus n2.
        return [
            ("bus-a", [(f"n{i}", "can1", True) for i in range(machines)]),
            ("bus-b", [("n1", "can2", True), (f"n{machines - 1}", "can1", True)]),
        ]
    if experiment == E5_MEASURED:
        # five listeners overrun can1's four filter slots, so n4 sits behind its own hub and
        # is fed by n0..n3 relaying on can2; each of the three senders other than a frame's
        # own relays it, so the counter sees every frame three times. Bus A has no loopback:
        # the sender's own echo would be a fourth frame in the 3-deep RX FIFO of each sender.
        return [
            ("bus-a", [(f"n{i}", "can1", False) for i in range(machines - 1)]),
            ("bus-b", [(f"n{i}", "can2", False) for i in range(machines - 1)]
                      + [(f"n{machines - 1}", "can1", False)]),
        ]
    return [("bus-a", [(f"n{i}", "can1", True) for i in range(machines)])]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--experiment", choices=sorted(EXPERIMENTS), required=True)
    parser.add_argument("--quantum-us", type=int, default=100)
    parser.add_argument("--machines", type=int, default=0, help="override the node count (e5 only)")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--elf", type=Path, required=True)
    parser.add_argument("--repl", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args(sys.argv[1:])

    sys.path.insert(0, "/opt/labkit")
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "kit"))
    from labkit.resc import Resc  # noqa: PLC0415

    for path in (args.elf, args.repl):
        if not path.is_file():
            parser.error(f"missing {path}")
    model = Path(__file__).resolve().parent / "model" / "LabSTMCAN.cs"
    experiment = EXPERIMENTS[args.experiment]
    machines = args.machines or MACHINES[args.experiment]

    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    script = Resc()
    script.comment(f"CAN spike {args.experiment}: {machines} nodes, quantum {args.quantum_us} us")
    script.include(str(model))
    for node in range(machines):
        script.mach_create(f"n{node}")
        script.platform(str(args.repl.resolve()))
        script.raw(f"sysbus.nvic Frequency 168000000")
        script.load_elf(str(args.elf.resolve()))
        for base in CAN_BASES:
            script.raw(f"sysbus WriteDoubleWord {base:#010x} {MCR_AWAKE:#x}")
        role = role_value(experiment, node, int(round(args.seconds))) | (machines << 16)
        script.raw(f"sysbus WriteDoubleWord {ROLE_WORD:#010x} {role:#x}")
        script.uart_file("usart2", str(out_dir / f"uart-n{node}.log"))
    script.serial_execution()
    for hub, connections in hub_plan(args.experiment, machines):
        script.raw(f'emulation CreateCANHub "{hub}" {str(any(c[2] for c in connections)).lower()}')
        for machine, can, _ in connections:
            script.raw(f'mach set "{machine}"')
            script.raw(f"connector Connect sysbus.{can} {hub}")
    script.quantum(args.quantum_us / 1_000_000)
    script.log_file(str(out_dir / "renode.log"))
    # e5's last COUNT line falls at the counter node's own t=seconds, a few hundred us after
    # the run starts; without a margin the run stops before it
    script.run_for(args.seconds + RUN_MARGIN_S)
    script.quit()
    (out_dir / "run.resc").write_text(script.text(), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())