#!/usr/bin/env python3
"""Stands in for west, ninja and the ARM tools where there is no Zephyr.

Installed as `west` and `ninja` by tests/test_participant_build.py. `ninja` compiles
ghost_protocol.c with the native compiler and -D__arm__ and links a shared object under
the name zephyr.elf, so the steps after it work on real ELF files. It compiles in the
participant's place and with the participant's rights, as the real build does.
"""

import json
import os
import subprocess
import sys
from pathlib import Path


def west(arguments: list[str]) -> int:
    build = Path(arguments[arguments.index("-d") + 1])
    source = Path(arguments[arguments.index("-d") + 2])
    (build / "zephyr").mkdir(parents=True)
    protocol = source / "ghost_protocol.c"
    if not protocol.is_file():  # the gateway
        (build / "zephyr/zephyr.elf").write_bytes(b"\x7fELF gateway")
        return 0
    named = [word.partition("=")[2] for word in arguments if word.startswith("-DUSER_CACHE_DIR=")]
    for cache in [*named, os.environ.get("XDG_CACHE_HOME", "")]:
        if not os.access(cache, os.W_OK):  # image gt21: Zephyr fell back to its own read-only tree
            print(f"CMake Error: cache directory {cache!r} cannot be written")
            return 1
    objects = build / "CMakeFiles/app.dir"
    objects.mkdir(parents=True)
    command = ["gcc", "-std=gnu17", "-O2", "-w", "-fPIC", "-fno-stack-protector", "-U_FORTIFY_SOURCE",
               "-D__arm__", "-I", str(source / "include"), "-c", str(protocol),
               "-o", str(objects / "ghost_protocol.c.obj")]
    (build / "compile_commands.json").write_text(json.dumps(
        [{"directory": str(build), "file": str(protocol), "arguments": command}]))
    return 0


def ninja(arguments: list[str]) -> int:
    build = Path(arguments[arguments.index("-C") + 1])
    database = build / "compile_commands.json"
    if not database.is_file():  # the gateway
        return 0
    command = json.loads(database.read_text())[0]["arguments"]
    status = subprocess.run(command, check=False).returncode
    return status or subprocess.run(
        ["gcc", "-shared", "-o", str(build / "zephyr/zephyr.elf"), command[-1]], check=False).returncode


if __name__ == "__main__":
    raise SystemExit((west if Path(sys.argv[0]).name == "west" else ninja)(sys.argv[1:]))
