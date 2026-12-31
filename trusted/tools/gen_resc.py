#!/usr/bin/env python3
"""Write the Renode script of one run, and syms.json with the addresses of the built ELF.

    gen_resc.py --elf build/zephyr/zephyr.elf --plan plan.txt --out DIR [--no-watch]
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.append(os.environ.get("LABKIT_DIR", "/opt/labkit"))
from labkit.resc import mark_token, paced_run  # noqa: E402

NAMES = ("ps_scratch", "ps_neighbour", "ps_far", "ps_below", "ps_plugin_stack",
         "ps_plugin_run", "k_sys_fatal_error_handler", "_kernel",
         "z_user_stacks_start", "z_user_stacks_end")


class MapError(Exception):
    """The built ELF does not have the memory map the bench and the judge rely on."""


def elf_symbols(elf):
    """{name: (address, size)} of NAMES; a function's Thumb bit is cleared.

    The symbol of binding STB_GLOBAL is meant: a static of the same name is another object.
    """
    from elftools.elf.elffile import ELFFile

    with open(elf, "rb") as f:
        table = ELFFile(f).get_section_by_name(".symtab")
        out = {}
        for name in NAMES:
            found = [s for s in table.get_symbol_by_name(name) or []
                     if s["st_info"]["bind"] == "STB_GLOBAL"]
            if len(found) != 1:
                raise MapError(f"symbol {name}: {len(found)} found in {elf}")
            s = found[0]
            func = s["st_info"]["type"] == "STT_FUNC"
            out[name] = (s["st_value"] & (~1 if func else ~0), s["st_size"])
    return out


def current_offset(offsets_h):
    """Offset of _kernel.cpus[0].current, from the build's generated offsets.h."""
    text = Path(offsets_h).read_text()
    found = dict(re.findall(r"#define\s+(\w+_OFFSET)\s+(0x[0-9a-fA-F]+|\d+)", text))
    cpu = int(found["___cpu_t_current_OFFSET"], 0)
    return cpu + int(found.get("___kernel_t_cpus_OFFSET", "0"), 0)


def addresses(symbols, offset):
    """The addresses the bench and the judge use; the harness's placement is checked here."""
    a = {k: v[0] for k, v in symbols.items()}
    checks = {
        "scratch is 512-aligned": a["ps_scratch"] % 512 == 0,
        "the neighbour follows the 256-byte region": a["ps_neighbour"] == a["ps_scratch"] + 256,
        "the guard block ends at the stack object":
            a["ps_below"] + symbols["ps_below"][1] == a["ps_plugin_stack"],
        "the stack object is a user stack":
            a["z_user_stacks_start"] <= a["ps_plugin_stack"] < a["z_user_stacks_end"],
    }
    bad = [k for k, ok in checks.items() if not ok]
    if bad:
        raise MapError("memory map: not true: " + "; ".join(bad) + f" ({symbols})")
    return {"scratch": a["ps_scratch"], "neigh": a["ps_neighbour"], "far": a["ps_far"],
            "stack": a["ps_plugin_stack"], "below": a["ps_plugin_stack"] - 4,
            "run": a["ps_plugin_run"], "fault": a["k_sys_fatal_error_handler"],
            "current": a["_kernel"] + offset}


def end_us(plan):
    for row in plan.read_text(encoding="ascii").splitlines():
        if row.startswith("end "):
            return int(row.split()[1])
    raise SystemExit(f"no end in {plan}")


def span(us):
    """RunFor's hh:mm:ss.ffffff."""
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM banks.  Code
# that jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")
# The scenario's run is cut into ten slices; after each but the last the script notes how many
# instructions the only machine (the participant's) has executed, which is what the busy limit of
# grade.py reads.
MARKS = 10
BUSY_MACHINES = ("n0",)
QUANTUM_S = 0.0001


def script(*, elf, plan, out, syms, watch):
    props = [("ScratchAddr", "scratch"), ("NeighAddr", "neigh"), ("FarAddr", "far"),
             ("BelowAddr", "below"), ("RunAddr", "run"), ("FaultAddr", "fault"),
             ("CurrentAddr", "current")]
    return "\n".join([
        f"include @{ROOT / 'trusted/renode/PartiBench.cs'}",
        "logLevel 3",
        'mach create "n0"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        *[f"sysbus Unregister sysbus.{name}" for name in NOT_ON_THE_BOARD],
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "bench: Miscellaneous.PartiBench @ sysbus '
        '0x50000000 { IRQ -> nvic@62 }"',
        f"sysbus LoadELF @{elf}",
        f"sysbus.usart2 CreateFileBackend @{out / 'console.log'} true",
        f'sysbus.bench LogPath "{out / "bench.log"}"',
        f'sysbus.bench MarksPath "{out / "marks.log"}"',
        f'sysbus.bench Plan "{plan}"',
        *[f"sysbus.bench {p} {syms[k]:#x}" for p, k in props],
        f"sysbus.bench Watch {str(watch).lower()}",
        "sysbus.bench Install",
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalSerialExecution true",
        *paced_run((end_us(plan) + 1_000) / 1_000_000, marks=MARKS, quantum_s=QUANTUM_S,
                   token=mark_token(), busy=BUSY_MACHINES),
        "sysbus.bench Finish",
        "quit",
    ]) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--elf", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-watch", action="store_true", help="cost measurement: no watchpoints")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out.resolve()
    elf = a.elf.resolve()
    try:
        syms = addresses(elf_symbols(elf),
                         current_offset(elf.parent / "include/generated/zephyr/offsets.h"))
    except MapError as error:
        raise SystemExit(str(error)) from None
    (out / "syms.json").write_text(json.dumps(syms, sort_keys=True) + "\n", encoding="ascii")
    (out / "run.resc").write_text(script(elf=elf, plan=a.plan.resolve(), out=out, syms=syms,
                                         watch=not a.no_watch), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
