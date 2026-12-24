#!/usr/bin/env python3
"""pytest for the Python mirror sp_ref.py and the C trace equivalence.

usage:
    python3 -m pytest -q trusted/tests/test_sp_ref.py trusted/tests/test_equivalence.py
"""

from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("sp_ref", COMMON_DIR / "sp_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["sp_ref"] = module
    spec.loader.exec_module(module)
    return module


ref = _load_ref()


def test_crc32_check_value() -> None:
    assert ref.crc32(b"123456789") == 0xCBF43926
    assert ref.crc32(b"") == 0


def test_frame_build_layout_and_roundtrip_through_parser() -> None:
    payload = ref.hello_pack(ref.Hello(0x0201, ref.SLOT_B, 0x0C, 0x1234, 0xDEADBEEF))
    frame = ref.frame_build(0x10, 0x01, ref.T_HELLO, 7, payload)
    assert len(frame) == ref.OVERHEAD + len(payload)
    assert frame[0] == ref.SYNC and frame[5:7] == bytes([len(payload), 0])
    p = ref.Parser()
    got = None
    for b in frame:
        got = p.feed(b)
    assert got is not None and got.type == ref.T_HELLO and got.payload == payload
    assert p.crc_errors == 0 and p.len_errors == 0 and p.sync_skips == 0


def test_parser_bad_crc_and_noise() -> None:
    payload = ref.result_pack(ref.Result(1, ref.RESULT_OK))
    good = ref.frame_build(0x10, 0x01, ref.T_RESULT, 3, payload)
    bad = bytearray(good)
    bad[-1] ^= 1
    p = ref.Parser()
    for b in b"\x00\x00":
        assert p.feed(b) is None
    assert p.sync_skips == 2
    for b in bad:
        assert p.feed(b) is None
    assert p.crc_errors == 1
    # after the bad frame's sync byte, the next 14 bytes (none of them 0x7E) are skipped
    assert p.sync_skips == 14
    # the parser is back in sync: the next good frame is delivered
    got = None
    for b in good:
        got = p.feed(b)
    assert got is not None and got.seq == 3 and got.payload == payload
    assert p.crc_errors == 1 and p.sync_skips == 14


def test_parser_too_long_payload_is_len_error() -> None:
    over = bytes([ref.SYNC, 1, 2, ref.T_GET, 0, (ref.MAX_PAYLOAD + 1) & 0xFF, (ref.MAX_PAYLOAD + 1) >> 8, 0, 0, 0, 0])
    p = ref.Parser()
    for b in over:
        assert p.feed(b) is None
    assert p.len_errors == 1


def test_payload_roundtrips() -> None:
    h = ref.Hello(0x0201, ref.SLOT_B, 0x0C, 0x1234, 0xDEADBEEF)
    assert ref.hello_unpack(ref.hello_pack(h)) == h
    o = ref.Offer(0x0301, 3, 0xABCD, ref.SLOT_A, 9)
    assert ref.offer_unpack(ref.offer_pack(o)) == o
    g = ref.Get(5, 0x1234, 512)
    assert ref.get_unpack(ref.get_pack(g)) == g
    assert ref.data_unpack(ref.data_pack(5, 0x10, b"\x01\x02")) == (5, 0x10, b"\x01\x02")
    r = ref.Result(5, ref.RESULT_TRUNCATED)
    assert ref.result_unpack(ref.result_pack(r)) == r
    c = ref.Confirmed(0x0200, ref.SLOT_A, 7)
    assert ref.confirmed_unpack(ref.confirmed_pack(c)) == c
    with pytest.raises(ValueError):
        ref.hello_unpack(b"\x00")
    assert ref.payload_len_ok(ref.T_STATUS, 0) and not ref.payload_len_ok(ref.T_STATUS, 1)
    assert ref.payload_len_ok(ref.T_DATA, ref.DATA_MAX_LEN)
    assert not ref.payload_len_ok(ref.T_DATA, ref.DATA_MAX_LEN + 1)


def test_header_pack_parse_and_checks() -> None:
    payload = bytes((i * 7 + 3) & 0xFF for i in range(128))
    h = ref.Header(
        image_version=0x20001,
        security_counter=2,
        load_address=ref.SLOT_A_BASE + ref.PAYLOAD_OFFSET,
        payload_size=len(payload),
        target_slot=ref.SLOT_A,
        flags=ref.FLAG_REQUIRES_CONFIRM,
        signature=b"\xa5" * ref.SIG_LEN,
    )
    header = ref.header_pack(h)
    assert len(header) == ref.HEADER_SIZE and header[0x100:] == b"\xff" * (ref.HEADER_SIZE - 0x100)
    assert header[0x80:0x84] == bytes([0x00, 0x04, 98, 0])
    h.sha256 = ref.image_hash(header, payload)
    header = ref.header_pack(h)
    image = header + payload
    assert ref.image_check(image, ref.SLOT_A) == ref.IMAGE_OK
    assert ref.image_check(image, ref.SLOT_B) == ref.IMAGE_ERR_SLOT
    assert ref.image_check(image[:-1], ref.SLOT_A) == ref.IMAGE_ERR_SIZE
    bad = bytearray(image)
    bad[ref.HEADER_SIZE] ^= 0xFF
    assert ref.image_check(bytes(bad), ref.SLOT_A) == ref.IMAGE_ERR_HASH


def test_journal_pack_unpack_roundtrip() -> None:
    rec = ref.JournalRecord(
        generation=0x01020304, active_slot=1, pending_slot=0, trial=1, attempts=2,
        security_counter=5, ota_image_id=4, ota_progress=13456)
    packed = ref.journal_pack(rec)
    assert len(packed) == ref.JOURNAL_RECORD_SIZE == 32
    assert ref.journal_valid(packed)
    unpacked = ref.journal_unpack(packed)
    assert unpacked.magic == ref.JOURNAL_MAGIC
    assert unpacked.generation == rec.generation
    assert unpacked.active_slot == rec.active_slot
    assert unpacked.pending_slot == rec.pending_slot
    assert unpacked.trial == rec.trial
    assert unpacked.attempts == rec.attempts
    assert unpacked.security_counter == rec.security_counter
    assert unpacked.ota_image_id == rec.ota_image_id
    assert unpacked.ota_progress == rec.ota_progress
    assert unpacked.crc32 == struct.unpack_from("<I", packed, 0x18)[0]
    assert unpacked.crc32 == ref.crc32(packed[:0x18])
    with pytest.raises(ValueError):
        ref.journal_unpack(packed[:28])


def test_journal_newest_skips_torn_record() -> None:
    page = bytearray(b"\xff" * ref.JOURNAL_PAGE_SIZE)
    for k in range(3):
        rec = ref.journal_pack(ref.JournalRecord(generation=k + 1, active_slot=ref.SLOT_A))
        page[k * ref.JOURNAL_RECORD_SIZE : (k + 1) * ref.JOURNAL_RECORD_SIZE] = rec
    torn = ref.journal_pack(ref.JournalRecord(generation=99, active_slot=ref.SLOT_A))
    page[3 * ref.JOURNAL_RECORD_SIZE : 4 * ref.JOURNAL_RECORD_SIZE] = b"\xff" * 4 + torn[4:]
    idx = ref.journal_newest(bytes(page))
    assert idx == 2
    assert ref.journal_valid(bytes(page[2 * ref.JOURNAL_RECORD_SIZE : 3 * ref.JOURNAL_RECORD_SIZE]))
    assert not ref.journal_valid(bytes(page[3 * ref.JOURNAL_RECORD_SIZE : 4 * ref.JOURNAL_RECORD_SIZE]))
    assert ref.journal_newest(b"\xff" * ref.JOURNAL_PAGE_SIZE) == -1