#!/usr/bin/env python3
"""Parser for tm24.log, the log of the trusted TM24 model.

A line is ``<t_us> <KIND> [fields]``.  The frame lines are

    CS_EDGE 0 frame=N          CS_EDGE 1 frame=N
    FRAME_START n=N            FRAME_END n=N bytes=B dur_us=D
    BYTE frame=N n=K tx=0xXX rx=0xYY
    FRAME_OVER n=N bytes=B max=97

and every other line is an event (WRITE, LATCH, FIFO_PUSH, IRQ, ...).  parse() returns the
frames (with their master bytes and replies), the event lines, and the raw lines.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

LINE_RE = re.compile(r"^(\d+) (\w+)(?: (.*))?$")
KV_RE = re.compile(r"(\w+)=([^\s]+)")


class LogParseError(ValueError):
    pass


@dataclass
class Byte:
    t_us: int
    n: int
    tx: int
    rx: int
    line_no: int


@dataclass
class Frame:
    number: int
    start_us: int
    end_us: int | None = None
    cs_rise_us: int | None = None
    cs_fall_line: int | None = None
    bytes: list[Byte] = field(default_factory=list)
    end_bytes: int | None = None
    dur_us: int | None = None
    closed: bool = False

    @property
    def tx(self) -> list[int]:
        return [b.tx for b in self.bytes]

    @property
    def rx(self) -> list[int]:
        return [b.rx for b in self.bytes]

    @property
    def command(self) -> int | None:
        return self.tx[0] if self.tx else None

    @property
    def read(self) -> bool | None:
        c = self.command
        return None if c is None else bool(c & 0x80)

    @property
    def addr(self) -> int | None:
        c = self.command
        return None if c is None else c & 0x3F


@dataclass
class Event:
    t_us: int
    kind: str
    fields: dict[str, str]
    rest: str
    line_no: int
    raw: str


@dataclass
class ParsedLog:
    frames: list[Frame]
    events: list[Event]
    lines: list[str]


def parse_kv(rest: str) -> dict[str, str]:
    return {k: v for k, v in KV_RE.findall(rest)}


def parse(text: str) -> ParsedLog:
    """Parse tm24.log text.  A malformed or incomplete frame raises LogParseError."""
    frames: list[Frame] = []
    open_frame: Frame | None = None
    events: list[Event] = []
    lines = [line for line in text.splitlines() if line.strip()]
    for line_no, raw in enumerate(lines, 1):
        m = LINE_RE.match(raw)
        if not m:
            raise LogParseError(f"line {line_no}: not '<t_us> KIND ...': {raw!r}")
        t_us = int(m.group(1))
        kind = m.group(2)
        rest = m.group(3) or ""
        kv = parse_kv(rest)
        if kind == "CS_EDGE":
            w = rest.split()
            if not w or w[0] not in ("0", "1"):
                raise LogParseError(f"line {line_no}: bad CS_EDGE: {raw!r}")
            level = int(w[0])
            num = int(kv["frame"])
            if level == 0:
                if open_frame is not None:
                    raise LogParseError(f"line {line_no}: CS fell inside frame {open_frame.number}")
                open_frame = Frame(number=num, start_us=t_us, cs_fall_line=line_no)
                frames.append(open_frame)
            else:
                if open_frame is None or open_frame.number != num:
                    raise LogParseError(f"line {line_no}: CS rose without frame {num} open")
                open_frame.cs_rise_us = t_us
                open_frame.closed = True
                open_frame = None
        elif kind == "FRAME_START":
            num = int(kv["n"])
            if open_frame is None or open_frame.number != num:
                raise LogParseError(f"line {line_no}: FRAME_START without CS fall of frame {num}")
        elif kind == "BYTE":
            num = int(kv["frame"])
            if open_frame is None or open_frame.number != num:
                raise LogParseError(f"line {line_no}: BYTE outside frame {num}")
            open_frame.bytes.append(Byte(t_us=t_us, n=int(kv["n"]),
                                         tx=int(kv["tx"], 16), rx=int(kv["rx"], 16),
                                         line_no=line_no))
        elif kind == "FRAME_END":
            num = int(kv["n"])
            if open_frame is None or open_frame.number != num:
                raise LogParseError(f"line {line_no}: FRAME_END without frame {num}")
            open_frame.end_us = t_us
            open_frame.end_bytes = int(kv["bytes"])
            open_frame.dur_us = int(kv["dur_us"])
        elif kind == "FRAME_OVER":
            # It belongs to the open frame; keep it as an event as well.
            events.append(Event(t_us, kind, kv, rest, line_no, raw))
        else:
            events.append(Event(t_us, kind, kv, rest, line_no, raw))
    if open_frame is not None:
        raise LogParseError(f"frame {open_frame.number} has no CS rise")
    for f in frames:
        if f.end_us is None or f.end_bytes is None:
            raise LogParseError(f"frame {f.number} has no FRAME_END")
        if len(f.bytes) != f.end_bytes:
            raise LogParseError(
                f"frame {f.number}: FRAME_END says {f.end_bytes} bytes, {len(f.bytes)} BYTE lines")
        if [b.n for b in f.bytes] != list(range(1, len(f.bytes) + 1)):
            raise LogParseError(f"frame {f.number}: byte numbers are not 1..n")
    return ParsedLog(frames=frames, events=events, lines=lines)