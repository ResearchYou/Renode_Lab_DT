#!/usr/bin/env python3
"""Write the starter firmware of one level.

    make_level.py {1,2,3} STARTER REFERENCE OUT

Every level is one module of the same BMU, and all of them end at the reference:

    1  the decisions   TODOs 5, 6, 7   src/proto.c: SoC, current limits, protection
    2  the wire        TODOs 1, 2, 3   src/chain.c, and startup and precharge in src/bms.c
    3  the cycle       TODOs 4, 8      src/bms.c: measurement slot, control step; balancing

firmware/ is the tree with every TODO open; it is the source of the stubs and no level by itself. What a level
does not open is taken from the reference when the image is built (docker/Dockerfile, stage "starter"),
so there is no second copy to keep in step. A level's starter therefore holds the work of the levels
before it.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

LEVELS = (1, 2, 3)
FILES = ("src/chain.c", "src/bms.c", "src/proto.c")
# What each level leaves open. A file that is not named is the reference's.
OPEN: dict[int, dict[str, tuple[str, ...]]] = {
    2: {"src/bms.c": ("bms_startup", "bms_step")},
    3: {"src/bms.c": ("bms_ping_localize", "bms_measure", "bms_control", "bms_send_balance", "bms_slot"),
        "src/proto.c": ("balance_update",)},
}
# Files that stay as they are in firmware/, but for these functions.
STUBS: dict[int, dict[str, tuple[str, ...]]] = {1: {"src/proto.c": ("balance_update",)}, 2: {"src/chain.c": ()}}


def function(source: str, name: str) -> str:
    """The definition of a function: from its return type to the closing brace in column 0."""
    match = re.search(rf"^\w[\w ]*\b{name}\([^;{{]*\)\n\{{\n.*?^\}}", source, re.M | re.S)
    if match is None:
        raise SystemExit(f"no definition of {name}")
    return match.group(0)


def make(level: int, starter: Path, reference: Path, out: Path) -> None:
    shutil.copytree(starter, out)
    for name in FILES:
        stubs, solved = (starter / name).read_text(), (reference / name).read_text()
        if name in STUBS.get(level, {}):
            text, source, names = stubs, solved, STUBS[level][name]
        else:
            text, source, names = solved, stubs, OPEN.get(level, {}).get(name, ())
        for one in names:
            text = text.replace(function(text, one), function(source, one))
        (out / name).write_text(text.replace("/* Reference BMU: TODOs 3-8", "/* The BMU: TODOs 3-8", 1))


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] not in map(str, LEVELS):
        raise SystemExit(__doc__)
    make(int(sys.argv[1]), *map(Path, sys.argv[2:]))
