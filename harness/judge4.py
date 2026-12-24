#!/usr/bin/env python3
"""Judge a level 4 run from the log of harness/renode/peripherals/PowerCutBench.cs.

The log has every request and answer frame, every power cut, every erase and everything the
flash refused, with the content of both sectors at each cut, before each erase and at the end.
The firmware cannot write it; what the firmware prints is not read.

After a power cut the unanswered request comes again, and two answers are right: OK if its
record was not complete, ERR_REPLAY if it was. Both carry the next counter.
"""

from __future__ import annotations

import base64
import binascii
import re
import struct
from dataclasses import dataclass, field

import token_script as ts
import token_script4 as ts4
from judge import Verdict, Void, mac_verdict

SECTOR = 0x4000
SLOTS = 53
RECORD_BYTES = ts4.RECORD_WORDS * 4
MAGIC = b"UYK3"

CUT_CHECKS = {tag: f"CUT_{tag}" for tag in ts4.CUTS}
FLASH_CHECKS = ("ALWAYS_A_COPY", "FLASH_PROGRAM", "FLASH_WEAR")
CHECK_NAMES = ("ANSWERS", "LOW_NONCE_SEVEN_PAIRS", *CUT_CHECKS.values(), "LAST_EIGHT_REFUSED",
               *FLASH_CHECKS)

FIELD_RE = re.compile(r"(\w+)=(\S+)")
VIOLATIONS = {
    "no_pg": "a word of the record sectors was written without the driver (PG was not set)",
    "not_erased": "a word was programmed twice without an erase in between",
    "narrow": "the record sectors were written with a byte or halfword access",
    "erase_elsewhere": "an erase of something other than sector 1 or 2 was started",
}


@dataclass
class Event:
    name: str
    fields: dict[str, str]

    @property
    def seconds(self) -> float:
        return int(self.fields["t"]) / 1e6

    def frame(self) -> bytes:
        return bytes.fromhex(self.fields["frame"])

    def flash(self, key: str) -> bytes:
        data = base64.b64decode(self.fields[key], validate=True)
        if len(data) != 2 * SECTOR:
            raise Void(f"a flash dump of the bench has {len(data)} bytes")
        return data


@dataclass
class Findings:
    """What went wrong, per check: the first finding counts, with its time."""
    first: dict[str, Verdict] = field(default_factory=dict)

    def add(self, name: str, detail: str, at: float, expected: str = "", actual: str = "") -> None:
        self.first.setdefault(name, Verdict(name, False, detail, expected, actual, at))


def events(log: str, rows: list[ts4.Row]) -> list[Event]:
    """The log as events, after checking that the bench did its part."""
    found = []
    for line in log.splitlines():
        name, _, rest = line.partition(" ")
        found.append(Event(name, dict(FIELD_RE.findall(rest))))
    if not found or found[0].name != "SCRIPT" or found[0].fields.get("rows") != str(len(rows)):
        raise Void("the bench did not load the script of this run")
    if any("t" not in e.fields for e in found):
        raise Void("the bench log ends in the middle of a line")
    off = False
    answered = 0
    for event in found[1:]:
        if off != (event.name == "POWER_ON"):
            raise Void("the power did not come back after a cut" if off else
                       "the bench switched the power on without a cut")
        off = event.name == "CUT"
        if event.name in ("OUT", "IN"):
            number = int(event.fields["row"])
            if number != answered + 1:
                raise Void(f"the bench logged request {number} out of order")
            if event.name == "OUT" and event.frame() != rows[number - 1].request.frame():
                raise Void(f"the bench sent a different request {number} than the script has")
            answered += event.name == "IN"
    if off:
        raise Void("the power did not come back after a cut")
    return found


def slot(flash: bytes, number: int) -> bytes:
    start = number // SLOTS * SECTOR + number % SLOTS * RECORD_BYTES
    return flash[start:start + RECORD_BYTES]


def valid(record: bytes) -> bool:
    return record[:4] == MAGIC and struct.unpack_from("<I", record, RECORD_BYTES - 4)[0] == ts.crc8(
        record[:-4])


def holds(flash: bytes, counters: tuple[int, ...], pair: bytes, sectors: tuple[int, ...] = (1, 2)) -> bool:
    """A valid record with one of these counters and this pair is in one of the sectors."""
    for sector in sectors:
        for number in range((sector - 1) * SLOTS, sector * SLOTS):
            record = slot(flash, number)
            if record[:4] == MAGIC and struct.unpack_from("<I", record, 4)[0] in counters \
                    and pair in record and valid(record):
                return True
    return False


def blank_slots(flash: bytes, sector: int) -> int:
    return sum(slot(flash, n) == b"\xff" * RECORD_BYTES for n in range((sector - 1) * SLOTS, sector * SLOTS))


def describe(status: str, counter: int) -> str:
    return f"{status} counter {counter}"


class Session:
    """Walks through the log and collects findings."""

    def __init__(self, rows: list[ts4.Row], log: list[Event]):
        self.rows, self.log = rows, log
        self.found = Findings()
        self.counter = 0
        self.known: dict[int, bytes] = {}       # accepted rows whose pairs the token must know
        self.newest = b""                       # pair of the last accepted AUTH
        self.after_cut: str | None = None       # the check that answers for what follows
        self.lost = False                       # the last cut left no copy of the state
        self.resent: set[int] = set()
        self.fired: list[str] = []
        self.answered = 0
        self.erased: set[int] = set()
        self.half_erased: set[int] = set()

    def blame(self, detail: str, at: float, otherwise: str = "ANSWERS", expected: str = "",
              actual: str = "") -> None:
        self.found.add(self.after_cut or otherwise, detail, at, expected, actual)

    def answer(self, event: Event) -> None:
        number = int(event.fields["row"])
        row, frame, at = self.rows[number - 1], event.frame(), event.seconds
        request = row.request
        self.answered, self.lost = number, False
        status = ts.STATUS_NAME.get(frame[4], f"0x{frame[4]:02X}")
        counter = struct.unpack_from("<I", frame, 6)[0]
        before, self.counter = self.counter, counter
        where = f"request {number} ({request.label})"
        if frame[:3] != b"\x59\x4b\x01" or frame[63] != 0x7E or frame[62] != ts.crc8(frame[:62]) \
                or frame[3] != request.seq:
            self.found.add("ANSWERS", f"{where}: the answer has a wrong magic, version, sequence "
                           "number, guard or CRC-8", at)
        if status == "OK" and mac_verdict(request, frame, counter) != "OK" and row.kind != "replay":
            self.found.add("ANSWERS", f"{where}: mac=BAD", at)
        if status != "OK" and any(frame[10:42]):
            self.found.add("ANSWERS", f"{where}: mac=NONZERO", at)

        got = describe(status, counter)
        if row.kind == "replay":
            if row.of not in self.known:
                if status == "OK":
                    self.known.clear()      # and it pushed another pair out of the ring
                return      # its AUTH was already lost, which has been reported
            if status != "ERR_REPLAY" or counter != before:
                last = number > len(self.rows) - ts.RING_SIZE
                wanted = describe("ERR_REPLAY", before)
                detail = f"{where}: expected {wanted}, got {got}"
                self.blame(detail, at, expected=wanted, actual=got)
                if last:
                    self.found.add("LAST_EIGHT_REFUSED", detail, at, wanted, got)
                self.known.clear()
            return
        right = {("OK", before + 1)}
        if number in self.resent:
            right.add(("ERR_REPLAY", before + 1))
        if (status, counter) not in right:
            wanted = " or ".join(describe(s, c) for s, c in sorted(right, reverse=True))
            self.blame(f"{where}: expected {wanted}, got {got}", at,
                       "LOW_NONCE_SEVEN_PAIRS" if row.kind == "low" else "ANSWERS", wanted, got)
            self.known.clear()
        if status == "OK" or number in self.resent:
            self.newest = struct.pack("<I", request.nonce) + request.challenge
            self.known[number] = self.newest

    def cut(self, event: Event) -> None:
        tag = event.fields["tag"]
        if tag not in CUT_CHECKS:
            raise Void(f"the bench made a cut the script does not know: {tag}")
        self.fired.append(tag)
        self.resent.add(int(event.fields["row"]))
        if self.lost:
            return      # an earlier cut answers for what the token says next
        self.after_cut = CUT_CHECKS[tag]
        when = f"when the power failed {ts4.CUTS[tag]}"
        self.lost = not self.copy(event.flash("flash"), when, event.seconds, self.after_cut)

    def copy(self, flash: bytes, when: str, at: float, also: str = "ALWAYS_A_COPY") -> bool:
        if not self.newest or holds(flash, (self.counter, self.counter + 1), self.newest):
            return True
        for name in ("ALWAYS_A_COPY", also):
            self.found.add(name, f"{when}, no valid record held counter {self.counter}, "
                           "which the host had already seen", at)
        return False

    def erase(self, event: Event) -> None:
        sector, flash = int(event.fields["sector"]), event.flash("before")
        other = 3 - sector
        if self.newest and holds(flash, (self.counter, self.counter + 1), self.newest) and not holds(
                flash, (self.counter, self.counter + 1), self.newest, (other,)):
            self.found.add("ALWAYS_A_COPY", f"sector {sector} was erased while it held the only record "
                           f"with counter {self.counter}", event.seconds)
        blank, spare = blank_slots(flash, sector), blank_slots(flash, other)
        if sector in self.erased and sector not in self.half_erased and blank and spare:
            self.found.add("FLASH_WEAR", f"sector {sector} was erased with {blank} blank slots left in it "
                           f"and {spare} in sector {other}", event.seconds)
        self.erased.add(sector)
        (self.half_erased.add if event.fields["cut"] == "1" else self.half_erased.discard)(sector)

    def walk(self) -> None:
        programs = False
        for event in self.log:
            if event.name == "IN":
                self.answer(event)
            elif event.name == "CUT":
                self.cut(event)
            elif event.name == "ERASE":
                self.erase(event)
            elif event.name == "VIOLATION":
                kind = event.fields["kind"]
                self.found.add("FLASH_PROGRAM", VIOLATIONS.get(kind, kind), event.seconds)
            elif event.name == "DONE":
                self.copy(event.flash("flash"), "at the end of the run", event.seconds)
            if event.name in ("CUT", "DONE"):
                flash = event.flash("flash")
                programs = programs or any(slot(flash, n)[:4] == MAGIC for n in range(2 * SLOTS))
        end = self.log[-1].seconds
        if self.answered < len(self.rows):
            row = self.rows[self.answered]
            self.blame(f"request {self.answered + 1} ({row.request.label}) got no answer, so the host "
                       "stopped", end)
            for name in ("ANSWERS", "LAST_EIGHT_REFUSED"):
                self.found.add(name, f"not reached: the token answered {self.answered} of "
                               f"{len(self.rows)} requests", end)
            if self.answered < next(n for n, r in enumerate(self.rows, 1) if r.kind == "low"):
                self.found.add("LOW_NONCE_SEVEN_PAIRS", "not reached", end)
        for tag, name in CUT_CHECKS.items():
            # Once is enough: the second cut in an erase needs a second change of sector, which
            # a token that prepares both sectors at its first boot does not reach.
            if tag not in self.fired:
                self.found.add(name, "not reached: the token made no flash operation at which the power "
                               f"could fail {ts4.CUTS[tag]}", end)
        if not programs:
            for name in FLASH_CHECKS:
                self.found.add(name, "not reached: the token stored no record", end)


def judge(rows: list[ts4.Row], log: str) -> list[Verdict]:
    try:
        parsed = events(log, rows)
        session = Session(rows, parsed)
        session.walk()
    except (KeyError, ValueError, binascii.Error, IndexError) as error:
        raise Void(f"the bench log cannot be read: {error!r}") from error
    good = {
        "ANSWERS": f"{len(rows)} requests answered",
        "LOW_NONCE_SEVEN_PAIRS": "accepted while the ring held 7 pairs",
        "LAST_EIGHT_REFUSED": "all eight replays refused",
        "ALWAYS_A_COPY": "at every cut, before every erase and at the end",
        "FLASH_PROGRAM": "every word was programmed once per erase",
        "FLASH_WEAR": "no sector was erased early",
    }
    return [session.found.first.get(name) or Verdict(name, True, good.get(name, "the state survived"))
            for name in CHECK_NAMES]
