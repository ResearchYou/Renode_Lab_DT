"""Cases of the MeterLink host suite for the five pure functions of ml_frame.c.

Expected values come from trusted/model/link.py. Random inputs are drawn with the run's
``random.SystemRandom`` (or another random source with the same interface), so a table from an
earlier report is worth nothing. The driver returns raw values and labkit.hostjudge decides.
"""

from __future__ import annotations

import random
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "model"))
import link  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

ADDR = 0x21


def _frame_case(frame: bytes, name: str, group: str) -> list[Case]:
    out = [Case(f"{group}-reset", "rx_reset", (), (), group=group)]
    d = link.Deframer()
    for i, byte in enumerate(frame):
        got = d.feed(byte)
        expect = (0,) if got is None else (1, got[0], got[1], got[2])
        out.append(Case(f"{group}-{i:03d}", "ml_rx_byte", (byte,), expect, group=group))
    return out


def _worked(rng: random.Random) -> list[Case]:
    out: list[Case] = []
    for data in (b"123456789", b"\x00"):
        out.append(Case(f"fcs-worked-{data.hex() or 'empty'}", "ml_fcs", (data,), link.fcs(data)))
    builds = [
        ("connect", ADDR, link.CONNECT, bytes((0x04, 0x30))),
        ("accept", ADDR, link.ACCEPT, bytes((0x04, 0x30))),
        ("ready", ADDR, 0x21, b""),
        ("disconnect", ADDR, link.DISCONNECT, b""),
        ("refused", ADDR, link.REFUSED, b""),
        ("information", ADDR, 0x00, bytes((0x01, 0x02, 0x10, 0x7E))),
    ]
    for name, addr, ctrl, info in builds:
        want = link.build(addr, ctrl, info)
        out.append(Case(f"build-worked-{name}", "ml_build", (addr, ctrl, info), (len(want), want),
                        show=f"expected {want.hex()}"))
    for name, addr, ctrl, info in builds:
        out += _frame_case(link.build(addr, ctrl, info), f"rx-worked-{name}", f"rx-worked-{name}")
    connect = link.build(ADDR, link.CONNECT, bytes((0x04, 0x30)))
    flipped = bytearray(connect)
    flipped[-2] ^= 0x01
    out += _frame_case(bytes(flipped), "rx-worked-bitflip", "rx-worked-bitflip")
    prefix = connect[:5]
    refused = link.build(ADDR, link.REFUSED, b"")
    mixed = prefix + refused
    out += _frame_case(mixed, "rx-worked-prefix-then-frame", "rx-worked-prefix-then-frame")
    esc_tail = connect[:7] + bytes((link.ESC, link.FLAG))
    out += _frame_case(esc_tail, "rx-worked-esc-tail", "rx-worked-esc-tail")
    for vs, va, window in ((1, 6, 4), (2, 6, 4)):
        want = int(link.may_send(vs, va, window))
        out.append(Case(f"may-worked-{vs}-{va}-{window}", "ml_may_send", (vs, va, window), want))
    for nr, va, vs in ((7, 6, 2), (2, 6, 2), (3, 6, 2)):
        out.append(Case(f"ack-worked-{nr}-{va}-{vs}", "ml_acked", (nr, va, vs), link.acks(nr, va, vs)))
    return out


def _random(rng: random.Random) -> list[Case]:
    out: list[Case] = []
    for i in range(20):
        n = rng.randrange(0, 65)
        data = bytes(rng.randrange(256) for _ in range(n))
        out.append(Case(f"fcs-random-{i}", "ml_fcs", (data,), link.fcs(data)))

    special = (link.FLAG, link.ESC)
    for i in range(20):
        addr = rng.randrange(0x10, 0x70)
        ctrl = rng.randrange(256)
        n = rng.choice((0, 1, 2, 5, 16, 31, 32, 48, 63, 64))
        if i < 5:
            body = bytearray(rng.randrange(256) for _ in range(max(n, 1)))
            body[rng.randrange(len(body))] = special[i % 2]
            if i == 4 and len(body) > 1:
                body[rng.randrange(len(body))] = special[i % 2 ^ 1]
            info = bytes(body)
        else:
            info = bytes(rng.randrange(256) for _ in range(n))
        want = link.build(addr, ctrl, info)
        out.append(Case(f"build-random-{i}", "ml_build", (addr, ctrl, info), (len(want), want),
                        show=f"expected {want.hex()}"))

    group = "rx-random-mixed"
    out.append(Case(f"{group}-reset", "rx_reset", (), (), group=group))
    d = link.Deframer()
    k = 0
    for i in range(10):
        noise = bytes(rng.choice((0x00, 0x55, link.ESC, link.ESC ^ 0x20, 0x21, 0x93)) for _ in range(3))
        for byte in noise:
            got = d.feed(byte)
            expect = (0,) if got is None else (1, got[0], got[1], got[2])
            out.append(Case(f"{group}-{k:04d}", "ml_rx_byte", (byte,), expect, group=group))
            k += 1
        n = rng.choice((0, 1, 2, 7, 16, 33, 64))
        info = bytes(rng.randrange(256) for _ in range(n))
        if i < 2:
            info = bytes([link.FLAG if i == 0 else link.ESC]) + info[: max(n - 1, 0)]
        frame = link.build(rng.randrange(256), rng.randrange(256), info)
        for byte in frame:
            got = d.feed(byte)
            expect = (0,) if got is None else (1, got[0], got[1], got[2])
            out.append(Case(f"{group}-{k:04d}", "ml_rx_byte", (byte,), expect, group=group))
            k += 1
        if i % 3 == 2:
            noise = bytes((link.FLAG,))
            for byte in noise:
                got = d.feed(byte)
                expect = (0,) if got is None else (1, got[0], got[1], got[2])
                out.append(Case(f"{group}-{k:04d}", "ml_rx_byte", (byte,), expect, group=group))
                k += 1

    for vs in range(8):
        for va in range(8):
            for window in range(1, 8):
                if (vs - va) % 8 > window:
                    continue          # a state no sender reaches with at most window in flight
                out.append(Case(f"may-{vs}-{va}-{window}", "ml_may_send", (vs, va, window),
                                int(link.may_send(vs, va, window))))
    for nr in range(8):
        for va in range(8):
            for vs in range(8):
                out.append(Case(f"ack-{nr}-{va}-{vs}", "ml_acked", (nr, va, vs),
                                link.acks(nr, va, vs)))
    return out


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    """All host-suite cases for ``level``: level 1 judges the three codec functions
    (R1..R7); level 2 judges all five (ml_may_send and ml_acked are SPEC section 7 L2)."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    if not hasattr(rng, "randrange"):
        raise TypeError("cases needs a random source with randrange")
    out = _worked(rng) + _random(rng)
    if level == 1:
        out = [c for c in out if c.call not in ("ml_may_send", "ml_acked")]
    return out