#!/usr/bin/env python3
"""Trusted decoding of the GhostTag journal bytes read from emulated flash.

This module is shared by the swarm script generator (trusted flash image) and
the validator (post-run decoding).  It implements the record format and the
lease/uncertain-slot rules of ide/problem/problem.md, not the participant's
code.
"""

from __future__ import annotations

import struct
import zlib
from dataclasses import dataclass

JOURNAL_BASE = 0x000FD000
JOURNAL_SIZE = 8192
PAGE_SIZE = 4096
PAGE_COUNT = 2
RECORD_SIZE = 40
RECORDS_PER_PAGE = PAGE_SIZE // RECORD_SIZE  # 102
JOURNAL_MAGIC = 0x47535452
JOURNAL_COMMIT = 0xC01117ED
LEASE_EPOCHS = 16
SKIP_EPOCHS = 2 * LEASE_EPOCHS


@dataclass(frozen=True)
class Record:
    generation: int
    resume_epoch: int
    erase_count: int
    key: bytes
    page: int
    slot: int
    offset: int
    raw: bytes


@dataclass(frozen=True)
class SlotInfo:
    page: int
    slot: int
    offset: int
    erased: bool
    valid: bool
    reason: str
    magic: int | None = None
    generation: int | None = None
    resume_epoch: int | None = None
    commit: int | None = None
    crc_ok: bool | None = None


@dataclass
class Scan:
    data: bytes
    newest: Record | None
    uncertain: bool
    slots: dict[tuple[int, int], SlotInfo]
    records: list[Record]

    def nearest_invalid(self) -> SlotInfo | None:
        if not self.slots:
            return None
        for key in sorted(self.slots):
            info = self.slots[key]
            if not info.erased and not info.valid:
                return info
        return None


def read_u32_le(data: bytes, offset: int = 0) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def write_u32_le(value: int) -> bytes:
    return struct.pack("<I", value & 0xFFFFFFFF)


def read_u64_le(data: bytes, offset: int = 0) -> int:
    return struct.unpack_from("<Q", data, offset)[0]


def write_u64_le(value: int) -> bytes:
    return struct.pack("<Q", value & 0xFFFFFFFFFFFFFFFF)


def rotate_left(value: int, shift: int) -> int:
    return ((value << shift) | (value >> (64 - shift))) & 0xFFFFFFFFFFFFFFFF


def _sip_round(v0: int, v1: int, v2: int, v3: int) -> tuple[int, int, int, int]:
    v0 = (v0 + v1) & 0xFFFFFFFFFFFFFFFF
    v1 = rotate_left(v1, 13)
    v1 ^= v0
    v0 = rotate_left(v0, 32)
    v2 = (v2 + v3) & 0xFFFFFFFFFFFFFFFF
    v3 = rotate_left(v3, 16)
    v3 ^= v2
    v0 = (v0 + v3) & 0xFFFFFFFFFFFFFFFF
    v3 = rotate_left(v3, 21)
    v3 ^= v0
    v2 = (v2 + v1) & 0xFFFFFFFFFFFFFFFF
    v1 = rotate_left(v1, 17)
    v1 ^= v2
    v2 = rotate_left(v2, 32)
    return v0, v1, v2, v3


def siphash24(key: bytes, message: bytes) -> int:
    """Canonical SipHash-2-4, matching the statement's contract."""
    if len(key) != 16:
        raise ValueError("SipHash key must be 16 bytes")
    k0 = read_u64_le(key, 0)
    k1 = read_u64_le(key, 8)
    v0 = 0x736F6D6570736575 ^ k0
    v1 = 0x646F72616E646F6D ^ k1
    v2 = 0x6C7967656E657261 ^ k0
    v3 = 0x7465646279746573 ^ k1
    full = len(message) & ~7
    for offset in range(0, full, 8):
        word = read_u64_le(message, offset)
        v3 ^= word
        v0, v1, v2, v3 = _sip_round(v0, v1, v2, v3)
        v0, v1, v2, v3 = _sip_round(v0, v1, v2, v3)
        v0 ^= word
    tail = (len(message) & 0xFF) << 56
    for index, byte in enumerate(message[full:]):
        tail |= byte << (8 * index)
    v3 ^= tail
    v0, v1, v2, v3 = _sip_round(v0, v1, v2, v3)
    v0, v1, v2, v3 = _sip_round(v0, v1, v2, v3)
    v0 ^= tail
    v2 ^= 0xFF
    for _ in range(4):
        v0, v1, v2, v3 = _sip_round(v0, v1, v2, v3)
    return v0 ^ v1 ^ v2 ^ v3


def seed_to_key(seed: int) -> bytes:
    low = (seed ^ 0xA5A5D3C7F00DBAAD) & 0xFFFFFFFFFFFFFFFF
    high = (rotate_left(seed, 29) ^ 0x6C7967656E657261) & 0xFFFFFFFFFFFFFFFF
    return write_u64_le(low) + write_u64_le(high)


def ratchet_step(key: bytes, next_epoch: int) -> bytes:
    prefix = bytes([0x52]) + write_u32_le(next_epoch)
    lane0 = siphash24(key, prefix + b"\x00")
    lane1 = siphash24(key, prefix + b"\x01")
    return write_u64_le(lane0) + write_u64_le(lane1)


def ratchet_key_from_key(key: bytes, steps: int) -> bytes:
    """Advance a key by ``steps`` ratchet epochs (the epoch value is ignored
    only in the statement's derivation? No: the statement hashes next_epoch,
    which the caller must supply; kept for callers that track epochs)."""
    raise NotImplementedError("use ratchet_to_epoch")


def ratchet_to_epoch(key: bytes, start_epoch: int, end_epoch: int) -> bytes:
    current = key
    for epoch in range(start_epoch + 1, end_epoch + 1):
        current = ratchet_step(current, epoch)
    return current


def ratchet_from_seed(seed: int, epoch: int) -> bytes:
    return ratchet_to_epoch(seed_to_key(seed), 0, epoch)


def payload_eid(key: bytes, epoch: int, sector: int) -> int:
    message = bytes([0x45]) + write_u32_le(epoch) + write_u32_le(sector)
    return siphash24(key, message)


def _all_erased(raw: bytes) -> bool:
    combined = 0xFF
    for byte in raw:
        combined &= byte
    return combined == 0xFF


def inspect_slot(data: bytes, page: int, slot: int) -> tuple[SlotInfo, Record | None]:
    offset = page * PAGE_SIZE + slot * RECORD_SIZE
    raw = data[offset : offset + RECORD_SIZE]
    if len(raw) < RECORD_SIZE:
        return (
            SlotInfo(page, slot, offset, False, False, "short slot"),
            None,
        )
    if _all_erased(raw):
        return SlotInfo(page, slot, offset, True, False, "erased"), None
    magic = read_u32_le(raw, 0)
    commit = read_u32_le(raw, 36)
    recorded_crc = read_u32_le(raw, 32)
    crc_ok = (zlib.crc32(raw[:32]) & 0xFFFFFFFF) == recorded_crc
    generation = read_u32_le(raw, 4)
    resume_epoch = read_u32_le(raw, 8)
    reason = ""
    if magic != JOURNAL_MAGIC:
        reason = f"magic 0x{magic:08x} is not 0x{JOURNAL_MAGIC:08x}"
    elif commit != JOURNAL_COMMIT:
        reason = f"commit 0x{commit:08x} is not 0x{JOURNAL_COMMIT:08x}"
    elif not crc_ok:
        reason = f"crc 0x{recorded_crc:08x} does not cover the body"
    info = SlotInfo(
        page=page,
        slot=slot,
        offset=offset,
        erased=False,
        valid=reason == "",
        reason=reason,
        magic=magic,
        generation=generation,
        resume_epoch=resume_epoch,
        commit=commit,
        crc_ok=crc_ok,
    )
    if reason:
        return info, None
    record = Record(
        generation=generation,
        resume_epoch=resume_epoch,
        erase_count=read_u32_le(raw, 12),
        key=raw[16:32],
        page=page,
        slot=slot,
        offset=offset,
        raw=raw,
    )
    return info, record


def scan_journal(data: bytes) -> Scan:
    if len(data) != JOURNAL_SIZE:
        raise ValueError(f"journal image is {len(data)} bytes, expected {JOURNAL_SIZE}")
    slots: dict[tuple[int, int], SlotInfo] = {}
    records: list[Record] = []
    newest: Record | None = None
    for page in range(PAGE_COUNT):
        for slot in range(RECORDS_PER_PAGE):
            info, record = inspect_slot(data, page, slot)
            slots[(page, slot)] = info
            if info.erased:
                break
            if record is not None:
                records.append(record)
                if newest is None or record.generation > newest.generation:
                    newest = record

    uncertain = False
    if newest is not None:
        first_page = newest.page
        last_page = newest.page + 1
        page = newest.page
        first_slot = newest.slot + 1
    else:
        first_page = 0
        last_page = PAGE_COUNT
        page = 0
        first_slot = 0
    for current_page in range(first_page, last_page):
        start = first_slot if current_page == page else 0
        for slot in range(start, RECORDS_PER_PAGE):
            raw = data[
                current_page * PAGE_SIZE + slot * RECORD_SIZE :
                current_page * PAGE_SIZE + (slot + 1) * RECORD_SIZE
            ]
            if _all_erased(raw):
                break
            info, record = inspect_slot(data, current_page, slot)
            slots[(current_page, slot)] = info
            if record is None:
                uncertain = True
                break
        if uncertain:
            break
    if not uncertain and newest is not None and newest.slot + 1 == RECORDS_PER_PAGE:
        other_page = (newest.page + 1) % PAGE_COUNT
        raw = data[other_page * PAGE_SIZE : other_page * PAGE_SIZE + RECORD_SIZE]
        if not _all_erased(raw):
            info, record = inspect_slot(data, other_page, 0)
            slots[(other_page, 0)] = info
            if record is None:
                uncertain = True
    return Scan(data=data, newest=newest, uncertain=uncertain, slots=slots, records=records)


def expected_boot(scan: Scan) -> dict:
    """What a conforming boot from this journal image produces before its
    first advertisement (the lease reservation that the boot writes)."""
    if scan.newest is not None:
        epoch = scan.newest.resume_epoch + (SKIP_EPOCHS if scan.uncertain else 0)
        recovered = True
        generation = scan.newest.generation + 1
    else:
        epoch = SKIP_EPOCHS if scan.uncertain else 0
        recovered = scan.uncertain
        generation = 1
    return {
        "epoch": epoch,
        "lease_end": epoch + LEASE_EPOCHS,
        "generation": generation,
        "recovered": recovered,
        "resume_epoch": epoch + LEASE_EPOCHS,
    }


def record_summary(scan: Scan) -> str:
    if scan.newest is None:
        invalid = scan.nearest_invalid()
        if invalid is not None:
            return (
                f"no committed record in reset flash; "
                f"page {invalid.page} slot {invalid.slot} is not a record "
                f"({invalid.reason})"
            )
        return "no committed record in reset flash (all slots erased)"
    record = scan.newest
    detail = (
        f"newest committed record page {record.page} slot {record.slot} "
        f"generation {record.generation} resume_epoch {record.resume_epoch}"
    )
    if scan.uncertain:
        invalid = None
        for key in sorted(scan.slots):
            info = scan.slots[key]
            if not info.erased and not info.valid:
                invalid = info
                break
        if invalid is not None:
            detail += (
                f" followed by an invalid slot page {invalid.page} "
                f"slot {invalid.slot} ({invalid.reason}); two-lease skip applies"
            )
        else:
            detail += "; an uncertain slot follows; two-lease skip applies"
    return detail


def make_record(
    generation: int,
    resume_epoch: int,
    erase_count: int,
    key: bytes,
    *,
    commit: bool = True,
    corrupt_crc: bool = False,
) -> bytes:
    raw = bytearray(b"\xff" * RECORD_SIZE)
    struct.pack_into("<I", raw, 0, JOURNAL_MAGIC)
    struct.pack_into("<I", raw, 4, generation)
    struct.pack_into("<I", raw, 8, resume_epoch)
    struct.pack_into("<I", raw, 12, erase_count)
    raw[16:32] = key
    crc = zlib.crc32(bytes(raw[:32])) & 0xFFFFFFFF
    if corrupt_crc:
        crc ^= 0x1
    struct.pack_into("<I", raw, 32, crc)
    if commit:
        struct.pack_into("<I", raw, 36, JOURNAL_COMMIT)
    return bytes(raw)


def empty_journal() -> bytearray:
    return bytearray(b"\xff" * JOURNAL_SIZE)


def put_slot(journal: bytearray, page: int, slot: int, raw: bytes) -> None:
    offset = page * PAGE_SIZE + slot * RECORD_SIZE
    journal[offset : offset + len(raw)] = raw