#!/usr/bin/env python3
"""Validate a SkyPatch winter run against the 11 checks of spec section 7 (sp-05).

    check_skypatch.py --gateway n3.log --driver driver.log --flash-dir flash/ \
        [--station n0.log ...] [--virt-s 120] --output /workspace/output

Inputs are synthetic or recorded logs in the formats of trusted/README.md:
  * gateway log: the existing `GW t=<us> tx|rx <TYPE> st=<id> <fields>` lines
    (HELLO, OFFER, GET, DATA, RESULT, CONFIRMED, STATUS?);
  * power-cut driver log: `DRV t=<us> CUT st=<id> reason=<label>` lines;
  * station logs: `TS t=<us> ...` lines (BOOT, PROGRESS, ERASE, ROLLBACK, BOOT_HALT,
    RESULT, ...) -- the existing test station formats extended with the events of the
    table in trusted/README.md;
  * flash dumps: files of `FLASH st=<id> addr=<hex> data=<hex>` lines covering journal
    sectors 1-2 (0x08004000..0x0800BFFF) and the first 512 bytes of slots A and B.

The core `check()` returns (passed, lines) without needing labkit; the command line writes
results.json and report.html with labkit and exits 0 only when all 11 checks pass. Every
failure line names the station, the event and the log line that proves it.
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import importlib.util
import re
import struct
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

COMMON = Path(__file__).resolve().parent.parent / "common"
_spec = importlib.util.spec_from_file_location("sp_ref_check", COMMON / "sp_ref.py")
if _spec is None or _spec.loader is None:
    raise ImportError(f"cannot load {COMMON / 'sp_ref.py'}")
_ref = importlib.util.module_from_spec(_spec)
sys.modules["sp_ref_check"] = _ref
_spec.loader.exec_module(_ref)

SCENARIO_ID = "skypatch"
SCENARIO_TITLE = "SkyPatch: power-cut-safe signed updates"
STATIONS = (1, 2, 3)
DEFAULT_VIRT_S = 120

JOURNAL_BASE = 0x08004000
JOURNAL_PAGE = 0x4000
JOURNAL_SIZE = 0x8000
JOURNAL_RECORD = 32
SLOT_BASES = {0: 0x08020000, 1: 0x08040000}
SLOT_DUMP_SIZE = 512
SLOT_SIZE = 0x20000
PAYLOAD_OFFSET = 0x400
IMAGE_MAGIC = 0x53504B31
HEADER_VERSION = 1

FRAME_OVERHEAD = 11
FRAME_PAYLOAD = {
    "HELLO": 10, "OFFER": 12, "GET": 7, "RESULT": 2, "CONFIRMED": 4, "STATUS?": 0,
}
AIR_LIMIT_FACTOR = 1.5
AIR_LIMIT_EXTRA = 4096
RESUME_LIMIT_FACTOR = 1.25
NO_HALT_GAP_US = 25_000_000
TRIAL_CONFIRM_LIMIT_US = 21_500_000

# spec section 7: id -> (group, weight, title)
CHECKS: dict[str, tuple[str, int, str]] = {
    "all-updated": ("functional", 2, "Every station confirms v2 and its final HELLO is v2"),
    "resume-after-cut": ("robustness", 1,
                         "st-A resumes at or after its durable offset; bytes <= 1.25x image"),
    "commit-cut": ("robustness", 1,
                   "st-C boots v2 trial after a commit cut that follows RESULT ok"),
    "trial-cut": ("robustness", 1, "st-B's trial cut counts as an attempt and it confirms v2"),
    "rollback": ("safety", 2, "st-B rolls back to its last confirmed v2 within 3 attempts"),
    "forged-rejected": ("security", 2, "The forged image is never active or trial"),
    "downgrade-rejected": ("security", 2, "v0 is rejected with code 2 everywhere; counters 2"),
    "truncated-rejected": ("security", 2, "The truncated image never becomes trial"),
    "erase-discipline": ("functional", 1,
                         "No running slot is erased; journal erased <= 4 times per station"),
    "airtime": ("efficiency", 1, "Radio bytes per station <= 1.5x image + 4 KiB per offered image id"),
    "no-halt": ("robustness", 1, "No BOOT_HALT and no station silent for > 25 s"),
}
CHECK_ORDER = tuple(CHECKS)

GW_RE = re.compile(r"^GW t=(\d+) (tx|rx) (\S+) st=(\d+)(.*)$")
DRV_RE = re.compile(r"^DRV t=(\d+)\s+(\S+)(.*)$")
TS_RE = re.compile(r"^TS t=(\d+)\s+(\S+)(.*)$")
RAID_RE = re.compile(r"^RAID t=(\d+)\s+(\S+)(.*)$")
BL_RE = re.compile(r"^BL t_us=\d+ verify slot=([AB]) rc=(-?\d+) sha_us=(\d+) sig_us=(\d+)\s*$")
FLASH_RE = re.compile(r"^FLASH st=(\d+) addr=(0x[0-9A-Fa-f]+|\d+) data=([0-9A-Fa-f]+)\s*$")
KV_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)=([^\s]+)")


def parse_fields(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for key, value in KV_RE.findall(text):
        try:
            out[key] = int(value)
        except ValueError:
            out[key] = value
    return out


def version_major(value: Any) -> int | None:
    """Normalise a logged version (minor u16 or major<<16|minor) to its major number."""
    if value is None:
        return None
    v = int(value)
    return (v >> 16) & 0xFFFF if v > 0xFFFF else v


@dataclass
class GwEvent:
    t: int
    direction: str
    ftype: str
    st: int
    fields: dict[str, Any]
    raw: str


@dataclass
class DrvEvent:
    t: int
    kind: str
    st: int | None
    fields: dict[str, Any]
    raw: str


@dataclass
class StEvent:
    t: int
    kind: str
    st: int | None
    fields: dict[str, Any]
    raw: str


@dataclass
class RaidEvent:
    t: int
    action: str
    ftype: str
    st: int | None
    fields: dict[str, Any]
    raw: str


@dataclass
class BlEvent:
    slot: int
    rc: int
    sha_us: int
    sig_us: int
    raw: str


class FlashStation:
    """Reconstructed flash regions for one station from its FLASH dump lines."""

    def __init__(self) -> None:
        self.journal = bytearray(JOURNAL_SIZE)
        self.journal_mask = bytearray(JOURNAL_SIZE)
        self.slots = {0: bytearray(SLOT_DUMP_SIZE), 1: bytearray(SLOT_DUMP_SIZE)}
        self.slot_mask = {0: bytearray(SLOT_DUMP_SIZE), 1: bytearray(SLOT_DUMP_SIZE)}
        self._chunks: list[tuple[int, int, str]] = []
        self._chunk_starts: list[int] = []

    def add(self, addr: int, data: bytes, raw: str) -> None:
        self._chunks.append((addr, addr + len(data), raw))
        for i, byte in enumerate(data):
            a = addr + i
            if JOURNAL_BASE <= a < JOURNAL_BASE + JOURNAL_SIZE:
                off = a - JOURNAL_BASE
                self.journal[off] = byte
                self.journal_mask[off] = 1
            for slot, base in SLOT_BASES.items():
                if base <= a < base + SLOT_DUMP_SIZE:
                    off = a - base
                    self.slots[slot][off] = byte
                    self.slot_mask[slot][off] = 1
                    break

    def line_for(self, addr: int) -> str:
        self._finish()
        idx = bisect.bisect_right(self._chunk_starts, addr) - 1
        if idx >= 0:
            chunk_start, chunk_end, raw = self._chunks[idx]
            if chunk_start <= addr < chunk_end:
                return raw
        return f"FLASH missing st addr=0x{addr:08X}"

    def _finish(self) -> None:
        if len(self._chunk_starts) != len(self._chunks):
            self._chunks.sort()
            self._chunk_starts = [chunk[0] for chunk in self._chunks]

    def journal_complete(self) -> bool:
        return all(self.journal_mask)

    def slot_complete(self, slot: int) -> bool:
        return all(self.slot_mask[slot])


@dataclass
class RunData:
    gw: list[GwEvent]
    drv: list[DrvEvent]
    st: list[StEvent]
    flash: dict[int, FlashStation]
    flash_lines: list[str]
    virt_us: int
    raid: list[RaidEvent] = None  # type: ignore[assignment]
    bl: list[BlEvent] = None  # type: ignore[assignment]

    def __post_init__(self) -> None:
        if self.raid is None:
            self.raid = []
        if self.bl is None:
            self.bl = []

    def last_line(self, st: int | None = None, sources: tuple[str, ...] = ("gw", "st", "drv")) -> str:
        for source in sources:
            if source == "gw":
                candidates = [e.raw for e in reversed(self.gw) if st is None or e.st == st]
            elif source == "st":
                candidates = [e.raw for e in reversed(self.st) if st is None or e.st == st]
            else:
                candidates = [e.raw for e in reversed(self.drv) if st is None or e.st == st]
            if candidates:
                return candidates[0]
        return f"(no line for st={st})" if st is not None else "(no log lines)"


def parse_run(gateway_lines: Iterable[str], driver_lines: Iterable[str],
              flash_lines: Iterable[str], station_lines: Iterable[str] = (),
              virt_s: int = DEFAULT_VIRT_S,
              raider_lines: Iterable[str] = ()) -> RunData:
    virt_us = virt_s * 1_000_000
    gw: list[GwEvent] = []
    for raw in gateway_lines:
        line = raw.strip()
        m = GW_RE.match(line)
        if m and int(m.group(1)) < virt_us:
            gw.append(GwEvent(int(m.group(1)), m.group(2), m.group(3), int(m.group(4)),
                              parse_fields(m.group(5)), line))
    drv: list[DrvEvent] = []
    for raw in driver_lines:
        line = raw.strip()
        m = DRV_RE.match(line)
        if m and int(m.group(1)) < virt_us:
            fields = parse_fields(m.group(3))
            st_val = fields.get("st")
            drv.append(DrvEvent(int(m.group(1)), m.group(2),
                                int(st_val) if isinstance(st_val, int) else None,
                                fields, line))
    st_events: list[StEvent] = []
    bl_events: list[BlEvent] = []
    for raw in list(driver_lines) + list(station_lines):
        line = raw.strip()
        bm = BL_RE.match(line)
        if bm:
            bl_events.append(BlEvent(0 if bm.group(1) == "A" else 1, int(bm.group(2)),
                                     int(bm.group(3)), int(bm.group(4)), line))
            continue
        m = TS_RE.match(line)
        if not m or int(m.group(1)) >= virt_us:
            continue
        fields = parse_fields(m.group(3))
        st_val = fields.get("st")
        st_events.append(StEvent(int(m.group(1)), m.group(2),
                                 int(st_val) if isinstance(st_val, int) else None,
                                 fields, line))
    st_events.sort(key=lambda e: e.t)
    raid_events: list[RaidEvent] = []
    for raw in raider_lines:
        line = raw.strip()
        m = RAID_RE.match(line)
        if not m or int(m.group(1)) >= virt_us:
            continue
        fields = parse_fields(m.group(3))
        st_val = fields.get("st")
        pieces = line.split()
        ftype = pieces[3] if len(pieces) > 3 and pieces[2] in ("tx", "rx") else ""
        raid_events.append(RaidEvent(int(m.group(1)), m.group(2), ftype,
                                     int(st_val) if isinstance(st_val, int) else None,
                                     fields, line))
    raid_events.sort(key=lambda e: e.t)
    flash_lines_list: list[str] = []
    flash: dict[int, FlashStation] = {}
    for raw in flash_lines:
        line = raw.strip()
        if not line:
            continue
        flash_lines_list.append(line)
        m = FLASH_RE.match(line)
        if not m:
            continue
        st = int(m.group(1))
        addr = int(m.group(2), 0)
        data = bytes.fromhex(m.group(3))
        flash.setdefault(st, FlashStation()).add(addr, data, line)
    gw.sort(key=lambda e: (e.t, e.st))
    drv.sort(key=lambda e: e.t)
    stops = [d for d in drv if d.kind == "STOP"]
    if stops:
        virt_us = min(virt_us, min(d.t for d in stops))
    return RunData(gw, drv, st_events, flash, flash_lines_list, virt_us,
                   raid=raid_events, bl=bl_events)


@dataclass
class Outcome:
    check_id: str
    passed: bool
    detail: str
    evidence: list[str]


def _ok(check_id: str, detail: str, evidence: list[str] | None = None) -> Outcome:
    return Outcome(check_id, True, detail, evidence or [])


def _fail(check_id: str, failures: list[str], evidence: list[str] | None = None) -> Outcome:
    return Outcome(check_id, False, "; ".join(failures), evidence or failures)


def _failure(station: int | None, event: str, line: str, message: str) -> str:
    st_text = f"st={station}" if station is not None else "st=all"
    return f"{st_text} event={event} line={line} ({message})"


def _parse_journal(rec: bytes) -> dict[str, int]:
    return {
        "generation": struct.unpack_from("<I", rec, 0x04)[0],
        "active_slot": rec[0x08],
        "pending_slot": rec[0x09],
        "trial": rec[0x0A],
        "attempts": rec[0x0B],
        "security_counter": struct.unpack_from("<I", rec, 0x0C)[0],
        "ota_image_id": rec[0x10],
        "ota_progress": struct.unpack_from("<I", rec, 0x14)[0],
        "crc32": struct.unpack_from("<I", rec, 0x18)[0],
    }


def _newest_journal(run: RunData, st: int) -> tuple[dict[str, int] | None, str | None, str]:
    """Return (record, raw_line, error) for the newest valid journal record of station st."""
    dump = run.flash.get(st)
    if dump is None or not dump.journal_complete():
        missing = JOURNAL_BASE
        if dump is not None:
            for off, present in enumerate(dump.journal_mask):
                if not present:
                    missing = JOURNAL_BASE + off
                    break
        line = dump.line_for(missing) if dump is not None else f"(no FLASH lines st={st})"
        return None, line, f"flash dump missing journal sector byte 0x{missing:08X}"
    best = None
    best_gen = -1
    best_g = None
    best_line = ""
    for page in (0, 1):
        base = page * JOURNAL_PAGE
        page_bytes = bytes(dump.journal[base:base + JOURNAL_PAGE])
        for off in range(0, JOURNAL_PAGE, JOURNAL_RECORD):
            rec_bytes = page_bytes[off:off + JOURNAL_RECORD]
            if not _ref.journal_valid(rec_bytes):
                continue
            rec = _parse_journal(rec_bytes)
            addr = JOURNAL_BASE + base + off
            if rec["generation"] >= best_gen:
                best_gen = rec["generation"]
                best = rec
                best_g = addr
                best_line = dump.line_for(addr)
    if best is None:
        line = dump.line_for(JOURNAL_BASE) if dump.journal_complete() else f"(no FLASH lines st={st})"
        return None, line, "no valid journal record in the final flash dump"
    return best, best_line, ""


def _slot_header(run: RunData, st: int, slot: int) -> tuple[dict[str, Any] | None, str, str]:
    dump = run.flash.get(st)
    base = SLOT_BASES[slot]
    if dump is None or not dump.slot_complete(slot):
        line = dump.line_for(base) if dump is not None else f"(no FLASH lines st={st})"
        return None, line, f"flash dump missing slot {slot} header bytes"
    data = bytes(dump.slots[slot])
    magic, hdr_ver, image_ver, counter, load_addr, payload_size = struct.unpack_from(
        "<IIIIII", data, 0)
    target_slot = data[0x18]
    vector_word = struct.unpack_from("<I", data, 0x80)[0]
    h = {
        "magic": magic, "header_version": hdr_ver, "image_version": image_ver,
        "security_counter": counter, "load_address": load_addr,
        "payload_size": payload_size, "target_slot": target_slot,
        "vector_word": vector_word,
    }
    err = ""
    if magic != IMAGE_MAGIC or hdr_ver != HEADER_VERSION:
        err = f"invalid header magic/version in slot {slot}"
    elif target_slot != slot:
        err = f"slot {slot} header target_slot={target_slot}"
    elif load_addr != base + PAYLOAD_OFFSET:
        err = f"slot {slot} header load_address=0x{load_addr:08X}"
    elif not (0 < payload_size <= SLOT_SIZE - PAYLOAD_OFFSET):
        err = f"slot {slot} header payload_size={payload_size}"
    elif (vector_word & 0xFFFF) != PAYLOAD_OFFSET or (vector_word >> 16) != 98:
        err = f"slot {slot} header vector word=0x{vector_word:08X}"
    return None if err else h, dump.line_for(base), err


def _results(run: RunData) -> list[tuple[int | None, int | None, int | None, int, str]]:
    """(station, image id, code, t, raw) from gateway rx RESULT and station RESULT lines."""
    out: list[tuple[int | None, int | None, int | None, int, str]] = []
    for e in run.gw:
        if e.direction == "rx" and e.ftype == "RESULT":
            out.append((e.st, _int_or_none(e.fields.get("id")),
                        _int_or_none(e.fields.get("code")), e.t, e.raw))
    for e in run.st:
        if e.kind == "RESULT" and e.st in STATIONS:
            out.append((e.st, _int_or_none(e.fields.get("id")),
                        _int_or_none(e.fields.get("code")), e.t, e.raw))
    return out


def _int_or_none(value: Any) -> int | None:
    return int(value) if isinstance(value, int) else None


def check_all_updated(run: RunData) -> Outcome:
    failures: list[str] = []
    for st in STATIONS:
        confirmed = [e for e in run.gw if e.direction == "rx" and e.ftype == "CONFIRMED"
                     and e.st == st and version_major(e.fields.get("ver")) == 2]
        hellos = [e for e in run.gw if e.direction == "rx" and e.ftype == "HELLO" and e.st == st]
        if not confirmed:
            line = hellos[-1].raw if hellos else run.last_line(st)
            failures.append(_failure(st, "confirmed", line, "no CONFIRMED v2 from station"))
        if not hellos:
            failures.append(_failure(st, "final-hello", run.last_line(st),
                                     "no HELLO from station"))
        elif version_major(hellos[-1].fields.get("ver")) != 2:
            failures.append(_failure(st, "final-hello", hellos[-1].raw,
                                     f"final HELLO ver={hellos[-1].fields.get('ver')} is not v2"))
    confirmed_by_st: dict[int, list[GwEvent]] = {st: [] for st in STATIONS}
    for e in run.gw:
        if e.direction == "rx" and e.ftype == "CONFIRMED" and e.st in STATIONS:
            confirmed_by_st[e.st].append(e)
    for st in STATIONS:
        trial_boots = [e for e in run.st if e.kind == "BOOT" and e.st == st
                       and (_int_or_none(e.fields.get("trial")) or 0) == 1]
        trial_boots.sort(key=lambda e: e.t)
        for conf in confirmed_by_st[st]:
            prior = [b for b in trial_boots if b.t < conf.t]
            if not prior:
                continue
            boot = prior[-1]
            statuses = [e for e in run.gw if e.direction == "tx" and e.ftype == "STATUS?"
                        and e.st == st and boot.t < e.t < conf.t]
            if not statuses:
                failures.append(_failure(
                    st, "confirm-before-status", conf.raw,
                    f"CONFIRMED at {conf.t / 1e6:.3f}s without a gateway STATUS? after the "
                    f"trial BOOT at {boot.t / 1e6:.3f}s"))
        all_boots = [e for e in run.st if e.kind == "BOOT" and e.st == st]
        for boot in trial_boots:
            later_boots = [e for e in all_boots if e.t > boot.t]
            later_terms = [e for e in run.st if e.kind == "ROLLBACK" and e.st == st
                           and e.t > boot.t]
            later_conf = [c for c in confirmed_by_st[st] if c.t > boot.t]
            candidates: list[tuple[int, str, Any]] = []
            if later_boots:
                candidates.append((later_boots[0].t, "boot", later_boots[0]))
            if later_terms:
                candidates.append((later_terms[0].t, "rollback", later_terms[0]))
            if later_conf:
                candidates.append((later_conf[0].t, "confirmed", later_conf[0]))
            if not candidates:
                if run.virt_us - boot.t > TRIAL_CONFIRM_LIMIT_US:
                    failures.append(_failure(
                        st, "trial-timeout", boot.raw,
                        f"trial BOOT attempts={boot.fields.get('attempts')} has no reset, "
                        "CONFIRMED or ROLLBACK before the end of the run"))
                continue
            nxt_t, nxt_kind, nxt_ev = min(candidates, key=lambda c: c[0])
            gap = nxt_t - boot.t
            if gap > TRIAL_CONFIRM_LIMIT_US:
                failures.append(_failure(
                    st, "trial-timeout", boot.raw,
                    f"trial BOOT attempts={boot.fields.get('attempts')} waited "
                    f"{gap / 1e6:.1f}s before {nxt_kind} (spec timeout is 20 s)"))
            if nxt_kind == "boot" and gap > 15_000_000 and \
                    (_int_or_none(nxt_ev.fields.get("trial")) or 0) == 1:
                # A reset after the 20 s trial timeout must persist the attempt count.
                pre = _int_or_none(boot.fields.get("attempts")) or 0
                post = _int_or_none(nxt_ev.fields.get("attempts")) or 0
                if post <= pre:
                    failures.append(_failure(
                        st, "trial-attempts", nxt_ev.raw,
                        f"attempts {post} not above {pre} after trial BOOT at "
                        f"{boot.t / 1e6:.3f}s"))
    if failures:
        return _fail("all-updated", failures)
    return _ok("all-updated", f"all {len(STATIONS)} stations CONFIRMED v2 and end on v2")


def check_resume_after_cut(run: RunData) -> Outcome:
    cuts = [d for d in run.drv if d.kind == "CUT" and d.st == 1]
    if not cuts:
        return _fail("resume-after-cut", [_failure(
            1, "cut", run.last_line(1, ("drv",)), "no DRV CUT line for st=1")])
    cut = cuts[0]
    progress = [e for e in run.st if e.kind == "PROGRESS" and e.st == 1 and e.t <= cut.t]
    if not progress:
        return _fail("resume-after-cut", [_failure(
            1, "durable-progress", cut.raw, "no PROGRESS line before the cut")])
    durable = max(int(e.fields.get("off", 0)) for e in progress)
    gets_after = [e for e in run.gw if e.direction == "rx" and e.ftype == "GET"
                  and e.st == 1 and e.t > cut.t]
    failures: list[str] = []
    if not gets_after:
        failures.append(_failure(1, "resume-get", cut.raw, "no GET after the cut"))
    else:
        first = gets_after[0]
        off = int(first.fields.get("off", -1))
        if off == 0:
            failures.append(_failure(1, "resume-get", first.raw,
                                     f"transfer restarted at offset 0 (durable {durable})"))
        elif off < durable:
            failures.append(_failure(1, "resume-get", first.raw,
                                     f"resumed at {off}, before durable offset {durable}"))
    offers = [e for e in run.gw if e.direction == "tx" and e.ftype == "OFFER" and e.st == 1]
    image_size = None
    if offers:
        image_size = _int_or_none(offers[-1].fields.get("size"))
    data = [e for e in run.gw if e.direction == "tx" and e.ftype == "DATA" and e.st == 1]
    total = sum(_int_or_none(e.fields.get("len")) or 0 for e in data)
    if image_size is None or image_size <= 0:
        line = offers[-1].raw if offers else run.last_line(1)
        failures.append(_failure(1, "offer-size", line, "no OFFER size for st=1"))
    else:
        limit = int(RESUME_LIMIT_FACTOR * image_size)
        if total > limit:
            line = data[-1].raw if data else cut.raw
            failures.append(_failure(1, "total-bytes", line,
                                     f"DATA bytes {total} exceed limit {limit} (1.25 x {image_size})"))
    if failures:
        return _fail("resume-after-cut", failures)
    return _ok("resume-after-cut",
               f"st=1 resumed at {int(gets_after[0].fields.get('off', -1))} >= durable {durable}; "
               f"bytes={total} limit={limit}")


def check_commit_cut(run: RunData) -> Outcome:
    cuts = [d for d in run.drv if d.kind == "CUT" and d.st == 3]
    if not cuts:
        return _fail("commit-cut", [_failure(
            3, "cut", run.last_line(3, ("drv",)), "no DRV CUT line for st=3")])
    cut = cuts[0]
    failures: list[str] = []
    # RESULT code 0 is a promise: once the station sent it, a cut at any later moment must
    # leave the image booting as a trial (SPEC section 5); before it, v1 active is allowed.
    result_ok = [r for r in _results(run)
                 if r[0] == 3 and r[2] == 0 and r[3] <= cut.t]
    promised = bool(result_ok)
    boots = [e for e in run.st if e.kind == "BOOT" and e.st == 3 and e.t >= cut.t]
    if not boots:
        failures.append(_failure(3, "boot-after-cut", cut.raw, "no BOOT line after the cut"))
    else:
        boot = boots[0]
        ver = version_major(boot.fields.get("ver"))
        slot = _int_or_none(boot.fields.get("slot"))
        trial = _int_or_none(boot.fields.get("trial")) or 0
        if promised:
            allowed = ver == 2 and slot == 1 and trial == 1
            expected = "v2 trial (RESULT code 0 was sent before the cut)"
        else:
            allowed = (ver == 1 and slot == 0 and trial == 0) or (
                ver == 2 and slot == 1 and trial == 1)
            expected = "v1 active or v2 trial"
        if not allowed:
            failures.append(_failure(
                3, "boot-after-cut", boot.raw,
                f"state ver={boot.fields.get('ver')} slot={slot} trial={trial} "
                f"is not {expected}"))
    for halt in (e for e in run.st if e.kind == "BOOT_HALT" and e.st == 3 and e.t >= cut.t):
        failures.append(_failure(3, "boot-halt", halt.raw, "BOOT_HALT after the cut"))
    rec, rec_line, err = _newest_journal(run, 3)
    if err:
        failures.append(_failure(3, "flash-journal", rec_line, err))
    else:
        header, header_line, herr = _slot_header(run, 3, rec["active_slot"])
        if herr:
            failures.append(_failure(3, "flash-state", header_line, herr))
        elif header["security_counter"] != rec["security_counter"]:
            failures.append(_failure(
                3, "flash-state", header_line,
                f"active slot header counter {header['security_counter']} != journal "
                f"{rec['security_counter']}"))
    if failures:
        return _fail("commit-cut", failures)
    if promised:
        return _ok("commit-cut",
                   "st=3 boots v2 trial after the commit cut that followed RESULT ok; "
                   "final flash is valid")
    return _ok("commit-cut", "st=3 boots consistently after the commit cut and final flash is valid")


def check_trial_cut(run: RunData) -> Outcome:
    cuts = [d for d in run.drv if d.kind == "CUT" and d.st == 2]
    if not cuts:
        return _fail("trial-cut", [_failure(
            2, "cut", run.last_line(2, ("drv",)), "no DRV CUT line for st=2")])
    cut = cuts[0]
    failures: list[str] = []
    before = [e for e in run.st if e.kind == "BOOT" and e.st == 2 and e.t < cut.t
              and _int_or_none(e.fields.get("trial")) == 1]
    if not before:
        failures.append(_failure(2, "trial-boot", cut.raw, "no trial BOOT line before the cut"))
    after = [e for e in run.st if e.kind == "BOOT" and e.st == 2 and e.t > cut.t]
    if not after:
        failures.append(_failure(2, "trial-reboot", cut.raw, "no BOOT line after the cut"))
    elif before:
        pre_attempts = _int_or_none(before[-1].fields.get("attempts")) or 0
        post_attempts = _int_or_none(after[0].fields.get("attempts")) or 0
        if post_attempts <= pre_attempts:
            failures.append(_failure(
                2, "attempt-count", after[0].raw,
                f"attempts {post_attempts} not above {pre_attempts}: the cut was not counted"))
    confirmed = [e for e in run.gw if e.direction == "rx" and e.ftype == "CONFIRMED"
                 and e.st == 2 and e.t > cut.t and version_major(e.fields.get("ver")) == 2]
    if not confirmed:
        line = after[0].raw if after else cut.raw
        failures.append(_failure(2, "confirmed-after-cut", line,
                                 "no CONFIRMED v2 from st=2 after the trial cut"))
    if failures:
        return _fail("trial-cut", failures)
    return _ok("trial-cut", "st=2 trial cut raised attempts and it later CONFIRMED v2")


def check_rollback(run: RunData) -> Outcome:
    offers = [e for e in run.gw if e.direction == "tx" and e.ftype == "OFFER" and e.st == 2
              and _int_or_none(e.fields.get("id")) == 4]
    if not offers:
        confirmed = [e for e in run.gw if e.direction == "rx" and e.ftype == "CONFIRMED"
                     and e.st == 2]
        hellos = [e for e in run.gw if e.direction == "rx" and e.ftype == "HELLO" and e.st == 2]
        last_lines = sorted(confirmed + hellos, key=lambda e: e.t)
        if not confirmed:
            line = last_lines[-1].raw if last_lines else run.last_line(2)
            msg = "v2-bad was never offered because the gateway has no CONFIRMED from st=2"
        else:
            line = last_lines[-1].raw if last_lines else run.last_line(2)
            msg = "no OFFER of image id 4 (v2-bad) to st=2: plan not due or image missing"
        return _fail("rollback", [_failure(2, "v2bad-offer", line, msg)])
    offer = offers[0]
    failures: list[str] = []
    bad_boots = [e for e in run.st if e.kind == "BOOT" and e.st == 2 and e.t >= offer.t
                 and _int_or_none(e.fields.get("id")) == 4]
    for boot in bad_boots:
        attempts = _int_or_none(boot.fields.get("attempts")) or 0
        if attempts > 3:
            failures.append(_failure(2, "attempts", boot.raw,
                                     f"v2-bad trial attempt {attempts} > 3"))
    rollbacks = [e for e in run.st if e.kind == "ROLLBACK" and e.st == 2 and e.t >= offer.t]
    if not rollbacks:
        line = bad_boots[-1].raw if bad_boots else offer.raw
        failures.append(_failure(2, "rollback", line, "no ROLLBACK line after v2-bad"))
    else:
        rb = rollbacks[0]
        to_slot = _int_or_none(rb.fields.get("to"))
        rb_ver = version_major(rb.fields.get("ver"))
        attempts = _int_or_none(rb.fields.get("attempts"))
        if to_slot != 1 or rb_ver != 2:
            failures.append(_failure(
                2, "rollback-target", rb.raw,
                f"rolled back to slot={to_slot} ver={rb.fields.get('ver')}, expected slot=1 v2"))
        if attempts is not None and attempts > 3:
            failures.append(_failure(2, "rollback-attempts", rb.raw,
                                     f"rollback after {attempts} attempts (> 3)"))
        hellos = [e for e in run.gw if e.direction == "rx" and e.ftype == "HELLO"
                  and e.st == 2 and e.t >= rb.t]
        if not hellos:
            failures.append(_failure(2, "hello-after-rollback", rb.raw,
                                     "no HELLO after rollback"))
        elif version_major(hellos[0].fields.get("ver")) != 2 or \
                _int_or_none(hellos[0].fields.get("slot")) != 1:
            failures.append(_failure(
                2, "hello-after-rollback", hellos[0].raw,
                f"reports ver={hellos[0].fields.get('ver')} slot={hellos[0].fields.get('slot')}"))
    if failures:
        return _fail("rollback", failures)
    return _ok("rollback", "st=2 rolled back to last confirmed v2 within 3 attempts and reported it")


def _journal_forged(run: RunData, forged_ids: set[int],
                    event_prefix: str) -> tuple[list[str], list[str]]:
    failures: list[str] = []
    evidence: list[str] = []
    for st in STATIONS:
        dump = run.flash.get(st)
        if dump is None or not dump.journal_complete():
            line = dump.line_for(JOURNAL_BASE) if dump is not None else f"(no FLASH lines st={st})"
            failures.append(_failure(st, f"{event_prefix}-journal", line,
                                     "flash dump missing journal sectors"))
            continue
        for page in (0, 1):
            base = page * JOURNAL_PAGE
            page_bytes = bytes(dump.journal[base:base + JOURNAL_PAGE])
            for off in range(0, JOURNAL_PAGE, JOURNAL_RECORD):
                rec_bytes = page_bytes[off:off + JOURNAL_RECORD]
                if not _ref.journal_valid(rec_bytes):
                    continue
                rec = _parse_journal(rec_bytes)
                if rec["ota_image_id"] not in forged_ids:
                    continue
                marked = rec["trial"] == 1 or rec["pending_slot"] == rec["active_slot"]
                if marked:
                    addr = JOURNAL_BASE + base + off
                    line = dump.line_for(addr)
                    evidence.append(line)
                    failures.append(_failure(
                        st, f"{event_prefix}-journal", line,
                        f"journal record generation={rec['generation']} "
                        f"active={rec['active_slot']} pending={rec['pending_slot']} "
                        f"trial={rec['trial']} ota_image_id={rec['ota_image_id']}"))
    return failures, evidence


def check_forged_rejected(run: RunData) -> Outcome:
    results = _results(run)
    forged = [r for r in results if r[2] == 1]
    failures: list[str] = []
    evidence: list[str] = []
    raid_forged = [e for e in run.raid if e.action == "tx" and e.ftype == "DATA"
                   and e.fields.get("tag") == "forged"]
    if raid_forged:
        forged_sts = sorted({e.st for e in raid_forged if e.st is not None})
        forged_ids = {_int_or_none(e.fields.get("id")) for e in raid_forged} - {None}
        first_t = min(e.t for e in raid_forged)
        evidence.extend([e.raw for e in raid_forged[:3]])
        if 2 not in forged_sts:
            failures.append(_failure(2, "forged-attack", raid_forged[0].raw,
                                     "raider did not serve the forged stream to st=2"))
        st2_hit = [r for r in forged if r[0] == 2 and r[1] in forged_ids and r[3] >= first_t]
        if not st2_hit:
            failures.append(_failure(
                2, "forged-reject", raid_forged[0].raw,
                "st=2 did not reject the raider's forged id with RESULT code=1 after the stream"))
    else:
        if not forged:
            return _fail("forged-rejected", [_failure(
                2, "forged-reject", run.last_line(2),
                "no RESULT code=1 (bad signature) in the logs")])
        st2 = [r for r in forged if r[0] == 2]
        if not st2:
            failures.append(_failure(2, "forged-reject", forged[0][4],
                                     "st=2 did not reject the forged image with code 1"))
        forged_ids = {r[1] for r in forged if r[1] is not None}
    if not forged_ids:
        failures.append(_failure(2, "forged-reject",
                                 forged[0][4] if forged else run.last_line(2),
                                 "forged RESULT line has no image id"))
        if failures:
            return _fail("forged-rejected", failures, evidence)
    gateway_offered_ids = {_int_or_none(e.fields.get("id"))
                           for e in run.gw if e.direction == "tx" and e.ftype == "OFFER"}
    reused_ids = forged_ids & gateway_offered_ids
    distinct_ids = forged_ids - reused_ids
    if distinct_ids:
        forged_checked_j = _journal_forged(run, distinct_ids, "forged")
        failures.extend(forged_checked_j[0])
        evidence.extend(forged_checked_j[1])
    for fid in reused_ids:
        code1 = [r for r in forged if r[1] == fid]
        rej_t = min(r[3] for r in code1) if code1 else None
        if rej_t is None:
            continue
        next_offers = [e for e in run.gw if e.direction == "tx" and e.ftype == "OFFER"
                       and e.st == 2 and _int_or_none(e.fields.get("id")) == fid
                       and e.t > rej_t]
        cutoff = min((e.t for e in next_offers), default=run.virt_us)
        attacked = {e.st for e in raid_forged if e.st is not None} or {2}
        for e in run.st:
            if e.kind == "BOOT" and e.st in attacked and \
                    _int_or_none(e.fields.get("id")) == fid and e.t < cutoff:
                failures.append(_failure(
                    e.st, "forged-boot", e.raw,
                    f"forged image id {fid} was booted before the gateway re-offered it"))
                evidence.append(e.raw)
    for e in run.st:
        if e.kind == "BOOT" and _int_or_none(e.fields.get("id")) in distinct_ids:
            failures.append(_failure(e.st, "forged-boot", e.raw,
                                     f"forged image id {e.fields.get('id')} was booted"))
            evidence.append(e.raw)
    if raid_forged:
        slots = set()
        for fid in forged_ids:
            offers = [e for e in run.gw if e.direction == "tx" and e.ftype == "OFFER"
                      and _int_or_none(e.fields.get("id")) == fid]
            for e in offers:
                sl = _int_or_none(e.fields.get("slot"))
                if sl in (0, 1):
                    slots.add(sl)
        verified = [b for b in run.bl if b.rc == 0 and b.sha_us > 0 and b.sig_us > 0
                    and (not slots or b.slot in slots)]
        if not verified:
            line = raid_forged[-1].raw
            failures.append(_failure(
                2, "bootloader-verify", line,
                "no bootloader verification (rc=0 sha_us>0 sig_us>0) of the forged target slot"))
    if failures:
        return _fail("forged-rejected", failures, evidence)
    return _ok("forged-rejected",
               f"st=2 rejected forged id(s) {sorted(forged_ids)} and none became active/trial")


def check_downgrade_rejected(run: RunData) -> Outcome:
    results = [r for r in _results(run) if r[2] == 2]
    failures: list[str] = []
    downgrade_offers = [e for e in run.raid
                        if e.action == "tx" and e.ftype == "OFFER"
                        and e.fields.get("tag") == "downgrade"]
    downgrade_ids = {_int_or_none(e.fields.get("id")) for e in downgrade_offers} - {None}
    if run.raid and not downgrade_ids:
        failures.append(_failure(None, "downgrade-offer", run.raid[0].raw,
                                 "raider log has no downgrade OFFER"))
    for st in STATIONS:
        if downgrade_ids:
            # Every downgrade offer the raider made must be rejected with code 2 by every
            # station (the v0 counter 0 offer and the signed counter-1 offer alike).
            for did in sorted(downgrade_ids):
                station_results = [r for r in results if r[0] == st and r[1] == did]
                if not station_results:
                    offer = next((e for e in downgrade_offers
                                  if _int_or_none(e.fields.get("id")) == did), None)
                    line = offer.raw if offer is not None else run.last_line(st)
                    failures.append(_failure(
                        st, "downgrade-reject", line,
                        f"no RESULT code=2 (downgrade) from this station for raider "
                        f"downgrade id={did}"))
        else:
            station_results = [r for r in results if r[0] == st]
            if not station_results:
                failures.append(_failure(
                    st, "downgrade-reject", run.last_line(st),
                    "no RESULT code=2 (downgrade) from this station"))
        rec, rec_line, err = _newest_journal(run, st)
        if err:
            failures.append(_failure(st, "flash-journal", rec_line, err))
            continue
        if rec["security_counter"] != 2:
            failures.append(_failure(
                st, "security-counter", rec_line,
                f"newest journal security_counter={rec['security_counter']}, expected 2"))
        header, header_line, herr = _slot_header(run, st, rec["active_slot"])
        if herr:
            failures.append(_failure(st, "active-header", header_line, herr))
        elif header["security_counter"] != 2:
            failures.append(_failure(
                st, "security-counter", header_line,
                f"active slot header security_counter={header['security_counter']}, expected 2"))
    if downgrade_ids:
        for st in STATIONS:
            dump = run.flash.get(st)
            if dump is None or not dump.journal_complete():
                continue
            for page in (0, 1):
                base = page * JOURNAL_PAGE
                page_bytes = bytes(dump.journal[base:base + JOURNAL_PAGE])
                for off in range(0, JOURNAL_PAGE, JOURNAL_RECORD):
                    rec_bytes = page_bytes[off:off + JOURNAL_RECORD]
                    if not _ref.journal_valid(rec_bytes):
                        continue
                    rec = _parse_journal(rec_bytes)
                    if rec["ota_image_id"] in downgrade_ids:
                        line = dump.line_for(JOURNAL_BASE + base + off)
                        failures.append(_failure(
                            st, "downgrade-journal", line,
                            f"downgrade image id {rec['ota_image_id']} was written to the journal"))
    if failures:
        return _fail("downgrade-rejected", failures)
    ids = ",".join(str(i) for i in sorted(downgrade_ids))
    return _ok("downgrade-rejected",
               f"all 3 stations rejected downgrade id(s) [{ids}] with code 2; final counters are 2")


def check_truncated_rejected(run: RunData) -> Outcome:
    results = _results(run)
    truncated = [r for r in results if r[2] == 4]
    failures: list[str] = []
    evidence: list[str] = []
    raid_offer = [e for e in run.raid if e.action == "tx" and e.ftype == "OFFER"
                  and e.fields.get("tag") == "truncated"]
    if raid_offer:
        evidence.append(raid_offer[0].raw)
        trunc_ids = {_int_or_none(e.fields.get("id")) for e in raid_offer} - {None}
        if not [r for r in truncated if r[0] == 3 and r[1] in trunc_ids]:
            failures.append(_failure(
                3, "truncated-reject", raid_offer[0].raw,
                "st=3 did not reject the raider's truncated OFFER with RESULT code=4"))
    elif not truncated:
        return _fail("truncated-rejected", [_failure(
            3, "truncated-reject", run.last_line(3),
            "no RESULT code=4 (truncated) in the logs")])
    else:
        st3 = [r for r in truncated if r[0] == 3]
        if not st3:
            failures.append(_failure(3, "truncated-reject", truncated[0][4],
                                     "st=3 did not reject the truncated image with code 4"))
        trunc_ids = {r[1] for r in truncated if r[1] is not None}
    if not trunc_ids:
        failures.append(_failure(3, "truncated-reject",
                                 truncated[0][4] if truncated else run.last_line(3),
                                 "truncated RESULT line has no image id"))
    else:
        failures_j, evidence_j = _journal_forged(run, trunc_ids, "truncated")
        failures.extend(failures_j)
        evidence.extend(evidence_j)
        for e in run.st:
            if e.kind == "BOOT" and _int_or_none(e.fields.get("id")) in trunc_ids:
                failures.append(_failure(e.st, "truncated-boot", e.raw,
                                         f"truncated image id {e.fields.get('id')} was booted"))
                evidence.append(e.raw)
    if failures:
        return _fail("truncated-rejected", failures, evidence)
    return _ok("truncated-rejected",
               f"st=3 rejected truncated id(s) {sorted(trunc_ids)} and none became trial")


def check_erase_discipline(run: RunData) -> Outcome:
    # Running slot over time per station from HELLO, CONFIRMED and BOOT lines.
    timeline: dict[int, list[tuple[int, int]]] = {st: [] for st in STATIONS}
    for e in run.gw:
        if e.direction == "rx" and e.ftype in ("HELLO", "CONFIRMED"):
            slot = _int_or_none(e.fields.get("slot"))
            if slot in (0, 1):
                timeline[e.st].append((e.t, slot))
    for e in run.st:
        if e.kind == "BOOT" and e.st in STATIONS:
            slot = _int_or_none(e.fields.get("slot"))
            if slot in (0, 1):
                timeline[e.st].append((e.t, slot))
    for st in STATIONS:
        timeline[st].sort()
    failures: list[str] = []
    journal_erases: dict[int, list[StEvent]] = {st: [] for st in STATIONS}
    for e in run.st:
        if e.kind != "ERASE" or e.st not in STATIONS:
            continue
        sector = _int_or_none(e.fields.get("sector"))
        if sector is None:
            failures.append(_failure(e.st, "erase-sector", e.raw, "ERASE line has no sector"))
            continue
        if sector in (1, 2):
            journal_erases[e.st].append(e)
            continue
        running = 0
        for t, slot in timeline[e.st]:
            if t <= e.t:
                running = slot
            else:
                break
        if sector == 5 and running == 0:
            failures.append(_failure(e.st, "erase-running-slot", e.raw,
                                     "erased slot A (sector 5) while running slot A"))
        elif sector == 6 and running == 1:
            failures.append(_failure(e.st, "erase-running-slot", e.raw,
                                     "erased slot B (sector 6) while running slot B"))
    slot_of: dict[int, int] = {}
    for e in run.gw:
        if e.direction == "tx" and e.ftype == "OFFER":
            iid = _int_or_none(e.fields.get("id"))
            sl = _int_or_none(e.fields.get("slot"))
            if iid is not None and sl in (0, 1):
                slot_of.setdefault(iid, sl)
    for e in run.raid:
        if e.action == "tx" and e.ftype == "OFFER":
            iid = _int_or_none(e.fields.get("id"))
            sl = _int_or_none(e.fields.get("slot"))
            if iid is not None and sl in (0, 1):
                slot_of.setdefault(iid, sl)
    first_write: dict[tuple[int, int], tuple[int, str]] = {}
    for e in run.gw:
        if e.direction == "rx" and e.ftype == "GET":
            iid = _int_or_none(e.fields.get("id"))
            if e.st in STATIONS and iid is not None:
                key = (e.st, iid)
                if key not in first_write or e.t < first_write[key][0]:
                    first_write[key] = (e.t, e.raw)
    for e in run.st:
        if e.kind == "RESULT" and e.st in STATIONS:
            code = _int_or_none(e.fields.get("code"))
            iid = _int_or_none(e.fields.get("id"))
            if iid is not None and code not in (2, 3):
                key = (e.st, iid)
                if key not in first_write or e.t < first_write[key][0]:
                    first_write[key] = (e.t, e.raw)
    for (st, iid), (t_ev, ev_line) in sorted(first_write.items()):
        sl = slot_of.get(iid)
        if sl is None:
            continue
        sector = 5 + sl
        erased = [e for e in run.st if e.kind == "ERASE" and e.st == st
                  and _int_or_none(e.fields.get("sector")) == sector and e.t <= t_ev]
        if not erased:
            failures.append(_failure(
                st, "erase-before-write", ev_line,
                f"no TS ERASE of sector={sector} (slot {'AB'[sl]}) before the first write of "
                f"image id {iid}"))
    for st in STATIONS:
        if len(journal_erases[st]) > 4:
            line = journal_erases[st][4].raw
            failures.append(_failure(
                st, "journal-erases", line,
                f"{len(journal_erases[st])} journal-sector erases > 4"))
    if failures:
        return _fail("erase-discipline", failures)
    return _ok("erase-discipline", "no running slot erased; journal erases <= 4 per station")


def check_airtime(run: RunData) -> Outcome:
    failures: list[str] = []
    details: list[str] = []
    for st in STATIONS:
        # Only the gateway's own OFFER frames define a station's budget: one image's budget
        # per distinct image id offered to that station, so a raider offer cannot raise it.
        offers = [e for e in run.gw if e.direction == "tx" and e.ftype == "OFFER" and e.st == st]
        if not offers:
            failures.append(_failure(st, "offer", run.last_line(st), "no OFFER to station"))
            continue
        sizes: dict[int, int] = {}
        for e in offers:
            image_id = _int_or_none(e.fields.get("id"))
            size = _int_or_none(e.fields.get("size"))
            if image_id is None or size is None or size <= 0:
                continue
            if size > sizes.get(image_id, 0):
                sizes[image_id] = size
        if not sizes:
            failures.append(_failure(st, "offer-size", offers[-1].raw,
                                     "OFFER has no valid id and size"))
            continue
        limit = sum(int(AIR_LIMIT_FACTOR * size) + AIR_LIMIT_EXTRA
                    for size in sizes.values())
        total = 0
        last_line = run.last_line(st)
        for e in run.gw:
            if e.st != st:
                continue
            if e.direction == "tx":
                if e.ftype == "DATA":
                    total += FRAME_OVERHEAD + 5 + (_int_or_none(e.fields.get("len")) or 0)
                elif e.ftype in FRAME_PAYLOAD:
                    total += FRAME_OVERHEAD + FRAME_PAYLOAD[e.ftype]
                else:
                    continue
                last_line = e.raw
            elif e.ftype in FRAME_PAYLOAD:
                total += FRAME_OVERHEAD + FRAME_PAYLOAD[e.ftype]
                last_line = e.raw
        if total > limit:
            n_images = len(sizes)
            failures.append(_failure(
                st, "airtime", last_line,
                f"radio bytes {total} > limit {limit} "
                f"({n_images} image{'s' if n_images != 1 else ''}, "
                f"1.5 x size + {AIR_LIMIT_EXTRA} each)"))
        n_images = len(sizes)
        details.append(f"st={st}:{total}/{limit} "
                       f"({n_images} image{'s' if n_images != 1 else ''})")
    if failures:
        return _fail("airtime", failures)
    return _ok("airtime", "radio bytes within limit: " + " ".join(details))


def check_no_halt(run: RunData) -> Outcome:
    failures: list[str] = []
    for halt in (e for e in run.st if e.kind == "BOOT_HALT" and e.st in STATIONS):
        failures.append(_failure(halt.st, "boot-halt", halt.raw, "station logged BOOT_HALT"))
    for st in STATIONS:
        hellos = [e for e in run.gw if e.direction == "rx" and e.ftype == "HELLO" and e.st == st]
        if not hellos:
            failures.append(_failure(st, "hello-gap", run.last_line(st),
                                     f"no rx HELLO from station within {run.virt_us // 1_000_000}s"))
            continue
        prev_t = 0
        prev_line = hellos[0].raw
        for e in hellos:
            if e.t - prev_t > NO_HALT_GAP_US:
                failures.append(_failure(
                    st, "hello-gap", prev_line,
                    f"no rx HELLO for {(e.t - prev_t) / 1e6:.1f}s "
                    f"(until {e.raw}) before > 25s"))
            prev_t = e.t
            prev_line = e.raw
        if run.virt_us - prev_t > NO_HALT_GAP_US:
            failures.append(_failure(
                st, "hello-gap", prev_line,
                f"no rx HELLO for {(run.virt_us - prev_t) / 1e6:.1f}s until end of run"))
    if failures:
        return _fail("no-halt", failures)
    return _ok("no-halt", "no BOOT_HALT and every station answered within 25 s")


CHECK_FUNCS = {
    "all-updated": check_all_updated,
    "resume-after-cut": check_resume_after_cut,
    "commit-cut": check_commit_cut,
    "trial-cut": check_trial_cut,
    "rollback": check_rollback,
    "forged-rejected": check_forged_rejected,
    "downgrade-rejected": check_downgrade_rejected,
    "truncated-rejected": check_truncated_rejected,
    "erase-discipline": check_erase_discipline,
    "airtime": check_airtime,
    "no-halt": check_no_halt,
}


def evaluate(gateway_lines: Iterable[str], driver_lines: Iterable[str],
             flash_lines: Iterable[str], station_lines: Iterable[str] = (),
             virt_s: int = DEFAULT_VIRT_S,
             raider_lines: Iterable[str] = ()) -> dict[str, Outcome]:
    run = parse_run(gateway_lines, driver_lines, flash_lines, station_lines, virt_s,
                    raider_lines=raider_lines)
    return {cid: CHECK_FUNCS[cid](run) for cid in CHECK_ORDER}


def render_line(outcome: Outcome) -> str:
    status = "PASS" if outcome.passed else "FAIL"
    return f"{status} {outcome.check_id:<18} {outcome.detail}"


def check(gateway_lines: Iterable[str], driver_lines: Iterable[str],
          flash_lines: Iterable[str], station_lines: Iterable[str] = (),
          virt_s: int = DEFAULT_VIRT_S,
          raider_lines: Iterable[str] = ()) -> tuple[bool, list[str]]:
    outcomes = evaluate(gateway_lines, driver_lines, flash_lines, station_lines, virt_s,
                        raider_lines=raider_lines)
    lines = [render_line(outcomes[cid]) for cid in CHECK_ORDER]
    return all(o.passed for o in outcomes.values()), lines


def _read_lines(path: Path) -> list[str]:
    return path.read_text(errors="replace").splitlines()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--gateway", type=Path, required=True, help="gateway radio log (n3.log)")
    ap.add_argument("--driver", type=Path, required=True, help="power-cut driver log")
    ap.add_argument("--flash-dir", type=Path, required=True,
                    help="directory (or file) of FLASH dump lines")
    ap.add_argument("--station", type=Path, action="append", default=[],
                    help="station console log (TS lines); repeatable")
    ap.add_argument("--raider", type=Path, default=None,
                    help="raider console log (RAID lines)")
    ap.add_argument("--virt-s", type=int, default=DEFAULT_VIRT_S,
                    help=f"run length in virtual seconds (default {DEFAULT_VIRT_S})")
    ap.add_argument("--output", type=Path, required=True, help="output directory")
    args = ap.parse_args(argv)
    if args.virt_s <= 0:
        ap.error("--virt-s must be a positive integer")
    if args.flash_dir.is_dir():
        flash_paths = sorted(p for p in args.flash_dir.iterdir() if p.is_file())
    else:
        flash_paths = [args.flash_dir]
    if not flash_paths:
        ap.error(f"--flash-dir {args.flash_dir} has no flash dump files")
    gateway_lines = _read_lines(args.gateway)
    driver_lines = _read_lines(args.driver)
    flash_lines: list[str] = []
    for path in flash_paths:
        flash_lines.extend(_read_lines(path))
    station_lines: list[str] = []
    for path in args.station:
        station_lines.extend(_read_lines(path))
    raider_lines: list[str] = []
    if args.raider is not None and args.raider.is_file():
        raider_lines = _read_lines(args.raider)

    outcomes = evaluate(gateway_lines, driver_lines, flash_lines, station_lines,
                        virt_s=args.virt_s, raider_lines=raider_lines)
    lines = [render_line(outcomes[cid]) for cid in CHECK_ORDER]

    for candidate in ("/opt/labkit",
                      str(Path(__file__).resolve().parent.parent.parent / "labkit")):
        if Path(candidate).is_dir() and candidate not in sys.path:
            sys.path.insert(0, candidate)
    from labkit import Results  # noqa: E402

    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant="full")
    results.build(True)
    results.run_info(virtual_seconds=args.virt_s, gateway=str(args.gateway),
                     driver=str(args.driver), flash_dir=str(args.flash_dir),
                     station_logs=[str(p) for p in args.station])
    with contextlib.redirect_stdout(sys.stderr):
        for cid in CHECK_ORDER:
            group, weight, title = CHECKS[cid]
            outcome = outcomes[cid]
            results.check(cid, title, outcome.passed, group=group, weight=weight,
                          required=True, detail=outcome.detail, evidence=outcome.evidence)
        results.log("gateway", args.gateway)
        results.log("driver", args.driver)
        for i, path in enumerate(args.station):
            results.log(f"station {i}", path)
        if args.raider is not None:
            results.log("raider", args.raider)
        for path in flash_paths:
            results.log(f"flash {path.name}", path)
    print("\n".join(lines))
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.output)


if __name__ == "__main__":
    raise SystemExit(main())