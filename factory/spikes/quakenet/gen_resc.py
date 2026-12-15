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
ACCEL = "/tmp/q/QnAccel.cs"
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
ROLE_FIFO = 6
ROLE_MMIO = 7
ACCEL_PATHS = ("i2c", "mmio")
ACCEL_MMIO_BASE = 0x50001000
# nvic line 62 (IRQ_CONNECT 62, the hub of the verified csharp-irq-probe); 13 is EXTI0
ACCEL_MMIO_LINE = "IRQ -> nvic@62"
ACCEL_MMIO_IRQ = 62
# hold the sensor back StartMs after the firmware enables it, so the start-up flood is read
ACCEL_START_MS = 1000
ACCEL_FILE = "burst.resd"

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
    sensor: bool | str = False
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


def feed(path: str, accel: str = "i2c") -> str:
    # the stock FeedAccelerationSamplesFromRESD cannot find the inner model through the
    # wrapper; LIS2DW12Bus.PlayResd plays the file itself
    if accel == "mmio":
        # the model loads the file on its first tick, once the script has left this line
        return f"sysbus.acc Path @{path}\nsysbus.acc StartMs \"{ACCEL_START_MS}\""
    return f"sysbus.i2c1.acc PlayResd @{path}"


def node_lines(node: Node, out_dir: Path, accel: str = "i2c") -> list[str]:
    lines = [f'mach create "{node.name}"', f"machine LoadPlatformDescription @{PLATFORM}"]
    if node.halt:
        lines.append("cpu IsHalted true")
    lines.append(f"sysbus.nvic Frequency {round(NOMINAL_HZ * (1 + (node.drift_ppm or 0) / 1e6))}")
    if node.sensor == "mmio":
        # the C# include goes at the top of the resc (see write): after a machine exists it
        # is ignored and the device cannot be created
        lines.append(f"machine LoadPlatformDescriptionFromString \"acc: Miscellaneous.QnAccel @ sysbus "
                     f"{ACCEL_MMIO_BASE:#x} {{ {ACCEL_MMIO_LINE} }}\"")
    elif node.sensor:
        lines.append(f"include @{WRAPPER}")
        lines.append('machine LoadPlatformDescriptionFromString "acc: Sensors.LIS2DW12Bus @ i2c1 0x19 '
                     '{ Interrupt1 -> gpioPortB@0 }"')
    lines.append(f"sysbus LoadELF @{ELF}")
    lines.append(f"sysbus WriteDoubleWord {ROLE_WORD:#010x} {node.role}")
    lines.append(f"sysbus.usart2 CreateFileBackend @{out_dir / (node.name + '.log')} true")
    if node.resd:
        # PlayResd takes the whole line as its path, so only the mmio setters get a word
        kind = node.sensor if node.sensor in ACCEL_PATHS else accel
        lines.extend(feed(str(out_dir / node.resd), kind).splitlines())
    return lines


def finish_lines(index: int, queries: list[str]) -> list[str]:
    """A tag line, then one ``ERR`` marker per query.

    A marker goes through ``log``, not ``echo``, because ``echo`` prints through a logger
    that command errors do not share; the error of a query therefore follows its marker.
    """
    lines = [f'log "TAG{index}"']
    lines.extend(f'log "ERR{index}"\n{query}' for query in queries)
    # a bare query line only logs its result; the change script with the "INS" prefix does too
    lines.extend(f'log "INS{index}="\n{query}' for query in queries)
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
    "path": ["sysbus.cpu ExecutedInstructions", "sysbus.i2c1.acc ResdApplied",
             "sysbus.acc Ticks", "sysbus.acc Count", "sysbus.acc Underruns"],
}


def finish(ex: str, nodes: list[Node]) -> list[str]:
    lines: list[str] = []
    for i, node in enumerate(nodes):
        lines.append(f'mach set "n{i}"')
        # the mmio and idle machines have no I2C sensor to query; QnAccel has its own counters
        query = [q for q in QUERIES[ex]
                 if (not q.startswith("sysbus.i2c1.acc") or node.sensor == "i2c")
                 and (not q.startswith("sysbus.acc") or node.sensor == "mmio")]
        if query:
            lines.extend(finish_lines(i, query))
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


# qn-sp4 sensor paths, one row per question. "machines" holds the sensor machines; "idle" adds
# idle ones, which print a line per second so a stall shows in the log.
PATH_ROWS = {
    "q1": {"machines": 1, "mode": ROLE_SENSOR_ALL, "sensor": "i2c"},
    "q1-idle": {"machines": 1, "mode": ROLE_IDLE},
    "q1-quiet": {"machines": 1, "mode": ROLE_SENSOR_QUIET, "sensor": "i2c"},
    "q2": {"machines": 1, "mode": ROLE_FIFO, "sensor": "i2c"},
    "q3": {"machines": 1, "mode": ROLE_MMIO, "sensor": "mmio"},
    "q4-4": {"machines": 4, "mode": ROLE_MMIO, "sensor": "mmio"},
    "q4-7": {"machines": 7, "idle": 1, "mode": ROLE_MMIO, "sensor": "mmio"},
}
PATH_QUERIES = ["sysbus.cpu ExecutedInstructions"]


def path_nodes(row: str, out_dir: Path) -> list[Node]:
    spec = PATH_ROWS[row]
    nodes = []
    for i in range(spec["machines"]):
        # the feed needs a sensor peripheral, an idle row like q1-idle has none
        sensor = spec.get("sensor", False)
        nodes.append(Node(f"n{i}", spec["mode"], sensor=sensor,
                          resd=ACCEL_FILE if sensor else None))
    for i in range(spec.get("idle", 0)):
        nodes.append(Node(f"n{len(nodes)}", ROLE_IDLE))
    return nodes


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
    if ex == "path":
        if row not in PATH_ROWS:
            raise ValueError(f"unknown row {row!r}")
        return Experiment(path_nodes(row, out_dir), normal_commands(seconds))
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
          overlay: str | None, accel: str = "i2c") -> int:
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        plan = experiment_for(ex, row, seconds, out_dir)
    except ValueError as exc:
        print(f"{ex} {row}: {exc}", file=sys.stderr)
        return 2
    plan.quantum_us = quantum_us
    plan.overlay = overlay
    # serial execution: without it two runs of the same script differ (review run cz-qn-det1)
    # the harness comments out the "emulation SetUserDataPrefix" line and writes the row dir
    # into a second one; the machine logs then land beside the console
    lines: list[str] = [f"# emulation SetUserDataPrefix {out_dir.resolve()}"]
    if any(node.sensor == "mmio" for node in plan.nodes):
        lines.append(f"include @{ACCEL}")
    lines += ['emulation CreateUARTHub "radio"', 'emulation SetGlobalSerialExecution true']
    for node in plan.nodes:
        lines.extend(node_lines(node, out_dir, accel))
        lines.extend([f'mach set "{node.name}"', "connector Connect sysbus.usart3 radio"])
    if plan.quantum_us:
        lines.append(f'emulation SetGlobalQuantum "00:00:00.{plan.quantum_us:06d}"')
    lines.extend(plan.commands)
    lines.extend(finish(ex, plan.nodes))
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
    parser.add_argument("--experiment", choices=["const", "resd", "drift", "lateboot", "cost", "path"],
                        required=True)
    parser.add_argument("--accel", choices=ACCEL_PATHS, default="i2c")
    parser.add_argument("--row", default="")
    parser.add_argument("--seconds", type=float)
    parser.add_argument("--quantum-us", type=int)
    parser.add_argument("--overlay")
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    default = {"resd": RESD_SECONDS, "const": CONST_SECONDS}.get(args.experiment, COST_SECONDS)
    return write(args.experiment, args.out_dir, seconds=args.seconds or default, row=args.row,
                 quantum_us=args.quantum_us, overlay=args.overlay, accel=args.accel)


if __name__ == "__main__":
    sys.exit(main())