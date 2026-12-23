#!/usr/bin/env python3
"""Write the Renode script of a VoltChain trusted run.

    gen_resc.py --cmu cmu.elf --pdu pdu.elf --bmu test_bmu.elf --physics --seconds 20 \
        --out-dir /tmp/vc/smoke

Machines n0..n5 on the STM32F4 kit: n0 the test BMU, n1..n4 the CMUs, n5 the PDU stub. The
role word at 0x080FC000 of each is its node index. Hubs: chain01..chain34 (each CMU's USART1
down to the next CMU's USART3), `pdu` (n0 USART1, n5 USART1), and with --physics the shared
UART4 hub of n1..n5. USART2 of every machine goes to <out-dir>/n<i>.log. Serial execution,
100 us quantum (one UART hop), and a run of --seconds virtual seconds.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, "/opt/labkit")

from labkit.resc import Resc  # noqa: E402

PLATFORM = "stm32f4_discovery-kit.repl"
ROLE_ADDRESS = 0x080FC000
BMU, FIRST_CMU, PDU = 0, 1, 5
CMUS = range(FIRST_CMU, FIRST_CMU + 4)
QUANTUM_S = 0.0001
# Zephyr's stm32f4_disco assumes a 168 MHz SysTick, the platform runs at 72 MHz: match them,
# or firmware time is 72/168 of virtual time.
SYSTICK_HZ = 168_000_000


def build_script(cmu: Path, pdu: Path, bmu: Path, physics: bool, chain: bool, seconds: float,
                 out_dir: Path) -> Resc:
    script = Resc().comment(f"VoltChain trusted run: {seconds:g} virtual seconds")
    # the script runs from its work directory: the board files resolve against the install
    renode_dir = Path(shutil.which("renode") or "renode").resolve().parent
    script.path_add(str(renode_dir))
    script.path_add(str(renode_dir / "platforms/boards"))
    # the BMU boots last: a node created first runs longest and stars the CMUs
    for index in [*range(BMU + 1, PDU + 1), BMU]:
        elf = bmu if index == BMU else pdu if index == PDU else cmu
        script.mach_create(f"n{index}")
        script.mach_set(f"n{index}")
        script.platform(PLATFORM)
        script.raw(f"sysbus.nvic Frequency {SYSTICK_HZ}")
        script.load_elf(str(elf))
        script.raw(f"sysbus WriteDoubleWord 0x{ROLE_ADDRESS:08X} {index}")
        script.uart_file("usart2", str(out_dir / f"n{index}.log"))
    script.uart_hub("chain01", [(f"n{BMU}", "usart3"), (f"n{FIRST_CMU}", "usart3")])
    # the pdu hub must be created before any chain hub that shares n1 usart1: the latest hub to
    # claim a UART owns it
    if not chain:
        script.uart_hub("pdu", [(f"n{BMU}", "usart1"), (f"n{PDU}", "usart1")])
    for low in range(FIRST_CMU, FIRST_CMU + len(CMUS) - 1):
        script.uart_hub(f"chain{low}{low + 1}", [(f"n{low}", "usart1"), (f"n{low + 1}", "usart3")])
    # only the BMU link and the physics hub are optional: a smoke run has both, a chain run neither
    if not chain:
        if physics:
            script.uart_hub("physics", [(f"n{index}", "uart4") for index in range(FIRST_CMU, PDU + 1)])
    script.raw("logLevel 3")
    script.quantum(QUANTUM_S)
    script.serial_execution()
    script.run_for(seconds)
    script.quit()
    return script


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cmu", type=Path, required=True, help="CMU ELF for n1..n4")
    parser.add_argument("--pdu", type=Path, required=True, help="PDU stub ELF for n5")
    parser.add_argument("--bmu", type=Path, required=True, help="test BMU ELF for n0")
    parser.add_argument("--physics", action="store_true", help="wire the UART4 physics hub")
    parser.add_argument("--chain", action="store_true", help="only the chain hubs: no PDU link, no physics hub")
    parser.add_argument("--seconds", type=float, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    args = parser.parse_args()

    for name, path in (("--cmu", args.cmu), ("--pdu", args.pdu), ("--bmu", args.bmu)):
        if not path.is_file():
            parser.error(f"{name}: no ELF at {path}")
    if args.seconds <= 0:
        parser.error("--seconds must be positive")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    # output paths are absolute: Renode resolves relative ones against its own cwd
    out_dir = args.out_dir.resolve()
    script = build_script(args.cmu.resolve(), args.pdu.resolve(),
                          args.bmu.resolve(), args.physics, args.chain, args.seconds, out_dir)
    print(script.write(out_dir / "voltchain.resc"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())