#!/usr/bin/env python3
"""Write run.resc: board S (participant) and board P (trusted) on one switch, with the capture.

    gen_resc.py --s zephyr.elf --p zephyr.elf --plan plan.bin --out DIR
"""
import argparse
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402

PLATFORM = ROOT / "trusted" / "renode" / "stm32f7_discovery-bb.repl"
CAPTURE = ROOT / "trusted" / "renode" / "capture.py"
PLAN_ADDR = 0x080C0000
CPU_HZ = 216_000_000
TAIL_US = 100_000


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


def script(*, s_elf, p_elf, plan, out, run_us):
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
    lines += [
        f"include @{out / 'capture.py'}",
        'emulation SetGlobalQuantum "00:00:00.000100"',
        "emulation SetGlobalAdvanceImmediately true",
        "emulation SetGlobalSerialExecution true",
        f'emulation RunFor "{span(run_us)}"',
        'python "sg_end()"',
        "quit",
    ]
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
    head = gen_plan.header(a.plan.read_bytes().rstrip(b"\0").decode("ascii"))
    (out / "capture.py").write_text(CAPTURE.read_text().replace("@LOG@", str(out / "frames.txt")))
    (out / "run.resc").write_text(script(
        s_elf=a.s.resolve(), p_elf=a.p.resolve(), plan=a.plan.resolve(), out=out,
        run_us=head["t0_us"] + head["end_us"] + TAIL_US), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
