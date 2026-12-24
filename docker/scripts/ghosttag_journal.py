#!/usr/bin/env python3
"""Trusted decoding of the GhostTag journal bytes read from emulated flash.

This module is shared by the swarm script generator (trusted flash image) and
the validator (post-run decoding).  It implements the record format and the
lease/uncertain-slot rules of ide/problem/problem.md, not the participant's
code.
"""

from __future__ import annotations

import random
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
    uncertain_slot: SlotInfo | None = None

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
    uncertain_slot = None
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
                uncertain_slot = info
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
                uncertain_slot = info
    return Scan(
        data=data,
        newest=newest,
        uncertain=uncertain,
        slots=slots,
        records=records,
        uncertain_slot=uncertain_slot,
    )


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
    if scan.uncertain_slot is not None:
        invalid = scan.uncertain_slot
        detail += (
            f" followed by an invalid slot page {invalid.page} "
            f"slot {invalid.slot} ({invalid.reason}); two-lease skip applies"
        )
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


# --- Field histories: what a tag that was in use before the run has in flash ---
#
# A journal page holds 102 records and one record covers 16 epochs of 2 s, so an
# 8 s run on blank flash never fills a page.  The harness therefore gives two tags
# the flash of a tag that has been in the field.  Every image below is produced by
# the rules of the statement (boot, lease, torn write, rollover), slot by slot.


@dataclass(frozen=True)
class FieldHistory:
    image: bytes
    description: str


class _TagLife:
    """The journal of a conforming tag, one reservation at a time."""

    def __init__(self, seed: int) -> None:
        self.journal = empty_journal()
        self.page = 0
        self.slot = 0
        self.generation = 0
        self.epoch = 0
        self.erase_count = 0
        self.key = seed_to_key(seed)

    def _advance(self, steps: int) -> None:
        self.key = ratchet_to_epoch(self.key, self.epoch, self.epoch + steps)
        self.epoch += steps

    def reserve(self, damage: str = "") -> None:
        """Write the record of the next lease and use the lease up.

        damage "body" is a power cut inside the body write, "bitflip" a committed
        record that lost one bit of its key afterwards.  The boot that follows
        skips two leases, because the damaged record may have been the newest.
        """
        if self.slot == RECORDS_PER_PAGE:
            self.page = 1 - self.page
            self.slot = 0
            start = self.page * PAGE_SIZE
            self.journal[start : start + PAGE_SIZE] = b"\xff" * PAGE_SIZE
            self.erase_count += 1
        resume = self.epoch + LEASE_EPOCHS
        raw = bytearray(
            make_record(
                self.generation + 1,
                resume,
                self.erase_count,
                ratchet_to_epoch(self.key, self.epoch, resume),
            )
        )
        if damage == "body":
            raw[20:] = b"\xff" * (RECORD_SIZE - 20)
        elif damage == "bitflip":
            raw[21] ^= 0x04
        put_slot(self.journal, self.page, self.slot, bytes(raw))
        self.slot += 1
        if damage:
            self._advance(SKIP_EPOCHS)
        else:
            self.generation += 1
            self._advance(LEASE_EPOCHS)


def reset_tag_history(seed: int, sector: int) -> FieldHistory:
    """Flash of the tag that loses power in the run.

    One slot is left on the page that is in use, and the slot before it is a
    committed record with one flipped key bit.  So the first boot of the run must
    refuse the bad CRC, skip two leases and use the last slot, and the next
    reservation must roll over to the other page.  Page and earlier torn slots
    are drawn from the sector.
    """
    draw = random.Random(f"ghosttag-reset-{sector}")
    life = _TagLife(seed)
    page = sector % 2
    torn = set(draw.sample(range(4, 96), draw.randint(1, 4)))
    while (life.page, life.slot) != (page, RECORDS_PER_PAGE - 2):
        life.reserve("body" if life.page == page and life.slot in torn else "")
    life.reserve("bitflip")
    return FieldHistory(
        bytes(life.journal),
        f"page {page} in use, {len(torn)} earlier torn slots, slot "
        f"{RECORDS_PER_PAGE - 2} with a flipped key bit, one free slot",
    )


def clean_tag_history(seed: int, sector: int) -> FieldHistory:
    """Flash of a tag that was switched off cleanly after two rollovers.

    The newest record is on page 0 and page 1 is full of older ones, so the
    record with the highest generation is not the last one in address order.
    """
    draw = random.Random(f"ghosttag-clean-{sector}")
    life = _TagLife(seed)
    used = draw.randint(3, 40)
    while not (life.erase_count == 2 and life.slot == used):
        life.reserve()
    return FieldHistory(
        bytes(life.journal), f"page 0 in use up to slot {used - 1}, page 1 full of older records"
    )


def torn_reservation(image: bytes) -> tuple[int, bytes]:
    """The other page after a power cut between the body and the commit write.

    ``image`` is the journal of a tag whose page is full.  Its next boot erases
    the other page, writes bytes 0..35 of the record into slot 0 and loses power.
    Returns (page, 4096 bytes).
    """
    scan = scan_journal(image)
    newest = scan.newest
    page = 1 - newest.page if newest is not None else 1
    generation = 1
    resume = LEASE_EPOCHS
    erase_count = 1
    key = b"\x00" * 16
    if newest is not None:
        boot = expected_boot(scan)
        generation = boot["generation"]
        resume = boot["resume_epoch"]
        erase_count = newest.erase_count + 1
        key = ratchet_to_epoch(newest.key, newest.resume_epoch, resume)
    raw = make_record(generation, resume, erase_count, key, commit=False)
    return page, raw + b"\xff" * (PAGE_SIZE - RECORD_SIZE)


def reference_boot(image: bytes, seed: int) -> bytes:
    """The journal after one conforming boot from ``image`` (its lease record)."""
    scan = scan_journal(image)
    boot = expected_boot(scan)
    if scan.newest is None:
        page, first, erase_count = 0, 0, 0
        key = ratchet_from_seed(seed, boot["resume_epoch"])
    else:
        page, first = scan.newest.page, scan.newest.slot + 1
        erase_count = scan.newest.erase_count
        key = ratchet_to_epoch(
            scan.newest.key, scan.newest.resume_epoch, boot["resume_epoch"]
        )
    journal = bytearray(image)
    slot = first
    while slot < RECORDS_PER_PAGE and not _all_erased(
        bytes(journal[page * PAGE_SIZE + slot * RECORD_SIZE :][:RECORD_SIZE])
    ):
        slot += 1
    if slot == RECORDS_PER_PAGE:
        page = 1 - page if scan.newest is not None else 0
        slot = 0
        journal[page * PAGE_SIZE : (page + 1) * PAGE_SIZE] = b"\xff" * PAGE_SIZE
        erase_count += 1
    put_slot(
        journal,
        page,
        slot,
        make_record(boot["generation"], boot["resume_epoch"], erase_count, key),
    )
    return bytes(journal)


def journal_after(before: bytes, seed: int, renewals: int) -> bytes:
    """The journal after one conforming boot and ``renewals`` lease renewals."""
    journal = reference_boot(before, seed)
    for _ in range(renewals):
        # A renewal stores the record a clean boot from the same flash would.
        journal = reference_boot(journal, seed)
    return journal


def boot_record_error(before: bytes, after: bytes, seed: int) -> str:
    """Compare the lease record a boot wrote with the statement's rules.

    ``before`` is the flash the boot started from, ``after`` a later dump of the
    same tag.  Returns "" when ``after`` holds exactly the record the rules
    require, at its slot, and otherwise what is wrong.
    """
    wanted = reference_boot(before, seed)
    start = scan_journal(before)
    boot = expected_boot(start)
    record = scan_journal(wanted).newest
    raw = after[record.offset : record.offset + RECORD_SIZE]
    if raw == record.raw:
        return ""
    where = f"page {record.page} slot {record.slot}"
    info, got = inspect_slot(after, record.page, record.slot)
    rule = (
        f"expected generation {record.generation}, resume_epoch {record.resume_epoch}, "
        f"erase_count {record.erase_count} (RAM epoch {boot['epoch']}"
        + (", two-lease skip" if start.uncertain else "")
        + ")"
    )
    if got is None:
        state = "erased" if info.erased else info.reason
        return f"{where} holds no committed record ({state}); {rule}"
    if (got.generation, got.resume_epoch, got.erase_count) == (
        record.generation,
        record.resume_epoch,
        record.erase_count,
    ):
        return f"{where} stores a key that is not the ratchet key of epoch {record.resume_epoch}"
    return (
        f"{where} has generation {got.generation}, resume_epoch {got.resume_epoch}, "
        f"erase_count {got.erase_count}; {rule}"
    )
