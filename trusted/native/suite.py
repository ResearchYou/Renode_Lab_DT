"""The host suite cases of ColdGate's pure functions, judged outside the participant's process.

Inputs are drawn per run from `rng` (seeded from the operating system in grade.py) so a table
of answers from an earlier report is worth nothing.  The expected values are computed here.
"""
from __future__ import annotations

import random

from labkit.hostjudge import Case

from trusted.model.cg_plan import crc16


def _parse_expect(data: bytes) -> tuple[int, int, int, int, int]:
    """The semantics of mbap_parse in the statement: 0 more, total when whole, <0 close."""
    if len(data) < 6:
        return (0, 0, 0, 0, 0)
    tid = int.from_bytes(data[0:2], "big")
    proto = int.from_bytes(data[2:4], "big")
    length = int.from_bytes(data[4:6], "big")
    if length < 2 or length > 254:
        return (-1, tid, proto, length, 0)
    if len(data) < 6 + length:
        return (0, tid, proto, length, 0)
    return (6 + length, tid, proto, length, data[6])


def _mbap(tid: int, proto: int, unit: int, pdu: bytes, length: int | None = None) -> bytes:
    n = len(pdu) + 1 if length is None else length
    return tid.to_bytes(2, "big") + proto.to_bytes(2, "big") + n.to_bytes(2, "big") + bytes([unit]) + pdu


def cases(rng: random.Random) -> list[Case]:
    out: list[Case] = []
    # CRC-16: fixed vectors and random byte strings.
    for data in (b"", b"\x01", b"123456789", bytes(range(256))):
        out.append(Case(f"crc-{len(data)}", "crc16", (data,), crc16(data)))
    for i in range(6):
        data = rng.randbytes(rng.randrange(1, 80))
        out.append(Case(f"crc-r{i}", "crc16", (data,), crc16(data)))

    # mbap_parse: whole, short, bad lengths and fields.
    for i in range(10):
        tid = rng.randrange(65536)
        proto = 0 if i < 8 else rng.randrange(65536)
        unit = rng.randrange(256)
        pdu = rng.randbytes(rng.randrange(2, 40))
        adu = _mbap(tid, proto, unit, pdu)
        out.append(Case(f"parse-whole-{i}", "mbap_parse", (adu,), _parse_expect(adu)))
        cut = rng.randrange(1, len(adu))
        out.append(Case(f"parse-short-{i}", "mbap_parse", (adu[:cut],), _parse_expect(adu[:cut])))
    for length in (0, 1, 255, 300):
        adu = _mbap(0x1234, 0, 7, b"\x03\x00\x00\x00\x01", length)
        out.append(Case(f"parse-length-{length}", "mbap_parse", (adu,), _parse_expect(adu)))
    out.append(Case("parse-two-bytes", "mbap_parse", (b"\x00\x01",), _parse_expect(b"\x00\x01")))

    # mbap_build: request header copied, protocol 0, length n+1, unit copied.
    for i in range(10):
        tid = rng.randrange(65536)
        unit = rng.randrange(256)
        pdu = rng.randbytes(rng.randrange(2, 60))
        want = _mbap(tid, 0, unit, pdu)
        out.append(Case(f"build-{i}", "mbap_build", (tid, unit, pdu), want))

    # rtu_build: unit, PDU, CRC low byte first.
    for i in range(10):
        unit = rng.randrange(1, 248)
        pdu = rng.randbytes(rng.randrange(2, 40))
        want = bytes([unit]) + pdu + crc16(bytes([unit]) + pdu).to_bytes(2, "little")
        out.append(Case(f"rtubuild-{i}", "rtu_build", (unit, pdu), want))

    # rtu_check: valid, exception function, bad CRC, bad unit, bad function, too short.
    for i in range(8):
        unit = rng.randrange(1, 248)
        function = rng.randrange(1, 20)
        pdu = bytes([function]) + rng.randbytes(rng.randrange(2, 30))
        if i % 4 == 3:
            pdu = bytes([function | 0x80, 0x02])
        frame = bytes([unit]) + pdu
        frame = frame + crc16(frame).to_bytes(2, "little")
        out.append(Case(f"check-good-{i}", "rtu_check", (frame, unit, function), len(pdu)))
    unit, function = 5, 3
    pdu = bytes([function, 2, 0, 1, 0, 2])
    good = bytes([unit]) + pdu
    good += crc16(good).to_bytes(2, "little")
    bad_crc = good[:-1] + bytes([good[-1] ^ 1])
    out.append(Case("check-bad-crc", "rtu_check", (bad_crc, unit, function), -1))
    out.append(Case("check-bad-unit", "rtu_check", (good, unit + 1, function), -1))
    out.append(Case("check-bad-function", "rtu_check", (good, unit, function + 1), -1))
    out.append(Case("check-short", "rtu_check", (good[:4], unit, function), -1))

    # The RTU receiver: empty is not done; a whole or paused frame is done after silence.
    out.append(Case("rx-empty", "rx_empty", (0,), 0))
    out.append(Case("rx-empty-late", "rx_empty", (10000,), 0))
    for i in range(4):
        unit = rng.randrange(1, 248)
        pdu = bytes([3, rng.randrange(2, 20)]) + rng.randbytes(rng.randrange(2, 30))
        frame = bytes([unit]) + pdu
        frame = frame + crc16(frame).to_bytes(2, "little")
        out.append(Case(f"rx-whole-{i}", "rx_split", (frame, len(frame), 0, 2500), 1))
        cut = rng.randrange(1, len(frame))
        out.append(Case(f"rx-paused-{i}", "rx_split", (frame, cut, 500, 2500), 1))
    frame_a = bytes([7, 3, 2, 0, 1]) + crc16(bytes([7, 3, 2, 0, 1])).to_bytes(2, "little")
    frame_b = bytes([7, 3, 2, 0, 2]) + crc16(bytes([7, 3, 2, 0, 2])).to_bytes(2, "little")
    out.append(Case("rx-two-frames", "rx_two", (frame_a, frame_b, 2500, 2500), 1))
    return out