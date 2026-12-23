#!/usr/bin/env python3
"""Write the Renode script of the PressGuard plant + fake channel run (ps-01b).

    gen_resc_plant.py --plant plant.elf --fake fake.elf --out-dir /tmp/pg

Creates ``out-dir/plant.resc``: n2 (role 0x02, plant) and n3 (role 0x0A, fake channel A, built
with PG_FAKE_OUTPUT_FAULTS for the old scripted 15/16/17 s OUTPUT faults) on the
stm32f4 kit, USART1 both on the ``plantnet`` hub, USART2 of each to its log, 100 us quantum,
serial execution, 20 virtual seconds and quit.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

for _p in ("/opt/labkit", str(Path(__file__).resolve().parent.parent.parent / "labkit")):
    sys.path.insert(0, _p)

from labkit.resc import Resc  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDR = 0x080FC000
ROLE_PLANT = 0x02
ROLE_FAKE = 0x0A  # channel A: run_plant.sh builds fake_ch with PG_FAKE_OUTPUT_FAULTS
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
HUB = "plantnet"
SECONDS = 20.0


def build_script(plant: Path, fake: Path, out_dir: Path) -> Resc:
    script = Resc()
    script.comment(f"PressGuard plant n2 and fake channel n3, {SECONDS} virtual seconds")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    boards = renode_dir / "platforms/boards"
    script.path_add(str(renode_dir))
    script.path_add(str(boards))
    for name, elf, role in (("n2", plant, ROLE_PLANT), ("n3", fake, ROLE_FAKE)):
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {role}")
        script.uart_file("usart2", str(out_dir / f"{name}.log"))
    script.uart_hub(HUB, [("n2", "usart1"), ("n3", "usart1")])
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