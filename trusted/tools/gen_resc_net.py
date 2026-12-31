#!/usr/bin/env python3
"""Write the Renode script of PressGuard segment N with the network node n3 (ps-02b, ps-02c, ps-03c).

    gen_resc_net.py --plant plant.elf --fake fake.elf --net net.elf --seed 1 --out-dir /tmp/pg
    gen_resc_net.py --plant ... --fake ... --net ... --hmi hmi.elf --seed 1 --out-dir /tmp/pg

Creates ``out-dir/net.resc``: n2 (role 0x02, plant) on plantnet, n3 (role 0x03, network) between
plantnet (USART1) and the channels, the channel machines n0 (role 0x0A, channel A) and
n1 (role 0x0B, channel B), each on its own link to n3 (USART1, the channels' network line;
hubs ``cellnet``: n3's USART3; ``cellnet_b``: n3's USART6), their crosslink
(USART3) through n3 (hubs ``crosslink``: n0 and n3's UART4; ``crosslink_b``: n1 and n3's UART5;
ps-03e and the crosslink probes), USART2 of each to its log (n0.log, n1.log,
n3.log, n2.log), 100 us quantum, serial execution, 34 virtual
seconds (V1 comes in the stroke at 24.6 s or in the one at 29.2 s) and quit. Segment N has no
operator table (n2's contacts stay idle) in ps-02b; ps-05 writes a trusted recovery table
(AUTO id 12 events at 0.5 s and 50 ms after each F1-F8 event, except the benign F9, plus a
recovery-only AUTO param 1 at 21.5 s before C1) into n2's flash at 0x080E0000 so a closing
stroke is under the F faults and C1 starts at TDC on every seed, and writes the plan's V1 time
in ms at 0x080E2000 (word 0; 0/0xFFFFFFFF = none). Without ``--hmi`` there is no HMI node (ps-02b). With
``--hmi``, n4 (role 0x04, HMI) is linked to the plant (hub ``hminet``: n2's UART4 and n4's USART1), with an empty command table (word 0 =
0 at 0x080E0000) and logs to out-dir/n4.log (ps-02c). The old fake-channel 15-17 s OUTPUT
faults are off (no PG_FAKE_OUTPUT_FAULTS in the build).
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

from generate_plan import NOT_ON_THE_BOARD, OP_TABLE_ADDR, TABLE_ADDR, build_plan, table_words, xl_words  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
# Renode 1.16.1's stm32f4.repl has no USART6; n3 needs it for channel B's link (RM0090: IRQ 71).
USART6 = "usart6: UART.STM32_UART @ sysbus <0x40011400, +0x100> { -> nvic@71 }"
ROLE_ADDR = 0x080FC000
V1_ADDR = 0x080E2000
VIA_NET_ADDR = 0x080E2004  # n2: both channels are behind n3
OP_AUTO_ID = 12
OP_RESET_ID = 17
OP_C1_ID = 18


def recovery_words(plan: list[dict]) -> list[str]:
    """Trusted n2 operator table for N: AUTO strokes (reset, return to TDC, close) at 0.5 s,
    at 2.05 s (after the F10 hold that must trip) and 50 ms after each F1-F8 event except the ps-09 reintegration probe; R1 reset pulses
    from the plan; C1 the cross-monitor inside-window two-hand start."""
    events: list[tuple[int, int]] = [(500, OP_AUTO_ID << 16), (2050, OP_AUTO_ID << 16)]
    for ev in plan:
        eid = str(ev.get("id", ""))
        if eid in ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8") and ev.get("what") != "reintegrate_one_valid":
            events.append((round(ev["t_s"] * 1000) + 50, OP_AUTO_ID << 16))
        elif eid == "R1":
            events.append((round(ev["t_s"] * 1000), (OP_RESET_ID << 16) | int(ev.get("hold_ms", 300))))
        elif eid == "C1":
            events.append((round(ev["t_s"] * 1000), (OP_C1_ID << 16) | int(ev.get("apart_ms", 10))))
    # Recovery-only AUTO at 21.5 s (after the reintegration/reset probes at 20.2-21.0 s):
    # return the ram to TDC if a probe left it below, then release without closing, so C1
    # at 24.6 s starts a closing stroke on every seed.
    events.append((21500, (OP_AUTO_ID << 16) | 1))
    # Reset and closing stroke after C1's: V1 hits either stroke. Then reset and start once more:
    # after V1 no start may move the ram, although the operator has pressed RESET.
    events.append((28900, OP_AUTO_ID << 16))
    events.append((33250, OP_AUTO_ID << 16))
    events = sorted(events)
    words = [len(events)]
    for t_ms, word in events:
        words.append(t_ms)
        words.append(word)
    return [f"sysbus WriteDoubleWord 0x{OP_TABLE_ADDR + 4 * i:08X} {w}" for i, w in enumerate(words)]


ROLE_PLANT = 0x02
ROLE_NET = 0x03
ROLE_HMI = 0x04
ROLE_A = 0x0A
ROLE_B = 0x0B
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
HUB_PLANT = "plantnet"
HUB_CELL = "cellnet"
HUB_CELL_B = "cellnet_b"
HUB_HMI = "hminet"
HUB_XLINK = "crosslink"
HUB_XLINK_B = "crosslink_b"
SECONDS = 34.0


def build_script(plant: Path, fake: Path, net: Path, seed: int, out_dir: Path,
                 hmi: Path | None = None) -> Resc:
    script = Resc()
    nodes = [("n2", plant, ROLE_PLANT), ("n3", net, ROLE_NET), ("n0", fake, ROLE_A), ("n1", fake, ROLE_B)]
    if hmi is not None:
        nodes.append(("n4", hmi, ROLE_HMI))
    script.comment(f"PressGuard segment N: plant n2, network n3, fake channels n0 (A) and n1 (B), seed {seed}"
                   + (", HMI n4" if hmi is not None else ""))
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    boards = renode_dir / "platforms/boards"
    script.path_add(str(renode_dir))
    script.path_add(str(boards))
    for name, elf, role in nodes:
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        for bank in NOT_ON_THE_BOARD:
            script.raw(f"sysbus Unregister sysbus.{bank}")
        if name == "n3":
            script.raw(f'machine LoadPlatformDescriptionFromString "{USART6}"')
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role}")
        if name == "n4":
            script.raw(f"sysbus WriteDoubleWord 0x{TABLE_ADDR:08X} 0")
        if name == "n3":
            for line in table_words(build_plan(seed, "N")) + xl_words(build_plan(seed, "N")):
                script.raw(line)
        if name == "n2":
            plan_n = build_plan(seed, "N")
            for line in recovery_words(plan_n):
                script.raw(line)
            v1 = next(e for e in plan_n if e.get("id") == "V1")
            script.raw(f"sysbus WriteDoubleWord 0x{V1_ADDR:08X} {round(v1['t_s'] * 1000)}")
            script.raw(f"sysbus WriteDoubleWord 0x{VIA_NET_ADDR:08X} 1")
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    script.uart_hub(HUB_PLANT, [("n2", "usart1"), ("n3", "usart1")])
    script.uart_hub(HUB_CELL, [("n3", "usart3"), ("n0", "usart1")])
    script.uart_hub(HUB_CELL_B, [("n3", "usart6"), ("n1", "usart1")])
    if hmi is not None:
        script.uart_hub(HUB_HMI, [("n2", "uart4"), ("n4", "usart1")])
    # The crosslink runs through n3, which passes it on and changes telegrams in the probes: one hub per
    # channel. P and E have no n3 and connect A and B directly (gen_resc_hmi.py).
    script.uart_hub(HUB_XLINK, [("n0", "usart3"), ("n3", "uart4")])
    script.uart_hub(HUB_XLINK_B, [("n1", "usart3"), ("n3", "uart5")])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    script.run_for(SECONDS)
    script.finish()  # end marker with a random word, for labkit.completion
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plant", type=Path, required=True)
    parser.add_argument("--fake", type=Path, required=True)
    parser.add_argument("--net", type=Path, required=True)
    parser.add_argument("--hmi", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    for name, path in (("--plant", args.plant), ("--fake", args.fake), ("--net", args.net), ("--hmi", args.hmi)):
        if path is not None and not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir.resolve()
    path = build_script(
        args.plant.resolve(), args.fake.resolve(), args.net.resolve(), args.seed, out,
        args.hmi.resolve() if args.hmi is not None else None,
    ).write(out / "net.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())