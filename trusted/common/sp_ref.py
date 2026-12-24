#!/usr/bin/env python3
"""Python mirror of the SkyPatch trusted C library (spec sections 3, 4 and 5 item 3).

Same functions and constants as `sp_crc32.c`, `sp_frame.c`, `sp_image.c`, `sp_journal.c` in
`trusted/common` with the `sp_` prefix dropped. `tests/test_equivalence.py` compares the C trace
with this module byte for byte. Also has `verify_image` / `main` for the signing tool.

Usage:
    python3 -m pytest -q trusted/tests/test_sp_ref.py
    python3 sp_ref.py verify IMAGE --key PUB
"""

from __future__ import annotations

import argparse
import hashlib
import struct
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path

SYNC = 0x7E
HEADER_LEN = 7
OVERHEAD = 11
MAX_PAYLOAD = 517
MAX_FRAME = MAX_PAYLOAD + OVERHEAD
MAX_DATA = 512

ADDR_GATEWAY = 0x10
ADDR_STATION_MIN = 0x01
ADDR_STATION_MAX = 0x03
ADDR_BROADCAST = 0xFF

T_HELLO = 0x01
T_OFFER = 0x02
T_GET = 0x03
T_DATA = 0x04
T_RESULT = 0x05
T_CONFIRMED = 0x06
T_STATUS = 0x07

SLOT_A = 0
SLOT_B = 1

RESULT_OK = 0
RESULT_BAD_SIGNATURE = 1
RESULT_DOWNGRADE = 2
RESULT_WRONG_SLOT = 3
RESULT_TRUNCATED = 4
RESULT_FLASH_ERROR = 5
RESULT_HASH_MISMATCH = 6

HELLO_LEN = 10
OFFER_LEN = 12
GET_LEN = 7
DATA_HDR_LEN = 5
DATA_MAX_LEN = DATA_HDR_LEN + MAX_DATA
RESULT_LEN = 2
CONFIRMED_LEN = 4
STATUS_LEN = 0

IMAGE_MAGIC = 0x53504B31
HEADER_VERSION = 1
HEADER_SIZE = 1024
HEADER_HASHED = 0x20
SIG_LEN = 64
HASH_LEN = 32
PAYLOAD_OFFSET = 0x400
VECTOR_OFFSET = 0x400
VECTOR_COUNT = 98
VECTOR_WORD = VECTOR_OFFSET | (VECTOR_COUNT << 16)
FLAG_REQUIRES_CONFIRM = 0x1

SLOT_A_BASE = 0x08020000
SLOT_B_BASE = 0x08040000
SLOT_SIZE = 0x20000
SLOT_PAYLOAD_MAX = SLOT_SIZE - PAYLOAD_OFFSET

IMAGE_OK = 0
IMAGE_ERR_MAGIC = -1
IMAGE_ERR_VERSION = -2
IMAGE_ERR_SLOT = -3
IMAGE_ERR_LOAD_ADDR = -4
IMAGE_ERR_SIZE = -5
IMAGE_ERR_VECTOR = -6
IMAGE_ERR_HASH = -7

JOURNAL_MAGIC = 0x53504A31
JOURNAL_RECORD_SIZE = 32
JOURNAL_PAGE_SIZE = 16384


# ---- crc32 -----------------------------------------------------------------------------


def crc32(data: bytes) -> int:
    return zlib.crc32(data) & 0xFFFFFFFF


# ---- frames ----------------------------------------------------------------------------


@dataclass
class Frame:
    dst: int = 0
    src: int = 0
    type: int = 0
    seq: int = 0
    payload: bytes = b""


def frame_build(dst: int, src: int, ftype: int, seq: int, payload: bytes) -> bytes:
    if len(payload) > MAX_PAYLOAD:
        return b""
    body = struct.pack("<BBBBH", dst, src, ftype, seq, len(payload)) + payload
    return bytes([SYNC]) + body + struct.pack("<I", crc32(body))  # body = dst..payload


@dataclass
class Parser:
    buf: bytearray = field(default_factory=lambda: bytearray(2048))
    have: int = 0
    consumed: int = 0
    crc_errors: int = 0
    len_errors: int = 0
    sync_skips: int = 0

    def _resync(self) -> None:
        start = 0
        while start < self.have and self.buf[start] != SYNC:
            start += 1
            self.sync_skips += 1
        if start > 0:
            self.have -= start
            self.buf[: self.have] = bytes(self.buf[start : start + self.have])

    def feed(self, byte: int) -> Frame | None:
        if self.consumed > 0:
            remaining = self.have - self.consumed
            self.buf[:remaining] = bytes(self.buf[self.consumed : self.have])
            self.have = remaining
            self.consumed = 0
            self._resync()
        if self.have == 0:
            if byte != SYNC:
                self.sync_skips += 1
                return None
            self.buf[0] = byte
            self.have = 1
            return None
        self.buf[self.have] = byte
        self.have += 1
        while True:
            if self.have < HEADER_LEN:
                return None
            n = self.buf[5] | (self.buf[6] << 8)
            if n > MAX_PAYLOAD:
                self.len_errors += 1
                self.have -= 1
                self.buf[: self.have] = bytes(self.buf[1 : 1 + self.have])
                self._resync()
                if self.have == 0:
                    return None
                continue
            if self.have < n + OVERHEAD:
                return None
            if crc32(bytes(self.buf[1 : HEADER_LEN + n])) == struct.unpack_from(
                "<I", self.buf, HEADER_LEN + n
            )[0]:
                frame = Frame(
                    self.buf[1],
                    self.buf[2],
                    self.buf[3],
                    self.buf[4],
                    bytes(self.buf[HEADER_LEN : HEADER_LEN + n]),
                )
                self.consumed = n + OVERHEAD
                return frame
            self.crc_errors += 1
            self.have -= 1
            self.buf[: self.have] = bytes(self.buf[1 : 1 + self.have])
            self._resync()
            if self.have == 0:
                return None


@dataclass
class Hello:
    version: int = 0
    slot: int = 0
    reset_reason: int = 0
    boot_count: int = 0
    security_counter: int = 0


@dataclass
class Offer:
    version: int = 0
    security_counter: int = 0
    size: int = 0
    slot: int = 0
    image_id: int = 0


@dataclass
class Get:
    image_id: int = 0
    offset: int = 0
    max_bytes: int = 0


@dataclass
class Result:
    image_id: int = 0
    code: int = 0


@dataclass
class Confirmed:
    version: int = 0
    slot: int = 0
    image_id: int = 0


def hello_pack(m: Hello) -> bytes:
    return struct.pack("<HBBHI", m.version, m.slot, m.reset_reason, m.boot_count, m.security_counter)


def hello_unpack(data: bytes) -> Hello:
    if len(data) != HELLO_LEN:
        raise ValueError("hello length")
    return Hello(*struct.unpack("<HBBHI", data))


def offer_pack(m: Offer) -> bytes:
    return struct.pack("<HIIBB", m.version, m.security_counter, m.size, m.slot, m.image_id)


def offer_unpack(data: bytes) -> Offer:
    if len(data) != OFFER_LEN:
        raise ValueError("offer length")
    return Offer(*struct.unpack("<HIIBB", data))


def get_pack(m: Get) -> bytes:
    return struct.pack("<BIH", m.image_id, m.offset, m.max_bytes)


def get_unpack(data: bytes) -> Get:
    if len(data) != GET_LEN:
        raise ValueError("get length")
    return Get(*struct.unpack("<BIH", data))


def data_pack(image_id: int, offset: int, data: bytes) -> bytes:
    if len(data) > MAX_DATA:
        return b""
    return struct.pack("<BI", image_id, offset) + data


def data_unpack(data: bytes) -> tuple[int, int, bytes]:
    if len(data) < DATA_HDR_LEN or len(data) > DATA_MAX_LEN:
        raise ValueError("data length")
    image_id, offset = struct.unpack_from("<BI", data, 0)
    return image_id, offset, data[DATA_HDR_LEN:]


def result_pack(m: Result) -> bytes:
    return struct.pack("<BB", m.image_id, m.code)


def result_unpack(data: bytes) -> Result:
    if len(data) != RESULT_LEN:
        raise ValueError("result length")
    return Result(*struct.unpack("<BB", data))


def confirmed_pack(m: Confirmed) -> bytes:
    return struct.pack("<HBB", m.version, m.slot, m.image_id)


def confirmed_unpack(data: bytes) -> Confirmed:
    if len(data) != CONFIRMED_LEN:
        raise ValueError("confirmed length")
    return Confirmed(*struct.unpack("<HBB", data))


def payload_len_ok(ftype: int, length: int) -> bool:
    return {
        T_HELLO: length == HELLO_LEN,
        T_OFFER: length == OFFER_LEN,
        T_GET: length == GET_LEN,
        T_DATA: DATA_HDR_LEN <= length <= DATA_MAX_LEN,
        T_RESULT: length == RESULT_LEN,
        T_CONFIRMED: length == CONFIRMED_LEN,
        T_STATUS: length == STATUS_LEN,
    }.get(ftype, False)


# ---- image header ----------------------------------------------------------------------


@dataclass
class Header:
    magic: int = IMAGE_MAGIC
    header_version: int = HEADER_VERSION
    image_version: int = 0
    security_counter: int = 0
    load_address: int = 0
    payload_size: int = 0
    target_slot: int = 0
    flags: int = 0
    sha256: bytes = bytes(HASH_LEN)
    signature: bytes = bytes(SIG_LEN)
    vector_offset: int = VECTOR_OFFSET
    vector_count: int = VECTOR_COUNT
    reserved: bytes = b"\xff" * (HEADER_SIZE - 0x100)


def slot_base(slot: int) -> int:
    return SLOT_A_BASE if slot == 0 else SLOT_B_BASE


def header_pack(h: Header) -> bytes:
    out = bytearray(b"\xff" * HEADER_SIZE)
    struct.pack_into(
        "<IIIIII",
        out,
        0,
        h.magic,
        h.header_version,
        h.image_version,
        h.security_counter,
        h.load_address,
        h.payload_size,
    )
    out[0x18] = h.target_slot & 0xFF
    struct.pack_into("<I", out, 0x1C, h.flags)
    out[0x20:0x40] = h.sha256
    out[0x40:0x80] = h.signature
    # C packs vector_offset | (vector_count << 16) into the 32-bit word at 0x80.
    struct.pack_into("<I", out, 0x80, (h.vector_offset & 0xFFFF) | ((h.vector_count & 0xFFFF) << 16))
    if len(h.reserved) != HEADER_SIZE - 0x100:
        raise ValueError("reserved length")
    out[0x100:0x400] = h.reserved
    return bytes(out)


def header_parse(data: bytes) -> Header:
    if len(data) < HEADER_SIZE:
        raise ValueError("header length")
    fields = struct.unpack_from("<IIIIII", data, 0)
    target_slot = data[0x18]
    flags = struct.unpack_from("<I", data, 0x1C)[0]
    word = struct.unpack_from("<I", data, 0x80)[0]
    return Header(
        magic=fields[0],
        header_version=fields[1],
        image_version=fields[2],
        security_counter=fields[3],
        load_address=fields[4],
        payload_size=fields[5],
        target_slot=target_slot,
        flags=flags,
        sha256=bytes(data[0x20:0x40]),
        signature=bytes(data[0x40:0x80]),
        vector_offset=word & 0xFFFF,
        vector_count=word >> 16,
        reserved=bytes(data[0x100:0x400]),
    )


def image_hash(header: bytes, payload: bytes) -> bytes:
    return hashlib.sha256(header[:HEADER_HASHED] + payload).digest()


def image_check_header(h: Header, slot: int) -> int:
    if h.magic != IMAGE_MAGIC:
        return IMAGE_ERR_MAGIC
    if h.header_version != HEADER_VERSION:
        return IMAGE_ERR_VERSION
    if h.target_slot != slot or slot > 1:
        return IMAGE_ERR_SLOT
    if h.load_address != slot_base(slot) + PAYLOAD_OFFSET:
        return IMAGE_ERR_LOAD_ADDR
    if h.payload_size == 0 or h.payload_size > SLOT_PAYLOAD_MAX:
        return IMAGE_ERR_SIZE
    if h.vector_offset != VECTOR_OFFSET or h.vector_count != VECTOR_COUNT:
        return IMAGE_ERR_VECTOR
    return IMAGE_OK


def image_check_hash(header: bytes, h: Header, payload: bytes) -> int:
    return IMAGE_OK if image_hash(header, payload) == h.sha256 else IMAGE_ERR_HASH


def image_check(image: bytes, slot: int) -> int:
    if len(image) < HEADER_SIZE:
        return IMAGE_ERR_SIZE
    h = header_parse(image)
    rc = image_check_header(h, slot)
    if rc != IMAGE_OK:
        return rc
    if len(image) - HEADER_SIZE < h.payload_size:
        return IMAGE_ERR_SIZE
    return image_check_hash(image[:HEADER_SIZE], h, image[HEADER_SIZE : HEADER_SIZE + h.payload_size])


def verify_image(image: bytes, public_key_pem: bytes) -> tuple[bool, str]:
    """Check header, payload hash and ECDSA P-256 signature over the header's sha256 field."""
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
    try:
        from cryptography.hazmat.primitives.asymmetric.utils import Prehashed
    except ImportError:
        Prehashed = hashes.Prehashed

    if len(image) < HEADER_SIZE:
        return False, "too short"
    try:
        h = header_parse(image)
    except ValueError as exc:
        return False, str(exc)
    if h.magic != IMAGE_MAGIC or h.header_version != HEADER_VERSION:
        return False, "bad magic or version"
    slot = h.target_slot
    if slot > 1:
        return False, "bad slot"
    rc = image_check_header(h, slot)
    if rc != IMAGE_OK:
        return False, f"header check {rc}"
    if len(image) - HEADER_SIZE < h.payload_size:
        return False, "truncated payload"
    if image_check_hash(image[:HEADER_SIZE], h, image[HEADER_SIZE : HEADER_SIZE + h.payload_size]) != IMAGE_OK:
        return False, "hash mismatch"
    key = serialization.load_pem_public_key(public_key_pem)
    if not isinstance(key, ec.EllipticCurvePublicKey) or not isinstance(key.curve, ec.SECP256R1):
        return False, "not a P-256 key"
    try:
        r = int.from_bytes(h.signature[:32], "big")
        s = int.from_bytes(h.signature[32:], "big")
        der = encode_dss_signature(r, s)
        key.verify(der, h.sha256, ec.ECDSA(Prehashed(hashes.SHA256())))
    except InvalidSignature:
        return False, "bad signature"
    return True, "ok"


# ---- journal ---------------------------------------------------------------------------


@dataclass
class JournalRecord:
    magic: int = JOURNAL_MAGIC
    generation: int = 0
    active_slot: int = 0
    pending_slot: int = 0
    trial: int = 0
    attempts: int = 0
    security_counter: int = 0
    ota_image_id: int = 0
    ota_progress: int = 0
    crc32: int = 0


def journal_pack(r: JournalRecord) -> bytes:
    body = struct.pack(
        "<IIBBBBIB3xI",
        JOURNAL_MAGIC,
        r.generation,
        r.active_slot,
        r.pending_slot,
        r.trial,
        r.attempts,
        r.security_counter,
        r.ota_image_id,
        r.ota_progress,
    )
    return body + struct.pack("<I", crc32(body)) + b"\xff\xff\xff\xff"


def journal_unpack(data: bytes) -> JournalRecord:
    if len(data) != JOURNAL_RECORD_SIZE:
        raise ValueError("journal length")
    f = struct.unpack("<IIBBBBIB3xII4x", data)
    return JournalRecord(f[0], f[1], f[2], f[3], f[4], f[5], f[6], f[7], f[8], f[9])


def journal_valid(data: bytes) -> bool:
    if len(data) < JOURNAL_RECORD_SIZE:
        return False
    if struct.unpack_from("<I", data, 0)[0] != JOURNAL_MAGIC:
        return False
    return crc32(data[:0x18]) == struct.unpack_from("<I", data, 0x18)[0]


def journal_newest(page: bytes) -> int:
    best = -1
    best_gen = 0
    for off in range(0, len(page) - JOURNAL_RECORD_SIZE + 1, JOURNAL_RECORD_SIZE):
        rec = page[off : off + JOURNAL_RECORD_SIZE]
        if not journal_valid(rec):
            continue
        gen = struct.unpack_from("<I", rec, 4)[0]
        if best < 0 or gen >= best_gen:
            best = off // JOURNAL_RECORD_SIZE
            best_gen = gen
    return best


# ---- command line ----------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="SkyPatch reference helpers")
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("verify", help="verify an image header, hash and P-256 signature")
    v.add_argument("image", type=Path)
    v.add_argument("--key", type=Path, required=True, help="PEM public key")
    args = ap.parse_args(argv)
    ok, why = verify_image(args.image.read_bytes(), args.key.read_bytes())
    print(f"{args.image.name} verify={'ok' if ok else 'bad'} ({why})")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())