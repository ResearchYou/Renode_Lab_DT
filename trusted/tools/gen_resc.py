#!/usr/bin/env python3
"""Write run.resc: board S (participant) and board P (trusted) on one switch, with the capture.

    gen_resc.py --s zephyr.elf --p zephyr.elf --plan plan.bin --out DIR

The run is cut into ten slices of whole 100 us quanta with a pace mark after each but the last,
counting the participant's processor s alone, and ends with labkit's end marker before quit.
"""
import argparse
import os
import struct
import sys
from pathlib import Path

HARNESS = Path(__file__).resolve().parents[1]
TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
for candidate in (HARNESS / "model", HARNESS.parent / "trusted" / "model"):
    if candidate.is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
LABKIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (LABKIT / "labkit").is_dir():
    LABKIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
if str(LABKIT) not in sys.path:
    sys.path.insert(0, str(LABKIT))

import gen_plan  # noqa: E402
from labkit.resc import end_marker, mark_token, paced_run  # noqa: E402

PLATFORM = HARNESS / "renode" / "stm32f7_discovery-bb.repl"
CAPTURE = HARNESS / "renode" / "capture.py"
PLAN_ADDR = 0x080C0000
CPU_HZ = 216_000_000
TAIL_US = 100_000
MARK_SLICES = 10
QUANTUM_S = 100e-6
BUSY_MACHINE = ("s",)


def image_start(elf):
    """Lowest physical address of a loaded segment with bytes in the file: the vector table."""
    data = Path(elf).read_bytes()
    if data[:6] != b"\x7fELF\x01\x01":
        raise ValueError(f"{elf}: not a 32-bit little-endian ELF")
    phoff, = struct.unpack_from("<I", data, 28)
    phentsize, phnum = struct.unpack_from("<HH", data, 42)
    starts = []
    for i in range(phnum):
        kind, _, _, paddr, filesz = struct.unpack_from("<IIIII", data, phoff + i * phentsize)
        if kind == 1 and filesz:
            starts.append(paddr)
    return min(starts)


def span(us):
    s, us = divmod(us, 1_000_000)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}.{us:06d}"


def plan_header(plan):
    raw = Path(plan).read_bytes().rstrip(b"\0").decode("ascii")
    return gen_plan.header(raw)


def run_length(plan):
    """(run_us, planned_s): the script's length and the plan's own end plus the tail."""
    head = plan_header(plan)
    planned_us = head["end_us"] + TAIL_US
    return head["t0_us"] + planned_us, planned_us / 1_000_000


def script(*, s_elf, p_elf, plan, out):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    run_us, planned_s = run_length(plan)
    lines = []
    for name, elf, start in (("s", s_elf, image_start(s_elf)), ("p", p_elf, image_start(p_elf))):
        lines += [
            f'mach create "{name}"',
            f"machine LoadPlatformDescription @{PLATFORM}",
            f"sysbus.nvic Frequency {CPU_HZ}",
            f"sysbus LoadELF @{elf}",
            f'macro reset "sysbus.cpu VectorTableOffset 0x{start:08X}; sysbus.nvic Frequency {CPU_HZ}"',
            f"sysbus.usart1 CreateFileBackend @{out / (name + '.log')} true",
        ]
    lines.append(f"sysbus LoadBinary @{plan} 0x{PLAN_ADDR:08X}")      # P is still the machine set
    lines.append('emulation CreateSwitch "switch"')
    for name in ("s", "p"):
        lines += [f'mach set "{name}"', "connector Connect sysbus.ethernet switch"]
    capture = out / "capture.py"
    capture.write_text(CAPTURE.read_text().replace("@LOG@", str(out / "frames.txt")))
    lines += [
        f"include @{capture}",
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
    ]
    lines += paced_run(run_us / 1_000_000, marks=MARK_SLICES, quantum_s=QUANTUM_S,
                       token=mark_token(), busy=BUSY_MACHINE)
    lines += ['python "sg_end()"']
    lines += end_marker(planned_s)
    lines += ["quit"]
    return "\n".join(lines) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--s", type=Path, required=True)
    ap.add_argument("--p", type=Path, required=True)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    out = a.out.resolve()
    (out / "run.resc").write_text(script(
        s_elf=a.s.resolve(), p_elf=a.p.resolve(), plan=a.plan.resolve(), out=out), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
