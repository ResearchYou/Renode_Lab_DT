#!/usr/bin/env python3
"""Write the starter firmware of one level.

    make_level.py {1,2} STARTER REFERENCE OUT

Level 2 is firmware/ as it is: all eight TODOs. Level 1 (the course level) gives the chain master,
the precharge and measurement glue and the balancing, and leaves TODOs 5, 6 and 7 in src/proto.c:
SoC, current limits and protection. The given parts are taken from the reference when the image is
built (docker/Dockerfile, stage "starter"), so there is no second copy to keep in step.
"""

from __future__ import annotations

import re
import shutil
import sys
from pathlib import Path

GIVEN_FILES = ("src/chain.c", "src/bms.c")
GIVEN_FUNCTIONS = ("balance_update",)  # in src/proto.c


def function(source: str, name: str) -> str:
    """The definition of a function: from its return type to the closing brace in column 0."""
    match = re.search(rf"^\w[\w ]*\b{name}\([^;{{]*\)\n\{{\n.*?^\}}", source, re.M | re.S)
    if match is None:
        raise SystemExit(f"no definition of {name}")
    return match.group(0)


def make(level: int, starter: Path, reference: Path, out: Path) -> None:
    shutil.copytree(starter, out)
    if level == 2:
        return
    for name in GIVEN_FILES:
        text = (reference / name).read_text()
        (out / name).write_text(text.replace("/* Reference BMU: TODOs 3-8", "/* Given at this level: TODOs 3-8", 1))
    proto = (out / "src/proto.c").read_text()
    solved = (reference / "src/proto.c").read_text()
    for name in GIVEN_FUNCTIONS:
        proto = proto.replace(function(proto, name), function(solved, name))
    (out / "src/proto.c").write_text(proto)


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] not in ("1", "2"):
        raise SystemExit(__doc__)
    make(int(sys.argv[1]), *map(Path, sys.argv[2:]))
