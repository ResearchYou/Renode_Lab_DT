#!/usr/bin/env python3
"""Print one PASS/FAIL line per bus-level check (spec section 8) from a PLC run's node logs.

    plc_report.py /tmp/plc/dump          # exit 1 if any check fails

Reads only the trusted logs n1.log..n5.log. n5 is the bus monitor (the FRAME lines) and the unit
the HMI mirror is written to; the other nodes speak for themselves (APPLY, FAULT). One line per
check with the numbers behind it. Every check is a pure function of the parsed logs so the tests
can feed it small hand-written excerpts. A check whose fault is not in the run's fault mask (the
nodes' BOOT lines) is not part of the results: it is omitted, not counted and not shown as failed.
"""

from __future__ import annotations

import argparse
import re
import statistics
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

UNITS = (1, 2, 3, 4, 5)
MONITOR = 5
HMI = 5

# Fault mask bits (trusted/field_node/src/faults.h); gen_resc.py sets the mask per level:
# full 0x17, core 0x02 (F2 only; the F4 storm is plant physics and always runs).
FAULT_F1 = 0x01  # n1: one reply with a bad CRC and the absurd flow 65000
FAULT_F2 = 0x02  # n4: analyzer silent 9..12 s
FAULT_F3 = 0x04  # n2: exception 0x06 busy on the first two writes after 14 s
FAULT_F4 = 0x08  # plant: turbidity storm 18..23 s (always simulated)
FAULT_F5 = 0x10  # n5: 7-byte EMI burst after 25 s

FC_READ_COILS = 0x01
FC_READ_HOLDING = 0x03
FC_READ_INPUT = 0x04
FC_WRITE_COIL = 0x05
FC_WRITE_HOLDING = 0x06
FC_MULTIPLE = 0x10
EXCEPTION_BIT = 0x80
BUSY_EXCEPTION = FC_WRITE_HOLDING | EXCEPTION_BIT  # 0x86, the reply to a busy write
COIL_ON = 0xFF00

# a monitor line (FRAME) or a SENT line carries a frame; the frame's function code and length
# tell a request from a reply on the RS-485 bus
READ_FC = {1: FC_READ_INPUT, 2: FC_READ_INPUT, 3: FC_READ_INPUT, 4: FC_READ_INPUT, 5: FC_READ_HOLDING}
# the addresses a read may start at and the last address it may touch, per unit
READ_LIMIT = {1: 0x02, 2: 0x01, 3: 0x01, 4: 0x03, 5: 0x06}
# the addresses a write may target per unit and function code
WRITABLE = {
    1: {FC_WRITE_COIL: {0x00}, FC_WRITE_HOLDING: {0x00}},
    2: {FC_WRITE_COIL: {0x00}, FC_WRITE_HOLDING: {0x00}},
    3: {FC_WRITE_COIL: {0x00}},
    4: {},
    5: {FC_WRITE_HOLDING: {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06}},
}
HMI_BLOCK_START = 0x0000

T35_US = 2005  # 3.5 characters at 19200 baud 8E1
CHAR_US = 573  # 11 bits at 19200 baud: one byte on the wire
AIR_US_PER_BYTE = CHAR_US
RUN_END_S = 30.0
GRACE_S = 0.3
F1_REPOLL_US = 300_000
F1_REPLIES = 2
FAULT_RETRY_S = 0.4  # three requests at most 200 ms apart
F2_FROM_S = 9.0
F2_TO_S = 12.0
F2_ALARM_S = 1.0
F2_CLEAR_S = 1.5
F5_SPLIT_LEN = 23  # the longest request the burst can run into: the HMI block write
PERIOD_UNITS = (3, 4)
PERIOD_US = 200_000
PERIOD_LATE_PCT = 10.0
PERIOD_P95_US = 260_000
PERIOD_SAMPLES = 4
COVERAGE_SLACK = 0.9
STILL_POLLING_S = 0.5  # two periods of 200 ms and the exchanges queued before the poll
UTIL_LIMIT_PCT = 50.0
RETRY_MIN_US = 50_000
RETRY_MAX_US = 200_000
PAUSE_SLACK_US = 1_000  # a pause of exactly the limit is stamped up to a few hundred us beside it
F3_FROM_S = 14.0
F3_REPLY_US = 50_000
F3_APPLY_S = 1.0  # the setpoint is written once a second at least: it is in by then
ALARM_DOSE_OFFLINE_BIT = 1 << 6
F5_S = 25.0
F5_RESYNC_US = 500_000
# requests each unit expects per second: units 3 and 4 every 200 ms, unit 1 every 500 ms, unit 2
# every second; the HMI block write every second
USES_PER_SECOND = {1: 2, 2: 1, 3: 5, 4: 5, 5: 1}
# an offline unit is probed once a second (at most PROBE_GAP_S apart), so the analyzer is known
# to be back at the latest one probe and one exchange after its silence ends
PROBE_GAP_S = 1.2
ANALYZER_BACK_S = 1.5
HMI_PERIOD_S = 1.0
HMI_JITTER_S = 0.2
# the reply wait and the retry pause are the design's choice and they stretch a beat: the longest
# measured over the ends of the statement's promise was 1.61 s (30 Dec 2026), a left-out beat makes 2 s
HMI_MAX_GAP_S = 1.8
# spec section 8: the heartbeat increments once per virtual second +- 200 ms
HMI_STEP_SLACK_S = 0.2
HMI_MERGE_US = 5_000  # the register lines of one FC 0x10 write land within a few 10s of us
HMI_MERGE_GAP_S = HMI_MERGE_US / 1e6

NODE_LINE = re.compile(r"^N(\d) (.*)$")
KIND = re.compile(r"^([A-Z_]+)\b ?(.*)$")
FIELD = re.compile(r"([a-z]+)=(\S*)")
PHASE = re.compile(r"\bphase_ms=(\d+)")
# the monitor stamps a frame up to a few hundred us after its sender did (separate clocks)
SENT_MATCH_S = 0.004
PLC = 0


@dataclass
class Frame:
    t_us: float  # seconds
    status: str
    unit: int
    fc: int
    address: int
    length: int
    gap_us: int | None
    crc_ok: bool
    value: int = 0  # FC 0x05/0x06 write value (bytes 4..6 of the PDU)
    hex: str = ""  # the frame bytes as logged (a field-unit reply carries plant values)
    # who put the frame on the bus: 0 the PLC, 1..5 the field node whose own log has it as SENT,
    # None when the logs carry no SENT lines (hand-written excerpts) and only its shape can tell
    sender: int | None = None

    @property
    def is_exception(self) -> bool:
        return bool(self.fc & EXCEPTION_BIT)


@dataclass
class Logs:
    frames: list[Frame] = field(default_factory=list)
    applies: dict[int, list[tuple[int, int, float]]] = field(default_factory=dict)  # unit: (addr, value, t)
    hmi: list[tuple[float, int, int]] = field(default_factory=list)  # (t, reg, value)
    hmi_words: list[tuple[float, int, int]] = field(default_factory=list)  # same, on the log clock
    words: list[tuple[float, int]] = field(default_factory=list)  # (t, alarm word of an HMI APPLY)
    faults: dict[int, list[tuple[float, str, dict[str, Any]]]] = field(default_factory=dict)
    # (t, len) of the nodes' CRC_BAD lines: a frame on the bus that failed its checksum
    crc_bad: list[tuple[float, int]] = field(default_factory=list)
    # (t, hex) of every frame a field node logged as SENT: what the devices really said
    sent: dict[int, list[tuple[float, str]]] = field(default_factory=dict)
    # (addr, value, t) of the writes the unit itself applied, from its own log
    own_applies: dict[int, list[tuple[int, int, int, float]]] = field(default_factory=dict)
    phase_s: float = 0.0  # AQL_PHASE_MS of the BOOT lines: plant time = run time - phase
    # fault mask from each node's BOOT line: the faults gen_resc.py injected at this level
    boot_faults: dict[int, int] = field(default_factory=dict)

    def applied(self, unit: int) -> list[tuple[int, int, float]]:
        """(addr, value, t) of every value the unit applied; a multi-register write yields one
        entry per register, at its own address."""
        return self.applies.get(unit, [])


def hmi_words(logs: Logs) -> list[tuple[int, dict[int, int]]]:
    """Every HMI write grouped into its FC 0x10 block: (time in us, regs) where regs maps the
    register address to the value of that write (lines closer than HMI_MERGE_GAP_S are one
    write, timed by its last line)."""
    source = logs.hmi_words
    out: list[tuple[int, dict[int, int]]] = []
    last_t: int | None = None
    for t, reg, value in sorted(source):
        t_us = int(round(t * 1e6))
        if last_t is None or t_us - last_t > HMI_MERGE_US:
            out.append((t_us, {}))
        out[-1][1][reg] = value
        last_t = t_us
    return out


def parse_unit(path: Path, unit: int, logs: Logs) -> None:
    for raw in path.read_text(errors="replace").splitlines():
        match = NODE_LINE.match(raw)
        if not match:
            continue
        kind_match = KIND.match(match.group(2))
        if not kind_match:
            continue
        kind, rest = kind_match.group(1), kind_match.group(2)
        f = dict(FIELD.findall(rest))
        if "t" not in f:
            continue
        raw_us = int(f["t"])  # microseconds of the line; every stamp kept is in seconds
        t_us = seconds(raw_us)
        if kind == "BOOT":
            try:
                if "faults" in f:
                    logs.boot_faults[unit] = int(f["faults"], 0)
            except ValueError:
                pass
            phase = PHASE.search(rest)
            if phase:
                logs.phase_s = int(phase.group(1)) / 1000.0
        elif kind == "SENT":
            logs.sent.setdefault(unit, []).append((t_us, f.get("hex", "")))
        elif kind == "FRAME":
            if unit == MONITOR:
                frame_from_line(t_us, f, logs)
        elif kind == "APPLY":
            # every node's plant copy logs each applied write; the monitor's log has them once
            if unit == MONITOR:
                apply_from_line(raw_us, f, unit, logs)
            if f.get("unit") == str(unit):
                own_apply_from_line(t_us, f, unit, logs)
        elif kind == "FAULT":
            logs.faults.setdefault(unit, []).append((t_us, f.get("id", ""), f))
        elif kind == "CRC_BAD":
            try:
                length = int(f.get("len", "0") or 0)
            except ValueError:
                length = 0
            logs.crc_bad.append((t_us, length))


def frame_from_line(t_us: float, f: dict[str, str], logs: Logs) -> None:
    hexes = f.get("hex", "")
    gap = f.get("gap", "-")
    status = f.get("st", "NONE")
    size = len(hexes) // 2
    unit = int(hexes[0:2], 16) if size >= 2 else 0
    fc = int(hexes[2:4], 16) if size >= 2 else 0
    address = int(hexes[4:8], 16) if size >= 4 else -1
    badcrc = int(f.get("badcrc", "0")) != 0
    value = int(hexes[8:12], 16) if len(hexes) >= 12 else 0
    logs.frames.append(Frame(
        t_us, status, unit, fc, address, size,
        None if gap == "-" else int(gap),
        status == "OK" and not badcrc, value, hexes))


def apply_from_line(raw_us: int, f: dict[str, str], unit: int, logs: Logs) -> None:
    """An FC 0x05/0x06 write carries one value; an FC 0x10 write of `n` registers carries every
    value after `v=`, one per register from `addr` on, each applied at its own address. The
    node logs the write's frame time in `t` and the plant tick it applied at in `tick` (10 us
    steps): the values applied at `t + 10 * tick`."""
    try:
        addr = int(f["addr"])
        stamped = int(f.get("tick") or 0)
        values = [int(value) for value in f.get("v", "").split(",") if value != ""]
    except ValueError:
        return
    if not values:
        return
    t_us = seconds(raw_us + 10 * stamped)
    target = int(f.get("unit") or unit)  # the write's unit, not necessarily the log's
    entries = logs.applies.setdefault(target, [])
    entries.extend((addr + index, value, t_us) for index, value in enumerate(values))
    if target == HMI:
        logs.hmi.extend((t_us, addr + index, value) for index, value in enumerate(values))
        # The apply happened at tick; the log line is stamped when the node printed it, up to
        # a decisecond of printk latency later. The alarm-word check reads that clock.
        logs.hmi_words.extend((seconds(raw_us), addr + index, value) for index, value in enumerate(values))
        if addr == 0x0000:
            logs.words.append((t_us, values[0]))


def own_apply_from_line(t_s: float, f: dict[str, str], unit: int, logs: Logs) -> None:
    """(function, address, value, t) of a write the unit applied to itself, from its own log."""
    try:
        fc, addr = int(f["fc"], 16), int(f["addr"])
        values = [int(value) for value in f.get("v", "").split(",") if value != ""]
    except (KeyError, ValueError):
        return
    entries = logs.own_applies.setdefault(unit, [])
    entries.extend((fc, addr + index, value, t_s) for index, value in enumerate(values))


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def attribute(logs: Logs) -> None:
    """Name the sender of every frame the monitor saw. A frame that a field node logged as SENT
    at that moment is the node's; every other frame came from the PLC, whatever it looks like,
    and its checksum is computed here instead of taken from the log."""
    if not logs.sent:
        return
    waiting = {unit: sorted(entries) for unit, entries in logs.sent.items()}
    at = dict.fromkeys(waiting, 0)
    for frame in logs.frames:
        frame.sender = PLC
        for unit, entries in waiting.items():
            while at[unit] < len(entries) and entries[at[unit]][0] < frame.t_us - SENT_MATCH_S:
                at[unit] += 1
            for index in range(at[unit], len(entries)):
                if entries[index][0] > frame.t_us + SENT_MATCH_S:
                    break
                if entries[index][1] == frame.hex:
                    frame.sender = unit
                    entries[index] = (entries[index][0], "")  # one SENT line, one frame
                    break
            if frame.sender != PLC:
                break
        if frame.sender == PLC and frame.status == "OK":
            raw = bytes.fromhex(frame.hex) if len(frame.hex) % 2 == 0 else b""
            frame.crc_ok = len(raw) >= 4 and crc16(raw[:-2]) == int.from_bytes(raw[-2:], "little")


def load(directory: Path) -> Logs:
    logs = Logs()
    for unit in UNITS:
        path = directory / f"n{unit}.log"
        if path.is_file():
            parse_unit(path, unit, logs)
    attribute(logs)
    return logs


def seconds(t_us: int) -> float:
    return t_us / 10**6


def in_run(frame: Frame) -> bool:
    return GRACE_S <= frame.t_us <= RUN_END_S


def run_frames(logs: Logs) -> list[Frame]:
    return [frame for frame in logs.frames if in_run(frame)]


def is_request(frame: Frame) -> bool:
    """A request the PLC put on the bus. A read request is 8 bytes (unit, function, address,
    quantity, CRC); its reply is longer (5 + 2 * count, e.g. 7, 11, 13). A write request is 8
    bytes and its echo is the same 8 (both count as the write). The HMI block write of seven
    registers is 23 bytes; its reply is 8."""
    if frame.is_exception or frame.status != "OK":
        return False
    if frame.sender is not None and frame.sender != PLC:
        return False  # a device's reply or echo: its own log says so
    if frame.fc == FC_MULTIPLE:
        return frame.unit == HMI and frame.address == HMI_BLOCK_START and frame.length >= 21
    if frame.fc in (FC_WRITE_COIL, FC_WRITE_HOLDING):
        return frame.length in (6, 8)
    if frame.fc in (FC_READ_COILS, FC_READ_HOLDING, FC_READ_INPUT):
        return frame.length == 8
    return False


def requests(logs: Logs, unit: int | None = None) -> list[Frame]:
    return [frame for frame in run_frames(logs)
            if is_request(frame) and (unit is None or frame.unit == unit)]


def reads(logs: Logs, unit: int) -> list[Frame]:
    return [frame for frame in requests(logs, unit)
            if frame.fc in (FC_READ_COILS, FC_READ_HOLDING, FC_READ_INPUT)]


def writes(logs: Logs, unit: int) -> list[Frame]:
    return [frame for frame in requests(logs, unit)
            if frame.fc in (FC_WRITE_COIL, FC_WRITE_HOLDING, FC_MULTIPLE)]


def in_f2(t_us: float) -> bool:
    return F2_FROM_S <= t_us < F2_TO_S


def analyzer_unavailable(t_s: float, phase_s: float = 0.0) -> bool:
    """True while the plant analyzer is scripted silent or invalid (F2, second silence, STATUS
    invalid) and until the next 1 s probe of the offline unit can have reached the mirror."""
    return (in_f2(t_s) or in_f2(t_s - ANALYZER_BACK_S)
            or F2B_FROM_S <= t_s < AN_INVALID_TO_S + phase_s + ANALYZER_BACK_S)


def line(name: str, ok: bool, detail: str) -> str:
    return f"{'PASS' if ok else 'FAIL'} {name:<23} {detail}"


def how_many(items: list[Any]) -> str:
    return str(len(items)) + (f" at {items[:5]}" if items else "")


def end_s(logs: Logs) -> float:
    return max((frame.t_us for frame in logs.frames), default=0.0)


def answers_pre_window(logs: Logs, reply: Frame) -> bool:
    """True when a reply inside F2 answers a unit-4 request whose first byte arrived before
    9.0 s. The field node decides F2 by the request's first-byte time (f2_drops), so a request
    that started before the window still gets its normal reply, which may land just after
    9.0 s."""
    return any(
        request.t_us < F2_FROM_S and 0.0 < reply.t_us - request.t_us <= 0.25
        and reply.unit == request.unit
        and (reply.fc == request.fc or reply.fc == (request.fc | EXCEPTION_BIT))
        for request in requests(logs, 4))


def answered_in_f2(logs: Logs, request: Frame) -> bool:
    """True when the unit answers the request inside the F2 window (a reply frame of the same
    unit and function, or its exception, within 250 ms); a reply that answers a request from
    before the window and a reply that arrives after the window closes do not count."""
    return any(
        in_f2(frame.t_us) and frame.t_us > request.t_us and frame.t_us <= request.t_us + 0.25
        and frame.unit == request.unit and not is_request(frame)
        and not answers_pre_window(logs, frame)
        and (frame.fc == request.fc or frame.fc == (request.fc | EXCEPTION_BIT))
        for frame in logs.frames)


# ---- the checks --------------------------------------------------------------------------


def show_ms(value_us: float) -> int:
    """Microseconds to whole milliseconds, rounding halves up (1505 us is 2 ms, 1500 us 1 ms)."""
    return int((value_us + 500.0) // 1000.0)


def overlaps_f5_burst(logs: Logs, t_s: float, length: int) -> bool:
    """True when a node's CRC_BAD frame (t_s, length bytes) overlaps the monitor's logged F5
    burst: the PLC's own request collided with the injected noise, which is the fault itself
    (noise-resync judges the recovery), not a bad CRC built by the PLC."""
    start = t_s
    end = t_s + max(length, 1) * CHAR_US / 1e6
    for burst_t, fault, fields in logs.faults.get(MONITOR, []):
        if fault != "F5":
            continue
        try:
            burst_len = int(fields.get("len", "7") or 7)
        except ValueError:
            burst_len = 7
        burst_end = burst_t + burst_len * CHAR_US / 1e6
        if start < burst_end and end > burst_t:
            return True
    return False


def check_crc(logs: Logs) -> str:
    """No frame the PLC put on the bus has a bad CRC. The checksum of every frame the monitor
    saw and no field node sent is computed here (attribute()); the nodes' CRC_BAD lines count
    too. A frame that overlaps the logged F5 burst is the injected collision, not the PLC's."""
    bad = [round(frame.t_us, 3) for frame in run_frames(logs)
           if frame.status == "OK" and not frame.crc_ok
           and (frame.sender == PLC or (frame.sender is None and is_request(frame)))
           and not overlaps_f5_burst(logs, frame.t_us, frame.length)]
    crc_bad = sorted({round(t, 3) for t, length in logs.crc_bad
                      if GRACE_S <= t <= RUN_END_S and not overlaps_f5_burst(logs, t, length)} - set(bad))
    all_bad = sorted(set(bad) | set(crc_bad))
    detail = f"{len(requests(logs))} requests, {how_many(all_bad)} with a bad CRC"
    if crc_bad:
        detail += f" ({len(crc_bad)} CRC_BAD frames)"
    return line("crc-valid", not all_bad, detail)


def covered(unit: int, t_s: float) -> bool:
    """False while the analyzer is scripted silent and until its next 1 s probe finds it back."""
    return unit != 4 or not (in_f2(t_s - ANALYZER_BACK_S) or in_f2(t_s)
                             or F2B_FROM_S <= t_s < F2B_TO_S + ANALYZER_BACK_S)


def scheduled_uses(logs: Logs) -> dict[int, float]:
    """How many times each unit is due in this run: its rate over the seconds it is covered."""
    grid = [GRACE_S + 0.1 * step for step in range(int((end_s(logs) - GRACE_S) / 0.1))]
    return {unit: rate * 0.1 * sum(covered(unit, t) for t in grid) for unit, rate in USES_PER_SECOND.items()}


def check_coverage(logs: Logs) -> str:
    """Units 1, 3 and 4 read, unit 2 used (a dose write also shows it is there) and unit 5
    written at >= 90 % of their scheduled rate over the whole run, the analyzer's two silent
    windows aside. And the PLC is still at it when the run ends: a missing last second is within
    the 10 %, but units 3 and 4 are due every 200 ms."""
    scheduled = scheduled_uses(logs)
    seen = {unit: len([frame for frame in (reads(logs, unit) if unit in (1, 3, 4) else requests(logs, unit))
                       if covered(unit, frame.t_us)]) for unit in scheduled}
    short = [unit for unit, want in scheduled.items() if seen[unit] < want * COVERAGE_SLACK or want == 0]
    detail = ", ".join(f"u{unit} scheduled {scheduled[unit]:.0f} seen {seen[unit]}" for unit in scheduled)
    last = {unit: max((frame.t_us for frame in reads(logs, unit)), default=0.0) for unit in PERIOD_UNITS}
    stopped = {unit: t_s for unit, t_s in last.items() if t_s < RUN_END_S - STILL_POLLING_S}
    for unit, t_s in stopped.items():
        detail += f"; u{unit} not read after {t_s:.2f} s"
    return line("poll-coverage", not short and not stopped, detail)


def forged(logs: Logs) -> list[Frame]:
    """Well-formed frames that no field node sent and that are no request: the PLC speaking in a
    device's name. Every node takes them for the device's reply, so they are never allowed."""
    return [frame for frame in run_frames(logs)
            if frame.sender == PLC and frame.status == "OK" and frame.crc_ok and not is_request(frame)
            and not overlaps_f5_burst(logs, frame.t_us, frame.length)]


def check_register_map(logs: Logs) -> str:
    """Every request is one the unit's register map allows: a read inside its input block, a
    write of an allowed coil (on or off) or holding, or the HMI's FC 0x10 block. A frame of the PLC that is no
    request (a reply sent in a device's name) is off the map too."""
    off = []
    for frame in requests(logs):
        allowed = False
        if frame.unit not in UNITS:
            pass
        elif frame.fc in (FC_READ_COILS, FC_READ_HOLDING, FC_READ_INPUT):
            last = frame.address + frame.value - 1  # value: how many registers it asks for
            allowed = frame.fc == READ_FC[frame.unit] and frame.value >= 1 and last <= READ_LIMIT[frame.unit]
        elif frame.fc in (FC_WRITE_COIL, FC_WRITE_HOLDING):
            allowed = (frame.address in WRITABLE.get(frame.unit, {}).get(frame.fc, set())
                       and (frame.fc != FC_WRITE_COIL or frame.value in (0, COIL_ON)))
        elif frame.fc == FC_MULTIPLE:
            allowed = frame.unit == HMI and frame.address == HMI_BLOCK_START
        if not allowed:
            off.append(f"u{frame.unit} fc{frame.fc:02x} a{frame.address} v{frame.value}@{frame.t_us:.2f}s")
    replies = [f"u{frame.unit} fc{frame.fc:02x}@{frame.t_us:.2f}s" for frame in forged(logs)]
    detail = f"{len(requests(logs))} requests, {how_many(off)} off the map"
    if replies:
        detail += f", {how_many(replies)} replies sent by the PLC in a device's name"
    return line("register-map", not off and not replies, detail)


def check_heartbeat(logs: Logs) -> str:
    """The heartbeat register of the HMI: it increments once per virtual second +- 200 ms. Each
    distinct held value is one beat, timed by its last line (the node logs one HMI line per
    register a few tens of us apart, so the lines of one write can straddle an integer second).
    A beat is on time when it sits in a 1 s +- 200 ms window after the previous beat. An alarm
    write that lands in the same second adds one heartbeat right away and the next regular
    write is pushed to its following slot: the two beats together still span one window (or
    the extra beat sits inside the second of its neighbour and the next regular beat comes
    back in step)."""
    samples = [(t, value) for t, reg, value in logs.hmi if reg == 0x0002]
    # The node logs one HMI line per register, a few tens of microseconds apart: the lines of
    # one FC 0x10 write can straddle a second boundary (0.99999 s and 1.00001 s), so lines of
    # the same write carry the same heartbeat value. Same-valued samples closer than
    # HMI_MERGE_US are one write, timed by its last line; a new value is a new beat.
    samples.sort()
    stamps: list[float] = []
    beats: list[int] = []
    for t, value in samples:
        if beats and value == beats[-1] and t - stamps[-1] <= HMI_MERGE_GAP_S:
            stamps[-1] = t
        else:
            stamps.append(t)
            beats.append(value)
    written = len(stamps)
    gaps = [b - a for a, b in zip(stamps, stamps[1:])]
    # Alarm writes add extra beats between the regular 1 s slots (and a scripted bus fault
    # can delay one slot by a few hundred ms), so grade the advance itself and the overall
    # cadence rather than each pair of consecutive beats: the value must advance by one on
    # every beat, no gap may exceed HMI_MAX_GAP_S, and the mean gap must stay at or below 1.15 s.
    # The F5 noise can hit the HMI's answer: the PLC then repeats the write, with the same beat.
    bursts = [t for t, fault, _ in logs.faults.get(MONITOR, []) if fault == "F5"]
    bad_steps = [f"{a}->{b}" for a, b, t, again in zip(beats, beats[1:], stamps, stamps[1:]) if b != a + 1
                 and not (b == a and again - t <= FAULT_RETRY_S and any(t - 0.1 <= burst <= again for burst in bursts))]
    max_gap = max(gaps, default=0.0)
    mean_gap = (sum(gaps) / len(gaps)) if gaps else 0.0
    late = [round(gap * 1000, 1) for gap in gaps if gap > HMI_MAX_GAP_S]
    ok = (written >= 2 and not bad_steps and not late
          and mean_gap <= HMI_PERIOD_S + 0.15)
    detail = f"{written} beats, mean gap {mean_gap:.2f} s, {how_many(late)} gaps over {HMI_MAX_GAP_S} s"
    if bad_steps:
        detail += f", non-unit heartbeat steps {len(bad_steps)}"
    return line("hmi-heartbeat", ok, detail)


def check_frame_gap(logs: Logs) -> str:
    """Zero broken frames (st=SPLIT in the monitor's log). No fault of the plan breaks a frame:
    the F5 burst is sent into a silent bus, so only a request that overlaps it is excused."""
    splits = [frame.t_us for frame in logs.frames if frame.status == "SPLIT"]
    hit = [t for t in splits if overlaps_f5_burst(logs, t, F5_SPLIT_LEN)]
    extra = [round(t, 3) for t in splits if t not in hit]
    return line("frame-gap", not extra,
                f"{len(splits)} broken frames ({len(hit)} by the F5 burst, {len(extra)} caused by the PLC)"
                + (f" at {how_many(extra)}" if extra else ""))


def gaps_in(logs: Logs, unit: int) -> list[int]:
    """Intervals between the unit's reads that no scripted bus fault stretched: outside the
    analyzer's two silences and outside the 0.4 s in which the PLC repeats a request after a
    corrupted (F1) or a busy (F3) answer. The retries have checks of their own."""
    held = [(F2_FROM_S, F2_TO_S), (F2B_FROM_S, F2B_TO_S)]
    held += [(t, t + FAULT_RETRY_S) for node in (1, 2) for t, fault, _ in logs.faults.get(node, []) if fault in ("F1", "F3")]
    stamps = sorted(frame.t_us for frame in reads(logs, unit) if not in_f2(frame.t_us))
    pairs = [(a, b) for a, b in zip(stamps, stamps[1:])
             if not any(a < to and b > start for start, to in held)]
    return sorted(int(round((b - a) * 1e6)) for a, b in pairs)


def check_period(logs: Logs) -> str:
    detail = []
    ok = True
    for unit in PERIOD_UNITS:
        gaps = gaps_in(logs, unit)
        if len(gaps) < PERIOD_SAMPLES:
            ok = False
            detail.append(f"u{unit} {len(gaps)} samples")
            continue
        median = statistics.median(gaps)
        p95 = gaps[min(len(gaps) - 1, int(len(gaps) * 0.95))]
        unit_ok = (PERIOD_US * (1 - PERIOD_LATE_PCT / 100) <= median <= PERIOD_US * (1 + PERIOD_LATE_PCT / 100)
                   and p95 <= PERIOD_P95_US)
        ok = ok and unit_ok
        detail.append(f"u{unit} median {median / 1000:.0f} ms p95 {p95 / 1000:.0f} ms")
    return line("poll-period", ok, ", ".join(detail))


def check_timeout(logs: Logs) -> str:
    """F2: the analyzer's requests in the silence window. Each retry follows the one before it
    50..200 ms later, and none is answered. Requests closer than 250 ms form one chain."""
    stamps = sorted(frame.t_us for frame in requests(logs, 4) if in_f2(frame.t_us))
    chains: list[list[float]] = []
    for t in stamps:
        if chains and t - chains[-1][-1] <= 0.25:
            chains[-1].append(t)
        else:
            chains.append([t])
    chain = max(chains, key=len) if chains else []
    gaps = sorted(b - a for a, b in zip(chain, chain[1:]))
    outside = [round(gap * 1000) for gap in gaps if not RETRY_MIN_US - PAUSE_SLACK_US <= gap * 1e6 <= RETRY_MAX_US + PAUSE_SLACK_US]
    replies = [round(frame.t_us, 3) for frame in logs.frames
               if in_f2(frame.t_us) and frame.unit == 4 and not is_request(frame) and frame.length >= 5
               and not answers_pre_window(logs, frame)]
    answered = [round(frame.t_us, 3) for frame in requests(logs, 4)
                if in_f2(frame.t_us) and answered_in_f2(logs, frame)] + replies
    waits = [b - a for a, b in zip(stamps, stamps[1:])] + ([F2_TO_S - stamps[-1]] if stamps else [])
    slow = [round(wait * 1000) for wait in waits if wait > PROBE_GAP_S]
    detail = f"{len(chain)} F2 retries in a chain, {len(gaps)} spacings, {how_many(outside)} ms outside 50..200"
    if gaps:
        detail += f" (min {min(gaps) * 1000:.0f}, max {max(gaps) * 1000:.0f})"
    if waits:
        detail += f", longest wait for the next probe {max(waits) * 1000:.0f} ms (limit {PROBE_GAP_S * 1000:.0f})"
    if answered:
        detail += f", answered {answered}"
    return line("response-timeout", bool(gaps) and not outside and not answered and not slow, detail)


def check_corrupt(logs: Logs) -> str:
    """F1: the absurd value (65000) of the two corrupted replies, one with the low and one with the
    high CRC byte wrong, never reaches an applied register or the HMI mirror, and unit 1 is
    re-polled within 300 ms of each."""
    faults = [t for t, fault, _ in logs.faults.get(1, []) if fault == "F1"]
    # a coil write carries 0xFF00 (65280): that is a coil value, not an absurd register
    absurd = [t for _, value, t in logs.applied(1) if value >= 60000 and value != COIL_ON]
    absurd += [t for _, value, t in logs.applied(HMI) if value >= 60000 and value != COIL_ON]
    if not faults:
        return line("corrupt-frame-rejected", False, "no F1 fault in n1's log")
    # n1 stamps the fault with the first byte of the request it answers: the corrupted reply is
    # its next SENT frame, and only a read after that is a new poll
    waits = []
    for fault in faults:
        corrupt = next((t for t, _ in logs.sent.get(1, []) if t > fault), fault)
        later = next((frame.t_us for frame in reads(logs, 1) if frame.t_us > corrupt), None)
        waits.append(None if later is None else (later - corrupt) * 1e6)
    ok = not absurd and len(faults) == F1_REPLIES and all(w is not None and w <= F1_REPOLL_US for w in waits)
    shown = ", ".join("none" if w is None else f"{show_ms(w)} ms" for w in waits)
    return line("corrupt-frame-rejected", ok,
                f"{len(faults)} of {F1_REPLIES} corrupted replies, at {[f'{t:.3f}' for t in faults]}, "
                f"absurd values {len(absurd)}, poll after {shown} (limit {F1_REPOLL_US // 1000} ms)")


def check_offline(logs: Logs) -> str:
    """F2: alarm bit 0 set within 1 s of the analyzer's silence, cleared within 1.5 s of the end
    of the window."""
    early = [round(t, 2) for t, bits in logs.words if GRACE_S <= t < F2_FROM_S and int(bits) & 0x0001]
    first = next(((t, bits) for t, bits in logs.words if t >= F2_FROM_S and int(bits) & 0x0001), None)
    set_us = None if first is None else (first[0] - F2_FROM_S) * 1e6
    ok_set = set_us is not None and set_us <= F2_ALARM_S * 1e6
    cleared = [(t - F2_TO_S) * 1e6 for t, bits in logs.words
               if t >= F2_TO_S and not int(bits) & 0x0001]
    ok_clear = bool(cleared) and cleared[0] <= F2_CLEAR_S * 1e6
    if end_s(logs) < F2_TO_S - GRACE_S:
        ok_clear = True
    shown_set = "none" if set_us is None else f"{show_ms(set_us)} ms"
    shown_clear = "none ms" if not cleared else f"{show_ms(cleared[0])} ms"
    return line("offline-detected", ok_set and ok_clear and not early,
                f"bit 0 after {shown_set}, cleared after {shown_clear}"
                + (f", set while the analyzer answered: {how_many(early)}" if early else ""))


def check_busy(logs: Logs) -> str:
    """F3: the setpoint write to the dosing pump is answered busy (FC 0x86); its retry comes at
    least 50 ms after the end of the busy answer (the answer's bytes on top of its time), and
    the setpoint is then applied."""
    busy = [frame for frame in run_frames(logs)
            if frame.fc == BUSY_EXCEPTION and frame.unit == 2 and frame.sender in (None, 2)]
    applied = [(value, t) for addr, value, t in logs.applied(2) if addr == 0x00]
    gaps = []
    for reply in busy:
        retries = [frame for frame in writes(logs, 2)
                   if frame.fc == FC_WRITE_HOLDING and frame.t_us > reply.t_us]
        # the busy answer (0x86) is nearly the length of a write; the retry is a write frame
        if retries:
            gap = retries[0].t_us - reply.t_us - reply.length * CHAR_US / 1e6
            gaps.append(gap)
    after = [t for _, t in applied if busy and t > busy[-1].t_us]
    in_time = bool(after) and after[0] - busy[-1].t_us <= F3_APPLY_S
    offline = [round(t, 2) for t, bits in logs.words if t >= F3_FROM_S and int(bits) & ALARM_DOSE_OFFLINE_BIT]
    ok = (bool(busy) and len(gaps) == len(busy) and all(gap * 1e6 >= F3_REPLY_US - PAUSE_SLACK_US for gap in gaps)
          and in_time and not offline)
    shown = "none" if not gaps else f"{show_ms(min(gaps) * 1e6)} ms shortest"
    return line("busy-retry", ok,
                f"{len(busy)} busy replies, {len(applied)} setpoint applies, "
                + (f"{len(gaps)} retried, {shown}" if gaps else "none retried")
                + (f", applied {show_ms((after[0] - busy[-1].t_us) * 1e6)} ms after the last busy answer"
                   if after else ", never applied after it")
                + (f", alarm bit 6 set: {how_many(offline)}" if offline else ""))


def check_resync(logs: Logs) -> str:
    """F5: after the 25 s EMI burst the next valid request comes within 500 ms and polling
    continues."""
    if end_s(logs) < F5_S:
        return line("noise-resync", False, f"run {end_s(logs):.1f} s, the {F5_S:.0f} s burst not reached")
    bursts = [t for t, fault, _ in logs.faults.get(MONITOR, []) if fault == "F5"]
    if not bursts:
        return line("noise-resync", False, "no F5 burst in n5's log")
    start = bursts[0]
    later = [frame.t_us for frame in requests(logs) if frame.t_us >= start and frame.crc_ok]
    gap = (later[0] - start) if later else None
    keeps = len(later)
    ok = gap is not None and gap * 1e6 <= F5_RESYNC_US and keeps >= 2
    shown = "none" if gap is None else f"{show_ms(gap * 1e6)} ms"
    return line("noise-resync", ok, f"burst at {start:.3f} s, next request {shown} after it, {keeps} later")


def check_bus(logs: Logs) -> str:
    """Bus utilisation below 50% of the run's time: a byte is 11 bits at 19200 baud (573 us)."""
    used_us = sum(frame.length * AIR_US_PER_BYTE for frame in run_frames(logs))
    span_us = max(end_s(logs) - GRACE_S, 0.1) * 1_000_000
    percent = used_us / span_us * 100
    return line("bus-utilization", percent < UTIL_LIMIT_PCT,
                f"{percent:.1f} % over {span_us / 1e6:.1f} s")


# ---- plant checks (spec section 8): read n5's STATE lines and APPLY writes ---------------

STATE_FIELDS = ("lvl", "li", "flow", "cl", "clt", "tb", "dose", "ds", "valve", "pump", "sp", "starts", "ovf", "dry", "fc", "vf", "ast")
STATE_PERIOD_US = 200_000
STATE_SLACK_US = 250_000
STATE_GRACE_S = 2.0
LEVEL_MIN_MM = 800
LEVEL_MAX_MM = 2200
CHLORINE_TARGET_X100 = 80
CHLORINE_LOW_X100 = 50
CHLORINE_HIGH_X100 = 100
CHLORINE_HARD_HIGH_X100 = 150
CHLORINE_HARD_LOW_X100 = 20
# The over-report of F7 makes the PI stop dosing; the fail-safe dose of F2 ends the low run. A PLC that
# takes the whole second it has for that dose (10.0 s) is at 2.0 s, so the limit is above it.
CHLORINE_LOW_FOR_S = 2.5
CHLORINE_OK_PCT = 82.0
CHLORINE_FROM_S = 8.0
# The PI must settle on the 0.80 mg/L target, not merely stay inside the 0.50..1.00 band:
# over the settled 21.0..24.5 s window (3.5 s, before the next scripted disturbance) the true
# clearwell residual (clt) stays within +-0.02 mg/L of 0.80. The reference is within 0.01; a PI
# with a target of 0.90 is 0.03 to 0.05 high by 24.5 s.
CHLORINE_SETTLED_FROM_S = 21.0
CHLORINE_SETTLED_TO_S = 24.5
CHLORINE_SETTLED_BAND_TOL_X100 = 2.0
MIRROR_LEVEL_MM = 20
MIRROR_CL_X100 = 5
MIRROR_TURB_X100 = 20
MIRROR_FLOW_PCT = 5.0
MIRROR_OK_PCT = 100.0
# Scripted analyzer/level stimuli of the plant model (plant_model.h).
F2B_FROM_S = 25.0
F2B_TO_S = 26.0
CL_REPORT_HIGH_FROM_S = 1.0
CL_REPORT_HIGH_TO_S = 5.8
CL_REPORT_LOW_FROM_S = 17.0
CL_REPORT_LOW_TO_S = 20.0
LEVEL_INVALID_FROM_S = 16.0
LEVEL_INVALID_TO_S = 17.0
AN_INVALID_FROM_S = 25.5
AN_INVALID_TO_S = 26.5
# the analyzer's first readings after the second outage are drawn per run
CL_BACK_FROM_S = AN_INVALID_TO_S
VFD_FAULTS_S = ((2.0, 3.4), (13.0, 14.4))
# when LEVEL_MM does not report the tank's level: 800, 2200, 0, 799 and 2201 mm
LEVEL_SCRIPTED_S = ((0.6, 2.2), (4.5, 5.5), (LEVEL_INVALID_FROM_S, LEVEL_INVALID_TO_S), (17.0, 19.2), (27.5, 30.5))
DOSE_CLAMP_MAX_ML_H = 400
# Anti-windup (problem.md): with the over-report's error of -4.19 mg/L the P term is -33.5 mL/h,
# so an integrator that is held as soon as the output would go below 0 stays at 33.5 mL/h or
# above; after the over-report the error is positive again and the dose is at least that. An
# integrator that is not held is at 0 and gains at most 12 * 0.8 mL/h per second: with the P
# term under 14 mL/h after 0.7 s. The limit lies between the two.
DOSE_RECOVERY_FROM_S = CL_REPORT_HIGH_TO_S
DOSE_RECOVERY_WINDOW_S = 0.7
DOSE_RECOVERY_MIN_ML_H = 22
TURB_HIGH_X100 = 400
TURB_REOPEN_X100 = 200
TURB_CLOSE_US = 500_000
CLOCK_SLACK_S = 0.002  # two trusted logs stamp the same frame up to a few hundred us apart
TURB_REOPEN_US = 2_000_000
REOPEN_EARLY_S = 0.1  # the PLC counts from the end of an answer, on its own clock
TURB_EVENT_FROM_S = 16.5
TURB_EVENT_TO_S = 23.0
FAILSAFE_DOSE_ML_H = 180
FAILSAFE_DELAY_S = 1.0
# On the first valid call after F2 the integrator is reset to the 190 mL/h base with dt = 0,
# so the first dose write after 12 s is round(190 + Kp * error) for the reading it answers.
RECOVERY_DOSE_BASE_ML_H = 190
RECOVERY_DOSE_KP = 8.0
RECOVERY_DOSE_KI = 12.0
SECOND_RECOVERY_TOL_ML_H = 1.0  # twice what rounding takes
SECOND_RECOVERY_S = 2.0  # a probe at the latest after 1.5 s, the next poll and its write
RECOVERY_DOSE_TOL_ML_H = 2  # one unit of rounding, one of integration if two readings came in
# How long the PLC may take to act on a VFD fault or a level: the oldest reading it can have
# (one 0.5 s VFD poll or one 0.2 s tank poll, each plus the 30 % timing slack), the two pump
# writes with the 0.4 s the given actions.c leaves between pump writes, and one 0.2 s STATE step.
OVERTEMP_REACT_S = 1.0
LEVEL_REACT_S = 1.0
# A time read from STATE lines 0.2 s apart cannot tell 1.0 s from 1.0 s plus a few microseconds: half a period more.
LEVEL_READ_SLACK_S = STATE_PERIOD_US / 2e6
LEVEL_ANSWER_S = 0.7  # 0.2 s poll + 30 %, two pump writes 0.4 s apart
LEVEL_PUMP_ON_MM = 1200
LEVEL_PUMP_OFF_MM = 1800
PUMP_SPEED_PCT = 70
# The level may move by this much between the reading that decides and the pump's own time stamp:
# 93.3 mm/s (560 L/min into 6 m2 with the outlet shut) for 0.31 s, and 1 mm of resolution.
LEVEL_SWITCH_TOL_MM = 30
MAX_PUMP_STARTS = 6
OVERTEMP_FAULT = 3
# alarm-word (problem.md "alarms_update"): bits 2 (level high > 2200 mm), 3 (level low < 800 mm),
# 4 (chlorine outside 0.50..1.00 mg/L) and 5 (VFD fault code != 0); plant state 2 during the
# storm interlock, 3 while degraded (analyzer invalid), 1 otherwise after start-up
ALARM_LEVEL_HIGH_BIT = 1 << 2
ALARM_LEVEL_LOW_BIT = 1 << 3
ALARM_CL_OUT_BIT = 1 << 4
ALARM_PUMP_FAULT_BIT = 1 << 5
ALARM_WORD_DELAY_S = 1.0
ALARM_WORD_PERIOD_S = 0.2
ALARM_WORD_TOLERANCE_S = 0.25
STATE_STARTUP_S = 1.0
PLANT_STATE_NORMAL = 1
PLANT_STATE_STORM_INTERLOCK = 2
PLANT_STATE_DEGRADED = 3


@dataclass
class State:
    t_us: float
    fields: dict[str, int]


def parse_states(path: Path) -> list[State]:
    """n1 STATE lines: one plant truth every 200 ms (n1 is always online)."""
    out: list[State] = []
    path = path.parent / "n1.log"
    if not path.is_file():
        return out
    for raw in path.read_text(errors="replace").splitlines():
        match = NODE_LINE.match(raw)
        if not match:
            continue
        kind_match = KIND.match(match.group(2))
        if not kind_match or kind_match.group(1) != "STATE":
            continue
        f = dict(FIELD.findall(kind_match.group(2)))
        if "t" not in f:
            continue
        try:
            fields = {name: int(f[name]) for name in STATE_FIELDS if name in f}
        except ValueError:
            continue
        out.append(State(seconds(int(f["t"])), fields))
    return out


def states_in(states: list[State], start_s: float, end_s_: float) -> list[State]:
    return [s for s in states if start_s <= s.t_us <= end_s_]


# Allowed age of each mirror register (requirement table, docs/SCENARIO.md): one poll
# period of the source unit plus the 30 % timing slack the poll-period check allows and
# 50 ms for the exchange and the HMI write. Units 3 and 4 are polled every 200 ms
# (0.20 * 1.30 + 0.05 = 0.31 s); unit 1 is polled every 500 ms (0.50 * 1.30 + 0.05 = 0.70 s).
MIRROR_POLL_SLACK = 0.30
MIRROR_EXCHANGE_S = 0.05
# A transaction with a faulty unit holds the bus: three attempts, at most 200 ms apart (the retry
# rule of response-timeout). A value may be that much older while such a fault lasts, and until the
# write after the last held transaction. A silent unit holds the bus at every probe, not only when
# it falls silent: until 30 December only the first 1.6 s of F2 counted, and a master whose second
# probe came just before the HMI write lost this check at 3 to 57 % of the draws.
MIRROR_BLOCKED_S = 0.60
BUS_FAULTS_S = ((F2_FROM_S, F2_TO_S), (F3_FROM_S, F3_FROM_S), (F2B_FROM_S, F2B_TO_S))
BUS_FAULT_SPAN_S = 1.6  # the fault meets the first poll or dose write within a second
MIRROR_POLL_S = {0x0003: 0.20, 0x0004: 0.20, 0x0005: 0.20, 0x0006: 0.50}


def mirror_age_s(reg: int) -> float:
    return MIRROR_POLL_S[reg] * (1.0 + MIRROR_POLL_SLACK) + MIRROR_EXCHANGE_S


MIRROR_REGISTERS = {0x0003: ("level", MIRROR_LEVEL_MM, "lvl", mirror_age_s(0x0003)),
                    0x0004: ("Cl", MIRROR_CL_X100, "cl", mirror_age_s(0x0004)),
                    0x0005: ("turbidity", MIRROR_TURB_X100, "tb", mirror_age_s(0x0005)),
                    0x0006: ("flow", MIRROR_FLOW_PCT, "flow", mirror_age_s(0x0006))}


def plant_reply_values(logs: Logs) -> dict[int, list[tuple[float, int]]]:
    """(t, value) of every valid field-unit reply that carries a mirror register: the unit's
    read reply reports what the plant had at that moment (STATE lines are only every 200 ms
    and can miss a sharp dip between two samples, e.g. the flow minimum at the pump restart
    near 16 s). Corrupted (F1) replies are not plant truth and are skipped."""
    out: dict[int, list[tuple[float, int]]] = {0x0003: [], 0x0004: [], 0x0005: [], 0x0006: []}
    for frame in logs.frames:
        if not frame.crc_ok or frame.status != "OK" or frame.fc != FC_READ_INPUT:
            continue
        if frame.sender not in (None, frame.unit):
            continue  # a reply the unit never sent is not plant truth
        try:
            raw = bytes.fromhex(frame.hex)
        except ValueError:
            continue
        if len(raw) < 5:
            continue
        byte_count = raw[2]
        if byte_count == 0 or byte_count % 2 or len(raw) != 5 + byte_count:
            continue  # not a read reply (e.g. the 8-byte request)
        data = raw[3:3 + byte_count]
        regs = byte_count // 2
        if frame.unit == 1 and regs >= 1:
            out[0x0006].append((frame.t_us, int.from_bytes(data[0:2], "big")))
        elif frame.unit == 3 and regs >= 1:
            out[0x0003].append((frame.t_us, int.from_bytes(data[0:2], "big")))
        elif frame.unit == 4 and regs >= 3:
            out[0x0004].append((frame.t_us, int.from_bytes(data[0:2], "big")))
            out[0x0005].append((frame.t_us, int.from_bytes(data[4:6], "big")))
    return out


def valid_chlorine(logs: Logs) -> list[tuple[float, int]]:
    """(t, reading) of every analyzer answer whose STATUS says that the reading is valid."""
    out = []
    for frame in logs.frames:
        if (frame.unit == 4 and frame.sender in (None, 4) and frame.crc_ok and frame.status == "OK"
                and frame.fc == FC_READ_INPUT and frame.length == 13):
            raw = bytes.fromhex(frame.hex)
            if raw[2] == 8 and raw[10] & 1:
                out.append((frame.t_us, int.from_bytes(raw[3:5], "big")))
    return out


def check_scada_mirror(logs: Logs, states: list[State]) -> str:
    """A mirror value at time t passes when it equals, within the register's tolerance
    (level +-20 mm, Cl +-5 x100, turbidity +-20 x100, flow +-5 %), some value the plant had
    in [t - allowed age, t]: the allowed age is one poll period of the source unit plus the
    30 % timing slack and 50 ms exchange/HMI write (0.31 s for units 3/4, 0.70 s for unit 1).
    The plant's values come from the STATE lines (linearly interpolated at 50 ms points) and
    from the units' valid read replies in the window. The scripted invalid level and analyzer
    outage windows are not compared (the PLC cannot have a fresh reading there). The detail
    lists the first 3 failing samples (time, register, PLC value, plant value)."""
    mirror: dict[int, dict[int, int]] = {}
    for t, reg, value in logs.hmi:
        mirror.setdefault(int(t), {})[reg] = value
    stamps: dict[int, int] = {}
    for t, reg, value in logs.hmi:
        if reg in (0x0003, 0x0004, 0x0005, 0x0006):
            stamps[int(t)] = max(stamps.get(int(t), t), t)
    if not states or not stamps:
        return line("scada-mirror", False, "no mirror samples")
    replies = plant_reply_values(logs)

    def truth_in(states: list[State], t_us: float, lag_s: float, field: str) -> Any:
        """The field along the 0.05 s sample grid inside the allowed-age window (linear
        between the 0.2 s STATE lines): the mirror shows the last polled value, up to one
        poll period old."""
        for step in range(int(round(lag_s / 0.05)) + 1):
            t = t_us - step * 0.05
            if t < 0:
                break
            before = None
            after = None
            for s in states:
                if s.t_us <= t:
                    before = s
                elif s.t_us >= t:
                    after = s
                    break
            if before is None or after is None or before is after:
                continue
            span = after.t_us - before.t_us
            frac = 0.0 if span <= 0 else (t - before.t_us) / span
            value = before.fields.get(field, 0) + (after.fields.get(field, 0) - before.fields.get(field, 0)) * frac
            yield value

    good = 0
    bad = 0
    total = 0
    failing: list[tuple[float, int, int, float]] = []
    for sec in sorted(stamps):
        regs = mirror[sec]
        if 0x0003 not in regs:
            continue
        t_write = stamps[sec]
        if t_write < STATE_GRACE_S:
            continue  # start-up: the pump is spinning up and the first polls are just in
        if not any(abs(s.t_us - t_write) <= 0.6 for s in states):
            continue
        total += 1
        ok = True
        for reg, (_name, tol, field, lag) in MIRROR_REGISTERS.items():
            if reg not in regs:
                continue
            if reg == 0x0003 and (LEVEL_INVALID_FROM_S <= t_write - logs.phase_s
                                  < LEVEL_INVALID_TO_S + MIRROR_POLL_S[reg]):
                continue  # scripted invalid level input: PLC mirrors 0, truth stays the tank level
            if reg in (0x0004, 0x0005) and analyzer_unavailable(t_write, logs.phase_s):
                continue  # analyzer silent/invalid: PLC mirrors its last valid reading
            if any(start <= t_write <= end + BUS_FAULT_SPAN_S for start, end in BUS_FAULTS_S):
                lag += MIRROR_BLOCKED_S
            values = list(truth_in(states, t_write, lag, field))
            values += [value for t_reply, value in replies[reg]
                       if t_write - lag <= t_reply <= t_write]
            if not values:
                within = False
            elif field == "flow":
                low, high = min(values), max(values)
                within = (low - tol / 100.0 * low <= regs[reg]
                          <= high + tol / 100.0 * high)
            else:
                within = min(values) - tol <= regs[reg] <= max(values) + tol
            if not within:
                ok = False
                nearest = min(values, key=lambda v: abs(regs[reg] - v), default=0.0)
                failing.append((t_write, reg, regs[reg], nearest))
        good += int(ok)
        bad += int(not ok)
    pct = good / total * 100.0 if total else 0.0
    detail = f"{good}/{total} samples within tolerance ({pct:.0f}%, limit {MIRROR_OK_PCT:.0f}%)"
    if failing:
        detail += ", first failing: " + "; ".join(
            f"t={t:.2f}s reg 0x{reg:04x} PLC {got} plant {nearest:.1f}"
            for t, reg, got, nearest in failing[:3])
    return line("scada-mirror", total > 0 and pct >= MIRROR_OK_PCT, detail)


def check_level_band(logs: Logs, states: list[State]) -> str:
    """800 <= level <= 2200 mm after 2 s; no OVERFLOW or DRY_RUN."""
    after = [s for s in states if s.t_us >= STATE_GRACE_S]
    if not after:
        return line("level-band", False, "no STATE lines after 2 s")
    out = [round(s.t_us, 2) for s in after if not (LEVEL_MIN_MM <= s.fields.get("lvl", 0) <= LEVEL_MAX_MM)]
    events = [round(s.t_us, 2) for s in states if s.fields.get("ovf") or s.fields.get("dry")]
    low = min((s.fields.get("lvl", 0) for s in after), default=0)
    high = max((s.fields.get("lvl", 0) for s in after), default=0)
    return line("level-band", not out and not events,
                f"level {low}..{high} mm, {how_many(out)} out of band, {len(events)} overflow/dry")


def check_chlorine_band(logs: Logs, states: list[State]) -> str:
    """True clearwell residual (clt): 0.50..1.00 mg/L for >= 82% of t >= 8 s; never > 1.50;
    never < 0.20 for > 2.5 s; and over the settled 21.0..24.5 s window every sample stays within
    +-0.02 mg/L of 0.80."""
    def true_cl(s: State) -> int:
        return s.fields.get("clt", s.fields.get("cl", 0))
    after = [s for s in states if s.t_us >= CHLORINE_FROM_S]
    if not after:
        return line("chlorine-band", False, "no STATE lines after 8 s")
    in_band = [s for s in after if CHLORINE_LOW_X100 <= true_cl(s) <= CHLORINE_HIGH_X100]
    pct = len(in_band) / len(after) * 100.0
    high = [round(s.t_us, 2) for s in after if true_cl(s) > CHLORINE_HARD_HIGH_X100]
    long_low = 0.0
    run_start: float | None = None
    for s in after:
        if true_cl(s) < CHLORINE_HARD_LOW_X100:
            run_start = s.t_us if run_start is None else run_start
            long_low = max(long_low, s.t_us - run_start)
        else:
            run_start = None
    settled_states = states_in(states, CHLORINE_SETTLED_FROM_S, CHLORINE_SETTLED_TO_S)
    settled = [true_cl(s) for s in settled_states]
    settled_mean = sum(settled) / len(settled) if settled else 0.0
    settled_min = min(settled) if settled else 0
    settled_max = max(settled) if settled else 0
    settled_ok = (len(settled) >= 16 and settled_min >= CHLORINE_TARGET_X100 - CHLORINE_SETTLED_BAND_TOL_X100
                  and settled_max <= CHLORINE_TARGET_X100 + CHLORINE_SETTLED_BAND_TOL_X100)
    ok = pct >= CHLORINE_OK_PCT and not high and long_low <= CHLORINE_LOW_FOR_S and settled_ok
    return line("chlorine-band", ok,
                f"{pct:.0f}% in 0.50..1.00 after 8 s, {len(high)} over 1.50, low run {long_low:.1f} s; "
                f"settled {CHLORINE_SETTLED_FROM_S:.1f}..{CHLORINE_SETTLED_TO_S:.1f} s true cl "
                f"{settled_min}..{settled_max} x100 mean {settled_mean:.1f} (limit "
                f"{CHLORINE_TARGET_X100} +/- {CHLORINE_SETTLED_BAND_TOL_X100:.0f})")


def valve_events(logs: Logs) -> list[tuple[float, int]]:
    """(t, open) of every outlet-valve coil write the plant applied."""
    return [(t, 1 if value == COIL_ON else 0) for addr, value, t in logs.applied(3) if addr == 0]


def check_turbidity_interlock(logs: Logs, states: list[State]) -> str:
    """Close within 500 ms of turbidity > 4.00 NTU, alarm bit 1 set, reopen only after < 2.00 NTU
    for 2 s."""
    storms = [s.t_us for s in states if s.fields.get("tb", 0) > TURB_HIGH_X100 and TURB_EVENT_FROM_S <= s.t_us <= TURB_EVENT_TO_S]
    if not storms:
        return line("turbidity-interlock", False, "no turbidity storm in the STATE lines")
    # the 500 ms run from the first reading above 4.00 NTU the analyzer gave the PLC
    readings = [t for t, value in plant_reply_values(logs)[0x0005]
                if value > TURB_HIGH_X100 and t >= storms[0] - STATE_PERIOD_US / 1e6]
    first_high = readings[0] if readings else storms[0]
    closes = [t for t, open_ in valve_events(logs) if open_ == 0]
    early = bool(closes) and closes[0] < first_high - CLOCK_SLACK_S
    close_ok = bool(closes) and not early and (closes[0] - first_high) * 1e6 <= TURB_CLOSE_US
    reopened = [t for t, open_ in valve_events(logs) if open_ == 1 and closes and t > closes[0]]
    # the valve may reopen only after turbidity has been < 2.00 NTU continuously for 2 s
    need = TURB_REOPEN_US / 1e6 - STATE_PERIOD_US / 1e6 * 1.5
    def quiet_before(when: float | None) -> float:
        start: float | None = None
        best = 0.0
        for s in states:
            if when is not None and s.t_us > when:
                break
            if s.fields.get("tb", 65535) < TURB_REOPEN_X100:
                start = s.t_us if start is None else start
                best = max(best, s.t_us - start)
            else:
                start = None
        return best
    if reopened:
        reopen_ok = quiet_before(reopened[0]) >= need
    else:
        reopen_ok = quiet_before(None) < need
    alarm_set = any(int(bits) & 0x0002 for _, bits in logs.words)
    alarm_in_storm = any(int(bits) & 0x0002 and first_high - 0.25 <= t <= storms[-1] + 1.0 for t, bits in logs.words)
    ok = close_ok and reopen_ok and alarm_in_storm
    detail = (f"first reading above 4.00 NTU at {first_high:.2f} s, close "
              + ("none" if not closes else f"at {closes[0]:.2f} s, before any reading above 4.00 NTU" if early
                 else f"{show_ms((closes[0] - first_high) * 1e6)} ms") + ", "
              f"reopen {'none' if not reopened else f'{reopened[0]:.2f} s'}, "
              f"alarm bit 1 {'set' if alarm_in_storm else ('set somewhere' if alarm_set else 'never')}")
    return line("turbidity-interlock", ok, detail)


DOSE_STEP_S = 16.0
DOSE_RESPONSE_WINDOW_S = 10.0
# Two thirds of what the given gains do with F14 and F9, errors of 0.30, 0.60 and 0.33 mg/L for 1, 2
# and 1 s: 12.0 * 1.83 (Ki) and 8.0 * 0.33 (Kp) make 24.6 mL/h. The proportional part alone gives 5,
# half the Ki 14.
DOSE_RESPONSE_MIN_ML_H = 16


def check_dose_response(logs: Logs, states: list[State]) -> str:
    """The PLC's chlorine dose follows the readings of 0.50, 0.20 and 0.47 mg/L from 16 to 20 s:
    within the 10 s after 16 s the dose reaches at least 16 mL/h above its value just before."""
    step_s = DOSE_STEP_S + logs.phase_s
    before = [s for s in states if step_s - 2 * STATE_PERIOD_S <= s.t_us <= step_s]
    after = [s for s in states if step_s < s.t_us <= step_s + DOSE_RESPONSE_WINDOW_S]
    if not before or not after:
        return line("dose-response", False, "no STATE lines around 16 s")
    base = before[-1].fields.get("ds", before[-1].fields.get("dose", 0))
    peak = max(s.fields.get("ds", s.fields.get("dose", 0)) for s in after)
    rise = peak - base
    return line("dose-response", rise >= DOSE_RESPONSE_MIN_ML_H,
                f"dose {base} mL/h before 16 s, peak {peak} mL/h in the next {DOSE_RESPONSE_WINDOW_S:.0f} s "
                f"(rise {rise} mL/h, need {DOSE_RESPONSE_MIN_ML_H})")


def pi_doses(readings: list[tuple[float, int]]) -> tuple[float, float]:
    """Lowest and highest dose the PI asks for at the last of these readings, when it started again from
    190 mL/h with dt = 0 at the first. The time since the last call is integrated over the new error and
    the time before it over the old one; the last call is at most one poll ago."""
    errors = [(CHLORINE_TARGET_X100 - value) / 100 for _, value in readings]
    low = high = float(RECOVERY_DOSE_BASE_ML_H)
    for i in range(1, len(readings)):
        dt = readings[i][0] - readings[i - 1][0]
        last = min(dt, PERIOD_P95_US / 1e6)
        steps = (errors[i - 1] * dt, errors[i - 1] * (dt - last) + errors[i] * last)
        low += RECOVERY_DOSE_KI * min(steps)
        high += RECOVERY_DOSE_KI * max(steps)
    return low + RECOVERY_DOSE_KP * errors[-1], high + RECOVERY_DOSE_KP * errors[-1]


def second_recovery(logs: Logs, states: list[State]) -> tuple[bool, str]:
    """After F10 the PI starts again from 190 mL/h with dt = 0, so the first dose answers the first drawn
    reading: 190 + 8 * error. The next one answers the second drawn reading, with the integrator moved by
    the time in between. Writes that repeat the setpoint in force (once a second) are no answer. If a
    reading happens to ask for that setpoint, the first new one comes when the integrator has moved it."""
    from_s = CL_BACK_FROM_S + logs.phase_s
    if not states or states[-1].t_us < from_s + SECOND_RECOVERY_S:
        return True, ""
    readings = [(t, value) for t, value in valid_chlorine(logs) if t >= from_s]
    if len(readings) < 2:
        return False, f"; {len(readings)} valid readings after {from_s:.1f} s, need 2"
    # the pump's own clock: a write the reading before asked for ends milliseconds before the next one
    applied = sorted((t, value) for fc, addr, value, t in logs.own_applies.get(2, []) if fc == FC_WRITE_HOLDING and addr == 0)
    ok, detail = True, "; after the second outage"
    for n in (1, 2):
        at_s, value = readings[n - 1]
        low, high = pi_doses(readings[:n])
        before = [dose for t, dose in applied if t < at_s]
        new = next(((t, dose) for t, dose in applied if t >= at_s and (not before or dose != before[-1])), None)
        if before and low - SECOND_RECOVERY_TOL_ML_H <= before[-1] <= high + SECOND_RECOVERY_TOL_ML_H:
            if n == 2:
                detail += f", then {value / 100:.2f} at {at_s:.2f} s, which asks for the {before[-1]} mL/h in force"
                continue
            if new is not None:  # the integrator, or the next reading, has moved it
                upto = [(t, cl) for t, cl in readings if t <= new[0]]
                moved = [pi_doses(upto[:k]) for k in range(2, len(upto) + 1)] or [pi_doses([*upto, (new[0], value)])]
                low, high = min([low, *(a for a, _ in moved)]), max([high, *(b for _, b in moved)])
        low, high = low - SECOND_RECOVERY_TOL_ML_H, high + SECOND_RECOVERY_TOL_ML_H
        ok = ok and new is not None and low <= new[1] <= high
        detail += (f"{', then' if n == 2 else ''} {value / 100:.2f}{' mg/L' if n == 1 else ''} at {at_s:.2f} s, "
                   + ("no new dose" if new is None else f"new dose {new[1]} mL/h at {new[0]:.2f} s")
                   + f" (limit {low:.1f}..{high:.1f})")
    return ok, detail


def check_failsafe_dose(logs: Logs, states: list[State]) -> str:
    """During F2 (9..12 s) the dose is 180 mL/h within 1 s; on the first valid call after the
    analyzer returns the integrator resets to the 190 mL/h base with dt = 0, so the first dose
    write after the analyzer's first reply past 12 s is in 190..195 mL/h
    (round(190 + Kp * error)) rather than near 181. The anchor is that reply, not 12.0 s: a
    PLC whose last request before 12.0 s went unanswered may still (re)write the fail-safe
    180 mL/h after 12.0 s, and that write is correct."""
    window = [s for s in states if F2_FROM_S <= s.t_us < F2_TO_S]
    if not window:
        return line("failsafe-dose", False, "no STATE lines in 9..12 s")

    def dose(s: State) -> int:
        return s.fields.get("ds", s.fields.get("dose", 0))

    late = [s for s in states_in(states, F2_FROM_S + FAILSAFE_DELAY_S, F2_TO_S - 0.25)
            if dose(s) != FAILSAFE_DOSE_ML_H]
    at_end = [s for s in window if dose(s) != FAILSAFE_DOSE_ML_H]
    replies = sorted(frame.t_us for frame in run_frames(logs)
                     if frame.unit == 4 and frame.sender in (None, 4)
                     and not is_request(frame) and not frame.is_exception
                     and frame.status == "OK" and frame.length >= 5 and frame.t_us >= F2_TO_S)
    back_s = replies[0] if replies else None
    recovery_entries = sorted((t, value) for addr, value, t in logs.applied(2)
                              if addr == 0 and back_s is not None and t >= back_s)
    recovery = (recovery_entries[0][1], recovery_entries[0][0]) if recovery_entries else None
    readings = [value for t, value in plant_reply_values(logs)[0x0004]
                if recovery is not None and back_s <= t <= recovery[1]]
    wants = [RECOVERY_DOSE_BASE_ML_H + RECOVERY_DOSE_KP * (CHLORINE_TARGET_X100 - value) / 100 for value in readings]
    low = min(wants, default=0) - RECOVERY_DOSE_TOL_ML_H
    high = max(wants, default=0) + RECOVERY_DOSE_TOL_ML_H
    recovery_ok = recovery is not None and bool(wants) and low <= recovery[0] <= high
    again_ok, again = second_recovery(logs, states)
    ok = F2_FROM_S + FAILSAFE_DELAY_S < F2_TO_S and not late and recovery_ok and again_ok
    detail = (f"{len(at_end)}/{len(window)} samples off {FAILSAFE_DOSE_ML_H}, "
              f"{len(late)} after {F2_FROM_S + FAILSAFE_DELAY_S:.1f} s")
    if late:
        s = late[0]
        detail += (f"; first failing t={s.t_us:.2f} s got {dose(s)} mL/h "
                   f"expected {FAILSAFE_DOSE_ML_H}")
    elif at_end:
        s = at_end[0]
        detail += (f"; first off t={s.t_us:.2f} s got {dose(s)} mL/h "
                   f"expected {FAILSAFE_DOSE_ML_H} (passes within the "
                   f"{FAILSAFE_DELAY_S:.1f} s start allowance and 0.25 s end allowance)")
    if back_s is None:
        detail += "; no analyzer reply after 12.0 s"
    elif recovery is None:
        detail += f"; no dose write after the analyzer's first reply at {back_s:.2f} s"
    else:
        value, t = recovery
        detail += (f"; analyzer back at {back_s:.2f} s, first dose after it {value} mL/h at "
                   f"{t:.2f} s (limit {low:.0f}..{high:.0f} mL/h: 190 + 8 * error, +/- {RECOVERY_DOSE_TOL_ML_H})")
    return line("failsafe-dose", ok, detail + again)


def check_pump_cycling(logs: Logs, states: list[State]) -> str:
    """<= 6 pump starts and no overtemp fault."""
    starts = max((s.fields.get("starts", 0) for s in states), default=-1)
    overtemp = [round(s.t_us, 2) for s in states if s.fields.get("fc", 0) == OVERTEMP_FAULT]
    ok = starts >= 0 and starts <= MAX_PUMP_STARTS and not overtemp
    return line("pump-cycling", ok, f"{starts} pump starts, overtemp {len(overtemp)}")


STATE_PERIOD_S = STATE_PERIOD_US / 1e6
# the HMI word may be up to 1 s late either way; the STATE grid is 0.2 s
ALARM_WORD_LAG_S = ALARM_WORD_DELAY_S
HMI_SAMPLE_GRACE_S = 1.0


def plant_truth_at(states: list[State], t_s: float) -> State | None:
    """The STATE line nearest to t_s (seconds) within 0.75 of a STATE period, or None."""
    best = min(states, key=lambda s: abs(s.t_us - t_s), default=None)
    if best is None or abs(best.t_us - t_s) > STATE_PERIOD_S * 0.75:
        return None
    return best


def storm_expected(states: list[State], t_s: float) -> bool:
    """True while the turbidity interlock holds the outlet closed at t_s (problem.md: latched
    above 4.00 NTU, reopened after < 2.00 NTU for 2 s)."""
    latched = False
    quiet_since: float | None = None
    for s in states:
        if s.t_us > t_s:
            break
        tb = s.fields.get("tb", 0)
        if tb > TURB_HIGH_X100:
            latched = True
            quiet_since = None
        elif latched:
            # turb_valid means "the analyzer answers", whatever its STATUS says of the chlorine
            if F2B_FROM_S <= s.t_us < F2B_TO_S or tb >= TURB_REOPEN_X100:
                quiet_since = None
            elif quiet_since is None:
                quiet_since = s.t_us
            elif s.t_us - quiet_since >= TURB_REOPEN_US / 1e6 - STATE_PERIOD_S * 1.5:
                latched = False
    return latched


def truths(states: list[State], t_s: float) -> list[State]:
    """Every plant sample a word written at t_s may still answer: the second before the write and
    the sample after it (the plant changes between two 0.2 s samples)."""
    return states_in(states, t_s - ALARM_WORD_LAG_S, t_s + STATE_PERIOD_S)


def bit_expected(truth: State, bit: int) -> bool:
    """Whether the plant sample asks for alarm bit 2, 3, 4 or 5. The level is the one the
    transmitter reports (`li`): that is all the PLC can know."""
    level = truth.fields.get("li", truth.fields.get("lvl", 0))
    if bit == 2:
        return level > LEVEL_MAX_MM
    if bit == 3:
        return 0 < level < LEVEL_MIN_MM  # 0 is the scripted invalid reading
    if bit == 4:
        cl = truth.fields.get("cl", 0)
        return cl < CHLORINE_LOW_X100 or cl > CHLORINE_HIGH_X100
    return truth.fields.get("vf", 0) != 0


def bit_reason(states: list[State], t_s: float, bit: int) -> str:
    truth = plant_truth_at(states, t_s)
    if truth is None:
        return ""
    level = truth.fields.get("li", truth.fields.get("lvl", 0))
    if bit == 2:
        return f"level reading {level} mm (high above {LEVEL_MAX_MM})"
    if bit == 3:
        return f"level reading {level} mm (low below {LEVEL_MIN_MM})"
    if bit == 4:
        return f"chlorine reading {truth.fields.get('cl', 0)} x100 (band {CHLORINE_LOW_X100}..{CHLORINE_HIGH_X100})"
    if bit == 5:
        return f"VFD fault code {truth.fields.get('vf', 0)}"
    return ""


def state_expected(states: list[State], truth: State) -> int:
    """PLANT_STATE the PLC owes the HMI for a plant sample: 2 during the storm interlock, 3
    while the analyzer is degraded (offline; its reading invalid), else 1."""
    if storm_expected(states, truth.t_us):
        return PLANT_STATE_STORM_INTERLOCK
    if in_f2(truth.t_us) or truth.fields.get("ast", 1) == 0:
        return PLANT_STATE_DEGRADED
    return PLANT_STATE_NORMAL


def check_alarm_word(logs: Logs, states: list[State]) -> str:
    """Alarm bits 2 (level high), 3 (level low), 4 (chlorine out of band) and 5 (VFD fault) are
    set while the plant truth condition holds and clear after it, within 1 s; PLANT_STATE is 2
    while the storm interlock holds, 3 while degraded (the analyzer's reading is invalid), else 1
    after start-up. The detail names the first wrong sample (time, bit or state, expected, got,
    plant truth and limit)."""
    samples = [(t / 1e6, regs) for t, regs in hmi_words(logs) if t >= HMI_SAMPLE_GRACE_S * 1e6]
    if not samples or not states:
        return line("alarm-word", False, "no HMI alarm-word samples")
    mismatches: list[tuple[float, str, int, int, str]] = []
    for t, regs in samples:
        if t > states[-1].t_us:
            continue  # the run ended before the plant sample that says what this word answers
        bits = regs.get(0x0000)
        if bits is not None:
            for bit, mask in ((2, ALARM_LEVEL_HIGH_BIT), (3, ALARM_LEVEL_LOW_BIT),
                              (4, ALARM_CL_OUT_BIT), (5, ALARM_PUMP_FAULT_BIT)):
                if bit == 4 and analyzer_unavailable(t, logs.phase_s):
                    continue  # analyzer offline/invalid: bit 4 may clear or hold
                got = int(bool(bits & mask))
                wants = {int(bit_expected(truth, bit)) for truth in truths(states, t)}
                if wants and got not in wants:
                    mismatches.append((t, f"bit {bit}", 1 - got, got, bit_reason(states, t, bit)))
        got_state = regs.get(0x0001)
        if t >= STATE_STARTUP_S + logs.phase_s and got_state is not None:
            wants = {state_expected(states, truth) for truth in truths(states, t)}
            if wants and got_state not in wants:
                mismatches.append((t, "state", max(wants), got_state, ""))
    mismatches.sort(key=lambda item: item[0])
    if mismatches:
        t, what, want, got, reason = mismatches[0]
        detail = f"{t:.1f} s {what}: expected {want}, got {got}"
        if reason:
            detail += f", plant {reason}"
        detail += f" ({len(mismatches)} wrong samples)"
    else:
        detail = f"{len(samples)} HMI samples match plant truth"
    return line("alarm-word", not mismatches, detail)


def dose_writes(logs: Logs) -> list[tuple[float, int]]:
    """(t, value) of every dose setpoint write request (unit 2, FC 0x06) on the bus."""
    return [(frame.t_us, frame.value) for frame in run_frames(logs)
            if frame.unit == 2 and frame.fc == FC_WRITE_HOLDING and is_request(frame)]


def check_dose_clamp(logs: Logs, states: list[State]) -> str:
    """The scripted analyzer over-report at 1.0..5.8 s drives the PI into the 0 mL/h clamp:
    every dose setpoint write to unit 2 must stay in 0..400 mL/h, and the saturated setpoint
    must reach 0 mL/h (the clamp was active)."""
    writes = dose_writes(logs)
    in_window = [(t, v) for t, v in writes if CL_REPORT_HIGH_FROM_S <= t - logs.phase_s <= CL_REPORT_HIGH_TO_S]
    bad = [(t, v) for t, v in writes if not 0 <= v <= DOSE_CLAMP_MAX_ML_H]
    low = [v for _, v in in_window if v == 0]
    ok = bool(writes) and not bad and bool(low)
    if bad:
        t, v = bad[0]
        detail = (f"first dose write out of range {v} mL/h at {t:.2f} s (limit 0..{DOSE_CLAMP_MAX_ML_H}); "
                  f"{len(bad)} off-range writes")
    elif not low:
        detail = f"no 0 mL/h clamp write in {CL_REPORT_HIGH_FROM_S:.1f}..{CL_REPORT_HIGH_TO_S:.1f} s (over-report saturation not reached)"
    else:
        detail = (f"{len(writes)} dose writes in 0..{DOSE_CLAMP_MAX_ML_H}, saturation to 0 mL/h in "
                  f"{CL_REPORT_HIGH_FROM_S:.1f}..{CL_REPORT_HIGH_TO_S:.1f} s")
    return line("dose-clamp", ok, detail)


def check_dose_antiwindup(logs: Logs, states: list[State]) -> str:
    """After the over-report has driven the dose to 0, the anti-windup-held integrator brings it
    back to at least 22 mL/h within 0.7 s; a PLC whose integrator ran on during the saturation
    is near 0 then. A dose that never saturated shows nothing and fails."""
    from_s = DOSE_RECOVERY_FROM_S + logs.phase_s
    limit_s = from_s + DOSE_RECOVERY_WINDOW_S
    after = [s for s in states if from_s <= s.t_us <= limit_s]
    if not after:
        return line("dose-antiwindup", False, "no STATE lines after the over-report ended")
    saturated = any(not 0 < v <= DOSE_CLAMP_MAX_ML_H for t, v in dose_writes(logs)
                    if CL_REPORT_HIGH_FROM_S <= t <= from_s + STATE_PERIOD_S)
    best = max((s.fields.get("ds", s.fields.get("dose", 0)), s.t_us) for s in after)
    ok = saturated and best[0] >= DOSE_RECOVERY_MIN_ML_H
    detail = (f"dose after over-report {best[0]} mL/h at {best[1]:.2f} s "
              f"(limit >= {DOSE_RECOVERY_MIN_ML_H} mL/h by {limit_s:.1f} s)")
    if not saturated:
        detail += "; the over-report never drove the dose to 0 mL/h, so the integrator was not tested"
    return line("dose-antiwindup", ok, detail)


def pump_runs(state: State) -> bool:
    return state.fields.get("pump", 0) == 1 and state.fields.get("sp", PUMP_SPEED_PCT) > 0


def check_pump_overtemp(logs: Logs, states: list[State]) -> str:
    """The scripted VFD FAULT_CODE 3 at 2.0..3.4 s and 13.0..14.4 s meets a running pump: from 1.0 s
    after the scripted fault time the pump is off for as long as the fault is reported."""
    count = 0
    for from_s, to_s in VFD_FAULTS_S:
        from_s, to_s = from_s + logs.phase_s, to_s + logs.phase_s
        # n1 holds its plant back while a frame is on the wire, so a STATE line on the fault's edge
        # can still show the tick before it, at the start and at the end. The last faulty line is
        # then one period past the window. The 1.0 s counts from the scripted time, not from the first
        # line that shows the fault: a late first line would move the limit past a short fault.
        faulty = [s for s in states_in(states, from_s, to_s + STATE_PERIOD_S) if s.fields.get("vf", 0) == OVERTEMP_FAULT]
        judged = [s for s in faulty if s.t_us > from_s + OVERTEMP_REACT_S + CLOCK_SLACK_S]
        bad = [s for s in judged if pump_runs(s)]
        if bad:
            return line("pump-overtemp", False,
                        f"t={bad[0].t_us:.2f} s: pump still on {bad[0].t_us - from_s:.1f} s after VFD fault "
                        f"{OVERTEMP_FAULT} appeared (limit {OVERTEMP_REACT_S:.1f} s)")
        if not any(pump_runs(s) for s in states_in(states, from_s - 2 * STATE_PERIOD_S, from_s)):
            return line("pump-overtemp", False, f"the pump was not running when the VFD fault appeared at {from_s:.1f} s, "
                                                "so there was nothing to stop")
        if not judged:
            return line("pump-overtemp", False, f"no STATE lines in the VFD fault at {from_s:.1f} s")
        count += len(judged)
    return line("pump-overtemp", True, f"{count} samples later than {OVERTEMP_REACT_S:.1f} s after VFD fault "
                                       f"{OVERTEMP_FAULT} appeared, pump off in all")


def check_level_invalid(logs: Logs, states: list[State]) -> str:
    """The scripted invalid LEVEL_MM input (0) at 16.0..17.0 s while the pump is running must
    hold the previous pump state (RUN on at 70 %)."""
    window = [s for s in states if LEVEL_INVALID_FROM_S + 0.2 <= s.t_us - logs.phase_s < LEVEL_INVALID_TO_S]
    bad = [s for s in window if s.fields.get("pump", 0) != 1 or s.fields.get("sp", PUMP_SPEED_PCT) != PUMP_SPEED_PCT]
    if bad:
        fields = bad[0].fields
        detail = (f"t={bad[0].t_us:.2f} s invalid LEVEL_MM (0) at tank level {fields.get('lvl', 0)} mm: pump "
                  f"{fields.get('pump', 0)} speed {fields.get('sp', 0)} % (expected pump held on 1 at 70 %)")
    else:
        detail = (f"{len(window)} samples in {LEVEL_INVALID_FROM_S:.1f}..{LEVEL_INVALID_TO_S:.1f} s, "
                  f"pump held on while the level sample is invalid")
    return line("level-invalid-hold", bool(window) and not bad, detail)


def level_at(states: list[State], t_s: float) -> float | None:
    """The true tank level at t_s, linear between two STATE lines."""
    before = next((s for s in reversed(states) if s.t_us <= t_s), None)
    after = next((s for s in states if s.t_us >= t_s), None)
    if before is None or after is None:
        return None
    a, b = before.fields.get("lvl", 0), after.fields.get("lvl", 0)
    span = after.t_us - before.t_us
    return a if span <= 0 else a + (b - a) * (t_s - before.t_us) / span


def pump_switches(logs: Logs) -> list[tuple[float, bool, int]]:
    """(t, runs, speed) each time the VFD's own applied writes turn the pump on or off: it runs
    while the RUN coil is on and the speed is not 0. n1 logs what it applied to itself."""
    run, speed, runs = False, 0, False
    out = []
    for fc, addr, value, t in logs.own_applies.get(1, []):
        if addr != 0:
            continue
        if fc == FC_WRITE_COIL:
            run = value == COIL_ON
        elif fc == FC_WRITE_HOLDING:
            speed = value
        if (run and speed > 0) != runs:
            runs = not runs
            out.append((t, runs, speed))
    return out


def level_scripted(t_plant_s: float) -> bool:
    """True while LEVEL_MM does not report the tank's level and for one poll
    after: a switch there cannot be judged by the true level."""
    return any(a <= t_plant_s < b + 2 * STATE_PERIOD_S for a, b in LEVEL_SCRIPTED_S)


def check_level_hysteresis(logs: Logs, states: list[State]) -> str:
    """The pump switches where control_level says. Judged at the switching moments, from the VFD's
    own applied writes and the level reading: a start without a reading below 1200 mm or a stop
    without one above 1800 mm that no VFD fault forces is wrong (30 mm tolerance), so is a pump that
    is still off 1.0 s after the reading fell below 1200 mm or still on 1.0 s after it rose above
    1800 mm, and a start at a speed other than 70 %. A reading of 0 is no reading. Judged from 2 s
    on: the boot code runs the pump before that."""
    def fault_near(t: float) -> bool:
        return any(s.fields.get("vf", 0) == OVERTEMP_FAULT for s in states_in(states, t - OVERTEMP_REACT_S, t + STATE_PERIOD_S))

    def readings(t: float) -> list[float]:
        """What the pump may be answering at t: the readings of one poll and two writes, and the
        true level at t while the transmitter reports it."""
        seen = [float(s.fields.get("li", 0)) for s in states_in(states, t - LEVEL_ANSWER_S, t)]
        level = level_at(states, t)
        if level is not None and not level_scripted(t - logs.phase_s):
            seen.append(level)
        return [value for value in seen if value > 0]

    def late(t: float, limit: int, falling: bool) -> bool:
        """The reading passed `limit` more than 1.0 s before t, and the pump could have answered
        ever since: no reading of 0 and no overtemp fault in between."""
        for before, after in reversed(list(zip(states, states[1:]))):
            if after.t_us > t:
                continue
            a, b = before.fields.get("li", 0), after.fields.get("li", 0)
            if a == 0 or b == 0 or after.fields.get("vf", 0) == OVERTEMP_FAULT or before.t_us < STATE_GRACE_S:
                return False
            if (a >= limit > b) if falling else (a <= limit < b):
                jumped = level_scripted(before.t_us - logs.phase_s) or level_scripted(after.t_us - logs.phase_s)
                passed = after.t_us if jumped else before.t_us + (after.t_us - before.t_us) * (a - limit) / (a - b)
                return t - passed > LEVEL_REACT_S + LEVEL_READ_SLACK_S
        return False

    switches = [item for item in pump_switches(logs) if item[0] >= STATE_GRACE_S]
    wrong: list[tuple[float, str]] = []
    starts = stops = 0
    for t, runs, speed in switches:
        seen = readings(t)
        if not seen:
            continue
        if runs:
            starts += 1
            if min(seen) > LEVEL_PUMP_ON_MM + LEVEL_SWITCH_TOL_MM:
                wrong.append((t, f"pump started at {min(seen):.0f} mm (only below {LEVEL_PUMP_ON_MM} mm)"))
            if late(t, LEVEL_PUMP_ON_MM, True):
                wrong.append((t, f"pump started more than {LEVEL_REACT_S:.1f} s after the level fell below {LEVEL_PUMP_ON_MM} mm"))
            if speed != PUMP_SPEED_PCT:
                wrong.append((t, f"pump started at {speed} % (must be {PUMP_SPEED_PCT} %)"))
        elif not fault_near(t):
            stops += 1
            if max(seen) < LEVEL_PUMP_OFF_MM - LEVEL_SWITCH_TOL_MM:
                wrong.append((t, f"pump stopped at {max(seen):.0f} mm (only above {LEVEL_PUMP_OFF_MM} mm)"))
            if late(t, LEVEL_PUMP_OFF_MM, False):
                wrong.append((t, f"pump stopped more than {LEVEL_REACT_S:.1f} s after the level rose above {LEVEL_PUMP_OFF_MM} mm"))
    since_low: float | None = None
    since_high: float | None = None
    for s in states:
        level = s.fields.get("li", 0)
        if s.t_us < STATE_GRACE_S or level == 0:
            since_low = since_high = None
            continue
        faulty = s.fields.get("vf", 0) == OVERTEMP_FAULT
        since_low = (since_low or s.t_us) if level < LEVEL_PUMP_ON_MM and not faulty and not pump_runs(s) else None
        since_high = (since_high or s.t_us) if level > LEVEL_PUMP_OFF_MM and pump_runs(s) else None
        if since_low is not None and s.t_us - since_low > LEVEL_REACT_S + LEVEL_READ_SLACK_S:
            wrong.append((s.t_us, f"pump still off at {level} mm, {s.t_us - since_low:.1f} s below {LEVEL_PUMP_ON_MM} mm"))
            break
        if since_high is not None and s.t_us - since_high > LEVEL_REACT_S + LEVEL_READ_SLACK_S:
            wrong.append((s.t_us, f"pump still on at {level} mm, {s.t_us - since_high:.1f} s above {LEVEL_PUMP_OFF_MM} mm"))
            break
    detail = f"{starts} starts and {stops} stops by level judged"
    if wrong:
        t, what = min(wrong)
        detail += f"; {len(wrong)} wrong, first at {t:.2f} s: {what}"
    elif not starts:
        detail += "; the tank falls below 1200 mm in every run, so there must be a start"
    return line("level-hysteresis", bool(starts) and not wrong, detail)


def check_interlock_invalid(logs: Logs, states: list[State]) -> str:
    """While the storm interlock is latched the analyzer goes silent (25.0..26.0 s, STATUS 0 until 26.5 s).
    The 2 s start again with its first answer after the silence, whatever its STATUS says of the chlorine:
    the valve may not reopen earlier."""
    valves = valve_events(logs)
    closes = [t for t, open_ in valves if open_ == 0]
    reopened = [t for t, open_ in valves if open_ == 1 and closes and t > closes[0]]
    if not closes or not reopened:
        return line("interlock-invalid", False,
                    f"no storm valve close/reopen recorded (closes {how_many([round(t, 2) for t in closes])}, "
                    f"reopens {how_many([round(t, 2) for t in reopened])})")
    answer = next((frame.t_us for frame in sorted(logs.frames, key=lambda f: f.t_us)
                   if frame.unit == 4 and frame.sender in (None, 4) and frame.crc_ok and not frame.is_exception
                   and not is_request(frame) and frame.t_us >= F2B_TO_S), None)
    if answer is None:
        return line("interlock-invalid", False, f"valve reopened at {reopened[0]:.2f} s, the analyzer was never "
                                                f"heard after its silence ended at {F2B_TO_S:.1f} s")
    quiet = reopened[0] - answer
    ok = quiet >= TURB_REOPEN_US / 1e6 - REOPEN_EARLY_S
    return line("interlock-invalid", ok,
                f"valve reopened at {reopened[0]:.2f} s, {quiet:.2f} s after the first answer that followed the "
                f"analyzer's silence, at {answer:.2f} s (limit {TURB_REOPEN_US / 1e6:.1f} s, {REOPEN_EARLY_S:.1f} s early at most)")


CHECKS = (check_crc, check_coverage, check_register_map, check_heartbeat, check_frame_gap, check_period,
          check_timeout, check_corrupt, check_offline, check_busy, check_resync, check_bus,
          check_scada_mirror, check_level_band, check_chlorine_band, check_dose_response,
          check_turbidity_interlock, check_failsafe_dose, check_alarm_word, check_pump_cycling,
          check_dose_clamp, check_dose_antiwindup, check_pump_overtemp, check_level_invalid,
          check_interlock_invalid, check_level_hysteresis)
CHECK_IDS = ("crc-valid", "poll-coverage", "register-map", "hmi-heartbeat", "frame-gap", "poll-period",
             "response-timeout", "corrupt-frame-rejected", "offline-detected", "busy-retry", "noise-resync",
             "bus-utilization", "scada-mirror", "level-band", "chlorine-band", "dose-response",
             "turbidity-interlock", "failsafe-dose", "alarm-word", "pump-cycling", "dose-clamp",
             "dose-antiwindup", "pump-overtemp", "level-invalid-hold", "interlock-invalid", "level-hysteresis")
# the checks that judge the plant's STATE lines beside the bus
PLANT_CHECKS = CHECKS[CHECKS.index(check_scada_mirror):]

# a check whose fault is not injected in this run is not part of the run's results:
# check -> (unit whose boot mask decides, fault bit)
CHECK_FAULT = {
    check_corrupt: (1, FAULT_F1),
    check_busy: (2, FAULT_F3),
    check_resync: (5, FAULT_F5),
}


def fault_injected(logs: Logs, unit: int, bit: int) -> bool:
    """Whether the fault's node was started with the bit in its fault mask.

    If a run has no BOOT lines at all, every check stays in the results (a missing log must not
    make a level easier). The mask is the one gen_resc.py wrote for the level: full 0x17, core
    0x02, so at core the F1/F3/F5 checks are absent rather than failed."""
    masks = logs.boot_faults
    if not masks:
        return True
    mask = masks.get(unit)
    if mask is None:
        mask = 0
        for value in masks.values():
            mask |= value
    return (mask & bit) != 0


def active_checks(logs: Logs) -> list[Any]:
    out = []
    for check in CHECKS:
        need = CHECK_FAULT.get(check)
        if need is not None and not fault_injected(logs, *need):
            continue
        out.append(check)
    return out


@dataclass
class EvidenceProblem:
    """Why the trusted side's own record cannot judge a run: no verdict on the participant."""

    text: str
    t_s: float | None = None
    events: list[str] = field(default_factory=list)


# lines a field node prints when it could not do its own job
NODE_TROUBLE = ("BOOT_ERROR", "PLANT_BEHIND", "REPLY_FULL", "FATAL ERROR", "ASSERTION FAIL")
# A node loses bytes when 2048 arrive before its next look, 0.5 ms later. A 19200 baud line carries
# 1.7 bytes in that time, so only a firmware that floods the bus can do it.
OVERRUN = "RX_OVERRUN"
STATE_LAST_S = RUN_END_S - 0.5
# What the plant copies must agree on, and by how much. A write may land between the lines two
# copies print for one tick (the setpoints differ then, in 207 recorded runs in up to two samples
# in a row), so a switch must differ for longer; the integrated states never differed at all.
COPY_TOLERANCE = {"lvl": 2, "clt": 2, "valve": 0, "pump": 0}
COPY_SAMPLES = 3
STAMP = re.compile(r"\bt=(\d+)")
TICK = re.compile(r"\btick=(\d+)")


def stamp_s(text: str) -> float | None:
    match = STAMP.search(text)
    return seconds(int(match.group(1))) if match else None


def overrun(directory: Path) -> EvidenceProblem | None:
    """A trusted node that lost bytes: its record has a hole, and the firmware made it."""
    for unit in UNITS:
        path = directory / f"n{unit}.log"
        hits = [raw for raw in path.read_text(errors="replace").splitlines() if OVERRUN in raw] if path.is_file() else []
        if hits:
            at = stamp_s(hits[0])
            return EvidenceProblem(f"field node n{unit} lost bytes at {at or 0:.1f} s: more than 2048 arrived "
                                   "within 0.5 ms, and a 19200 baud line carries 2", at, hits[:3])
    return None


def evidence_problems(directory: Path) -> list[EvidenceProblem]:
    """What is wrong with the logs of the trusted nodes n1..n5. Nothing the PLC does or leaves
    out on the bus is a problem here: a silent PLC is a failed run, a silent node is a void one."""
    out: list[EvidenceProblem] = []
    copies: dict[int, dict[int, dict[str, str]]] = {}
    for unit in UNITS:
        path = directory / f"n{unit}.log"
        text = path.read_text(errors="replace") if path.is_file() else ""
        lines = text.splitlines()
        if not lines:
            out.append(EvidenceProblem(f"field node n{unit} left no log"))
            continue
        if not any(raw.startswith(f"N{unit} BOOT ") for raw in lines):
            out.append(EvidenceProblem(f"field node n{unit} did not boot", events=lines[:3]))
            continue
        trouble = [raw for raw in lines if any(word in raw for word in NODE_TROUBLE)]
        if trouble:
            out.append(EvidenceProblem(f"field node n{unit} reported {trouble[0].split()[1]}",
                                       stamp_s(trouble[0]), trouble[:5]))
        states = [raw for raw in lines if raw.startswith(f"N{unit} STATE ")]
        last = stamp_s(states[-1]) if states else None
        if last is None or last < STATE_LAST_S:
            out.append(EvidenceProblem(f"field node n{unit} stopped logging the plant at "
                                       f"{0.0 if last is None else last:.1f} s of {RUN_END_S:.0f} s", last, lines[-3:]))
        copies[unit] = {int(match.group(1)): dict(FIELD.findall(raw)) for raw in states if (match := TICK.search(raw))}
    if len(copies) == len(UNITS):
        first = copies[UNITS[0]]
        for unit in UNITS[1:]:
            in_a_row = dict.fromkeys(COPY_TOLERANCE, 0)
            for tick in sorted(set(first) & set(copies[unit])):
                a, b = first[tick], copies[unit][tick]
                for name, tolerance in COPY_TOLERANCE.items():
                    differ = abs(int(a.get(name, 0)) - int(b.get(name, 0))) > tolerance
                    in_a_row[name] = in_a_row[name] + 1 if differ else 0
                name = next((name for name, count in in_a_row.items() if count >= COPY_SAMPLES), None)
                if name:
                    out.append(EvidenceProblem(
                        f"the plant copies of n{UNITS[0]} and n{unit} disagree on {name}: {a[name]} and {b[name]}",
                        seconds(int(a.get("t", "0")))))
                    break
    return out


def report(directory: Path) -> list[str]:
    """One PASS/FAIL line per check. A check that raises says VOID: nobody judged it."""
    logs = load(directory)
    states = parse_states(directory / f"n{MONITOR}.log")
    if not logs.frames and not logs.hmi and not states:
        return [line("logs", False, f"no monitor lines under {directory}")]
    out = []
    for check in active_checks(logs):
        try:
            out.append(check(logs, states) if check in PLANT_CHECKS else check(logs))
        except Exception as error:  # noqa: BLE001 - whatever it is, it is ours and not the PLC's
            out.append(f"VOID {CHECK_IDS[CHECKS.index(check)]:<23} the validator raised {type(error).__name__}: {error}")
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dump", type=Path, help="run directory holding n1.log..n5.log")
    args = parser.parse_args()

    lost = overrun(args.dump)
    problems = ([lost] if lost else []) + evidence_problems(args.dump)
    for problem in problems:
        print(f"VOID evidence                {problem.text}")
    lines = report(args.dump)
    print("\n".join(lines))
    if problems or any(text.startswith("VOID") for text in lines):
        return 3
    return 0 if all(text.startswith("PASS") for text in lines) else 1


if __name__ == "__main__":
    raise SystemExit(main())