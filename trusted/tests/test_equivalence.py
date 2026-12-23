#!/usr/bin/env python3
"""The C trace printed by sp_trace.c must equal the sp_ref.py trace line for line.

usage:
    python3 -m pytest -q trusted/tests/test_equivalence.py
"""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TESTS_DIR = Path(__file__).resolve().parent
COMMON_DIR = TESTS_DIR.parent / "common"
TRACE_BIN = TESTS_DIR / "sp_trace"


def _load_ref() -> Any:
    spec = importlib.util.spec_from_file_location("sp_ref", COMMON_DIR / "sp_ref.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules["sp_ref"] = module
    spec.loader.exec_module(module)
    return module


ref = _load_ref()


def _hex(data: bytes) -> str:
    return data.hex()


def _parse_result_line(name: str, p: Any, ftype: int = 0, seq: int = 0, dst: int = 0, src: int = 0,
                       payload: bytes = b"", got: int = 1) -> str:
    if got == 1:
        head = f"{name} ok {dst} {src} {ftype:02x} {seq:02x} {len(payload)} {_hex(payload)}"
    else:
        head = f"{name} got {got}"
    return f"{head} crc={p.crc_errors} len={p.len_errors} sync={p.sync_skips}"


def python_lines() -> list[str]:
    lines = [f"crc {ref.crc32(b'123456789'):08x}", f"crc empty {ref.crc32(b''):08x}"]

    hello = ref.Hello(0x0201, ref.SLOT_B, 0x0C, 0x1234, 0xDEADBEEF)
    offer = ref.Offer(0x0201, 2, 0xF000, ref.SLOT_A, 0x5A)
    get = ref.Get(0x5A, 0x400, 512)
    res = ref.Result(0x5A, ref.RESULT_BAD_SIGNATURE)
    conf = ref.Confirmed(0x0201, ref.SLOT_A, 0x5A)
    data8 = bytes([0x10, 0x20, 0x30, 0x40, 0x50, 0x60, 0x70, 0x80])

    lines.append(f"payload 01 {_hex(ref.hello_pack(hello))}")
    lines.append(f"payload 02 {_hex(ref.offer_pack(offer))}")
    lines.append(f"payload 03 {_hex(ref.get_pack(get))}")
    lines.append(f"payload 04 {_hex(ref.data_pack(0x5A, 0x400, data8))}")
    lines.append(f"payload 05 {_hex(ref.result_pack(res))}")
    lines.append(f"payload 06 {_hex(ref.confirmed_pack(conf))}")

    good_payload = ref.hello_pack(hello)
    good = ref.frame_build(ref.ADDR_GATEWAY, ref.ADDR_STATION_MIN, ref.T_HELLO, 7, good_payload)
    offer_frame = ref.frame_build(
        ref.ADDR_STATION_MIN, ref.ADDR_GATEWAY, ref.T_OFFER, 9, ref.offer_pack(offer)
    )

    p = ref.Parser()
    f = None
    for b in good:
        f = p.feed(b)
    assert f is not None
    lines.append(_parse_result_line("parse good", p, f.type, f.seq, f.dst, f.src, f.payload))

    bad = bytearray(good)
    bad[-1] ^= 0x01
    p = ref.Parser()
    got = 0
    for b in bad:
        if p.feed(b):
            got += 1
    lines.append(_parse_result_line("parse badcrc", p, got=got))

    # A bad frame followed by a good one: the rescan after the CRC failure finds the good frame
    # and delivers it in the same feed when its last byte arrives.
    badframe = bytearray(good)
    badframe[-1] ^= 0x01
    p = ref.Parser()
    out = []
    for b in bytes(badframe) + offer_frame:
        fr = p.feed(b)
        if fr is not None:
            out.append(f"[{len(out) + 1}:{fr.type:02x} seq={fr.seq} len={len(fr.payload)}]")
    lines.append(
        f"parse split {' '.join(out)} got={len(out)} crc={p.crc_errors} len={p.len_errors} sync={p.sync_skips}"
    )

    # a frame split across two feeds (a padding byte between the halves: the frame is broken
    # unless the halves are fed back to back); here the halves are fed back to back with a
    # pause between them, and the frame completes on its last byte.
    p = ref.Parser()
    fr = None
    for b in good[:5]:
        assert p.feed(b) is None
    for b in good[5:]:
        fr = p.feed(b) or fr
    assert fr is not None
    lines.append(
        f"parse split2 {fr.type:02x} {fr.seq} {len(fr.payload)} crc={p.crc_errors} sync={p.sync_skips}"
    )

    over = bytes(
        [ref.SYNC, 0x01, 0x02, ref.T_GET, 0x00, (ref.MAX_PAYLOAD + 1) & 0xFF, (ref.MAX_PAYLOAD + 1) >> 8]
        + [0, 0, 0, 0]
    )
    p = ref.Parser()
    got = 0
    for b in over:
        if p.feed(b):
            got += 1
    lines.append(_parse_result_line("parse len", p, got=got))

    lines.append(f"sha256 abc {__import__('hashlib').sha256(b'abc').hexdigest()}")
    lines.append(f"sha256 123456789 {__import__('hashlib').sha256(b'123456789').hexdigest()}")

    payload = bytes((i * 7 + 3) & 0xFF for i in range(128))
    h = ref.Header(
        image_version=0x00020001,
        security_counter=2,
        load_address=ref.SLOT_A_BASE + ref.PAYLOAD_OFFSET,
        payload_size=len(payload),
        target_slot=ref.SLOT_A,
        flags=ref.FLAG_REQUIRES_CONFIRM,
        signature=b"\xa5" * ref.SIG_LEN,
    )
    header = ref.header_pack(h)
    h.sha256 = ref.image_hash(header, payload)
    header = ref.header_pack(h)
    image = header + payload
    lines.append(f"header {_hex(header)}")
    lines.append(
        f"image check A {ref.image_check(image, ref.SLOT_A)} B {ref.image_check(image, ref.SLOT_B)}"
    )
    tampered = bytearray(image)
    tampered[ref.HEADER_SIZE + 5] ^= 0xFF
    lines.append(f"image check tampered {ref.image_check(bytes(tampered), ref.SLOT_A)}")
    lines.append(f"image check short {ref.image_check(image[:-1], ref.SLOT_A)}")
    tampered = bytearray(image)
    tampered[0x1C] ^= 0x02
    lines.append(f"image check flags hashed {ref.image_check(bytes(tampered), ref.SLOT_A)}")
    tampered = bytearray(image)
    tampered[0x80] ^= 0x04
    lines.append(f"image check vector word {ref.image_check(bytes(tampered), ref.SLOT_A)}")

    page = bytearray(b"\xff" * ref.JOURNAL_PAGE_SIZE)
    for k in range(3):
        r = ref.JournalRecord(
            generation=k + 1,
            active_slot=ref.SLOT_A,
            pending_slot=ref.SLOT_B,
            trial=1 if k == 2 else 0,
            attempts=k,
            security_counter=k + 1,
            ota_image_id=0x40 + k,
            ota_progress=k * 1024,
        )
        rec = ref.journal_pack(r)
        page[k * ref.JOURNAL_RECORD_SIZE : (k + 1) * ref.JOURNAL_RECORD_SIZE] = rec
        lines.append(f"journal {k} {_hex(rec)}")
    torn = ref.journal_pack(
        ref.JournalRecord(generation=99, active_slot=ref.SLOT_A, pending_slot=ref.SLOT_B)
    )
    page[3 * ref.JOURNAL_RECORD_SIZE : 4 * ref.JOURNAL_RECORD_SIZE] = b"\xff" * 4 + torn[4:]
    idx = ref.journal_newest(bytes(page))
    valid = ref.journal_valid(bytes(page[idx * ref.JOURNAL_RECORD_SIZE : (idx + 1) * ref.JOURNAL_RECORD_SIZE])) if idx >= 0 else 0
    lines.append(f"journal newest {idx} valid={int(valid)}")
    torn_valid = ref.journal_valid(bytes(page[3 * ref.JOURNAL_RECORD_SIZE : 4 * ref.JOURNAL_RECORD_SIZE]))
    lines.append(f"journal torn valid {int(torn_valid)}")
    return lines


@pytest.fixture(scope="module")
def c_lines() -> list[str]:
    subprocess.run(["make", "-C", str(TESTS_DIR), "sp_trace"], check=True)
    out = subprocess.run([str(TRACE_BIN)], cwd=TESTS_DIR, capture_output=True, text=True, check=True)
    return out.stdout.splitlines()


def test_vector_counts_match(c_lines: list[str]) -> None:
    assert len(c_lines) == len(python_lines())


def test_every_vector_line_matches(c_lines: list[str]) -> None:
    for i, (c_line, py_line) in enumerate(zip(c_lines, python_lines())):
        assert c_line == py_line, f"line {i + 1} differs:\n  C:  {c_line}\n  py: {py_line}"