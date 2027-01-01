#!/usr/bin/env python3
"""Judge one run from evidence the simulator wrote. Nothing the firmware prints is read.

Evidence (docs/INSTRUCTOR.md, "Where the evidence comes from"):

- renode.log: the mock host's own lines with every answer frame, byte for byte;
- the console of the monitor script: sector 1 of the flash as bytes, at both power cuts and
  at the end;
- flash_cr.log: every write to the flash control register, from a Renode hook, with a mark
  at each dump.

`judge()` returns one Verdict per check and raises Void when the evidence itself is missing or
inconsistent: that is a failure of the platform, never of the participant.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass, replace

import token_script as ts

FLASH_CHECKS = ("STATE_IN_FLASH", "FLASH_PROGRAM", "FLASH_WEAR")
CHECK_NAMES = ts.LABELS + (ts.DRAWN_CHECK,) + FLASH_CHECKS

SECTOR_SIZE = 0x4000
ERASED = 0xFFFFFFFF
RECORD_MAGIC = b"UYK3"
DUMPS = 3
# One erase at boot (the sector's content is unknown then) and one when all 53 slots are full.
# A run accepts 15 AUTHs, so a second full sector within one power-up cannot happen.
ERASES_PER_POWER_UP = 2

CR_PG, CR_SER, CR_MER, CR_STRT = 1 << 0, 1 << 1, 1 << 2, 1 << 16

HOST_RE = re.compile(r"MOCK_USB_HOST: (?P<event>[A-Z_]+)(?P<rest>[^\r\n]*)")
FIELD_RE = re.compile(r"(\w+)=(\S+)")
# A line of Renode's log in the console, with its own newline: the logger writes while the monitor is
# still printing, so its line can land inside a marker or a byte, and what stood around it must meet again.
LOG_LINE_RE = re.compile(r"\d{2}:\d{2}:\d{2}\.\d+\s+\[[A-Z]+\][^\n]*\n?")
ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
HEX_BYTE_RE = re.compile(r"0x([0-9A-Fa-f]{2})\b")


class Void(Exception):
    """The run cannot be judged; the text goes to the instructor."""


@dataclass(frozen=True)
class Verdict:
    name: str
    passed: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: float | None = None     # virtual seconds


def host_events(renode_log: str) -> list[tuple[str, dict[str, str]]]:
    return [(m["event"], dict(FIELD_RE.findall(m["rest"])))
            for m in HOST_RE.finditer(renode_log)]


def answers(events: list[tuple[str, dict[str, str]]], requests: list[ts.Request]) -> dict[int, bytes]:
    """Answer frame per 1-based request number, after checking that the host did its part."""
    loaded = [fields for event, fields in events if event == "SCRIPT"]
    if [f.get("rows") for f in loaded] != [str(len(requests))]:
        raise Void("the mock host did not load the script of this run")
    cuts = ts.cut_rows(requests)
    holds = [int(f["after"]) for e, f in events if e == "HOLD"]
    resumes = [int(f["row"]) for e, f in events if e == "RESUME"]
    if holds != cuts[:len(holds)]:
        raise Void(f"the mock host held after requests {holds}, the script says {cuts}")
    if resumes != [h + 1 for h in holds]:
        raise Void(f"the power cut did not happen: held after {holds}, resumed at {resumes}")
    found: dict[int, bytes] = {}
    for event, fields in events:
        if event == "OUT":
            number = int(fields["row"])
            if bytes.fromhex(fields["frame"]) != requests[number - 1].frame():
                raise Void(f"the mock host sent a different request {number} than the script has")
        elif event == "IN":
            number = int(fields["row"])
            if number in found or number != len(found) + 1:
                raise Void(f"the mock host logged the answer to request {number} out of order")
            found[number] = bytes.fromhex(fields["frame"])
    return found


def answer_times(events: list[tuple[str, dict[str, str]]]) -> dict[int, float]:
    """Virtual seconds of each request's answer, or of its presentation if none came."""
    times: dict[int, float] = {}
    for event, fields in events:
        if event in ("OUT", "IN") and "t" in fields:
            times[int(fields["row"])] = int(fields["t"]) / 1e6
    return times


def slowest_power_up(events: list[tuple[str, dict[str, str]]], power_on_s: float) -> float | None:
    """Seconds from power-on to the last answer, the largest of the three power-ups."""
    times = [int(f["t"]) / 1e6 for e, f in events if e == "IN" and "t" in f]
    return max((t % power_on_s for t in times), default=None)


def mac_verdict(request: ts.Request, frame: bytes, counter: int) -> str:
    mac = frame[10:42]
    if request.expected != "OK":
        return "NONZERO" if any(mac) else "OK"
    if request.command == ts.CMD_GET_INFO:
        return "OK" if mac == ts.GET_INFO_MAC else "BAD"
    return "OK" if mac == ts.lab_mac(request.nonce, request.challenge, counter) else "BAD"


def request_verdicts(requests: list[ts.Request], found: dict[int, bytes],
                     late: int | None) -> list[Verdict]:
    verdicts = []
    previous = 0
    for number, request in enumerate(requests, 1):
        frame = found.get(number)
        if frame is None:
            why = "no answer"
            if late is not None and number >= late:
                why = (f"no answer: the token had not answered request {late} before the "
                       "power went off, so the host stopped")
            verdicts.append(Verdict(request.label, False, why, actual="no answer",
                                    expected=f"{request.expected} before the power goes off"))
            continue
        status = ts.STATUS_NAME.get(frame[4], f"0x{frame[4]:02X}")
        counter = struct.unpack_from("<I", frame, 6)[0]
        # Counters are compared with the token's previous answer, so one wrong decision
        # fails one request and not every later one.
        advances = request.is_auth and request.expected == "OK"
        expected_counter = (previous + 1) & 0xFFFFFFFF if advances else previous
        previous = counter
        problems = []
        if frame[:3] != b"\x59\x4b\x01" or frame[63] != 0x7E or frame[62] != ts.crc8(frame[:62]):
            problems.append("the frame has a wrong magic, version, guard or CRC-8")
        if frame[3] != request.seq:
            problems.append(f"sequence number {frame[3]} instead of the request's {request.seq}")
        mac = mac_verdict(request, frame, counter)
        if status != request.expected or counter != expected_counter or mac != "OK" or problems:
            wanted = f"{request.expected} counter {expected_counter}"
            got = f"{status} counter {counter} mac={mac}"
            verdicts.append(Verdict(request.label, False,
                                    "; ".join([f"expected {wanted}, got {got}"] + problems),
                                    expected=wanted, actual="; ".join([got] + problems)))
        else:
            verdicts.append(Verdict(request.label, True, f"{status} counter {counter}"))
    return verdicts


def flash_dump(console: str, number: int) -> bytes:
    """Sector 1 as printed between the two markers of dump `number`."""
    text = LOG_LINE_RE.sub("", ANSI_RE.sub("", console).replace("\r", ""))
    begin, end = f"YK-FLASH-BEGIN {number}\n", f"YK-FLASH-END {number}\n"
    # The monitor may echo the command as well as its output: the last marker counts.
    start = text.rfind(begin)
    stop = text.find(end, start)
    if start < 0 or stop < 0:
        raise Void(f"flash dump {number} is missing from the simulator's console")
    data = bytes(int(h, 16) for h in HEX_BYTE_RE.findall(text[start:stop]))
    if len(data) != SECTOR_SIZE:
        raise Void(f"flash dump {number} has {len(data)} bytes instead of {SECTOR_SIZE}")
    return data


def control_writes(log: str) -> list[list[tuple[int, int]]]:
    """(offset, value) of the FLASH_CR writes in each of the three power-ups."""
    phases: list[list[tuple[int, int]]] = [[]]
    for line in log.splitlines():
        part = line.split()
        if len(part) != 2:
            raise Void(f"unreadable line in the flash control log: {line!r}")
        if part[0] == "mark":
            if part[1] != str(len(phases)):
                raise Void("the marks of the flash control log are out of order")
            phases.append([])
        else:
            phases[-1].append((int(part[0].rstrip("L")), int(part[1].rstrip("L"))))
    if len(phases) != DUMPS + 1 or phases[-1]:
        raise Void(f"the flash control log has {len(phases) - 1} marks instead of {DUMPS}")
    return phases[:DUMPS]


def is_erase(value: int) -> bool:
    return bool(value & CR_STRT and value & (CR_SER | CR_MER))


def erases_sector_1(value: int) -> bool:
    return is_erase(value) and bool(value & CR_MER or (value >> 3) & 0xF == 1)


def erases(phases: list[list[tuple[int, int]]]) -> list[int]:
    return [sum(1 for _, value in phase if is_erase(value)) for phase in phases]


def records(dump: bytes) -> list[bytes]:
    """The records in sector 1 without their magic: counter first, ring pairs after it."""
    return dump.split(RECORD_MAGIC)[1:]


def lost_record(requests: list[ts.Request], found: dict[int, bytes], dump: bytes,
                first: int, last: int) -> str | None:
    """An AUTH accepted in requests first..last whose record is no longer in the sector."""
    stored = records(dump)
    for number in range(first, last + 1):
        request, frame = requests[number - 1], found.get(number)
        if frame is None or frame[4] != 0 or not request.is_auth or request.expected != "OK":
            continue
        pair = struct.pack("<I", request.nonce) + request.challenge
        if not any(r.startswith(frame[6:10]) and pair in r for r in stored):
            return f"{request.label} (counter {struct.unpack_from('<I', frame, 6)[0]})"
    return None


def flash_verdicts(requests: list[ts.Request], found: dict[int, bytes], dumps: list[bytes],
                   phases: list[list[tuple[int, int]]]) -> list[Verdict]:
    ends = ts.cut_rows(requests) + [len(requests)]
    where = [f"at the power cut after request {n}" for n in ends[:-1]] + ["at the end of the run"]

    stored = Verdict("STATE_IN_FLASH", True,
                     "sector 1 held every remembered pair at both cuts and at the end")
    accepted = {r.label for n, r in enumerate(requests, 1) if n in found and found[n][4] == 0}
    for dump, count, place in zip(dumps, ends, where):
        # A pair the token refused is a fault of its own request, not of its flash.
        pairs = [r for r in ts.ring_after(requests, count) if r.label in accepted]
        if not pairs:
            stored = Verdict("STATE_IN_FLASH", False, f"{place}, no AUTH had been accepted")
            break
        missing = [r.label for r in pairs
                   if struct.pack("<I", r.nonce) + r.challenge not in dump]
        if missing:
            stored = Verdict("STATE_IN_FLASH", False,
                             f"{place}, sector 1 did not hold {len(missing)} of the "
                             f"{len(pairs)} pairs to remember: {', '.join(missing)}")
            break

    if not stored.passed:
        # Without saved state there is no flash use to judge, and "no erase" is no merit.
        reason = "not reached: sector 1 does not hold the token's state (STATE_IN_FLASH)"
        return [stored, Verdict("FLASH_PROGRAM", False, reason),
                Verdict("FLASH_WEAR", False, reason)]

    program = Verdict("FLASH_PROGRAM", True, "every word was programmed once per erase")
    erased = False
    programmed = 0
    for dump, phase, place in zip(dumps, phases, where):
        for offset, value in phase:
            if offset != 0x10:
                program = Verdict("FLASH_PROGRAM", False,
                                  "FLASH_CR was written with a byte or halfword access; "
                                  "use the driver of the starter")
            elif erases_sector_1(value):
                erased, programmed = True, 0
            elif value & CR_PG and not value & CR_SER:
                programmed += 1
        used = sum(1 for (word,) in struct.iter_unpack("<I", dump) if word != ERASED)
        if not program.passed:
            break
        if not erased:
            program = Verdict("FLASH_PROGRAM", False,
                              f"{place}, sector 1 had been programmed but never erased")
        elif programmed != used:
            program = Verdict("FLASH_PROGRAM", False,
                              f"{place}, the driver had programmed {programmed} words since the "
                              f"last erase but {used} words of sector 1 are in use: "
                              + ("words were programmed twice without an erase"
                                 if programmed > used else
                                 "words were written without flash_program_word"))

    counts = erases(phases)
    wear = Verdict("FLASH_WEAR", max(counts) <= ERASES_PER_POWER_UP,
                   f"erases per power-up {counts[0]}, {counts[1]}, {counts[2]}; "
                   f"at most {ERASES_PER_POWER_UP} each",
                   expected=f"at most {ERASES_PER_POWER_UP} in each power-up",
                   actual=", ".join(map(str, counts)))
    if program.passed and wear.passed:
        # A record stays readable until its sector is erased, and the script never fills the
        # sector. The dump shows an overwritten record however it was overwritten: the
        # control register does not see a store that bypasses the driver.
        for dump, first, last, place in zip(dumps, [1] + [n + 1 for n in ends], ends, where):
            lost = lost_record(requests, found, dump, first, last)
            if lost:
                program = Verdict("FLASH_PROGRAM", False,
                                  f"{place}, sector 1 no longer held the record of {lost}, "
                                  "accepted since power-on: it was overwritten, or erased "
                                  "before the sector was full")
                break
    return [stored, program, wear]


def judge_requests(requests: list[ts.Request], events: list[tuple[str, dict[str, str]]]
                   ) -> tuple[dict[int, bytes], list[Verdict]]:
    """The answers and a verdict for each request, with the time of each failure."""
    found = answers(events, requests)
    late = next((int(f["row"]) for e, f in events if e == "LATE"), None)
    if late is None and len(found) < len(requests):
        late = len(found) + 1
    times = answer_times(events)
    return found, [v if v.passed else replace(v, at=times.get(number))
                   for number, v in enumerate(request_verdicts(requests, found, late), 1)]


def split_drawn(requests: list[ts.Request], verdicts: list[Verdict]
                ) -> tuple[list[Verdict], dict[str, Verdict]]:
    """Levels 2 and 3: one verdict per printed request, and one for all drawn replays.

    A drawn replay is refused when the answer is ERR_REPLAY with the unchanged counter and
    the request's sequence number (request_verdicts checks status, counter, MAC, sequence
    number, frame and CRC). The drawn verdict names the first drawn replay that was not,
    by the printed request it followed.
    """
    printed = [v for r, v in zip(requests, verdicts) if r.drawn_after is None]
    drawn = [(r, v) for r, v in zip(requests, verdicts) if r.drawn_after is not None]
    name = ts.DRAWN_CHECK
    if len(drawn) != ts.DRAWN_REPLAYS:
        message = f"the script has {len(drawn)} drawn replays instead of {ts.DRAWN_REPLAYS}"
        verdict = Verdict(name, False, message, expected=f"{ts.DRAWN_REPLAYS} drawn replays",
                          actual=f"{len(drawn)} drawn replays")
    else:
        failed = next(((r, v) for r, v in drawn if not v.passed), None)
        if failed is None:
            verdict = Verdict(name, True, "all 8 drawn replays answered ERR_REPLAY "
                                          "with the right counter and sequence number")
        else:
            request, bad = failed
            message = f"a drawn replay after request {request.drawn_after}: {bad.detail}"
            verdict = Verdict(name, False, message, expected=bad.expected,
                              actual=bad.actual, at=bad.at)
    return printed, {name: verdict}


def level2_verdicts(requests: list[ts.Request], events: list[tuple[str, dict[str, str]]]
                    ) -> list[Verdict]:
    _, verdicts = judge_requests(requests, events)
    printed, drawn = split_drawn(requests, verdicts)
    return printed + list(drawn.values())


def judge(requests: list[ts.Request], renode_log: str, console: str,
          control_log: str) -> list[Verdict]:
    found, asked = judge_requests(requests, host_events(renode_log))
    printed, drawn = split_drawn(requests, asked)
    dumps = [flash_dump(console, n) for n in range(1, DUMPS + 1)]
    phases = control_writes(control_log)
    return printed + list(drawn.values()) + flash_verdicts(requests, found, dumps, phases)
