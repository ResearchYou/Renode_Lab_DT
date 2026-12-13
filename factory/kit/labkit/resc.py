#!/usr/bin/env python3
"""Build Renode monitor scripts and run Renode under a wall-clock timeout.

    script = Resc()
    script.include(platform)          # -> "include @platform"
    script.run_for(10)                # -> 'emulation RunFor "00:00:10.000000"'
    script.write(run_dir / "run.resc")
"""

from __future__ import annotations

import os
import signal
import subprocess
import time
from pathlib import Path
from typing import Any

TIMEOUT_EXIT_CODE = 124


def format_duration(seconds: float) -> str:
    """Renode time span: ``1.5`` becomes ``00:00:01.500000``."""
    whole = int(seconds)
    hours, rest = divmod(whole, 3600)
    minutes, secs = divmod(rest, 60)
    micros = round((seconds - whole) * 1_000_000)
    if micros >= 1_000_000:  # round-up carried into the next second
        secs, micros = secs + 1, 0
        if secs >= 60:
            minutes, secs = minutes + 1, 0
        if minutes >= 60:
            hours, minutes = hours + 1, 0
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{micros:06d}"


class Resc:
    """Collects monitor commands line by line."""

    def __init__(self) -> None:
        self._lines: list[str] = []

    def comment(self, text: str) -> Resc:
        self._lines.append(f"# {text}")
        return self

    def raw(self, line: str) -> Resc:
        self._lines.append(line)
        return self

    def path_add(self, path: str) -> Resc:
        self._lines.append(f"path add @{path}")
        return self

    def include(self, path: str) -> Resc:
        self._lines.append(f"include @{path}")
        return self

    def mach_create(self, name: str) -> Resc:
        self._lines.append(f'mach create "{name}"')
        return self

    def mach_set(self, name: str) -> Resc:
        self._lines.append(f'mach set "{name}"')
        return self

    def platform(self, repl: str) -> Resc:
        self._lines.append(f"machine LoadPlatformDescription @{repl}")
        return self

    def load_elf(self, path: str) -> Resc:
        self._lines.append(f"sysbus LoadELF @{path}")
        return self

    def uart_file(self, uart: str, path: str) -> Resc:
        self._lines.append(f"sysbus.{uart} CreateFileBackend @{path} true")
        return self

    def log_file(self, path: str) -> Resc:
        self._lines.append(f"logFile @{path} true")
        return self

    def quantum(self, seconds: float) -> Resc:
        self._lines.append(f'emulation SetGlobalQuantum "{format_duration(seconds)}"')
        return self

    def serial_execution(self) -> Resc:
        self._lines.append("emulation SetGlobalSerialExecution true")
        return self

    def _hub(self, kind: str, hub: str, connections: list[tuple[str, str]]) -> None:
        self._lines.append(f'emulation Create{kind}Hub "{hub}"')
        for machine, uart in connections:
            self._lines.append(f'mach set "{machine}"')
            self._lines.append(f"connector Connect sysbus.{uart} {hub}")

    def uart_hub(self, hub: str, connections: list[tuple[str, str]]) -> Resc:
        self._hub("UART", hub, connections)
        return self

    def can_hub(self, hub: str, connections: list[tuple[str, str]]) -> Resc:
        self._hub("CAN", hub, connections)
        return self

    def run_for(self, seconds: float) -> Resc:
        self._lines.append(f'emulation RunFor "{format_duration(seconds)}"')
        return self

    def quit(self) -> Resc:
        self._lines.append("quit")
        return self

    def text(self) -> str:
        return "\n".join(self._lines) + "\n"

    def write(self, path: Path) -> Path:
        path = Path(path)
        path.write_text(self.text(), encoding="utf-8")
        return path


def run_renode(resc_path: Path, log_path: Path, *, timeout_s: float, renode: str = "renode") -> dict[str, Any]:
    """Run Renode on ``resc_path`` with output in ``log_path``; kill the group on timeout."""
    started = time.monotonic()
    with Path(log_path).open("wb") as log:
        proc = subprocess.Popen(
            [renode, "--disable-xwt", "--console", str(resc_path)],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        timed_out = False
        try:
            proc.wait(timeout=timeout_s)
        except subprocess.TimeoutExpired:
            timed_out = True
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
    return {
        "exit_code": TIMEOUT_EXIT_CODE if timed_out else proc.returncode,
        "wall_seconds": round(time.monotonic() - started, 3),
        "timed_out": timed_out,
    }