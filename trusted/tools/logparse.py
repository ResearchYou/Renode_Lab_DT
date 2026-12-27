#!/usr/bin/env python3
"""Strict parsers for the uv03 evidence logs.

Every parser raises LogParseError on a malformed or cut line (an incomplete line at
the end of a file is a cut log and is an error).  Formats:
  lamps<i>.log   <t_us> <LAMP> <0|1>
  io<i>.log      <t_us> BTN <0|1> | FAULT_ASSERT | FAULT_CLEAR | STRAP0|1 <0|1>
                 and SYST_RVR <value> (the reload register, written at the end of a run)
  bus.log        <t_us> <src> <hex> crc_ok=<0|1>
  centre.log     <t_us> SYNC|PLAN|PREEMPT|RELEASE|RESET|INJECT_BADCRC|INJECT_FOREIGN <hex>
                 (the C# centre; parse_centre reads the old uv03 Zephyr console form)

The logs of a run end with the marker line "<t_us> END" (split_end).
"""
from __future__ import annotations

import re
from dataclasses import dataclass

LAMPS = ("MAIN_R", "MAIN_Y", "MAIN_G", "CROSS_R", "CROSS_Y", "CROSS_G", "PED_R", "PED_G")
LAMP_RE = re.compile(r"^(\d+) (MAIN_R|MAIN_Y|MAIN_G|CROSS_R|CROSS_Y|CROSS_G|PED_R|PED_G) ([01])$")
IO_RE = re.compile(r"^(\d+) (BTN ([01])|FAULT_ASSERT|FAULT_CLEAR|STRAP0 ([01])|STRAP1 ([01])|SYST_RVR (\d+))$")
BUS_RE = re.compile(r"^(\d+) (\w+) ([0-9a-fA-F]+) crc_ok=([01])$")
CENTRE_BOOT_RE = re.compile(r"^SMOKE CENTRE boot at=(\d+)$")
CENTRE_RE = re.compile(r"^CENTRE (SYNC|BCAST) n=(\d+) at=(\d+) cyc0=(\d+) cyc1=(\d+)$")


END_RE = re.compile(r"^(\d+) END$")
TWIN_CENTRE_RE = re.compile(
    r"^(\d+) (SYNC|PLAN|PREEMPT|RELEASE|RESET|INJECT_BADCRC|INJECT_FOREIGN) ((?:[0-9a-f]{2})+)$")


class LogParseError(ValueError):
    pass


def split_end(text: str) -> tuple[str, int]:
    """(the lines before the end marker, the time of the marker)."""
    if not text.endswith("\n"):
        raise LogParseError("cut log: no newline at the end")
    cut = text.rfind("\n", 0, -1) + 1
    m = END_RE.match(text[cut:-1])
    if not m:
        raise LogParseError("no END marker as the last line")
    return text[:cut], int(m.group(1))


def _lines(text: str):
    if text and not text.endswith("\n"):
        raise LogParseError("cut log: last line has no newline")
    for no, raw in enumerate(text.splitlines(), 1):
        if raw == "":
            continue
        yield no, raw


def crc16_ccitt_false(data: bytes) -> int:
    c = 0xFFFF
    for b in data:
        c ^= b << 8
        for _ in range(8):
            c = ((c << 1) ^ 0x1021) & 0xFFFF if c & 0x8000 else (c << 1) & 0xFFFF
    return c


@dataclass
class LampEdge:
    t_us: int
    lamp: str
    level: int
    line_no: int


def parse_lamps(text: str) -> list[LampEdge]:
    out: list[LampEdge] = []
    state: dict[str, int] = {}
    last_t = -1
    for no, raw in _lines(text):
        m = LAMP_RE.match(raw)
        if not m:
            raise LogParseError(f"lamps line {no}: {raw!r}")
        t, lamp, lv = int(m.group(1)), m.group(2), int(m.group(3))
        if t < last_t:
            raise LogParseError(f"lamps line {no}: time goes backwards")
        last_t = t
        if lamp in state and state[lamp] == lv:
            # the initial t=0 block and no-op reports are allowed only at t=0
            if t != 0:
                raise LogParseError(f"lamps line {no}: repeated level {lv} for {lamp}")
        if t == 0 and no <= 8:
            if lv != (1 if lamp in ("MAIN_R", "CROSS_R", "PED_R") else 0):
                raise LogParseError(f"lamps line {no}: bad power-on level for {lamp}")
        state[lamp] = lv
        out.append(LampEdge(t, lamp, lv, no))
    if not out:
        raise LogParseError("empty lamps log")
    if set(state) != set(LAMPS) and all(e.t_us == 0 for e in out):
        raise LogParseError("power-on block does not name all eight lamps")
    return out


@dataclass
class IoEvent:
    t_us: int
    kind: str
    level: int | None
    line_no: int


def parse_io(text: str) -> list[IoEvent]:
    out: list[IoEvent] = []
    last_t = -1
    for no, raw in _lines(text):
        m = IO_RE.match(raw)
        if not m:
            raise LogParseError(f"io line {no}: {raw!r}")
        t = int(m.group(1))
        if t < last_t:
            raise LogParseError(f"io line {no}: time goes backwards")
        last_t = t
        kind = m.group(2)
        if kind.startswith("BTN "):
            out.append(IoEvent(t, "BTN", int(m.group(3)), no))
        elif kind.startswith("FAULT"):
            out.append(IoEvent(t, kind, None, no))
        elif kind.startswith("SYST_RVR"):
            out.append(IoEvent(t, "SYST_RVR", int(m.group(6)), no))
        elif kind.startswith("STRAP0"):
            out.append(IoEvent(t, "STRAP0", int(m.group(4)), no))
        else:
            out.append(IoEvent(t, "STRAP1", int(m.group(5)), no))
    return out


@dataclass
class BusFrame:
    t_us: int
    source: str
    data: bytes
    crc_ok: bool
    line_no: int


def parse_bus(text: str) -> list[BusFrame]:
    out: list[BusFrame] = []
    last_t = -1
    for no, raw in _lines(text):
        m = BUS_RE.match(raw)
        if not m:
            raise LogParseError(f"bus line {no}: {raw!r}")
        t, src, hx, ok = int(m.group(1)), m.group(2), m.group(3), bool(int(m.group(4)))
        if len(hx) % 2:
            raise LogParseError(f"bus line {no}: odd hex length")
        try:
            data = bytes.fromhex(hx)
        except ValueError as exc:
            raise LogParseError(f"bus line {no}: {exc}") from exc
        if len(data) < 5 or len(data) != 3 + data[2] + 2:
            raise LogParseError(f"bus line {no}: frame length does not match header")
        if t < last_t:
            raise LogParseError(f"bus line {no}: time goes backwards")
        last_t = t
        if ok != (crc16_ccitt_false(data[:-2]) == int.from_bytes(data[-2:], "big")):
            raise LogParseError(f"bus line {no}: crc_ok flag disagrees with bytes")
        out.append(BusFrame(t, src, data, ok, no))
    return out


@dataclass
class CentreEvent:
    t_at_ms: int
    kind: str
    n: int
    cyc0: int
    cyc1: int
    line_no: int


def parse_centre(text: str) -> list[CentreEvent]:
    out: list[CentreEvent] = []
    last_at = -1
    for no, raw in _lines(text):
        if CENTRE_BOOT_RE.match(raw):
            continue
        m = CENTRE_RE.match(raw)
        if not m:
            raise LogParseError(f"centre line {no}: {raw!r}")
        at = int(m.group(3))
        if at < last_at:
            raise LogParseError(f"centre line {no}: time goes backwards")
        last_at = at
        out.append(CentreEvent(at, m.group(1), int(m.group(2)), int(m.group(4)), int(m.group(5)), no))
    return out

@dataclass
class TwinFrame:
    t_us: int
    kind: str
    data: bytes
    line_no: int


def parse_twin_centre(text: str) -> list[TwinFrame]:
    out: list[TwinFrame] = []
    last_t = -1
    for no, raw in _lines(text):
        m = TWIN_CENTRE_RE.match(raw)
        if not m:
            raise LogParseError(f"centre line {no}: {raw!r}")
        t = int(m.group(1))
        if t < last_t:
            raise LogParseError(f"centre line {no}: time goes backwards")
        last_t = t
        out.append(TwinFrame(t, m.group(2), bytes.fromhex(m.group(3)), no))
    return out
