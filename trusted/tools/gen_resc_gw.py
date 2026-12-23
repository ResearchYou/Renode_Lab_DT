#!/usr/bin/env python3
"""Write the Renode script for the SkyPatch gateway transfer run (sp-04a).

    gen_resc_gw.py --gateway gw.elf --station ts.elf --images /tmp/img --stations 3 --out-dir /tmp/gw

Creates out-dir/gw.resc: n3 is the gateway (stm32f4_disco), n0..n{N-1} are test stations on the
radio hub "radio" (USART3 on every node). The gateway's flash gets the five images v1-a, v1-b,
v2-a, v2-b, v2-bad at 0x08080000 + i * 0x10000 (sp_plan_table.h) and a plan table at 0x080E0000
that offers v2 (image index 2 + target slot: 2 = v2-a for a station running from B, 3 = v2-b
for a station running from A) to stations 1..N at t = 5 s. Each test station gets its role word
(station id) at 0x080FC000. Logs: out-dir/n3.log (gateway), out-dir/n0.log .. n{N-1}.log.
The run is --seconds virtual seconds (default 50; see trusted/README.md "Known issue: memory").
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
PLAN_TABLE_ADDR = 0x080E0000
IMAGE_BASE = 0x08080000
IMAGE_STRIDE = 0x10000
IMAGES = ("v1-a", "v1-b", "v2-a", "v2-b", "v2-bad")
PLAN_T_MS = 5000
QUANTUM_S = 0.0001
SYSTICK_HZ = 168_000_000
SECONDS = 120.0


def load_image_lines(image_dir: Path) -> list[str]:
    lines = []
    for i, name in enumerate(IMAGES):
        path = image_dir / f"{name}.bin"
        if not path.is_file():
            raise SystemExit(f"missing image {path}")
        lines.append(f"sysbus LoadBinary @{path.resolve()} 0x{IMAGE_BASE + i * IMAGE_STRIDE:08X}")
    return lines


def plan_lines(stations: int) -> list[str]:
    """One entry per station: at 5 s, offer image 3 (v2-b) to a station that runs from A."""
    words: list[int] = [stations]
    for st in range(1, stations + 1):
        words += [PLAN_T_MS, st, 3]
    return [f"sysbus WriteDoubleWord 0x{PLAN_TABLE_ADDR + 4 * i:08X} {w}" for i, w in enumerate(words)]


def build_script(gateway: Path, station: Path, image_dir: Path, stations: int, out_dir: Path,
                 seconds: float = SECONDS, quantum: float = QUANTUM_S,
                 serial_execution: bool = True, file_logs: bool = True,
                 plan: bool = True) -> Resc:
    """Write the run script; the keyword switches exist for the sp-04a4 growth bisect."""
    script = Resc()
    script.comment(f"SkyPatch gateway transfer run: gateway n3, {stations} test station(s), "
                   f"{seconds:g} s")
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    script.mach_create("n3")
    script.mach_set("n3")
    script.platform(PLATFORM)
    script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
    script.load_elf(str(gateway))
    for line in load_image_lines(image_dir):
        script.raw(line)
    if plan:
        for line in plan_lines(stations):
            script.raw(line)
    if file_logs:
        script.uart_file("usart2", str(out_dir / "n3.log"))
    for i in range(stations):
        name = f"n{i}"
        script.mach_create(name)
        script.mach_set(name)
        script.platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(station))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDR:08X} {i + 1}")
        if file_logs:
            script.uart_file("usart2", str(out_dir / f"{name}.log"))
    conns = [("n3", "usart3")] + [(f"n{i}", "usart3") for i in range(stations)]
    script.uart_hub("radio", conns)
    script.raw("logLevel 3")
    script.quantum(quantum)
    if serial_execution:
        script.serial_execution()
    script.run_for(seconds)
    script.quit()
    return script


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gateway", type=Path, required=True)
    ap.add_argument("--station", type=Path, required=True)
    ap.add_argument("--images", type=Path, required=True)
    ap.add_argument("--stations", type=int, required=True, choices=(1, 2, 3))
    ap.add_argument("--seconds", type=int, default=int(SECONDS),
                    help="virtual seconds to run (default 50)")
    ap.add_argument("--out-dir", type=Path, required=True)
    args = ap.parse_args()
    if args.seconds <= 0:
        ap.error("--seconds must be a positive integer")
    for name, path in (("--gateway", args.gateway), ("--station", args.station)):
        if not path.is_file():
            ap.error(f"{name}: no ELF at {path}")
    args.out_dir.mkdir(parents=True, exist_ok=True)
    out = args.out_dir.resolve()
    script = build_script(args.gateway.resolve(), args.station.resolve(), args.images.resolve(),
                          args.stations, out, float(args.seconds))
    path = script.write(out / "gw.resc")
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())