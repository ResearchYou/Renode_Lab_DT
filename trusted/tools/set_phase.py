#!/usr/bin/env python3
"""Write the phase of one run into the finished bus controller.

    set_phase.py BC_ELF PHASE_US

trusted/bc/src/main.c keeps the phase in flash, behind two marker words, instead of compiling it in.
So the image holds one checked bus controller (labkit.prebuilt) and every run takes a copy and sets
its own phase, 0 to 9999 us after the plan's times. Exit 1 when the file has no such place, more
than one, or a phase already set.
"""

from __future__ import annotations

import struct
import sys
from pathlib import Path

MARKER = b"HALOPHAS"
UNSET = 0xFFFFFFFF
PHASE_MAX_US = 9999


def with_phase(elf: bytes, phase_us: int) -> bytes:
    if not 0 <= phase_us <= PHASE_MAX_US:
        raise ValueError(f"the phase must be 0..{PHASE_MAX_US}: {phase_us}")
    if elf.count(MARKER) != 1:
        raise ValueError(f"{elf.count(MARKER)} places for a phase in this file, need 1")
    at = elf.index(MARKER) + len(MARKER)
    if elf[at : at + 4] != struct.pack("<I", UNSET):
        raise ValueError("this bus controller already has a phase")
    return elf[:at] + struct.pack("<I", phase_us) + elf[at + 4 :]


def main() -> int:
    if len(sys.argv) != 3 or not sys.argv[2].isdecimal():
        print(__doc__, file=sys.stderr)
        return 2
    path = Path(sys.argv[1])
    try:
        path.write_bytes(with_phase(path.read_bytes(), int(sys.argv[2])))
    except (OSError, ValueError) as error:
        print(f"set_phase.py: {path}: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
