"""Cases for the participant's modbus.c. The expected values come from the Modbus RTU model below,
not from a run of the reference; the frames marked "drawn" differ in every run."""

from __future__ import annotations

import random
from typing import Iterator

from labkit.hostjudge import Case

READ_COILS, READ_HOLDING, READ_INPUT, WRITE_COIL, WRITE_HOLDING, WRITE_MULTIPLE = 1, 3, 4, 5, 6, 16
# enum mb_parse in modbus.h
OK, TOO_SHORT, CRC, UNIT, FC, EXCEPTION, BYTE_COUNT, LENGTH = range(8)
REQ_MAX, RESP_MAX = 23, 32
BUSY = 6


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def framed(body: bytes) -> bytes:
    return body + crc16(body).to_bytes(2, "little")


def read_reply(unit: int, fc: int, words: list[int]) -> bytes:
    return framed(bytes([unit, fc, 2 * len(words)]) + b"".join(word.to_bytes(2, "big") for word in words))


def request(unit: int, fc: int, address: int, value: int, words: bytes = b"") -> bytes:
    body = bytes([unit, fc]) + address.to_bytes(2, "big") + value.to_bytes(2, "big")
    return framed(body + (bytes([len(words)]) + words if fc == WRITE_MULTIPLE else b""))


def flipped(frame: bytes, index: int, bit: int) -> bytes:
    out = bytearray(frame)
    out[index] ^= 1 << bit
    return bytes(out)


def _build(name: str, unit: int, fc: int, address: int, value: int, words: bytes = b"", room: int = REQ_MAX) -> Case:
    want = request(unit, fc, address, value, words)
    return Case(name, "build_request", (unit, fc, address, value, words, room), want if len(want) <= room else b"")


def _parse(name: str, unit: int, fc: int, frame: bytes, verdict: int, count: int = 0, exception: int = 0) -> Case:
    return Case(name, "parse_response", (unit, fc, frame), (verdict, count, exception))


def cases(rng: random.Random) -> list[Case]:
    return list(_cases(rng))


def _cases(rng: random.Random) -> Iterator[Case]:
    drawn = [rng.randrange(0x101, 0x10000) for _ in range(3)]
    unit, address, value = rng.randrange(1, 6), rng.randrange(0x101, 0x10000), rng.randrange(0x101, 0x10000)

    yield Case("crc of 123456789", "crc16", (b"123456789",), 0x4B37)
    yield Case("crc of nothing", "crc16", (b"",), 0xFFFF)
    noise = rng.randbytes(rng.randrange(4, 24))
    yield Case("crc, drawn bytes", "crc16", (noise,), crc16(noise))

    yield _build("build a read", 4, READ_INPUT, 0, 4)
    yield _build("build a coil write", 1, WRITE_COIL, 0, 0xFF00)
    yield _build("build a register write, drawn", unit, WRITE_HOLDING, address, value)
    yield _build("build a holding read, drawn", unit, READ_HOLDING, address, 2)
    block = rng.randbytes(14)
    yield _build("build the HMI block, drawn", 5, WRITE_MULTIPLE, 0, 7, block)
    yield _build("build: the frame just fits", 5, WRITE_MULTIPLE, 0, 7, block, 23)
    yield _build("build: one byte too few", 5, WRITE_MULTIPLE, 0, 7, block, 22)
    yield _build("build: a read just fits", 3, READ_INPUT, 0, 1, b"", 8)
    yield _build("build: a read does not fit", 3, READ_INPUT, 0, 1, b"", 7)
    yield Case("build: unknown function", "build_request", (1, 0x2B, 0, 1, b"", REQ_MAX), b"")

    reply = read_reply(1, READ_INPUT, drawn)
    yield _parse("parse a reply, drawn", 1, READ_INPUT, reply, OK, 6)
    yield _parse("parse a holding reply", 5, READ_HOLDING, read_reply(5, READ_HOLDING, [7]), OK, 2)
    for fc in (WRITE_COIL, WRITE_HOLDING, WRITE_MULTIPLE):
        yield _parse(f"parse the echo of 0x{fc:02x}", 2, fc, framed(bytes([2, fc, 0, 0, 0, 7])), OK)
    # one wrong bit is enough, in either byte of the CRC and in the data
    for name, index in (("low CRC byte", -2), ("high CRC byte", -1), ("data", 4)):
        yield _parse(f"parse: one wrong bit, {name}", 1, READ_INPUT, flipped(reply, index, rng.randrange(8)), CRC)
    yield _parse("parse: another unit", 1, READ_INPUT, read_reply(4, READ_INPUT, drawn), UNIT)
    yield _parse("parse: another function", 1, READ_INPUT, read_reply(1, READ_HOLDING, drawn), FC)
    yield _parse("parse: busy", 2, WRITE_HOLDING, framed(bytes([2, 0x86, BUSY])), EXCEPTION, 0, BUSY)
    code = rng.randrange(1, 5)
    yield _parse("parse: an exception, drawn", 3, READ_INPUT, framed(bytes([3, 0x84, code])), EXCEPTION, 0, code)
    yield _parse("parse: an exception that is too long", 2, WRITE_HOLDING, framed(bytes([2, 0x86, BUSY, 0])), LENGTH)
    yield _parse("parse: four bytes", 2, WRITE_HOLDING, framed(bytes([2, 0x86])), TOO_SHORT)
    yield _parse("parse: odd byte count", 4, READ_INPUT, framed(bytes([4, 4, 3, 0, 1, 0])), LENGTH, 3)
    yield _parse("parse: a byte short", 4, READ_INPUT, framed(bytes([4, 4, 4, 0, 1, 0])), LENGTH, 4)
    yield _parse("parse: a byte long", 4, READ_INPUT, framed(bytes([4, 4, 2, 0, 1, 0])), LENGTH, 2)
    yield _parse("parse: absurd byte count", 4, READ_INPUT, framed(bytes([4, 4, 200, 0])), BYTE_COUNT, 200)

    for index, word in enumerate(drawn):
        yield Case(f"word {index}, drawn", "read_word", (reply, index), word)
    yield Case("last word that fits", "read_word", (reply[:9], 2), drawn[2])
    yield Case("word past the end", "read_word", (reply[:9], 3), 0)
