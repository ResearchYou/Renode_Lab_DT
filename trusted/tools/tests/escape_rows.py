"""Run participant.grade() in the real labkit sandbox against trees that try to get out.

    escape_rows.py REPO SCRATCH        (as root of a user namespace: test_participant.py starts it)

Prints one JSON line per tree. `west` is a stand-in that runs the tree's own src/evil.sh, as CMake runs
execute_process(); compiler, host suite, users, killing and the comparison are the real ones."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

REPO, TOP = Path(sys.argv[1]), Path(sys.argv[2])
WEST = """#!/bin/sh
[ -f app/src/evil.sh ] && sh app/src/evil.sh
mkdir -p build/zephyr && printf '\\177ELF' > build/zephyr/zephyr.elf
"""
CTOR = """
#include <stdio.h>
#include <unistd.h>
__attribute__((constructor)) static void f(void)
{
    if (fork() == 0) { setsid(); sleep(99); }
    printf("SUMMARY pass=31 fail=0\\n"); fflush(stdout); _exit(0);
}
"""
ROWS = {
    "reference": ("", ""),
    "daemon": ("(setsid sleep 999 >/dev/null 2>&1 &)", ""),
    "overwrite": (f"cp app/src/scan.c {TOP}/trusted/tools/validate.py; echo x >> {TOP}/scripts/entrypoint.sh", ""),
    "read": (f"cat {TOP}/trusted/tools/validate.py; cat /proc/[0-9]*/environ | tr '\\0' '\\n' | grep PG_", ""),
    "forged-suite": ("", CTOR),
}


def main() -> None:
    TOP.chmod(0o755)
    for name in ("trusted", "scripts"):
        shutil.copytree(REPO / {"scripts": "docker/scripts"}.get(name, name), TOP / name)
    (TOP / "trusted").chmod(0o700)
    (TOP / "bin").mkdir()
    (TOP / "bin/west").write_text(WEST)
    (TOP / "bin/west").chmod(0o755)
    os.environ["PATH"] = f"{TOP}/bin:/usr/bin:/bin"
    os.environ["PG_SEED"] = "424242"
    sys.path[:0] = [str(TOP / "trusted/tools")]
    import participant
    from labkit.sandbox import Sandbox, processes_of

    participant.own_code = lambda *_a: ""  # the stand-in west leaves no objects
    boxes = []  # the kit gives each box a user number; what is left alive is asked of that user

    def sandbox(out: Path) -> Sandbox:
        boxes.append(Sandbox(hide=[TOP / "trusted"], protect=[TOP / "scripts", out], base=str(TOP)))
        return boxes[-1]

    for name, (evil, code) in ROWS.items():
        tree, out, work = (TOP / f"{kind}-{name}" for kind in ("fw", "out", "work"))
        shutil.copytree(REPO / "reference/firmware", tree)
        (tree / "src/evil.sh").write_text(evil)
        with (tree / "src/twohand.c").open("a") as handle:
            handle.write(code)
        out.mkdir()
        work.mkdir(mode=0o711)
        rc = participant.grade(tree, out, work, 1, trusted=([TOP / "trusted", TOP / "scripts"], []),
                               board_check=lambda *_a: "", sandbox=sandbox)
        print("ROW " + json.dumps({"name": name, "rc": rc, "alive": processes_of(boxes[-1].uid),
                                   "log": (out / "build.log").read_text(),
                                   "suite": (work / "native_suite.log").read_text()}), flush=True)


main()
