#!/usr/bin/env python3
"""Serve the trusted PressGuard app ELFs prebuilt in the image; build anything else with west.

run_segments.sh builds plant, fake_ch, net and hmi on every run, then the participant's
channel app copied to apps/ref_ch. The trusted ELFs are built once in docker/Dockerfile at
/opt/pg-prebuilt/<app>.elf; this wrapper is selected with WEST_PYTHON and copies the
prebuilt ELF into the build directory for those apps, and execs the real west for ref_ch.
"""

from __future__ import annotations

import os
import shutil
import sys
from pathlib import Path

REAL_WEST = "/opt/zephyr-venv/bin/west"
PREBUILT = Path("/opt/pg-prebuilt")
TRUSTED_APPS = ("plant", "fake_ch", "net", "hmi")


def main(argv: list[str]) -> int:
    if argv and argv[0] == "build":
        head = argv[: argv.index("--")] if "--" in argv else argv
        dest: str | None = None
        positional: list[str] = []
        i = 1
        while i < len(head):
            arg = head[i]
            if arg == "-d" and i + 1 < len(head):
                dest = head[i + 1]
                i += 2
                continue
            if arg in ("-b", "-p", "-t", "-o") and i + 1 < len(head):
                i += 2
                continue
            if arg.startswith("-"):
                i += 1
                continue
            positional.append(arg)
            i += 1
        if dest and positional:
            source = Path(positional[-1])
            app = source.name
            elf = PREBUILT / f"{app}.elf"
            if app in TRUSTED_APPS and elf.is_file():
                out = Path(dest) / "zephyr"
                out.mkdir(parents=True, exist_ok=True)
                shutil.copy2(elf, out / "zephyr.elf")
                print(f"prebuilt {app}: {elf}")
                return 0
    os.execv(REAL_WEST, [REAL_WEST, *argv])
    return 127


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
