"""Cases of the StreamGate host suite for the pure functions of sg_pure.c (SPEC sections 3 and 7).

Expected values come from trusted/model/gate.py and stay on this side: the driver returns only
what the participant's function returned and labkit.hostjudge decides. Everything enumerable is
enumerated; the CRC strings, parser streams, filter and queue scripts are drawn with the run's
random source. The three consequences of D6 (depth 16..64) are found from the participant's own
first push that answers true; the suite then judges the rest against that depth. Both levels have
the same pure functions and the same cases.
"""

from __future__ import annotations

import dataclasses
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "gate.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import gate  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

DRAWN_CRC = 50
DRAWN_STREAMS = 20
DRAWN_FILTER = 3
PROBE_PUSHES = 105
OVERFLOW_PUSHES = 66
MIN_DEPTH = 16
MAX_DEPTH = 64

# The rows of results.json, in reading order: the first word of a case id -> what the row is about.
GROUPS = {
    "crc": "sg_crc32_ieee, the standard vector and drawn strings",
    "dgram_length": "sg_check_datagram, every length 0 to 64",
    "dgram_header": "sg_check_datagram, one header field wrong alone and each source",
    "dgram_bits": "sg_check_datagram, every bit of one good record flipped",
    "dgram_out": "sg_check_datagram, out's source, number and raw bytes after a good record",
    "parser_frames": "sg_parser_feed, drawn HELLO/PING streams whole, byte by byte and in chunks",
    "parser_two": "sg_parser_feed, two parsers fed in turn",
    "filter_first": "sg_filter_seen, first arrivals rising from 1 with gaps, sources apart",
    "filter_repeat": "sg_filter_seen, repeats within 16 records of their source",
    "queue_push": "sg_queue_push, depth found from the first true, drop oldest, order",
    "queue_pop": "sg_queue_pop, empty, FIFO order, two queues in turn",
}

GOOD_SRC, GOOD_NUM, GOOD_TIME = 2, 7, 123456
GOOD_SAMPLES = bytes(range(32))
GOOD_RAW = gate.build_record(GOOD_SRC, GOOD_NUM, GOOD_TIME, GOOD_SAMPLES)


def _wait_guard(show: str):
    return show + "; the last number is 0 when the guard bytes around the struct are intact"


def _rec_raw(number: int, source: int) -> bytes:
    number &= 0xFFFFFFFF
    return bytes((number * 13 + i * 7 + source) & 0xFF for i in range(gate.RECORD_LEN))


def _enc_frames(frames) -> bytes:
    out = bytearray()
    for ftype, body, _raw in frames:
        mask = body[0] if ftype == gate.TYPE_HELLO and len(body) == 1 else 0
        out += bytes((ftype, mask))
    return bytes(out)


def _crc_cases(rng: random.Random) -> list[Case]:
    fixed = [
        ("crc-fixed-known", b"123456789"),
        ("crc-fixed-len0", b""),
        ("crc-fixed-len1", b"\x00"),
        ("crc-fixed-len44", bytes(range(44))),
        ("crc-fixed-len48", bytes(range(48))),
    ]
    out = [Case(cid, "crc", (data,), gate.crc32_ieee(data),
                show=f"arguments {len(data)} bytes {data.hex()}")
           for cid, data in fixed]
    for i in range(DRAWN_CRC):
        n = rng.randrange(0, 65)
        data = bytes(rng.randrange(256) for _ in range(n))
        out.append(Case(f"crc-drawn-{i}", "crc", (data,), gate.crc32_ieee(data),
                        show=f"arguments {n} bytes {data.hex()}"))
    return out


def _with_crc(raw: bytearray) -> bytes:
    raw = bytearray(raw)
    raw[44:48] = (gate.crc32_ieee(bytes(raw[:44])) & 0xFFFFFFFF).to_bytes(4, "big")
    return bytes(raw)


def _dgram_cases(rng: random.Random) -> list[Case]:
    out = []
    # lengths 0 to 64
    for n in range(0, 65):
        raw = GOOD_RAW[:n] if n <= len(GOOD_RAW) else GOOD_RAW + bytes(n - len(GOOD_RAW))
        want = gate.check_datagram(raw)
        out.append(Case(f"dgram_length-{n}", "check", (raw,), (int(want), 0),
                        show=_wait_guard(f"arguments {n} bytes {raw[:8].hex()}...")))
    # one header field wrong alone, with the CRC recomputed; the good record is the control
    header = [("good", bytearray(GOOD_RAW))]
    for name, pos, val in (
        ("magic-swapped", 0, bytes((0x47, 0x53))),
        ("magic-zero", 0, b"\x00\x00"),
        ("version-0", 2, bytes((0,))),
        ("version-2", 2, bytes((2,))),
        ("version-255", 2, bytes((255,))),
    ):
        b = bytearray(GOOD_RAW)
        b[pos:pos + len(val)] = val
        header.append((name, b))
    for name, src in (("source-0", 0), ("source-1", 1), ("source-2", 2), ("source-3", 3),
                      ("source-4", 4), ("source-5", 5), ("source-255", 255)):
        b = bytearray(GOOD_RAW)
        b[3] = src
        header.append((name, b))
    for name, b in header:
        raw = bytes(b) if name == "good" else _with_crc(b)
        want = gate.check_datagram(raw)
        out.append(Case(f"dgram_header-{name}", "check", (raw,), (int(want), 0),
                        show=_wait_guard(f"arguments field {name}, {raw.hex()}")))
    # every bit of one good record flipped, with the unflipped record as control
    out.append(Case("dgram_bits-control", "check", (GOOD_RAW,), (1, 0),
                    show=_wait_guard(f"arguments the good record {GOOD_RAW.hex()}")))
    for bit in range(len(GOOD_RAW) * 8):
        b = bytearray(GOOD_RAW)
        b[bit // 8] ^= 1 << (bit % 8)
        out.append(Case(f"dgram_bits-{bit}", "check", (bytes(b),), (0, 0),
                        show=_wait_guard(f"arguments byte {bit // 8} bit {bit % 8} flipped")))
    # out after a good record
    for tag, src, num, t_us in (("good", GOOD_SRC, GOOD_NUM, GOOD_TIME),
                                ("ordered", 4, 0x01020304, 0x11223344)):
        samples = bytes((i * 9 + 5) & 0xFF for i in range(32))
        raw = gate.build_record(src, num, t_us, samples)
        want = (1, src, num, raw, 0)
        out.append(Case(f"dgram_out-{tag}", "check_out", (raw,), want,
                        show=_wait_guard(f"arguments source {src} number {num} time {t_us}")))
    return out


def _draw_stream(rng: random.Random) -> bytes:
    count = rng.randint(2, 5)
    kinds = [gate.TYPE_HELLO, gate.TYPE_PING]
    kinds += [rng.choice((gate.TYPE_HELLO, gate.TYPE_PING)) for _ in range(count - 2)]
    rng.shuffle(kinds)
    if gate.TYPE_PING not in kinds:  # keep every stream non-empty of both
        kinds[rng.randrange(len(kinds))] = gate.TYPE_PING
    if gate.TYPE_HELLO not in kinds:
        kinds[rng.randrange(len(kinds))] = gate.TYPE_HELLO
    raw = bytearray()
    for kind in kinds:
        if kind == gate.TYPE_HELLO:
            raw += gate.hello_frame(rng.randrange(1, 16))
        else:
            raw += gate.ping_frame()
    return bytes(raw)


def _chunks(rng: random.Random, data: bytes) -> list[bytes]:
    cuts = sorted(rng.sample(range(1, len(data)), rng.randint(1, min(4, len(data) - 1)))) \
        if len(data) > 1 else []
    bounds = [0] + cuts + [len(data)]
    return [data[a:b] for a, b in zip(bounds, bounds[1:]) if b > a]


def _parser_cases(rng: random.Random) -> list[Case]:
    out = []
    for i in range(DRAWN_STREAMS):
        stream = _draw_stream(rng)
        whole = gate.StreamParser()
        want = _enc_frames(whole.feed(stream))
        chunks = _chunks(rng, stream)
        out.append(Case(f"parser_frames-whole-{i}", "parser_whole", (0, stream), (want, 0),
                        show=_wait_guard(f"arguments stream {stream.hex()}")))
        out.append(Case(f"parser_frames-bytes-{i}", "parser_bytes", (0, stream), (want, 0),
                        show=_wait_guard(f"arguments stream {stream.hex()} byte by byte")))
        out.append(Case(f"parser_frames-chunks-{i}", "parser_chunks", (0, *chunks), (want, 0),
                        show=_wait_guard(f"arguments stream {stream.hex()} chunks "
                                         + " ".join(c.hex() for c in chunks))))
    for i in range(DRAWN_STREAMS):
        a = _draw_stream(rng)
        b = _draw_stream(rng)
        want_a = _enc_frames(gate.StreamParser().feed(a))
        want_b = _enc_frames(gate.StreamParser().feed(b))
        out.append(Case(f"parser_two-{i}", "parser_two", (a, b), (want_a, want_b, 0),
                        show=_wait_guard(f"arguments stream A {a.hex()}, stream B {b.hex()}")))
    return out


def _filter_first_cases(rng: random.Random) -> list[Case]:
    out = []
    for i in range(DRAWN_FILTER):
        lists = {}
        for src in (1, 2, 3, 4):
            nums = [1]
            for _ in range(rng.randint(1, 5)):
                nums.append(nums[-1] + rng.choice((1, 1, 2, 3)))
            lists[src] = nums
        events = []
        while any(lists.values()):
            src = rng.choice([s for s in (1, 2, 3, 4) if lists[s]])
            events.append((src, lists[src].pop(0)))
        for j, (src, num) in enumerate(events):
            fresh = 1 if j == 0 else 0
            out.append(Case(f"filter_first-{i}-{j}", "filter_seen", (0, fresh, src, num),
                            (0, 0), show=_wait_guard(
                                f"arguments source {src}, number {num}, fresh {fresh}")))
    return out


def _filter_repeat_cases(rng: random.Random) -> list[Case]:
    out = []
    for i in range(DRAWN_FILTER):
        src = rng.randrange(1, 5)
        events = []          # calls of this source in order
        seen = set()
        highest = 0
        calls_of = {}        # number -> list of call indices
        total = rng.randint(18, 32)
        for step in range(total):
            can_repeat = [n for n, idxs in calls_of.items()
                          if 2 <= len(events) - idxs[-1] <= 16]
            force = step in (5, 12, 19)
            if (force or (step >= 4 and rng.random() < 0.35)) and can_repeat:
                num = rng.choice(can_repeat)
            else:
                highest += rng.choice((1, 1, 2))
                num = highest
            events.append(num)
            calls_of.setdefault(num, []).append(step)
        seen_calls = set()
        for j, num in enumerate(events):
            fresh = 1 if j == 0 else 0
            want = 1 if (src, num) in seen_calls else 0
            seen_calls.add((src, num))
            out.append(Case(f"filter_repeat-{i}-{j}", "filter_seen", (0, fresh, src, num),
                            (want, 0), show=_wait_guard(
                                f"arguments source {src}, number {num}, fresh {fresh}")))
    return out


class _Depth:
    """What the participant's push returns at its depth; learned from the first true."""

    def __init__(self):
        self.depth: int | None = None


def _queue_cases(rng: random.Random) -> list[Case]:
    out = []
    state = _Depth()

    def probe_expect(k):
        def check(values):
            dropped, found, guard = values
            if guard != 0:
                return False
            if state.depth is None:
                if dropped:
                    state.depth = found
                    return MIN_DEPTH <= found <= MAX_DEPTH
                return found == 0
            return dropped == 1 and found == state.depth
        return check

    for k in range(1, PROBE_PUSHES + 1):
        fresh = 1 if k == 1 else 0
        out.append(Case(f"queue_push-probe-{k}", "queue_push", (0, fresh, 1, k),
                        probe_expect(k),
                        show=_wait_guard(
                            f"arguments slot 0, record {k} of source 1, fresh {fresh}; "
                            "the second number is the depth found from the first push that "
                            "answered true, which must be 16 to 64")))

    def depth_expect(values):
        found, guard = values
        return guard == 0 and MIN_DEPTH <= found <= MAX_DEPTH
    out.append(Case("queue_push-depth", "queue_depth", (0,), depth_expect,
                    show=_wait_guard("arguments slot 0; the depth found from the first push "
                                     "that answered true in 105 pushes must be 16 to 64")))

    def overflow_push_expect(i):
        def check(values):
            dropped, found, guard = values
            if guard != 0:
                return False
            if state.depth is None:
                return True
            if i <= state.depth:
                return dropped == 0
            return dropped == 1 and found == state.depth
        return check

    for i in range(1, OVERFLOW_PUSHES + 1):
        fresh = 1 if i == 1 else 0
        out.append(Case(f"queue_push-overflow-{i}", "queue_push", (1, fresh, 1, i),
                        overflow_push_expect(i),
                        show=_wait_guard(f"arguments slot 1, record {i} of source 1, fresh {fresh}")))

    def pop_expect(j):
        def check(values):
            popped, src, num, raw, guard = values
            if guard != 0:
                return False
            d = state.depth if state.depth else 16
            want_num = OVERFLOW_PUSHES - d + 1 + j
            return (popped, src, num, raw) == (1, 1, want_num, _rec_raw(want_num, 1))
        return check

    for j in range(4):
        out.append(Case(f"queue_push-order-{j}", "queue_pop", (1, 0), pop_expect(j),
                        show=_wait_guard("arguments slot 1 after the overflow, in FIFO order")))

    # a fresh queue in a new slot: empty, then five records out in order, then empty again
    def push_plain(slot, fresh, src, num, want):
        return Case(f"queue_pop-push-{slot}-{num}", "queue_push", (slot, fresh, src, num),
                    (want, 0, 0), show=_wait_guard(
                        f"arguments slot {slot}, source {src}, number {num}, fresh {fresh}"))

    out.append(Case("queue_pop-empty", "queue_pop", (2, 1), (0, 0, 0, b"", 0),
                    show=_wait_guard("arguments slot 2, fresh 1, empty queue")))
    for k in range(5):
        out.append(push_plain(2, 1 if k == 0 else 0, 2, 10 + k, 0))
    for k in range(5):
        num = 10 + k
        out.append(Case(f"queue_pop-fifo-{k}", "queue_pop", (2, 0),
                        (1, 2, num, _rec_raw(num, 2), 0),
                        show=_wait_guard(f"arguments slot 2, pop {k} of 5")))
    out.append(Case("queue_pop-empty-after", "queue_pop", (2, 0), (0, 0, 0, b"", 0),
                    show=_wait_guard("arguments slot 2, empty after five pops")))
    # two queues used in turn
    out.append(Case("queue_pop-two-a0", "queue_push", (2, 1, 1, 1), (0, 0, 0),
                    show=_wait_guard("arguments slot 2 fresh, source 1 number 1")))
    out.append(Case("queue_pop-two-b0", "queue_push", (3, 1, 1, 2), (0, 0, 0),
                    show=_wait_guard("arguments slot 3 fresh, source 1 number 2")))
    out.append(Case("queue_pop-two-a1", "queue_pop", (2, 0), (1, 1, 1, _rec_raw(1, 1), 0),
                    show=_wait_guard("arguments slot 2, pop its only record")))
    out.append(Case("queue_pop-two-a2", "queue_push", (2, 0, 1, 3), (0, 0, 0),
                    show=_wait_guard("arguments slot 2, source 1 number 3")))
    out.append(Case("queue_pop-two-b1", "queue_pop", (3, 0), (1, 1, 2, _rec_raw(2, 1), 0),
                    show=_wait_guard("arguments slot 3, pop its only record")))
    out.append(Case("queue_pop-two-a3", "queue_pop", (2, 0), (1, 1, 3, _rec_raw(3, 1), 0),
                    show=_wait_guard("arguments slot 2, pop its only record")))
    out.append(Case("queue_pop-two-b2", "queue_pop", (3, 0), (0, 0, 0, b"", 0),
                    show=_wait_guard("arguments slot 3, empty")))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    all_cases = (_crc_cases(rng) + _dgram_cases(rng) + _parser_cases(rng)
                 + _filter_first_cases(rng) + _filter_repeat_cases(rng) + _queue_cases(rng))
    return [dataclasses.replace(c, group=c.id.split("-")[0]) for c in all_cases]


def lines(verdict) -> list[str]:
    """One line per group of cases, in GROUPS' order: how many are right and, of the first wrong
    one, the function, its arguments and what it returned. Never an expected value."""
    out = []
    for word, title in GROUPS.items():
        found = [r for r in verdict.results if r.id.split("-")[0] == word]
        if not found:
            continue
        wrong = [r for r in found if not r.ok]
        text = f"{title}: {len(found) - len(wrong)} of {len(found)} right"
        if wrong:
            text += f"; first: {wrong[0].detail}"
        out.append(text)
    return out


def check(results, verdict, title: str, **kwargs) -> bool:
    """Write the `host-tests` row into labkit's Results: evidence is one line per group."""
    total, wrong = len(verdict.results), len(verdict.failed)
    return results.check("host-tests", title, verdict.ok, group=kwargs.pop("group", "build"),
                         detail=f"{total - wrong} of {total} cases right",
                         evidence=lines(verdict), **kwargs)
