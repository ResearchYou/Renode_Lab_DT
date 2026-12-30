"""Cases of the CarpatSat host suite and what they expect. No participant code here.

The cases ask only what the statement says: the CCSDS header fields and length-minus-one, the
telecommand checks in their protective order and each answer code, the counter window, the mode
machine's thresholds and consecutive-report counts, the switch table, and at level 2 the
planner's bounds and the two record copies. Values are drawn per run, so a table copied from an
earlier report is worth nothing.
"""

from __future__ import annotations

import hashlib
import hmac
import random
import re
import signal
import struct
import zlib

from labkit.hostjudge import Case, CaseResult, Verdict
from labkit.hostjudge import judge as _kit_judge
from labkit.hostjudge import not_built as _kit_not_built

APID = 0x2A
SAFE, DETUMBLE, NOMINAL = 0, 1, 2
NOOP, SET_MODE, RESERVED = 0, 1, 2
RECORD = struct.Struct("<IIHBBI")  # generation, counter, seq, mode, reserved, crc
RECORD_FIELDS = {"generation": 0, "counter": 4, "seq": 8, "mode": 10, "reserved": 11, "crc": 12}


def _record_bytes(generation: int, counter: int, seq: int, mode: int, reserved: int = 0) -> bytes:
    body = struct.pack("<IIHBB", generation, counter, seq, mode, reserved)
    return body + struct.pack("<I", zlib.crc32(body) & 0xFFFFFFFF)


def _packet(service: int, data: bytes, seq: int) -> bytes:
    return (bytes([0x00, APID]) + (0xC000 | (seq & 0x3FFF)).to_bytes(2, "big")
            + len(data).to_bytes(2, "big") + bytes([service]) + data)


def _command(key: bytes, counter: int, opcode: int = NOOP, arg: int = 0, *, apid: int = APID,
             length: int = 13, flip: int = 0, seq_flags: int = 3, version: int = 0, type_: int = 1) -> bytes:
    first = (version << 5) | (type_ << 4) | ((apid >> 8) & 7)
    head = bytes([first, apid & 0xFF]) + ((seq_flags << 14) | 0x1234).to_bytes(2, "big") + length.to_bytes(2, "big")
    body = head + counter.to_bytes(4, "big") + bytes([opcode, arg])
    mac = bytearray(hmac.new(key, body, hashlib.sha256).digest()[:8])
    mac[7] ^= flip
    return body + bytes(mac)


def _events(*items: tuple[int, int, int]) -> bytes:
    """(flags, soc, rate) events: flags bit0 eps_new, bit1 rate_new, bit2 leave_safe."""
    out = bytearray()
    for flags, soc, rate in items:
        out += bytes([flags, soc]) + (rate & 0xFFFF).to_bytes(2, "little")
    return bytes(out)


def _eps(soc: int) -> tuple[int, int, int]:
    return (1, soc, 0)


def _rate(rate: int) -> tuple[int, int, int]:
    return (2, 0, rate)


def _leave() -> tuple[int, int, int]:
    return (4, 0, 0)


def _level1_cases(r: random.Random) -> list[Case]:
    out: list[Case] = []

    # ---- CCSDS pack ---------------------------------------------------------------------------
    seq = r.randrange(0, 0x3FFF)
    data5 = r.randbytes(5)
    out.append(Case("build-ack", "build", (1, data5, seq), (_packet(1, data5, seq), seq + 1, 7 + len(data5))))
    seq = r.randrange(0, 0x3FFF)
    data10 = r.randbytes(10)
    out.append(Case("build-hk", "build", (2, data10, seq), (_packet(2, data10, seq), seq + 1, 7 + len(data10))))
    out.append(Case("build-empty-data", "build", (1, b"", 7), (_packet(1, b"", 7), 8, 7)))
    one = r.randbytes(1)
    out.append(Case("build-one-byte", "build", (2, one, 20), (_packet(2, one, 20), 21, 8)))
    out.append(Case("build-seq-wrap", "build", (2, data5, 0x3FFF),
                    (_packet(2, data5, 0x3FFF), 0, 7 + len(data5))))
    out.append(Case("build-seq-zero", "build", (1, data5, 0),
                    (_packet(1, data5, 0), 1, 7 + len(data5))))

    # ---- CCSDS parse --------------------------------------------------------------------------
    parsed = _packet(2, data10, 42)
    out.append(Case("parse-built-hk", "parse", (parsed,), (0, 0, 0, 0, 3, APID, 42, 10)))
    parsed = _packet(1, data5, 0x1555)
    out.append(Case("parse-built-ack", "parse", (parsed,), (0, 0, 0, 0, 3, APID, 0x1555, 5)))
    version, typ, sec, flags = r.randrange(8), r.randrange(2), r.randrange(2), r.randrange(4)
    apid, count = r.randrange(0x800), r.randrange(0x4000)
    payload = r.randbytes(r.randrange(2, 18))
    first = (version << 5) | (typ << 4) | (sec << 3) | (apid >> 8)
    raw = (bytes([first, apid & 0xFF]) + ((flags << 14) | count).to_bytes(2, "big")
           + (len(payload) - 1).to_bytes(2, "big") + payload)
    out.append(Case("parse-header-fields", "parse", (raw,), (0, version, typ, sec, flags, apid, count, len(payload) - 1)))
    out.append(Case("parse-short", "parse", (raw[:6],), lambda v: v[0] == -1, show="six bytes are not a packet"))
    out.append(Case("parse-empty", "parse", (b"",), lambda v: v[0] == -1, show="an empty buffer is not a packet"))
    bad = bytearray(raw)
    bad[4:6] = len(payload).to_bytes(2, "big")
    out.append(Case("parse-length-one-more", "parse", (bytes(bad),), lambda v: v[0] == -1, show="the length field is data bytes minus one"))
    bad = bytearray(raw)
    bad[4:6] = (max(0, len(payload) - 2)).to_bytes(2, "big")
    out.append(Case("parse-length-one-less", "parse", (bytes(bad),), lambda v: v[0] == -1,
                    show="the length field is data bytes minus one"))
    out.append(Case("parse-trailing-byte", "parse", (raw + b"\x00",), lambda v: v[0] == -1,
                    show="a trailing byte is not part of the packet"))

    # ---- telecommands -------------------------------------------------------------------------
    key = r.randbytes(16)
    last = r.randrange(1000, 100000)
    base = {"key": key, "last": last}

    def tc_call(packet: bytes, *, last_value: int = last, mode: int = SAFE, soc: int = 150):
        return "tc", (key, last_value, mode, soc, packet)

    out.append(Case("tc-valid-noop", *tc_call(_command(key, last + 1)),
                    (0, last + 1, NOOP, 0, last + 1)))
    out.append(Case("tc-valid-reserved", *tc_call(_command(key, last + 2, RESERVED)),
                    (0, last + 2, RESERVED, 0, last + 2)))
    out.append(Case("tc-valid-set-mode", *tc_call(_command(key, last + 1, SET_MODE, DETUMBLE), mode=SAFE, soc=110),
                    (0, last + 1, SET_MODE, DETUMBLE, last + 1)))
    out.append(Case("tc-refused-low-soc", *tc_call(_command(key, last + 1, SET_MODE, DETUMBLE), mode=SAFE, soc=109),
                    (6, last + 1, SET_MODE, DETUMBLE, last + 1)))
    out.append(Case("tc-refused-wrong-arg", *tc_call(_command(key, last + 1, SET_MODE, 2), mode=SAFE, soc=150),
                    (6, last + 1, SET_MODE, 2, last + 1)))
    out.append(Case("tc-refused-not-safe", *tc_call(_command(key, last + 1, SET_MODE, DETUMBLE), mode=DETUMBLE, soc=150),
                    (6, last + 1, SET_MODE, DETUMBLE, last + 1)))
    out.append(Case("tc-refused-nominal", *tc_call(_command(key, last + 1, SET_MODE, DETUMBLE), mode=NOMINAL, soc=150),
                    (6, last + 1, SET_MODE, DETUMBLE, last + 1)))
    good = _command(key, last + 1)
    out.append(Case("tc-bad-length-short", *tc_call(good[:19]),
                    (1, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-length-long", *tc_call(good + b"\x00"),
                    (1, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-length-field", *tc_call(_command(key, last + 1, length=14)),
                    (1, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-length-tiny", *tc_call(good[:10]),
                    lambda v: v[0] == 1 and v[4] == last,
                    show="code 1 and the last accepted counter unchanged (10 bytes: fields not filled)"))
    out.append(Case("tc-bad-apid", *tc_call(_command(key, last + 1, apid=0x2B)),
                    (2, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-apid-and-mac", *tc_call(_command(key, last + 1, apid=0x2B, flip=0x01)),
                    (2, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-mac", *tc_call(_command(key, last + 1, flip=0x01)),
                    (3, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-mac-bit7", *tc_call(_command(key, last + 1, flip=0x80)),
                    (3, last + 1, NOOP, 0, last)))
    out.append(Case("tc-bad-mac-before-counter", *tc_call(_command(key, last, flip=0x01)),
                    (3, last, NOOP, 0, last)))
    out.append(Case("tc-counter-replay", *tc_call(_command(key, last)),
                    (4, last, NOOP, 0, last)))
    out.append(Case("tc-counter-low", *tc_call(_command(key, last - 1)),
                    (4, last - 1, NOOP, 0, last)))
    out.append(Case("tc-counter-high-65", *tc_call(_command(key, last + 65)),
                    (4, last + 65, NOOP, 0, last)))
    out.append(Case("tc-counter-window-64", *tc_call(_command(key, last + 64)),
                    (0, last + 64, NOOP, 0, last + 64)))
    out.append(Case("tc-counter-window-2", *tc_call(_command(key, last + 2)),
                    (0, last + 2, NOOP, 0, last + 2)))
    out.append(Case("tc-counter-before-opcode", *tc_call(_command(key, last + 65, opcode=3)),
                    (4, last + 65, 3, 0, last)))
    out.append(Case("tc-bad-opcode", *tc_call(_command(key, last + 1, opcode=3)),
                    (5, last + 1, 3, 0, last + 1)))
    out.append(Case("tc-bad-opcode-255", *tc_call(_command(key, last + 1, opcode=255)),
                    (5, last + 1, 255, 0, last + 1)))
    wrap_last = 0xFFFFFFFE
    out.append(Case("tc-counter-wrap-accept", *tc_call(_command(key, 0xFFFFFFFF), last_value=wrap_last),
                    (0, 0xFFFFFFFF, NOOP, 0, 0xFFFFFFFF)))
    out.append(Case("tc-counter-wrap-high", *tc_call(_command(key, 0), last_value=wrap_last),
                    (0, 0, NOOP, 0, 0)))

    # ---- modes --------------------------------------------------------------------------------
    calm = [r.randrange(0, 200) for _ in range(12)]
    fast = [r.randrange(501, 1200) for _ in range(6)]
    out.append(Case("modes-default", "modes_run", (_events(),), DETUMBLE))
    out.append(Case("modes-ten-calm", "modes_run", (_events(*[_rate(calm[i]) for i in range(10)]),), NOMINAL))
    out.append(Case("modes-nine-calm", "modes_run", (_events(*[_rate(calm[i]) for i in range(9)]),), DETUMBLE))
    out.append(Case("modes-calm-reset-by-200", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(5)], _rate(200), *[_rate(calm[i]) for i in range(9)]),),
                    DETUMBLE))
    out.append(Case("modes-calm-after-reset", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(5)], _rate(200), *[_rate(calm[i]) for i in range(10)]),),
                    NOMINAL))
    out.append(Case("modes-exact-200-not-calm", "modes_run", (_events(*[_rate(200) for _ in range(10)]),), DETUMBLE))
    out.append(Case("modes-exact-199-calm", "modes_run", (_events(*[_rate(199) for _ in range(10)]),), NOMINAL))
    nominal = _events(*[_rate(calm[i]) for i in range(10)])
    out.append(Case("modes-fast-three", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(10)], _rate(fast[0]), _rate(fast[1]), _rate(fast[2])),),
                    DETUMBLE))
    out.append(Case("modes-fast-two-stays", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(10)], _rate(fast[0]), _rate(fast[1])),), NOMINAL))
    out.append(Case("modes-exact-500-stays-nominal", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(10)], *[_rate(500) for _ in range(5)]),), NOMINAL))
    out.append(Case("modes-fast-reset-by-500", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(10)], _rate(fast[0]), _rate(fast[1]), _rate(500),
                              _rate(fast[2]), _rate(fast[3])),), NOMINAL))
    out.append(Case("modes-safe-trip-79", "modes_run", (_events(_eps(79)),), SAFE))
    out.append(Case("modes-not-trip-80", "modes_run", (_events(_eps(80)),), DETUMBLE))
    out.append(Case("modes-safe-leave-only-by-command", "modes_run",
                    (_events(_eps(79), _eps(120), _rate(calm[0])),), SAFE))
    out.append(Case("modes-safe-leave-detumble", "modes_run",
                    (_events(_eps(79), _eps(120), _leave()),), DETUMBLE))
    out.append(Case("modes-safe-rate-ignored", "modes_run",
                    (_events(_eps(79), *[_rate(calm[i]) for i in range(10)]),), SAFE))
    out.append(Case("modes-safe-leave-resets-count", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(5)], _eps(79), _leave(),
                              *[_rate(calm[i]) for i in range(9)]),), DETUMBLE))
    out.append(Case("modes-safe-leave-needs-ten-new", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(5)], _eps(79), _leave(),
                              *[_rate(calm[i]) for i in range(10)]),), NOMINAL))
    out.append(Case("modes-nominal-trip-safe", "modes_run",
                    (_events(*[_rate(calm[i]) for i in range(10)], _eps(79), _eps(120)),), SAFE))
    del nominal

    # ---- switches -----------------------------------------------------------------------------
    out += [
        Case("switches-safe-sun", "switches", (SAFE, 1, 1), (0, 0, 0)),
        Case("switches-safe-eclipse", "switches", (SAFE, 0, 1), (0, 1, 0)),
        Case("switches-detumble-sun", "switches", (DETUMBLE, 1, 1), (1, 0, 0)),
        Case("switches-detumble-eclipse", "switches", (DETUMBLE, 0, 1), (1, 1, 0)),
        Case("switches-nominal-sun", "switches", (NOMINAL, 1, 1), (1, 0, 1)),
        Case("switches-nominal-no-payload", "switches", (NOMINAL, 1, 0), (1, 0, 0)),
        Case("switches-nominal-eclipse", "switches", (NOMINAL, 0, 1), (1, 1, 0)),
    ]
    return out


def _level2_cases(r: random.Random) -> list[Case]:
    out: list[Case] = []

    # ---- planner ------------------------------------------------------------------------------
    # Only what every planner that keeps both limits must do, however it predicts: off in eclipse,
    # off below the floor plus one eclipse (46.0 + 14.4 = 60.4 %, 120.8 u8; 120 is below it), on at
    # 90 % with the eclipse at hand, and on with a full battery and 20 s of sun left, where a
    # planner that counts the payload's own drain still sees 86 % at the eclipse.  With 20 s of sun
    # left the drawn low charge stays at 42.5 % or less: a planner with 8 points of reserve that
    # counts the charge still to come may already say yes at 51.5 %.  What lies between is the
    # student's choice.  See docs/cs16-forward-planners.md.
    high = r.randrange(181, 201)
    low = r.randrange(30, 86)
    out += [
        Case("planner-eclipse-off", "planner", (1, 200, 0, 0, 0, 0, 40), (0, 0)),
        Case("planner-off-in-eclipse", "planner", (0, 200, 0, 300, 0, 0, 0), (0, 0)),
        Case("planner-high-charge-on", "planner", (0, 180, 1, 0, 0, 0, 0), (1, 1)),
        Case("planner-high-charge-on-state", "planner", (1, 180, 1, 0, 0, 0, 40), (1, 1)),
        Case("planner-random-high-on", "planner", (0, high, 1, 0, 0, 0, 0), (1, 1)),
        Case("planner-random-high-on-state", "planner", (1, high, 1, 0, 0, 0, 40), (1, 1)),
        Case("planner-full-with-20-s-of-sun-on", "planner", (0, 200, 1, 200, 0, 0, 0), (1, 1)),
        Case("planner-full-with-20-s-of-sun-on-state", "planner", (1, 200, 1, 200, 0, 0, 40), (1, 1)),
        Case("planner-low-charge-off", "planner", (0, 120, 1, 0, 0, 0, 0), (0, 0)),
        Case("planner-random-low-with-sun", "planner", (0, low, 1, 200, 0, 0, 0), (0, 0)),
        Case("planner-off-already-on-119", "planner", (1, 119, 1, 0, 0, 0, 40), (0, 0)),
    ]

    # ---- record -------------------------------------------------------------------------------
    empty = (0, 0, 0, 0, 0, 0, 0)
    store1 = _record_bytes(1, 100, 5, 2)
    store2 = _record_bytes(2, 101, 16383, 1)
    # With both copies damaged nothing is left to count on from. A board that goes on from the count it
    # still has in RAM stores generation 3, one that starts again as at the first boot stores 1.
    store3, again = _record_bytes(3, 102, 7, 0), _record_bytes(1, 102, 7, 0)
    loaded3, loaded_again = ((1, *struct.unpack("<IIHBBI", record)) for record in (store3, again))
    out += [
        Case("record-empty-first-boot", "record_load", (), empty, group="record"),
        Case("record-first-store-both-copies", "record_store", (100, 5, 2), (store1, store1), group="record"),
        Case("record-load-after-first", "record_load", (), (1, 1, 100, 5, 2, 0, struct.unpack("<I", store1[12:])[0]),
             group="record"),
        Case("record-second-store-both-copies", "record_store", (101, 16383, 1), (store2, store2), group="record"),
        Case("record-load-after-second", "record_load", (), (1, 2, 101, 16383, 1, 0, struct.unpack("<I", store2[12:])[0]),
             group="record"),
        Case("record-flip-a-counter", "record_flip", (0, 4, 3), (0,), group="record"),
        Case("record-load-a-damaged", "record_load", (), (1, 2, 101, 16383, 1, 0, struct.unpack("<I", store2[12:])[0]),
             group="record"),
        Case("record-flip-b-crc", "record_flip", (1, 12, 0), (0,), group="record"),
        Case("record-load-both-damaged", "record_load", (), empty, group="record"),
        Case("record-repair-store", "record_store", (102, 7, 0),
             lambda v: v[0] == v[1] and v[0] in (store3, again), group="record",
             show=f"{store3.hex()} (or generation 1: {again.hex()}) in both copies"),
        Case("record-load-after-repair", "record_load", (), lambda v: v in (loaded3, loaded_again), group="record",
             show=", ".join(map(str, loaded3)) + " (or generation 1 and its CRC)"),
    ]
    for copy, copy_name in ((0, "a"), (1, "b")):
        for field, offset in RECORD_FIELDS.items():
            c, s, m = r.randrange(1000, 9999), r.randrange(0, 0x4000), r.randrange(0, 3)
            out.append(Case(f"record-any-flip-{copy_name}-{field}", "record_flip_case",
                            (copy, offset, r.randrange(8), c, s, m), (1, c, s, m)))
    for copy, copy_name in ((0, "a"), (1, "b")):
        out.append(Case(f"record-newer-than-stale-{copy_name}-flip", "record_two_store_case", (copy, 0), (1, 101, 6, 2)))
        out.append(Case(f"record-newer-than-stale-{copy_name}-old", "record_two_store_case", (copy, 1), (1, 101, 6, 2)))
    return out


def cases(level: int, r: random.Random) -> list[Case]:
    out = _level1_cases(r)
    return out + _level2_cases(r) if level == 2 else out


_SIGNAL = re.compile(r"^the process was killed by signal (\d+)$")
_EXIT = re.compile(r"^the process left with exit code (-?\d+)$")


def _values_text(values: tuple) -> str:
    text = ", ".join(v.hex() if isinstance(v, (bytes, bytearray)) else str(v) for v in values) or "nothing"
    return text if len(text) <= 120 else text[:119] + "\u2026"


def _expected_text(case: Case) -> str:
    if callable(case.expect):
        return case.show or "a value that satisfies the case"
    want = case.expect if isinstance(case.expect, tuple) else (case.expect,)
    text = _values_text(want)
    return f"{text} ({case.show})" if case.show else text


def _signal_name(number: int) -> str:
    try:
        return signal.Signals(number).name
    except ValueError:
        return f"signal {number}"


def _got_text(result: CaseResult) -> str:
    if result.values is not None:
        return _values_text(result.values)
    match = _SIGNAL.match(result.detail)
    if match:
        number = int(match.group(1))
        return f"killed by signal {number} ({_signal_name(number)})"
    match = _EXIT.match(result.detail)
    if match:
        return f"exit code {match.group(1)}"
    return result.detail


def _shape(cases: list[Case], verdict: Verdict) -> Verdict:
    """Every failure line says what the case expected and what came back, and a crash names its signal."""
    by_id = {case.id: case for case in cases}
    out = []
    for result in verdict.results:
        if result.ok:
            out.append(result)
            continue
        detail = f"expected {_expected_text(by_id[result.id])}, got {_got_text(result)}"
        out.append(CaseResult(result.id, False, detail, result.values))
    return Verdict(out, verdict.log)


def judge(box, cases, *args, **kwargs) -> Verdict:
    return _shape(cases, _kit_judge(box, cases, *args, **kwargs))


def not_built(cases, outcome) -> Verdict:
    return _shape(cases, _kit_not_built(cases, outcome))
