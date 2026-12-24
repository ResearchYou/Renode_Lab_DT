#!/usr/bin/env python3
"""Refuse a firmware image that would load anything outside its own memory.

    elf_guard.py token.elf

The image is loaded again at every power cut. A segment inside flash sector 1 would put a
ready-made (or blank) state there each time, and a segment at a peripheral address would
write its registers. Exits 1 with a compiler-style error line.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

ALLOWED = (
    (0x08000000, 0x08004000, "flash sector 0"),
    (0x08008000, 0x08100000, "flash from sector 2 on"),
    (0x20000000, 0x20020000, "RAM"),
)
PT_LOAD = 1
EM_ARM = 40


def problem(data: bytes) -> str | None:
    """Why this image cannot be loaded, or None."""
    if len(data) < 52 or data[:7] != b"\x7fELF\x01\x01\x01":
        return "not a 32-bit little-endian ELF file"
    if struct.unpack_from("<H", data, 18)[0] != EM_ARM:
        return "not an ARM image"
    offset = struct.unpack_from("<I", data, 28)[0]
    entry_size, count = struct.unpack_from("<HH", data, 42)
    if entry_size != 32 or count == 0 or offset + 32 * count > len(data):
        return "no usable program headers"
    for i in range(count):
        kind, _, _, paddr, filesz, memsz = struct.unpack_from("<6I", data, offset + 32 * i)
        size = max(filesz, memsz)
        if kind != PT_LOAD or size == 0:
            continue
        if not any(low <= paddr and paddr + size <= high for low, high, _ in ALLOWED):
            return (f"the image loads 0x{paddr:08X}..0x{paddr + size - 1:08X}; it may only use "
                    + ", ".join(name for _, _, name in ALLOWED)
                    + " (flash sector 1, 0x08004000..0x08007FFF, holds the token's state)")
    return None


def main() -> int:
    text = problem(Path(sys.argv[1]).read_bytes())
    if text:
        print(f"token.elf: error: {text}")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
