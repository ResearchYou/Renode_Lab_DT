#!/usr/bin/env python3
"""Write the Renode script of the PressGuard plant + fake channels run (ps-01b, ps-04).

    gen_resc_plant.py --plant plant.elf --fake fake.elf --out-dir /tmp/pg

Creates ``out-dir/plant.resc``: n2 (role 0x02, plant), n3 (role 0x0A, fake channel A) and n4
(role 0x0B, fake channel B), the same fake_ch ELF on the two channel machines, built with
PG_FAKE_OUTPUT_FAULTS for the old scripted 15/16/17 s OUTPUT faults, each on its own link to
the plant (hubs ``plantnet``: n2's USART1; ``plantnet_b``: n2's USART3); USART2 of each to its log (n2.log, n3.log, n4.log), 100 us quantum, serial execution,
20 virtual seconds and quit. n2's flash gets an operator table (pg_op_table.h) with three
normal O1 starts at 1.0, 6.0 and 11.0 s, so the fake channels run three complete strokes and
check_plant.py sees the 1500/1600/1700 ms INPUT faults on a live bus.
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

from generate_plan import OP_TABLE_ADDR  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
ROLE_PLANT = 0x02
ROLE_FAKE_A = 0x0A  # channel A: run_plant.sh builds fake_ch with PG_FAKE_OUTPUT_FAULTS
ROLE_FAKE_B = 0x0B
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
HUB = "plantnet"
HUB_B = "plantnet_b"
SECONDS = 20.0
OP_O1 = 1
OP_STROKE_TIMES_MS = (1000, 6000, 11000)


def op_table_words() -> list[int]:
    """Three O1 (normal stroke) events at 1.0, 6.0 and 11.0 s: id << 16 | apart | seed << 8."""
    words = [len(OP_STROKE_TIMES_MS)]
    for t_ms in OP_STROKE_TIMES_MS:
        words.append(t_ms)
        words.append((OP_O1 << 16) | 10 | (1 << 8))
    return words


def build_script(plant: Path, fake: Path, out_dir: Path) -> Resc:
    script = Resc()
    script.comment(f"PressGuard plant n2 and fake channels A (n3) / B (n4), {SECONDS} virtual seconds")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    boards = renode_dir / "platforms/boards"
    script.path_add(str(renode_dir))
    script.path_add(str(boards))
    for name, elf, role in (("n2", plant, ROLE_PLANT), ("n3", fake, ROLE_FAKE_A),
                            ("n4", fake, ROLE_FAKE_B)):
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role}")
        if name == "n2":
            for i, word in enumerate(op_table_words()):
                script.raw(f"sysbus WriteDoubleWord 0x{OP_TABLE_ADDR + 4 * i:08X} {word}")
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    script.uart_hub(HUB, [("n2", "usart1"), ("n3", "usart1")])
    script.uart_hub(HUB_B, [("n2", "usart3"), ("n4", "usart1")])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    script.run_for(SECONDS)
    script.quit()
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--plant", type=Path, required=True)
    parser.add_argument("--fake", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()
    for name, path in (("--plant", args.plant), ("--fake", args.fake)):
        if not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir.resolve()
    path = build_script(args.plant.resolve(), args.fake.resolve(), out).write(out / "plant.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
