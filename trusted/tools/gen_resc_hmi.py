#!/usr/bin/env python3
"""Write the Renode script of PressGuard segment P (with the HMI node n4) or E (ps-02c, ps-03c).

    gen_resc_hmi.py --plant plant.elf --fake fake.elf --hmi hmi.elf --seed 1 --out-dir /tmp/pg
    gen_resc_hmi.py --plant plant.elf --fake fake.elf --hmi hmi.elf --seed 1 --out-dir /tmp/pg \\
        --no-hmi --seconds 20

Creates ``out-dir/hmi.resc`` (P) or ``out-dir/e.resc`` (E): n2 (role 0x02, plant), the
channel machines n0 (role 0x0A, channel A) and n1 (role 0x0B, channel B) and the HMI n4. Every
hub has two stations (there is no n3 in P and E, so the plant is wired to each of the others:
``cellnet`` n2.usart1-n0.usart1, ``cellnet_b`` n2.usart3-n1.usart1, ``hminet``
n2.uart4-n4.usart1), USART2 of each to its log (n0.log, n1.log,
n2.log, n4.log), the channels' USART3 on the ``crosslink`` hub (n0 <-> n1, ps-03e), 100 us
quantum,
serial execution, 25 virtual seconds (P) or ``--seconds`` (E) and quit. The plan's H1 events are
written to n4's command table at 0x080E0000 after LoadELF; the operator table of the segment
(generate_plan.py --segment P|E --resc-words) is written to n2's flash at 0x080E0000. The old
fake-channel OUTPUT faults are off (no PG_FAKE_OUTPUT_FAULTS in the build).

Segment E halts channel B at the plan's X1 time: the script runs to X1, halts ``n1``'s CPU
only (``cpu IsHalted true`` after ``mach set "n1"``; Renode 1.16.1 has no ``machine`` command
and ``machine Pause`` is not one: ``pause`` pauses the whole emulation), runs the rest, and
lets n0, n2 and n4 go on.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

for _p in ("/opt/labkit", str(Path(__file__).resolve().parent.parent.parent / "labkit")):
    sys.path.insert(0, _p)
sys.path.insert(0, str(Path(__file__).resolve().parent))

from labkit.resc import Resc  # noqa: E402

from generate_plan import NOT_ON_THE_BOARD, TABLE_ADDR, build_plan, hmi_words, op_words  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
ROLE_A = 0x0A
ROLE_B = 0x0B
ROLE_PLANT = 0x02
ROLE_HMI = 0x04
FAKE_FAULTS_OFF = 0xFFFFFFFF
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
HUB_PLANT = "plantnet"
HUB_CELL = "cellnet"
HUB_CELL_B = "cellnet_b"
HUB_HMI = "hminet"
HUB_XLINK = "crosslink"
SECONDS = 36.0


def x1_time(seed: int) -> float:
    plan = build_plan(seed, "E")
    return next(e["t_s"] for e in plan if e["id"] == "X1")


def build_script(plant: Path, fake: Path, hmi: Path | None, seed: int, out_dir: Path,
                 seconds: float = SECONDS) -> Resc:
    segment = "P" if hmi is not None else "E"
    script = Resc()
    if hmi is None:
        script.comment(f"PressGuard segment E: plant n2, fake channels n0 (A) and n1 (B), "
                       f"{seconds:g} s, n1 paused at X1")
    else:
        script.comment(f"PressGuard segment P: plant n2, fake channels n0 (A) and n1 (B), HMI n4, seed {seed}")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    boards = renode_dir / "platforms/boards"
    script.path_add(str(renode_dir))
    script.path_add(str(boards))
    nodes = [("n2", plant, ROLE_PLANT), ("n0", fake, ROLE_A), ("n1", fake, ROLE_B)]
    if hmi is not None:
        nodes.append(("n4", hmi, ROLE_HMI))
    for name, elf, role in nodes:
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        for bank in NOT_ON_THE_BOARD:
            script.raw(f"sysbus Unregister sysbus.{bank}")
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role}")
        if name == "n4":
            for line in hmi_words(build_plan(seed, "P")):
                script.raw(line)
        if name == "n2":
            # P: the P plan's operator table; E: the E plan's table (write_table from main)
            for line in op_words(build_plan(seed, segment)):
                script.raw(line)
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    # P and E have no n3: the plant has one link to each channel and, in P, one to the HMI, whose
    # frames and the channels' STATUS frames it passes on. Two stations a hub: none can collide.
    script.uart_hub(HUB_CELL, [("n2", "usart1"), ("n0", "usart1")])
    script.uart_hub(HUB_CELL_B, [("n2", "usart3"), ("n1", "usart1")])
    if hmi is not None:
        script.uart_hub(HUB_HMI, [("n2", "uart4"), ("n4", "usart1")])
    # USART3 of n0/n1: the crosslink to the partner (a channel without it latches SAFE on
    # partner silence 20 ms after boot). The fake channels leave USART3 unused, so this is
    # harmless for them.
    script.uart_hub(HUB_XLINK, [("n0", "usart3"), ("n1", "usart3")])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    if segment == "E":
        x1 = x1_time(seed)
        script.comment(f"X1 {x1} s: channel B halted (n1's CPU halted: cpu IsHalted true), the rest keeps running")
        script.run_for(x1)
        script.mach_set("n1")
        script.raw("cpu IsHalted true")
        # librresc's format_duration truncates 4.75 s to 4.75 exactly; float subtraction can
        # round 4.75 to 4.7499 (seen as a negative time in ps03c-dbg-2); keep the sum exact
        rest = round(seconds - x1, 6)
        script.run_for(rest)
    else:
        script.run_for(seconds)
    script.finish()  # end marker with a random word, for labkit.completion
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plant", type=Path, required=True)
    parser.add_argument("--fake", type=Path, required=True)
    parser.add_argument("--hmi", type=Path, required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--no-hmi", action="store_true",
                        help="segment E: plant and the two fake channels only, no n4, no H1 table (e.resc)")
    parser.add_argument("--seconds", type=float, default=SECONDS)
    args = parser.parse_args()
    for name, path in (("--plant", args.plant), ("--fake", args.fake), ("--hmi", args.hmi)):
        if not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir.resolve()
    hmi = None if args.no_hmi else args.hmi.resolve()
    name = "e.resc" if args.no_hmi else "hmi.resc"
    path = build_script(
        args.plant.resolve(), args.fake.resolve(), hmi, args.seed, out, args.seconds
    ).write(out / name)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())