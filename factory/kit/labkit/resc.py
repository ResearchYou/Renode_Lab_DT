#!/usr/bin/env python3
"""Build Renode monitor scripts and run Renode under a wall-clock timeout.

    script = Resc()
    script.include(platform)          # -> "include @platform"
    script.run_for(10)                # -> 'emulation RunFor "00:00:10.000000"'
    script.finish()                   # end marker and quit
    run = run_renode(script.write(run_dir / "run.resc"), run_dir / "renode.log",
                     timeout_s=280, cpu_budget_s=180)

From a shell script::

    python3 -P -m labkit.resc run run.resc renode.log --timeout 280 --cpu-budget 180 --out run.json

``labkit.completion`` decides from ``run`` (or run.json) whether the logs may be judged.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import secrets
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Iterable, Iterator, Sequence

from .logs import ANSI_RE

TIMEOUT_EXIT_CODE = 124
CPU_EXIT_CODE = 152  # what a shell reports for SIGXCPU
OUTPUT_EXIT_CODE = 153  # and for SIGXFSZ
ABORT_EXIT_CODE = 154  # Renode's CPU abort: the firmware jumped outside RAM and flash
BUSY_EXIT_CODE = 155  # the firmware kept the processor busy past the busy limit at a pace mark
OUTPUT_LIMIT_MIB = 64.0  # the references of ten scenarios write 0.2 to 8 MiB (RUNTIME.md)
_MACHINE_RE = re.compile(r"[A-Za-z0-9_-]+")
END_WORD = "LABKIT-END"
MARK_WORD = "LABKIT-AT"
_END_RE = re.compile(rf'^echo "({END_WORD} \S+ t=(\d+\.\d+))"$', re.M)
_MARK_RE = re.compile(rf'^python ".*?f\.write\(\'{MARK_WORD} ([0-9a-f]+) at=\' \+ ', re.M)
_LOG_TAIL = 4 << 20
_NO_OUTPUT = re.compile(r"^/(dev|proc|sys)/|/renode-\d+/")  # the last: Renode's directory for temporary files
_ABORT_MARK = b"CPU abort [PC="
# `03:55:45.3336 [ERROR] n0/cpu: CPU abort [PC=0x60000000]: ...`, nothing else before it: a UART's line that quotes one is not one
_ABORT_RE = re.compile(r"^\s*(?:\d\d:\d\d:\d\d\.\d+\s+)?(?P<line>(?:\[[A-Z]+\]\s+)?(?:([^\s/]+)/)?[^\s/:]+: CPU abort "
                       r"\[PC=(0x[0-9A-Fa-f]+)\].*)", re.S)
END_FILE = "LABKIT_END_FILE"  # environment of Renode: where the script's last command but two writes the marker
# --plain with standard input held open: one CPU. Without both, Renode's console spins on the end of
# its input, which costs a second CPU and memory that grows for as long as the run lasts (RUNTIME.md).
RENODE_ARGS = ("--disable-xwt", "--console", "--plain")
COLOUR_CONSOLE_ARGS = ("--disable-xwt", "--console")  # the only way up to labkit 1.5.0
RAM_FILL = 0xA5
# What Renode's F4 platform keeps through a reset: its SRAM is 256 KiB, the F407 has 128, and a firmware can write to
# all of it (CargoLog cl03-p4). The CCM of the F407 is not mapped there; its fill is for a platform that has it.
STM32F4_RAM = ((0x20000000, 256 * 1024), (0x10000000, 64 * 1024))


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


def ram_fill(directory: Path, regions: Iterable[tuple[int, int]] = STM32F4_RAM, *,
             value: int = RAM_FILL) -> list[str]:
    """Write one fill file per RAM region ``(base, size)``; returns the monitor commands that load them."""
    commands = []
    for base, size in regions:
        path = Path(directory) / f"ram_{base:08x}.bin"
        path.write_bytes(bytes([value]) * size)
        commands.append(f"sysbus LoadBinary @{path} 0x{base:08X}")
    return commands


def _note(words: str, busy: Sequence[str] = ()) -> str:
    """The monitor command that appends ``words`` and the virtual time to the proof file.

    With ``busy``, each named machine follows after ``at=`` as `` busy=<machine>:<instructions>/<mips>``.
    """
    if isinstance(busy, str):
        raise ValueError(f"busy is a sequence of machine names, not one string: {busy!r}")
    if not busy:
        write = ("import os; from Antmicro.Renode.Core import EmulationManager; "
                 f"path = os.environ.get('{END_FILE}'); f = open(path or os.devnull, 'a'); f.write('{words} at=' + "
                 "str(EmulationManager.Instance.CurrentEmulation.MasterTimeSource.ElapsedVirtualTime.TotalSeconds) "
                 "+ chr(10)); f.close()")
        return f'python "{write}"'
    reads = []
    for name in busy:
        if not _MACHINE_RE.fullmatch(name):
            raise ValueError(f"a machine name is letters, digits, _ and -: {name!r}")
        reads.append(f"m=[x for x in e.Machines if x.ToString()=='{name}'][0]; "
                     f"c=list(m.SystemBus.GetCPUs())[0]; "
                     f"b.append('{name}:' + str(int(c.ExecutedInstructions)) + '/' + str(c.PerformanceInMips))")
    write = ("import os; from Antmicro.Renode.Core import EmulationManager; "
             f"path = os.environ.get('{END_FILE}'); "
             "e=EmulationManager.Instance.CurrentEmulation; t=e.MasterTimeSource.ElapsedVirtualTime.TotalSeconds; b=[]; "
             + "; ".join(reads) + f"; f = open(path or os.devnull, 'a'); f.write('{words} at=' + str(t) + "
             "' busy=' + ' '.join(b) + chr(10)); f.close()")
    return f'python "{write}"'


def end_marker(planned_s: float) -> list[str]:
    """The commands that prove the script came to its end; put them right before ``quit``.

    The first has the monitor write the marker, with the virtual time, into a file only the grader
    knows. That is the proof: the console is written by several threads, and because ``echo`` prints
    one character at a time, a log line can land inside it (YubiKey yk17, one void run in 200).
    The echo is the second witness. Firmware reaches neither: it is no process of the host and has no
    way to a file the script did not give it, and the marker carries a random word it never sees.
    """
    marker = f"{END_WORD} {secrets.token_hex(8)} t={planned_s:.6f}"
    return [_note(marker), f'echo "{marker}"']


def mark_token() -> str:
    """The random word of a script's pace marks; one per script."""
    return secrets.token_hex(8)


def pace_mark(token: str, busy: Sequence[str] = ()) -> str:
    """The monitor command that notes, in the proof file, how far the run has come."""
    if not re.fullmatch(r"[0-9a-f]+", token):
        raise ValueError("a mark token is lower-case hexadecimal: take it from mark_token()")
    return _note(f"{MARK_WORD} {token}", busy)


def paced_run(seconds: float, *, marks: int, quantum_s: float, token: str, busy: Sequence[str] = ()) -> list[str]:
    """One run cut into ``marks`` slices with a pace mark between them, for a script written by hand.

    ``quantum_s`` is the quantum the script sets; every paced run of a script takes the same token.
    Every slice but the last is a whole number of quanta: a RunFor that ends between two quanta gives
    another run (ColdGate cg16spike: 32.5 s in 33 equal slices, off the 100 us quantum, left other
    trusted logs; 10 slices of 3.25 s left the same, in both levels). Whole quanta are no promise that the
    sliced run is the uncut one: on GhostTag's Bluetooth medium nine slices move about one packet a gateway.
    The same slices give the same logs every time, so choose them once and measure with them.
    """
    if marks < 2:
        raise ValueError("marks must be 0 or at least 2")
    quantum_us = round(quantum_s * 1_000_000)
    if quantum_us <= 0:
        raise ValueError("marks need the quantum")
    total = round(seconds * 1_000_000)
    quanta = total // quantum_us
    slices = [(quanta * (i + 1) // marks - quanta * i // marks) * quantum_us for i in range(marks)]
    if any(part == 0 for part in slices):
        raise ValueError("more marks than quanta")
    slices[-1] += total - quanta * quantum_us
    lines = []
    for index, part in enumerate(slices):
        lines.append(f'emulation RunFor "{format_duration(part / 1_000_000)}"')
        if index < marks - 1:  # after the last slice the script goes on: its end marker, or its own mark
            lines.append(pace_mark(token, busy))
    return lines


class Resc:
    """Collects monitor commands line by line."""

    def __init__(self) -> None:
        self._lines: list[str] = []
        self._planned = 0.0
        self._token = secrets.token_hex(8)
        self._quantum_us = 0  # the quantum this script set; marks need it
        self._machines = 0
        self._released: int | None = None  # machines that existed when the real-time hold was lifted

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
        self._machines += 1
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
        self._quantum_us = round(seconds * 1_000_000)
        return self

    def serial_execution(self) -> Resc:
        self._lines.append("emulation SetGlobalSerialExecution true")
        return self

    def lift_realtime_hold(self) -> Resc:
        """Let virtual time run ahead of the host's clock; without it an idle CPU sleeps until they agree.

        Renode sets the flag on the machines that exist at that moment, and one machine that still
        sleeps holds all others back: call it after the last ``mach_create``, and again after a
        machine that is created between two ``run_for``. Which scenarios may use it: RUNTIME.md.
        """
        self._lines.append("emulation SetGlobalAdvanceImmediately true")
        self._released = self._machines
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

    def run_for(self, seconds: float, *, marks: int = 0, busy: Sequence[str] = ()) -> Resc:
        if self._released is not None and self._released != self._machines:
            raise ValueError("a machine was created after lift_realtime_hold: call it again, or Renode "
                             "holds that machine, and with it the run, to real time")
        if marks == 0:
            self._lines.append(f'emulation RunFor "{format_duration(seconds)}"')
        else:
            if not self._quantum_us:
                raise ValueError("marks need the quantum: call quantum() before run_for")
            self._lines += paced_run(seconds, marks=marks, quantum_s=self._quantum_us / 1_000_000, token=self._token,
                                     busy=busy)
        self._planned += seconds
        return self

    def reset_macro(self, elf: str, *after: str) -> Resc:
        """Define and run the ``reset`` macro: load ``elf``, then the commands ``after``.

        Renode runs it on every reset of the machine, also on one the firmware asks for (SYSRESETREQ,
        watchdog). A RAM fill in here therefore wipes the RAM on those too, which hardware
        does not; use ``power_cut`` unless the cut comes from a hook in the middle of a RunFor.
        """
        self._lines.append(f'macro reset "{"; ".join([f"sysbus LoadELF @{elf}", *after])}"')
        self._lines.append("runMacro $reset")
        return self

    def power_cut(self, machine: str, fill: Sequence[str]) -> Resc:
        """Cut the power of ``machine`` between two ``run_for``: flash stays, RAM is destroyed.

        ``machine Reset`` keeps the RAM. ``fill`` (from ``ram_fill``) overwrites it after the reset
        and before the first instruction, so also what ``LoadELF`` in the reset macro zeroed.
        """
        if not fill:
            raise ValueError("a power cut needs the RAM fill: machine Reset alone keeps the RAM")
        self._lines += [f'mach set "{machine}"', "machine Reset", *fill]
        return self

    def finish(self, planned_s: float | None = None) -> Resc:
        """``end_marker``, then ``quit``. ``planned_s``: default, the sum of ``run_for``."""
        self._lines += end_marker(self._planned if planned_s is None else planned_s)
        return self.quit()

    def quit(self) -> Resc:
        self._lines.append("quit")
        return self

    def text(self) -> str:
        return "\n".join(self._lines) + "\n"

    def write(self, path: Path) -> Path:
        path = Path(path)
        path.write_text(self.text(), encoding="utf-8")
        return path


def _session(leader: int) -> Iterator[tuple[int, list[bytes]]]:
    """The living processes of a session: pid and the fields of /proc/PID/stat after the name."""
    for entry in os.scandir("/proc"):
        if not entry.name.isdigit():
            continue
        try:
            with open(f"/proc/{entry.name}/stat", "rb") as handle:
                fields = handle.read().rpartition(b")")[2].split()
        except OSError:
            continue
        if len(fields) > 14 and int(fields[3]) == leader:
            yield int(entry.name), fields


def _session_cpu(leader: int) -> float:
    """Processor seconds of the living processes of a session, with the children they reaped."""
    ticks = sum(int(value) for _, fields in _session(leader) for value in fields[11:15])
    return ticks / os.sysconf("SC_CLK_TCK")


class _Output:
    """Bytes a Renode process has written: its log, every regular file it holds open for writing
    (UART and log backends, a peripheral's CSV) and the files of ``extra``.

    A file counts from the size it has when it is first seen. Renode's own temporary files (memory
    of the machines, unpacked register descriptions) are no output.
    """

    def __init__(self, log: Path, extra: Iterable[Path]) -> None:
        self.extra = [Path(path) for path in extra]
        self.first: dict[tuple[int, int], int] = {}
        self.grown: dict[tuple[int, int], tuple[int, str]] = {}
        for path in (log, *self.extra):  # opened by us, or there before the start
            self._see(path, path.name)

    def _see(self, path: Path | str, name: str) -> None:
        try:
            info = os.stat(path)
        except OSError:
            return
        if stat.S_ISREG(info.st_mode):
            key = (info.st_dev, info.st_ino)
            size = info.st_size - self.first.setdefault(key, info.st_size)
            self.grown[key] = max(self.grown.get(key, (0, name)), (size, name))

    def look(self, leader: int) -> int:
        for path in self.extra:
            if path.exists():  # one that is new since the start counts from its first byte
                info = os.stat(path)
                self.first.setdefault((info.st_dev, info.st_ino), 0)
            self._see(path, path.name)
        for pid, _ in _session(leader):
            try:
                handles = os.listdir(f"/proc/{pid}/fd")
            except OSError:
                continue
            for handle in handles:
                try:
                    target = os.readlink(f"/proc/{pid}/fd/{handle}")
                    if not target.startswith("/") or _NO_OUTPUT.search(target):
                        continue
                    flags = re.search(r"^flags:\s*(\d+)", Path(f"/proc/{pid}/fdinfo/{handle}").read_text(), re.M)
                except OSError:
                    continue
                if flags and int(flags[1], 8) & os.O_ACCMODE != os.O_RDONLY:
                    self._see(f"/proc/{pid}/fd/{handle}", Path(target).name)
        return sum(size for size, _ in self.grown.values())

    def largest(self) -> str:
        return max(self.grown.values(), default=(0, ""))[1]




def _end_reached(resc: Path, log: Path, proof: Path) -> dict[str, Any]:
    """What the end marker says; ``end_reached`` is ``None`` when the script has no marker.

    ``proof`` is the file the marker's python command writes. On the console only a whole line counts:
    Renode's message about a command that failed quotes the command, marker included.
    """
    script = resc.read_text(encoding="utf-8", errors="replace")
    marks = _MARK_RE.findall(script)
    reached_seconds = _mark_reached(proof, marks[-1]) if marks else None
    markers = _END_RE.findall(script)
    if not markers:
        return {"end_reached": None, "end_seen_in": [], "planned_seconds": None, "virtual_seconds": None,
                "reached_seconds": reached_seconds}
    text, planned = markers[-1]
    seen, virtual = [], None
    for line in proof.read_text(errors="replace").splitlines() if proof.is_file() else ():
        marker, _, at = line.partition(" at=")
        if marker == text:
            seen, virtual = ["file"], float(at) if re.fullmatch(r"\d+(\.\d+)?", at) else None
    with log.open("rb") as handle:
        handle.seek(max(0, log.stat().st_size - _LOG_TAIL))
        tail = ANSI_RE.sub("", handle.read().decode("utf-8", errors="replace"))
    if any(line.strip() == text for line in tail.splitlines()):
        seen.append("console")
    if reached_seconds is not None and "file" in seen and virtual is not None:
        reached_seconds = max(reached_seconds, virtual)
    return {"end_reached": bool(seen), "end_seen_in": seen, "planned_seconds": float(planned), "virtual_seconds": virtual,
            "reached_seconds": reached_seconds}


def _abort_info(raw: bytes) -> dict[str, str] | None:
    """The CPU abort in ``raw``, if any: machine, PC and the line without its time."""
    text = ANSI_RE.sub("", raw.decode("utf-8", errors="replace").replace("\r", ""))
    found = _ABORT_RE.match(text)
    if not found:
        return None
    return {"machine": found[2] or "", "pc": found[3], "line": found["line"].strip()[:300]}


class _AbortScan:
    """Read only what is new in the log, carrying its offset and unfinished last line."""

    def __init__(self, path: Path) -> None:
        self._handle = path.open("rb")
        self._pending = b""
        self.found: dict[str, str] | None = None

    def poll(self, final: bool = False) -> dict[str, str] | None:
        if self.found is not None:
            return self.found
        chunk = self._handle.read()
        if not chunk and not (final and self._pending):
            return None
        data = self._pending + chunk
        mark = data.find(_ABORT_MARK)
        while mark >= 0:
            end = data.find(b"\n", mark)
            start = data.rfind(b"\n", 0, mark) + 1
            if end < 0:
                if final:
                    self.found = _abort_info(data[start:])
                break
            self.found = _abort_info(data[start:end])
            if self.found is not None:
                break
            mark = data.find(_ABORT_MARK, end + 1)
        last = data.rfind(b"\n")
        self._pending = data[last + 1:] if last >= 0 else (b"" if final else data)
        return self.found

    def close(self) -> None:
        self._handle.close()


def _proof_marks(proof: Path, token: str | None) -> list[tuple[float, dict[str, tuple[int, float]]]]:
    """Complete mark lines for ``token``, in file order: (at, {machine: (instructions, mips)}).

    The instructions are those since the start: where a count falls, the machine was reset and what it had
    executed before is added. Old lines without ``busy=`` give an empty dictionary; a line cut in the middle
    is not read.
    """
    if token is None or not proof.is_file():
        return []
    try:
        raw = proof.read_bytes()
    except OSError:
        return []
    text = raw[: raw.rfind(b"\n") + 1].decode("utf-8", errors="replace")
    pattern = re.compile(rf"{re.escape(MARK_WORD)} {re.escape(token)} at=(\d+(?:\.\d+)?)(?: busy=(.*))?")
    marks: list[tuple[float, dict[str, tuple[int, float]]]] = []
    seen: dict[str, int] = {}
    before: dict[str, int] = {}
    for line in text.split("\n")[:-1]:
        found = pattern.fullmatch(line)
        if not found:
            continue
        busy: dict[str, tuple[int, float]] = {}
        for item in found[2].split() if found[2] else ():
            name, _, rest = item.partition(":")
            instr, _, mips = rest.partition("/")
            try:
                count, speed = int(instr), float(mips)
            except ValueError:
                continue
            if count < seen.get(name, 0):
                before[name] = before.get(name, 0) + seen[name]
            seen[name] = count
            busy[name] = (before.get(name, 0) + count, speed)
        marks.append((float(found[1]), busy))
    return marks


def _share(tag: tuple[int, float], seconds: float) -> float | None:
    instructions, mips = tag
    if mips <= 0 or seconds <= 0:
        return None
    return instructions / (mips * 1e6 * seconds)


def _busy_summary(marks: list[tuple[float, dict[str, tuple[int, float]]]]) -> tuple[dict[str, float], dict[str, float]]:
    """(busy at the last mark, busy between the last two marks), each machine's share since the start."""
    last_at, last_busy = None, {}
    for at, busy in marks:
        if busy:
            last_at, last_busy = at, busy
    busy_at: dict[str, float] = {}
    if last_at is not None:
        for machine, tag in last_busy.items():
            share = _share(tag, last_at)
            if share is not None:
                busy_at[machine] = round(share, 6)
    busy_last: dict[str, float] = {}
    with_busy = [(at, busy) for at, busy in marks if busy]
    if len(with_busy) >= 2:
        (at1, first), (at2, second) = with_busy[-2], with_busy[-1]
        if at2 > at1:
            for machine, tag2 in second.items():
                tag1 = first.get(machine)
                if tag1 is None:
                    continue
                share = _share((tag2[0] - tag1[0], tag2[1]), at2 - at1)
                if share is not None:
                    busy_last[machine] = round(share, 6)
    return busy_at, busy_last


def _busy_slices(marks: list[tuple[float, dict[str, tuple[int, float]]]]) -> dict[str, list[float]]:
    """Each machine's share in every finished slice; a machine that is missing at a mark is left out."""
    shares: dict[str, list[float]] = {}
    names = set.intersection(*(set(busy) for _, busy in marks)) if marks else set()
    for name in sorted(names):
        row, last_at, last_count = [], 0.0, 0
        for at, busy in marks:
            count, mips = busy[name]
            share = _share((count - last_count, mips), at - last_at)
            row.append(0.0 if share is None else round(share, 6))
            last_at, last_count = at, count
        shares[name] = row
    return shares


def _busy_exceeded(proof: Path, token: str | None, limit: float, after_s: float) -> dict[str, Any] | None:
    """The first mark in file order at or after ``after_s`` with a machine above ``limit``."""
    for at, busy in _proof_marks(proof, token):
        if at < after_s:
            continue
        for machine, tag in busy.items():
            share = _share(tag, at)
            if share is not None and share > limit:
                return {"machine": machine, "share": round(share, 6), "at": at}
    return None


def _mark_reached(proof: Path, token: str) -> float:
    """The largest ``at=`` of the proof's exact mark lines for ``token``; 0.0 when there is none."""
    return max((at for at, _ in _proof_marks(proof, token)), default=0.0)


def run_renode(resc_path: Path, log_path: Path, *, timeout_s: float, cpu_budget_s: float | None = None,
               renode: str = "renode", args: Sequence[str] = RENODE_ARGS, hold_stdin: bool | None = None,
               output_limit_mib: float = OUTPUT_LIMIT_MIB, outputs: Iterable[Path] = (),
               busy_limit: float | None = None, busy_after_s: float = 1.0) -> dict[str, Any]:
    """Run Renode on ``resc_path`` with output in ``log_path``; kill the group at a limit.

    ``cpu_budget_s`` limits the processor time of Renode. A loaded host adds to it (up to 1.8 times was
    seen for one tree and seed, factory/results/BUDGET-AUDIT.md): set it to at least three times what
    the reference needs, and ``timeout_s`` well above it. Standard input
    is held open with ``--plain`` and at end of file without it; ``hold_stdin`` overrides that. For the
    start of labkit 1.5.0 and before, pass ``args=COLOUR_CONSOLE_ARGS``.

    ``output_limit_mib`` limits what Renode writes to the log and to the files it keeps open; firmware
    that writes to a register the chip does not have gets a warning line per access. ``outputs``
    names files a python hook opens and closes for each line, which are not seen otherwise. What was
    written stays. ``labkit.completion`` counts the budget and this limit as the firmware's doing.
    A ``CPU abort`` line in the log stops the run two seconds later with exit code 154; ``cpu_abort``
    in the result names the machine ("" when one machine flies), the PC and the line.
    """
    if cpu_budget_s is not None and cpu_budget_s >= timeout_s:
        raise ValueError("the processor budget must be below the wall clock limit, or firmware that never "
                         "sleeps reaches that limit first and voids its run")
    if hold_stdin is None:
        hold_stdin = "--plain" in args
    # Callers of 1.5.0 wrote (*RENODE_ARGS, "--plain"), which now names it twice.
    args = [arg for at, arg in enumerate(args) if arg != "--plain" or "--plain" not in args[:at]]
    script_marks = _MARK_RE.findall(Path(resc_path).read_text(encoding="utf-8", errors="replace"))
    token = script_marks[-1] if script_marks else None
    with tempfile.TemporaryDirectory(prefix="labkit-end-") as private:  # mode 0700: not for the sandbox user
        proof = Path(private) / "end"
        started = time.monotonic()
        cpu, stopped = 0.0, ""
        busy_exceeded = None
        slice_cpu: list[float] = []
        last_mark_s: float | None = None
        last_mark_cpu = 0.0
        seen_marks = 0
        with Path(log_path).open("wb") as log:
            output = _Output(Path(log_path), outputs)
            proc = subprocess.Popen(
                [renode, *args, str(resc_path)],
                stdin=subprocess.PIPE if hold_stdin else subprocess.DEVNULL,
                stdout=log,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                env={**os.environ, END_FILE: str(proof)},
            )
            scan = _AbortScan(Path(log_path))
            abort, abort_deadline = None, None
            written = 0
            try:
                while True:
                    pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                    if pid:
                        break
                    # Firmware that can print a whole line into this log fails its own run with it, or voids it: no gain.
                    abort = scan.poll()
                    if abort is not None and abort_deadline is None:
                        abort_deadline = time.monotonic() + 2.0
                    cpu = max(cpu, _session_cpu(proc.pid))
                    if token is not None:
                        marks_now = _proof_marks(proof, token)
                        if len(marks_now) > seen_marks:
                            delta = cpu - last_mark_cpu
                            for index, (at, _busy) in enumerate(marks_now[seen_marks:]):
                                slice_cpu.append(round(delta if index == 0 else 0.0, 3))
                            last_mark_cpu = cpu
                            last_mark_s = marks_now[-1][0]
                            seen_marks = len(marks_now)
                    written = output.look(proc.pid)
                    now = time.monotonic()
                    if written > output_limit_mib * 2**20:
                        stopped = "output"
                    elif cpu_budget_s is not None and cpu > cpu_budget_s:
                        stopped = "cpu"
                    elif busy_limit is not None and busy_exceeded is None and (
                            busy_exceeded := _busy_exceeded(proof, token, busy_limit, busy_after_s)) is not None:
                        stopped = "busy"
                    elif now - started > timeout_s:
                        stopped = "wall"
                    elif abort_deadline is not None and now >= abort_deadline:
                        stopped = "abort"
                    if stopped:
                        os.killpg(proc.pid, signal.SIGKILL)
                        pid, status, usage = os.wait4(proc.pid, 0)
                        break
                    time.sleep(0.1)
                proc.returncode = os.waitstatus_to_exitcode(status)
                final_cpu = max(cpu, usage.ru_utime + usage.ru_stime)
                if token is not None:
                    marks_now = _proof_marks(proof, token)
                    if len(marks_now) > seen_marks:
                        delta = final_cpu - last_mark_cpu
                        for index, (at, _busy) in enumerate(marks_now[seen_marks:]):
                            slice_cpu.append(round(delta if index == 0 else 0.0, 3))
                        last_mark_cpu = final_cpu
                        last_mark_s = marks_now[-1][0]
                        seen_marks = len(marks_now)
                if abort is None:
                    abort = scan.poll(final=True)
            finally:
                scan.close()
                if proc.returncode is None:  # interrupted: leave nothing behind
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
                if proc.stdin:
                    proc.stdin.close()
        if busy_limit is not None and busy_exceeded is None:
            busy_exceeded = _busy_exceeded(proof, token, busy_limit, busy_after_s)
        if busy_exceeded is not None and not stopped:
            stopped = "busy"  # the run was over before the loop looked: the same marks, the same end
        end = _end_reached(Path(resc_path), Path(log_path), proof)
        marks = _proof_marks(proof, token)
        has_busy = any(busy for _, busy in marks)
        busy_at, busy_last = _busy_summary(marks)
        slice_busy = _busy_slices(marks)
    info = {
        "exit_code": {"wall": TIMEOUT_EXIT_CODE, "cpu": CPU_EXIT_CODE,
                      "output": OUTPUT_EXIT_CODE, "abort": ABORT_EXIT_CODE,
                      "busy": BUSY_EXIT_CODE}.get(stopped, proc.returncode),
        "cpu_abort": abort,
        "wall_seconds": round(time.monotonic() - started, 3),
        "cpu_seconds": round(final_cpu, 3),
        "cpu_budget_seconds": cpu_budget_s,
        "timed_out": stopped == "wall",
        "cpu_exceeded": stopped == "cpu",
        "output_exceeded": output.largest() if stopped == "output" else "",
        "output_mib": round(written / 2**20, 3),
        "output_limit_mib": output_limit_mib,
        **end,
    }
    if has_busy or busy_limit is not None:
        info.update(busy_limit=busy_limit, busy=busy_at, busy_last=busy_last, slice_busy=slice_busy,
                    busy_exceeded=busy_exceeded)
    if slice_cpu:
        info.update(slice_cpu=slice_cpu, last_mark_s=last_mark_s,
                    open_cpu=round(max(0.0, final_cpu - last_mark_cpu), 3))
    return info


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run Renode under a wall clock limit and a processor budget.")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="exit code: Renode's, 124 at the wall clock limit, 152 at the budget, "
                                             "153 at the output limit, 154 at a CPU abort, 155 over the busy limit")
    run.add_argument("resc", type=Path)
    run.add_argument("log", type=Path)
    run.add_argument("--timeout", type=float, required=True, metavar="S")
    run.add_argument("--cpu-budget", type=float, metavar="S")
    run.add_argument("--output-limit", type=float, default=OUTPUT_LIMIT_MIB, metavar="MIB",
                     help="what Renode may write to its log and the files it keeps open (default %(default)g)")
    run.add_argument("--output", type=Path, action="append", default=[], metavar="FILE",
                     help="count this file too: one that a python hook opens and closes for each line")
    run.add_argument("--busy-limit", type=float, metavar="SHARE", help="stop at the first pace mark whose busy share is above this")
    run.add_argument("--busy-after", type=float, default=1.0, metavar="S",
                     help="ignore pace marks before this virtual time (default %(default)g)")
    run.add_argument("--out", type=Path, required=True, help="JSON file for labkit.completion")
    run.add_argument("--renode", default="renode")
    run.add_argument("--plain", action=argparse.BooleanOptionalAction, default=True,
                     help="start Renode with --plain and standard input held open: one CPU instead of two")
    args = parser.parse_args(argv)
    info = run_renode(args.resc, args.log, timeout_s=args.timeout, cpu_budget_s=args.cpu_budget, renode=args.renode,
                      args=RENODE_ARGS if args.plain else COLOUR_CONSOLE_ARGS,
                      output_limit_mib=args.output_limit, outputs=args.output,
                      busy_limit=args.busy_limit, busy_after_s=args.busy_after)
    args.out.write_text(json.dumps(info, indent=2) + "\n", encoding="utf-8")
    code = info["exit_code"]
    return code if code >= 0 else 128 - code


if __name__ == "__main__":
    raise SystemExit(main())
