#!/usr/bin/env python3
"""Preprocess ghost_protocol.c exactly as the tag build compiled it.

    preprocess_tag_source.py COMPILE_COMMANDS_JSON OUTPUT

Reads the compile command of ghost_protocol.c, replaces "-c -o OBJECT" by
"-E -o OUTPUT" and runs it. Exits 1 when there is no such command or it fails.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import sys
from pathlib import Path


def preprocess_command(database: list[dict], output: str) -> tuple[list[str], str] | None:
    for entry in database:
        if Path(entry["file"]).name != "ghost_protocol.c":
            continue
        words = entry.get("arguments") or shlex.split(entry["command"])
        command = []
        skip = False
        for word in words:
            if skip:
                skip = False
            elif word == "-o":
                skip = True
            elif word != "-c":
                command.append(word)
        # ccache cannot be assumed to be writable here; call the compiler itself.
        if Path(command[0]).name == "ccache":
            command = command[1:]
        return [*command, "-E", "-o", output], entry["directory"]
    return None


def main() -> int:
    database = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    found = preprocess_command(database, str(Path(sys.argv[2]).resolve()))
    if found is None:
        print("no compile command for ghost_protocol.c", file=sys.stderr)
        return 1
    return subprocess.run(found[0], cwd=found[1], check=False).returncode


if __name__ == "__main__":
    raise SystemExit(main())
