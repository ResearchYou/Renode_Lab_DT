#!/usr/bin/env python3
"""Write the Renode script of one spike experiment and its ``machines.json``.

Each machine gets USART2 to ``<name>.log``, USART3 on the ``radio`` hub, the role word after
``LoadELF`` and either the nominal SysTick clock or a drifted one. The late-boot experiment
halts the CPU of the late machine and thaws it 1.2 virtual s into the run.

Usage::

    python3 gen_resc.py --experiment cost --row f --out-dir /tmp/q/results/cost-f
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

PLATFORM = "/opt/renode/platforms/boards/stm32f4_discovery-kit.repl"
WRAPPER = "/tmp/q/probe/LIS2DW12Bus.cs"
ELF = "/tmp/q/build/zephyr/zephyr.elf"
ROLE_WORD = 0x080FC000
OVERLAY = "/tmp/q/node/app.overlay"

# Board crystal value; every machine gets it, the drift is added on top where there is one.
NOMINAL_HZ = 168_000_000
ROLE_SENSOR_ALL = 1
ROLE_SENSOR_QUIET = 2
ROLE_IDLE = 3
ROLE_CLOCK_REF = 4
ROLE_CLOCK_LISTEN = 5

LATE_BOOT_S = 1.2
COST_SECONDS = 10
# 10 s of pattern, then 1 s to watch what the finished file leaves behind
RESD_SECONDS = 11
CONST_SECONDS = 2
QUANTUM_US = 1000
FAST_I2C_OVERLAY = "/tmp/q/node/fast.overlay"
FAST_I2C_PROPERTY = "\tclock-frequency = <I2C_BITRATE_FAST>;"
OVERLAY_I2C1 = "&i2c1 {"


@dataclass
class Node:
    name: str
    role: int
    sensor: bool = False
    resd: str | None = None
    halt: bool = False
    drift_ppm: int | None = None


@dataclass
class Experiment:
    nodes: list[Node]
    commands: list[str] = field(default_factory=list)
    overlay: str | None = None
    quantum_us: int | None = None


def role_word(mode: int, ppm: int | None) -> int:
    return mode if ppm is None else mode | ((ppm & 0xFFFF) << 8)


def feed(path: str) -> str:
    # the stock FeedAccelerationSamplesFromRESD cannot find the inner model through the
    # wrapper; LIS2DW12Bus.PlayResd plays the file itself
    return f"sysbus.i2c1.acc PlayResd @{path}"


def node_lines(node: Node, out_dir: Path) -> list[str]:
    lines = [f'mach create "{node.name}"', f"machine LoadPlatformDescription @{PLATFORM}"]
    if node.halt:
        lines.append("cpu IsHalted true")
    lines.append(f"sysbus.nvic Frequency {round(NOMINAL_HZ * (1 + (node.drift_ppm or 0) / 1e6))}")
    if node.sensor:
        lines.append(f"include @{WRAPPER}")
        lines.append('machine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12Bus @ i2c1 0x19 '
                     '{ Interrupt1 -> gpioPortB@0 }"')
    lines.append(f"sysbus LoadELF @{ELF}")
    lines.append(f"sysbus WriteDoubleWord {ROLE_WORD:#010x} {node.role}")
    lines.append(f"sysbus.usart2 CreateFileBackend @{out_dir / (node.name + '.log')} true")
    if node.resd:
        lines.append(feed(node.resd))
    return lines


def finish_lines(index: int, queries: list[str]) -> list[str]:
    """A tag line, then one ``ERR`` marker per query.

    A marker goes through ``log``, not ``echo``, because ``echo`` prints through a logger
    that command errors do not share; the error of a query therefore follows its marker.
    """
    lines = [f'log "TAG{index}"']
    lines.extend(f'log "ERR{index}"\n{query}' for query in queries)
    return lines


def normal_commands(seconds: float) -> list[str]:
    return [f'emulation RunFor "{seconds:g}"']


def late_commands(seconds: float) -> list[str]:
    rest = max(seconds - LATE_BOOT_S, 0)
    return [f'emulation RunFor "{LATE_BOOT_S:g}"', 'mach set "n1"', "cpu IsHalted false",
            f'emulation RunFor "{rest:g}"']


def cost_nodes(row: str) -> list[Node]:
    sensor = row not in ("a",)
    mode = {"a": ROLE_IDLE, "b": ROLE_SENSOR_ALL}.get(row, ROLE_SENSOR_QUIET)
    count = {"f": 2, "g": 4}.get(row, 1)
    return [Node(f"n{i}", mode, sensor=sensor) for i in range(count)]


QUERIES = {
    "resd": ["sysbus.i2c1.acc DrdyPulses", "sysbus.i2c1.acc ResdApplied", "sysbus.i2c1.acc ResdLastIndex"],
    "const": ["sysbus.i2c1.acc DrdyPulses"],
    "drift": ["sysbus.cpu ExecutedInstructions"],
    "lateboot": ["sysbus.cpu ExecutedInstructions"],
    "cost": ["sysbus.cpu ExecutedInstructions"],
}


def finish(ex: str, node_count: int) -> list[str]:
    lines: list[str] = []
    for i in range(node_count):
        lines.append(f'mach set "n{i}"')
        if ex == "resd":
            lines.extend(finish_lines(i, QUERIES[ex]))
        else:
            lines.extend(finish_lines(i, QUERIES[ex]))
    return lines


def fast_overlay() -> str:
    """Copy of the node overlay with the fast I2C bit rate set (row e)."""
    out: list[str] = []
    done = False
    for line in Path(OVERLAY).read_text(encoding="utf-8").splitlines():
        out.append(line)
        if line.strip() == OVERLAY_I2C1 and not done:
            out.append(FAST_I2C_PROPERTY)
            done = True
    if not done:
        raise ValueError(f"{OVERLAY} has no {OVERLAY_I2C1} node")
    Path(FAST_I2C_OVERLAY).write_text("\n".join(out) + "\n", encoding="utf-8")
    return FAST_I2C_OVERLAY


def experiment_for(ex: str, row: str, seconds: float, out_dir: Path) -> Experiment:
    if ex == "const":
        node = Node("n0", ROLE_SENSOR_ALL, sensor=True, resd=str(out_dir / "const.resd"))
        return Experiment([node], normal_commands(seconds))
    if ex == "resd":
        node = Node("n0", ROLE_SENSOR_ALL, sensor=True, resd=str(out_dir / "pattern.resd"))
        return Experiment([node], normal_commands(seconds))
    if ex == "drift":
        nodes = [Node("n0", ROLE_CLOCK_REF), Node("n1", ROLE_CLOCK_LISTEN, drift_ppm=180),
                 Node("n2", ROLE_CLOCK_LISTEN, drift_ppm=-90)]
        return Experiment(nodes, normal_commands(seconds))
    if ex == "lateboot":
        return Experiment([Node("n0", ROLE_CLOCK_REF), Node("n1", ROLE_CLOCK_LISTEN, drift_ppm=180, halt=True)],
                          late_commands(seconds))
    if ex == "cost":
        if row not in "abcdefg":
            raise ValueError(f"unknown row {row!r}")
        if row == "d":
            return Experiment(cost_nodes(row), normal_commands(seconds), quantum_us=QUANTUM_US)
        if row == "e":
            return Experiment(cost_nodes(row), normal_commands(seconds), overlay=fast_overlay())
        return Experiment(cost_nodes(row), normal_commands(seconds))
    raise ValueError(f"unknown experiment {ex}")


def write(ex: str, out_dir: Path, *, seconds: float, row: str, quantum_us: int | None,
          overlay: str | None) -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        plan = experiment_for(ex, row, seconds, out_dir)
    except ValueError as exc:
        print(f"{ex} {row}: {exc}", file=sys.stderr)
        return 2
    plan.quantum_us = quantum_us
    plan.overlay = overlay
    # serial execution: without it two runs of the same script differ (review run cz-qn-det1)
    lines: list[str] = ['emulation CreateUARTHub "radio"', 'emulation SetGlobalSerialExecution true']
    for node in plan.nodes:
        lines.extend(node_lines(node, out_dir))
        lines.extend([f'mach set "{node.name}"', "connector Connect sysbus.usart3 radio"])
    if plan.quantum_us:
        lines.append(f'emulation SetGlobalQuantum "00:00:00.{plan.quantum_us:06d}"')
    lines.extend(plan.commands)
    lines.extend(finish(ex, len(plan.nodes)))
    lines.append("quit")
    name = ex if not row else f"{ex}-{row}"
    resc = out_dir / f"{name}.resc"
    resc.write_text("\n".join(lines) + "\n", encoding="utf-8")
    wall = {"resd": 240, "drift": 420, "lateboot": 480}.get(ex, 900)
    (out_dir / "machines.json").write_text(json.dumps({
        "resc": str(resc), "machines": [n.name for n in plan.nodes], "wall_seconds": wall}) + "\n",
        encoding="utf-8")
    print(resc)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--experiment", choices=["const", "resd", "drift", "lateboot", "cost"], required=True)
    parser.add_argument("--row", default="")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--quantum-us", type=int)
    parser.add_argument("--overlay")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    default = {"resd": RESD_SECONDS, "const": CONST_SECONDS}.get(args.experiment, COST_SECONDS)
    return write(args.experiment, args.out_dir, seconds=args.seconds or default, row=args.row,
                 quantum_us=args.quantum_us, overlay=args.overlay)


if __name__ == "__main__":
    sys.exit(main())