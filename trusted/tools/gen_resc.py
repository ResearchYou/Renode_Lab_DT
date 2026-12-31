#!/usr/bin/env python3
"""Write the Renode script of a VanGate smoke run.

    gen_resc.py SEED SECONDS GW_ELF OUT_DIR

Creates OUT_DIR/vangate.resc: five STM32F4 kit machines on the LabSTMCAN model (n0 VCU, n1
BMS+ABS, n2 gateway, n3 body controller, n4 OBD dongle), pt and body CAN hubs, 100 us quantum,
serial execution, a run of SECONDS virtual seconds and quit. The role words and the run seed
are written into flash after LoadELF. Also writes OUT_DIR/meta.json (seed, seconds).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import secrets
import shutil
import sys
from pathlib import Path

ROLE_ADDR = 0x080FC000
SEED_ADDR = 0x080FC004
LEVEL_ADDR = 0x080FC008
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
CAN_MCR_ADDRS = (0x40006400, 0x40006800)
ROLE_WORDS = {"n0": 0, "n1": 1, "n3": 3, "n4": 4}
# The kit board's stm32f4.repl maps a fake FSMC bank at 0x60000000 and two extra ROM banks; take
# them away so a jump to 0x60000001 faults instead of sliding through writable memory.
UNREGISTER = ("fsmcBank1", "rom1", "rom2")


def gateway_seed(seed: int) -> int:
    """The gateway's own seed word (its UDS seed stream). Firmware must not learn the shift's
    seed from its flash: from that it could compute every fault time and value."""
    return int.from_bytes(hashlib.sha256(f"vangate gateway {seed}".encode()).digest()[:4], "big") or 1


def format_duration(seconds: float) -> str:
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    micros = round((seconds - whole) * 1_000_000)
    if micros >= 1_000_000:
        secs += 1
        micros = 0
        if secs >= 60:
            minutes += 1
            secs = 0
            if minutes >= 60:
                hours += 1
                minutes = 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


def prepare_platform(out_dir: Path, model_src: Path) -> tuple[Path, Path]:
    """Copy and rename the board/platform files so CAN.LabSTMCAN replaces CAN.STMCAN."""
    lab_dir = out_dir / "lab"
    lab_dir.mkdir(parents=True, exist_ok=True)
    renode_dir = Path(shutil.which("renode") or "/opt/renode").resolve().parent
    cpus = renode_dir / "platforms/cpus"
    boards = renode_dir / "platforms/boards"
    stm32f4 = (cpus / "stm32f4.repl").read_text()
    stm32f4_lab = lab_dir / "stm32f4-lab.repl"
    stm32f4_lab.write_text(stm32f4.replace("CAN.STMCAN", "CAN.LabSTMCAN"))
    for board in boards.glob("stm32f4_discovery*.repl"):
        text = board.read_text()
        text = text.replace('"platforms/cpus/stm32f4.repl"', f'"{stm32f4_lab}"')
        (lab_dir / board.name).write_text(text)
    kit = lab_dir / "stm32f4_discovery-kit.repl"
    if not kit.is_file():
        raise SystemExit(f"stm32f4 debug kit board not found under {boards}")
    shutil.copyfile(kit, lab_dir / "board.repl")
    model = lab_dir / "LabSTMCAN.cs"
    shutil.copyfile(model_src, model)
    return lab_dir / "board.repl", model


def build_script(seed: int, seconds: float, node_elf: Path, gw_elf: Path, out_dir: Path,
                 board: Path, model: Path, level: int = 3) -> str:
    lines: list[str] = []
    lines.append(f"# VanGate shift seed {seed}, {seconds} virtual seconds")
    lines.append(f"include @{model}")
    machines = [
        ("n0", "node"),
        ("n1", "node"),
        ("n2", "gw"),
        ("n3", "node"),
        ("n4", "node"),
    ]
    for name, kind in machines:
        elf = gw_elf if kind == "gw" else node_elf
        lines.append(f'mach create "{name}"')
        lines.append(f'mach set "{name}"')
        lines.append(f"machine LoadPlatformDescription @{board}")
        for bank in UNREGISTER:
            lines.append(f"sysbus Unregister sysbus.{bank}")
        lines.append(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        lines.append(f"sysbus LoadELF @{elf}")
        for addr in CAN_MCR_ADDRS:
            lines.append(f"sysbus WriteDoubleWord 0x{addr:08X} 0x10000")
        if name in ROLE_WORDS:
            lines.append(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {ROLE_WORDS[name]}")
        word = gateway_seed(seed) if name == "n2" else seed
        lines.append(f"sysbus WriteDoubleWord 0x{SEED_ADDR:08X} {word}")
        lines.append(f"sysbus WriteDoubleWord 0x{LEVEL_ADDR:08X} {level}")
        lines.append(f"sysbus.usart2 CreateFileBackend @{out_dir / (name + '.log')} true")
    lines.append("emulation SetGlobalSerialExecution true")
    lines.append('emulation CreateCANHub "pt"')
    lines.append('emulation CreateCANHub "body"')
    for name, controller, hub in (
        ("n0", "can1", "pt"),
        ("n1", "can1", "pt"),
        ("n2", "can1", "pt"),
        ("n2", "can2", "body"),
        ("n3", "can1", "body"),
        ("n4", "can1", "body"),
    ):
        lines.append(f'mach set "{name}"')
        lines.append(f"connector Connect sysbus.{controller} {hub}")
    lines.append('mach set "n2"')
    lines.append(f"sysbus.can1 TransmitLog @{out_dir / 'gw_pt.log'}")
    lines.append(f"sysbus.can2 TransmitLog @{out_dir / 'gw_body.log'}")
    lines.append("logLevel 3")
    lines.append(f'emulation SetGlobalQuantum "{format_duration(QUANTUM_S)}"')
    lines.append(f'emulation RunFor "{format_duration(seconds)}"')
    # End marker of labkit.completion (the line Resc.finish writes): a random word per run.
    lines.append(f'echo "LABKIT-END {secrets.token_hex(8)} t={seconds:.6f}"')
    lines.append("quit")
    return "\n".join(lines) + "\n"


def write_meta(out_dir: Path, seed: int, seconds: float, level: int) -> None:
    (out_dir / "meta.json").write_text(json.dumps(
        {"seed": seed, "gateway_seed": gateway_seed(seed), "seconds": seconds, "level": level}, indent=2) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("seed", type=int)
    parser.add_argument("seconds", type=float)
    parser.add_argument("gw_elf", type=Path)
    parser.add_argument("out_dir", type=Path)
    args = parser.parse_args()
    if not 0 <= args.seed <= 0xFFFFFFFF:
        parser.error("seed must fit in 32 bits")
    if args.seconds <= 0:
        parser.error("seconds must be positive")
    gw_elf = args.gw_elf.resolve()
    if not gw_elf.is_file():
        parser.error(f"no gateway ELF at {gw_elf}")
    out_dir = args.out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    candidates = []
    if os.environ.get("VG_NODE_ELF"):
        candidates.append(Path(os.environ["VG_NODE_ELF"]))
    candidates.extend([
        out_dir / "node.elf",
        Path(__file__).resolve().parent.parent / "node/build/zephyr/zephyr.elf",
        Path("/tmp/vg-work/build/node/zephyr/zephyr.elf"),
    ])
    node_elf_path = next((c.resolve() for c in candidates if c.is_file()), None)
    if node_elf_path is None:
        parser.error("no node ELF found (set VG_NODE_ELF, or build trusted/node first)")
    model_src = Path(__file__).resolve().parent.parent / "renode/LabSTMCAN.cs"
    board, model = prepare_platform(out_dir, model_src)
    level = int(os.environ.get("VG_LEVEL", "3"))
    script = build_script(args.seed, args.seconds, node_elf_path, gw_elf, out_dir, board, model, level)
    path = out_dir / "vangate.resc"
    path.write_text(script)
    write_meta(out_dir, args.seed, args.seconds, level)
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
