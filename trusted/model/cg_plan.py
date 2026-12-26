#!/usr/bin/env python3
"""Everything one ColdGate run draws: the requests of both clients and what the two devices do.

    plan = draw(seed, level)          # level 1: 32 virtual s, level 2: 60 virtual s
    python3 -m trusted.model.cg_plan --seed 1 --level 2 --json

The design is factory/plans/modbus-gateway/SPEC.md, sections 3 to 5; docs/TRUSTED.md lists where
the numbers fixed here differ from that document.  Times are milliseconds of virtual time.
The same seed gives the same Plan; level 1 is the first 32 s of level 2.
"""
from __future__ import annotations

import argparse
import json
import random
import zlib
from dataclasses import asdict, dataclass, field

END_MS = {1: 32000, 2: 60000}
SCADA, PANEL = "scada", "panel"
CLIENTS = (SCADA, PANEL)
MAC = {SCADA: "020000000011", PANEL: "020000000012", "gw": "020000000002"}
IP = {SCADA: "10.0.0.11", PANEL: "10.0.0.12", "gw": "10.0.0.2"}

MAP_SIZE = 256                 # entries of each table of each device
RESPONSE_TIMEOUT_MS = 1000     # a client's repeat timer (SPEC R9); it does not repeat
PIPE_TIMEOUT_MS = 2000
BCAST_LISTEN_MS = 300          # nothing may come back after a broadcast
CLOSE_TIMEOUT_MS = 500         # a connection with a wrong length must close within this (SPEC R22)
LATE_DELAY_MS = 600
UNKNOWN_FCS = (0x07, 0x0B, 0x0C, 0x11, 0x14, 0x16, 0x18, 0x2B, 0x41, 0x42, 0x43, 0x44, 0x64, 0x65, 0x66)

# Event kinds: the rows of the stimulus table of SPEC section 4.  The index is the code in the pages
# (trusted/node/include/cg_page.h keeps the same names; a test compares them).
EVENTS = (
    "poll", "mixed", "split", "door_pulse", "twin", "exc01", "exc02", "silent", "absent", "slow",
    "bad_crc", "truncated", "wrong_addr", "wrong_func", "b2b", "late", "late_repeat", "stall",
    "pipe4", "pipe8", "pipe_other", "broadcast", "bcast_follow", "reserved", "reconn_half",
    "reconn_bus", "reconn_clean", "after_reconn", "proto_id", "len300", "len1", "subset",
)
# The number of each event kind per level (SPEC: "fixed").  Unit: requests of a client, except
# pipe4/pipe8 (pipelines) and door_pulse (pulses of three requests); "poll" is filler and not fixed.
COUNTS_L1 = {
    "mixed": 26, "split": 6, "door_pulse": 1, "twin": 8, "exc01": 2, "exc02": 2, "silent": 3,
    "absent": 2, "slow": 3, "bad_crc": 2, "truncated": 2, "wrong_addr": 2, "wrong_func": 2, "b2b": 80,
    "subset": 6,
}
COUNTS_L2 = dict(COUNTS_L1, **{
    "late": 2, "late_repeat": 2, "stall": 3, "pipe4": 2, "pipe8": 1, "pipe_other": 3, "broadcast": 2,
    "bcast_follow": 2, "reserved": 2, "reconn_half": 4, "reconn_bus": 2, "reconn_clean": 2,
    "after_reconn": 10, "proto_id": 2, "len300": 1, "len1": 1,
})
COUNTS = {1: COUNTS_L1, 2: COUNTS_L2}

OP_CONNECT, OP_SEND, OP_ABORT, OP_EXPECT_CLOSE = 1, 2, 3, 4
OP_NAMES = {OP_CONNECT: "connect", OP_SEND: "send", OP_ABORT: "abort", OP_EXPECT_CLOSE: "expect_close"}

ACT_NORMAL, ACT_SILENT, ACT_BAD_CRC, ACT_TRUNCATED, ACT_WRONG_ADDR, ACT_WRONG_FUNC, ACT_LATE = range(7)
ACT_NAMES = ("normal", "silent", "bad_crc", "truncated", "wrong_addr", "wrong_func", "late")


# ----------------------------------------------------------------------------- data and frame rules
def data_word(seed: int, unit: int, addr: int, txn: int) -> int:
    """The 16 bit value a device reports for one address in its txn-th transaction (cg_data.h)."""
    h = 0x811C9DC5
    for word in (seed, unit, addr, txn):
        h = ((h ^ (word & 0xFFFFFFFF)) * 0x01000193) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x2C1B3C6D) & 0xFFFFFFFF
    h ^= h >> 12
    h = (h * 0x297A2D39) & 0xFFFFFFFF
    h ^= h >> 15
    return h & 0xFFFF


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc


def rtu_frame(unit: int, pdu: bytes) -> bytes:
    body = bytes([unit]) + pdu
    crc = crc16(body)
    return body + bytes([crc & 0xFF, crc >> 8])


def adu(tid: int, unit: int, pdu: bytes, proto: int = 0, length: int | None = None) -> bytes:
    length = 1 + len(pdu) if length is None else length
    return (tid.to_bytes(2, "big") + proto.to_bytes(2, "big") + length.to_bytes(2, "big")
            + bytes([unit]) + pdu)


# ----------------------------------------------------------------------------------------- the plan
@dataclass
class Adu:
    """One Modbus TCP message inside an op and what should come back for it."""
    n: int                 # request number, unique in the run
    tid: int
    unit: int
    pdu: str               # hex
    expect: str            # reply exc01 exc02 exc0A exc0B none close exc06|reply aborted


@dataclass
class Op:
    """One thing a client does: connect, send, abandon the connection, or provoke a close."""
    client: str
    t_ms: int              # not before this time
    think_ms: int          # and not before this long after its previous op ended
    op: int
    event: str
    data: str = ""         # bytes to send, hex
    cuts: tuple[int, int] = (0, 0)    # send data[:c0], pause, data[c0:c1], pause, the rest
    pause_ms: int = 0
    nresp: int = 0         # responses waited for
    timeout_ms: int = 0
    hold_ms: int = 0       # OP_ABORT: wait this long after sending, then close and reconnect
    adus: list[Adu] = field(default_factory=list)


@dataclass
class Rule:
    """What the addressed device does when a request with this unit and PDU arrives."""
    n: int
    unit: int              # 0: broadcast
    pdu: str
    action: int
    delay_ms: int
    cuts: tuple[int, int] = (0, 0)    # byte offsets in the reply frame; 0: not cut
    param: int = 0         # wrong_addr: unit sent; wrong_func: function sent; truncated: bytes dropped


@dataclass
class Plan:
    seed: int
    level: int
    end_ms: int
    unit_a: int            # the fridge
    unit_b: int            # the rack
    absent: tuple[int, int]
    unknown_fcs: tuple[int, int]
    coil_base: int         # the same on both devices, so that a broadcast moves coils on both
    disc_base: dict[int, int]
    hold_base: dict[int, int]
    input_base: dict[int, int]
    tid_start: dict[str, int]
    tid_step: dict[str, int]
    start_offset_ms: dict[str, int]
    ops: dict[str, list[Op]]
    rules: list[Rule]

    def counts(self) -> dict[str, int]:
        """How often each event kind occurs, in the units of COUNTS."""
        out = dict.fromkeys(EVENTS, 0)
        for ops in self.ops.values():
            for op in ops:
                if op.op == OP_CONNECT:
                    continue
                if op.event in ("pipe4", "pipe8", "stall", "split"):
                    out[op.event] += 1
                elif op.event == "proto_id":
                    out[op.event] += 1
                elif op.event == "door_pulse":
                    out[op.event] += 1
                elif op.event in ("reconn_half", "reconn_bus", "reconn_clean", "len300", "len1"):
                    out[op.event] += 1
                else:
                    out[op.event] += len(op.adus)
        out["door_pulse"] //= 3
        return out

    def requests(self) -> list[tuple[str, Op, Adu]]:
        return [(c, op, a) for c in CLIENTS for op in self.ops[c] for a in op.adus]

    def to_dict(self) -> dict:
        return asdict(self)


def reply_len(pdu: bytes, plan: Plan, unit: int) -> int:
    """Length of the RTU reply frame a device gives to this request (exceptions included)."""
    code = exception_code(plan, unit, pdu)
    if code:
        return 5
    fc = pdu[0]
    qty = int.from_bytes(pdu[3:5], "big")
    if fc in (1, 2):
        return 5 + (qty + 7) // 8
    if fc in (3, 4):
        return 5 + 2 * qty
    return 8                      # 05, 06, 0F, 10 echo address and value or quantity


def table_base(plan: "Plan", unit: int, fc: int) -> int:
    if fc in (1, 5, 15):
        return plan.coil_base
    if fc == 2:
        return plan.disc_base[unit]
    if fc == 4:
        return plan.input_base[unit]
    return plan.hold_base[unit]


def exception_code(plan: "Plan", unit: int, pdu: bytes) -> int:
    """0, or the exception a correct device answers with (01 unknown function, 02 outside the map)."""
    fc = pdu[0]
    if fc not in (1, 2, 3, 4, 5, 6, 15, 16):
        return 1
    if unit == 0:
        unit = plan.unit_a
    addr = int.from_bytes(pdu[1:3], "big")
    qty = 1 if fc in (5, 6) else int.from_bytes(pdu[3:5], "big")
    base = table_base(plan, unit, fc)
    if addr < base or addr + qty > base + MAP_SIZE:
        return 2
    return 0


# ---------------------------------------------------------------------------------------- the draw
class _Draw:
    def __init__(self, seed: int):
        self.seed = seed
        self.rng = random.Random(f"coldgate:{seed}")
        rng = self.rng
        ids = rng.sample(range(2, 248), 5)
        unit_a, unit_b, absent = ids[0], ids[1], (ids[2], ids[3])
        self.alt_unit = ids[4]
        bases = lambda: rng.randrange(0x0100, 0xFD00)   # noqa: E731
        self.plan = Plan(
            seed=seed, level=2, end_ms=END_MS[2], unit_a=unit_a, unit_b=unit_b, absent=absent,
            unknown_fcs=tuple(rng.sample(UNKNOWN_FCS, 2)), coil_base=bases(),
            disc_base={unit_a: bases(), unit_b: bases()},
            hold_base={unit_a: bases(), unit_b: bases()},
            input_base={unit_a: bases(), unit_b: bases()},
            tid_start={c: rng.randrange(0x10000) for c in CLIENTS},
            tid_step={c: rng.randrange(3, 400) for c in CLIENTS},
            start_offset_ms={c: rng.randrange(0, 101) for c in CLIENTS},
            ops={c: [] for c in CLIENTS}, rules=[])
        self.tid = dict(self.plan.tid_start)
        self.n = 0
        self.seen: set[tuple[int, bytes]] = set()

    # -- request contents ----------------------------------------------------------------------
    def unit(self) -> int:
        return self.rng.choice((self.plan.unit_a, self.plan.unit_b))

    def pdu_read(self, unit: int, fc: int | None = None, qty: int | None = None,
                 max_qty: int = 125) -> bytes:
        rng = self.rng
        fc = fc or rng.choice((1, 2, 3, 4))
        qty = qty or rng.randrange(1, max_qty + 1)
        addr = table_base(self.plan, unit, fc) + rng.randrange(0, MAP_SIZE - qty + 1)
        return bytes([fc]) + addr.to_bytes(2, "big") + qty.to_bytes(2, "big")

    def pdu_write(self, unit: int, fc: int | None = None, max_qty: int = 60) -> bytes:
        rng = self.rng
        fc = fc or rng.choice((5, 6, 15, 16))
        base = table_base(self.plan, unit or self.plan.unit_a, fc)
        if fc in (5, 6):
            addr = base + rng.randrange(MAP_SIZE)
            value = rng.choice((0x0000, 0xFF00)) if fc == 5 else rng.randrange(0x10000)
            return bytes([fc]) + addr.to_bytes(2, "big") + value.to_bytes(2, "big")
        qty = rng.randrange(1, max_qty + 1)
        addr = base + rng.randrange(0, MAP_SIZE - qty + 1)
        if fc == 15:
            data = bytearray(rng.randbytes((qty + 7) // 8))
            if qty % 8:
                data[-1] &= (1 << (qty % 8)) - 1
        else:
            data = rng.randbytes(2 * qty)
        return bytes([fc]) + addr.to_bytes(2, "big") + qty.to_bytes(2, "big") + bytes([len(data)]) + bytes(data)

    def pdu_coils(self, qty: int) -> bytes:
        """Write multiple coils (0F) at an address both devices have."""
        addr = self.plan.coil_base + self.rng.randrange(0, MAP_SIZE - qty + 1)
        data = bytearray(self.rng.randbytes((qty + 7) // 8))
        if qty % 8:
            data[-1] &= (1 << (qty % 8)) - 1
        return b"\x0f" + addr.to_bytes(2, "big") + qty.to_bytes(2, "big") + bytes([len(data)]) + bytes(data)

    def pdu_mixed(self, unit: int) -> bytes:
        return self.pdu_read(unit) if self.rng.random() < 0.6 else self.pdu_write(unit)

    def unique(self, unit: int, make) -> bytes:
        """A PDU this unit has not been asked in this run (the devices recognise requests by it)."""
        for _ in range(1000):
            pdu = make()
            if (unit, pdu) not in self.seen:
                self.seen.add((unit, pdu))
                return pdu
        raise RuntimeError("no unused request left")

    # -- one ADU with its device rule ----------------------------------------------------------
    def adu(self, client: str, unit: int, pdu: bytes, expect: str, *, action: int = ACT_NORMAL,
            delay: int | None = None, tid: int | None = None, rule: bool = True) -> Adu:
        self.n += 1
        if tid is None:
            tid = self.tid[client]
            self.tid[client] = (tid + self.plan.tid_step[client]) & 0xFFFF
        a = Adu(self.n, tid, unit, pdu.hex(), expect)
        plan = self.plan
        if rule and unit in (0, plan.unit_a, plan.unit_b):
            delay = self.rng.randrange(5, 151) if delay is None else delay
            param = 0
            if action == ACT_WRONG_ADDR:
                param = self.alt_unit
            elif action == ACT_WRONG_FUNC:
                param = {1: 2, 2: 1, 3: 4, 4: 3}.get(pdu[0], pdu[0] ^ 1)
            elif action == ACT_TRUNCATED:
                param = self.rng.randrange(1, 4)
            plan.rules.append(Rule(self.n, unit, pdu.hex(), action, delay, (0, 0), param))
        return a

    def send(self, client: str, t_ms: int, event: str, adus: list[Adu], *, think: int = 0,
             nresp: int | None = None, timeout: int = RESPONSE_TIMEOUT_MS, cuts=(0, 0), pause=0,
             data: bytes | None = None) -> Op:
        if data is None:
            data = b"".join(adu(a.tid, a.unit, bytes.fromhex(a.pdu)) for a in adus)
        op = Op(client, t_ms, think, OP_SEND, event, data.hex(), tuple(cuts), pause,
                len(adus) if nresp is None else nresp, timeout, 0, adus)
        self.plan.ops[client].append(op)
        return op

    def think(self) -> int:
        return self.rng.randrange(50, 251)

    def normal(self, client: str, t_ms: int, event: str, *, unit: int | None = None, make=None,
               delay: int | None = None, think: int | None = None) -> Op:
        unit = self.unit() if unit is None else unit
        pdu = self.unique(unit, make or (lambda: self.pdu_mixed(unit)))
        a = self.adu(client, unit, pdu, "reply", delay=delay)
        return self.send(client, t_ms, event, [a], think=self.think() if think is None else think)

    def estimate(self, op: Op) -> int:
        """Planned end of an op: the devices' delays and 15 ms for the rest."""
        by_n = {r.n: r for r in self.plan.rules}
        return sum(by_n[a.n].delay_ms + 15 for a in op.adus if a.n in by_n)


def _phase_start(d: _Draw) -> dict[str, int]:
    """0 to 8 s: connect, mixed reads and writes, split requests, the door pulse."""
    rng, plan = d.rng, d.plan
    scada_at = 100 + plan.start_offset_ms[SCADA]
    connect = {SCADA: scada_at, PANEL: scada_at + rng.randrange(200, 601)}
    for c in CLIENTS:
        plan.ops[c].append(Op(c, connect[c], 0, OP_CONNECT, "poll"))
    pulse_client = rng.choice(CLIENTS)
    off = [a for a in range(plan.coil_base, plan.coil_base + MAP_SIZE)
           if not data_word(d.seed, plan.unit_a, a, 0) & 1]        # the pulse must move the door
    coil = rng.choice(off).to_bytes(2, "big")
    pulse = (b"\x05" + coil + b"\xff\x00", b"\x01" + coil + b"\x00\x01", b"\x05" + coil + b"\x00\x00")
    d.seen.update((plan.unit_a, pdu) for pdu in pulse)     # before any random request can take one
    for c in CLIENTS:
        items = ["mixed"] * 13 + ["split"] * 3
        rng.shuffle(items)
        if c == pulse_client:
            items.insert(rng.randrange(4, len(items)), "door_pulse")
        t = connect[c]
        in_header = 0
        for kind in items:
            think = d.think()
            t += think
            if kind == "door_pulse":
                for pdu in pulse:
                    op = d.send(c, t, "door_pulse", [d.adu(c, plan.unit_a, pdu, "reply")], think=think)
                    t += d.estimate(op) + think
                continue
            op = d.normal(c, t, kind, think=think)
            if kind == "split":
                size = len(op.data) // 2
                parts = rng.choice((2, 3))
                first = rng.randrange(1, 7) if in_header == 0 or rng.random() < 0.5 else rng.randrange(8, size)
                in_header += 1
                cuts = [first]
                if parts == 3:
                    second = rng.randrange(1, size)
                    while second == first:
                        second = rng.randrange(1, size)
                    cuts = sorted((first, second))
                op.cuts = (cuts[0], cuts[1] if len(cuts) > 1 else 0)
                op.pause_ms = rng.randrange(5, 51)
                t += op.pause_ms * len(cuts)
            t += d.estimate(op)
    return connect


def _phase_subset(d: _Draw) -> None:
    """1 to 8 s: 3 times, X reads q registers and the other client reads q2 wholly inside them 80 to
    300 ms later, same unit and function; both read PDUs are new for the unit (SPEC correction 12).
    """
    rng, plan = d.rng, d.plan
    prev_end = {}
    for c in CLIENTS:
        prev_end[c] = max((op.t_ms + d.estimate(op) for op in plan.ops[c]), default=0)
    for _ in range(3):
        while True:
            unit = d.unit()
            fc = rng.choice((3, 4))
            q = rng.randrange(8, 41)
            base = table_base(plan, unit, fc)
            addr = base + rng.randrange(0, MAP_SIZE - q + 1)
            pdu_x = bytes([fc]) + addr.to_bytes(2, "big") + q.to_bytes(2, "big")
            q2 = rng.randrange(1, q)
            addr2 = addr + rng.randrange(0, q - q2 + 1)
            pdu_o = bytes([fc]) + addr2.to_bytes(2, "big") + q2.to_bytes(2, "big")
            if (unit, pdu_x) not in d.seen and (unit, pdu_o) not in d.seen and pdu_x != pdu_o:
                d.seen.update(((unit, pdu_x), (unit, pdu_o)))
                break
        delta = rng.randrange(80, 301)
        delay_x = rng.randrange(5, 151)
        delay_o = rng.randrange(5, 151)
        fits = None
        for x in CLIENTS:
            other = PANEL if x == SCADA else SCADA
            t_x = max(1000, max(prev_end[x], prev_end[other] - delta) + 30)
            if t_x + delta < 7950:
                fits = (x, other, t_x)
                break
        if fits is None:
            raise RuntimeError("subset pairs do not fit the mixed window")
        x, other, t_x = fits
        t_o = t_x + delta
        a_x = d.adu(x, unit, pdu_x, "reply", delay=delay_x)
        a_o = d.adu(other, unit, pdu_o, "reply", delay=delay_o)
        d.send(x, t_x, "subset", [a_x], think=0)
        d.send(other, t_o, "subset", [a_o], think=0)
        finish = max(t_x + delay_x + 30, t_o + delay_x + delay_o + 30)
        prev_end[x] = finish
        prev_end[other] = finish


def _phase_twin(d: _Draw) -> None:
    """8 to 10 s: both clients at once with equal ids, function and quantity."""
    rng, plan = d.rng, d.plan
    for i in range(4):
        t = 8000 + 500 * i
        tid = rng.randrange(0x10000)
        fc = rng.choice((3, 4))          # words: two answers that were swapped cannot look alike
        qty = rng.randrange(1, 61)
        units = [plan.unit_a, plan.unit_b]
        rng.shuffle(units)
        for c, unit in zip(CLIENTS, units):
            pdu = d.unique(unit, lambda: d.pdu_read(unit, fc, qty))
            d.send(c, t, "twin", [d.adu(c, unit, pdu, "reply", tid=tid)])


def _phase_exceptions(d: _Draw) -> None:
    """10 to 14 s: two unknown function codes and two addresses outside the map."""
    rng, plan = d.rng, d.plan
    codes = list(plan.unknown_fcs)
    for c in CLIENTS:
        items = ["exc01", "exc02"] + ["poll"] * 6
        rng.shuffle(items)
        t = 10000
        for kind in items:
            unit = d.unit()
            think = d.think() + 150
            if kind == "exc01":
                fc = codes.pop()
                pdu = d.unique(unit, lambda: bytes([fc]) + rng.randbytes(4))
                op = d.send(c, t, kind, [d.adu(c, unit, pdu, "exc01")], think=think)
            elif kind == "exc02":
                fc = rng.choice((1, 2, 3, 4))

                def outside(fc=fc, unit=unit) -> bytes:
                    base = table_base(plan, unit, fc)
                    addr = base + MAP_SIZE + rng.randrange(0, 200)
                    return bytes([fc]) + addr.to_bytes(2, "big") + rng.randrange(1, 100).to_bytes(2, "big")

                pdu = d.unique(unit, outside)
                op = d.send(c, t, kind, [d.adu(c, unit, pdu, "exc02")], think=think)
            else:
                op = d.normal(c, t, "poll", unit=unit, think=think)
            t += think + d.estimate(op)


def _fill(d: _Draw, client: str, start: int, stop: int, every: int, event: str = "poll",
          max_delay: int = 40) -> None:
    """Short reads of a live unit, one every `every` ms: the other client goes on working."""
    for t in range(start, stop, every):
        unit = d.unit()
        d.normal(client, t, event, unit=unit, make=lambda: d.pdu_read(unit, max_qty=30),
                 delay=d.rng.randrange(5, max_delay + 1), think=20)


def _phase_dead(d: _Draw) -> None:
    """14 to 22 s: silent units, absent units, slow replies; the other client polls."""
    rng, plan = d.rng, d.plan
    faults = ["silent"] * 3 + ["absent"] * 2 + ["slow"] * 3
    rng.shuffle(faults)
    absent = list(plan.absent)
    slots = [14200 + 950 * i for i in range(len(faults))]
    owner = [CLIENTS[i % 2] for i in range(len(faults))]
    busy: dict[str, list[tuple[int, Op]]] = {c: [] for c in CLIENTS}
    for t, c, kind in zip(slots, owner, faults):
        if kind == "absent":
            unit = absent.pop()
            pdu = d.unique(unit, lambda: d.pdu_read(plan.unit_a))
            a = d.adu(c, unit, pdu, "exc0B")
        else:
            unit = d.unit()
            pdu = d.unique(unit, lambda: d.pdu_read(unit, max_qty=60))
            if kind == "silent":
                a = d.adu(c, unit, pdu, "exc0B", action=ACT_SILENT)
            else:
                a = d.adu(c, unit, pdu, "reply", delay=rng.randrange(130, 151))
        busy[c].append((t, Op(c, t, 20, OP_SEND, kind, adu(a.tid, a.unit, pdu).hex(), (0, 0), 0, 1,
                              RESPONSE_TIMEOUT_MS, 0, [a])))
    for c in CLIENTS:
        t = 14000
        pending = busy[c]
        while t < 21700:
            if pending and t >= pending[0][0]:
                plan.ops[c].append(pending.pop(0)[1])
                t += 700
                continue
            unit = d.unit()
            d.normal(c, t, "poll", unit=unit, make=lambda: d.pdu_read(unit, max_qty=30),
                     delay=rng.randrange(5, 41), think=20)
            t += 250
            if pending and t > pending[0][0]:
                t = pending[0][0]
        for _, op in pending:
            plan.ops[c].append(op)


def _phase_broken(d: _Draw) -> None:
    """22 to 28 s: four kinds of broken reply, one of each on each client, order drawn."""
    rng = d.rng
    actions = {"bad_crc": ACT_BAD_CRC, "truncated": ACT_TRUNCATED, "wrong_addr": ACT_WRONG_ADDR,
               "wrong_func": ACT_WRONG_FUNC}
    for j, c in enumerate(CLIENTS):
        order = list(actions)
        rng.shuffle(order)
        t = 22200 + 350 * j
        for kind in order:
            unit = d.unit()
            pdu = d.unique(unit, lambda: d.pdu_read(unit))
            d.send(c, t, kind, [d.adu(c, unit, pdu, "exc0B", action=actions[kind])], think=20)
            t += 700
            d.normal(c, t, "poll", unit=unit, make=lambda: d.pdu_read(unit, max_qty=30),
                     delay=rng.randrange(5, 41), think=20)
            t += 650


def _phase_b2b(d: _Draw) -> None:
    """28 to 32 s: 40 exchanges per client with no think time."""
    for c in CLIENTS:
        for _ in range(40):
            unit = d.unit()
            d.normal(c, 28000, "b2b", unit=unit,
                     make=lambda: d.pdu_read(unit, max_qty=60) if d.rng.random() < 0.6
                     else d.pdu_write(unit, max_qty=30),
                     delay=d.rng.randrange(5, 16), think=0)


def _phase_late(d: _Draw) -> None:
    """32 to 36 s: a reply after 600 ms, both clients silent for a second, the same request again."""
    order = list(CLIENTS)
    d.rng.shuffle(order)
    for i, c in enumerate(order):
        t = 32200 + 1900 * i
        unit = d.unit()
        pdu = d.unique(unit, lambda: d.pdu_read(unit, d.rng.choice((3, 4))))   # a stale reply shows
        first = d.adu(c, unit, pdu, "exc0B", action=ACT_LATE, delay=LATE_DELAY_MS)
        d.send(c, t, "late", [first])
        again = d.adu(c, unit, pdu, "reply", delay=d.rng.randrange(5, 41))
        d.send(c, t + 1200, "late_repeat", [again])


def _phase_stall(d: _Draw) -> None:
    """36 to 42 s: three requests stopped for 1 to 3 s in the middle; the other client polls."""
    rng = d.rng
    while True:
        pauses = [rng.randrange(1000, 3001) for _ in range(3)]
        if sum(pauses) <= 5200:
            break
    where = ["header", "pdu", rng.choice(("header", "pdu"))]
    rng.shuffle(where)
    first = rng.randrange(2)
    staller = [CLIENTS[(first + i) % 2] for i in range(3)]
    t = 36000
    for i in range(3):
        c, other = staller[i], CLIENTS[1 - CLIENTS.index(staller[i])]
        unit = d.unit()
        pdu = d.unique(unit, lambda: d.pdu_write(unit, 16) if rng.random() < 0.5 else d.pdu_read(unit))
        a = d.adu(c, unit, pdu, "reply", delay=rng.randrange(5, 41))
        cut = rng.randrange(3, 7) if where[i] == "header" else rng.randrange(8, 10)
        d.send(c, t, "stall", [a], cuts=(cut, 0), pause=pauses[i])
        _fill(d, other, t + 200, t + pauses[i], 250)
        t += pauses[i] + 250


def _phase_pipe(d: _Draw) -> None:
    """42 to 47 s: 4 requests in one segment twice and 8 once; the other sends one in the middle."""
    rng = d.rng
    first = rng.randrange(2)
    for i, (t, count) in enumerate(((42200, 4), (43700, 4), (45200, 8))):
        c = CLIENTS[(first + i) % 2]
        other = CLIENTS[1 - CLIENTS.index(c)]
        adus = []
        multiple = [True] * (count // 2) + [False] * (count - count // 2)   # borders fall anywhere
        rng.shuffle(multiple)
        for long in multiple:
            unit = d.unit()
            pdu = d.unique(unit, lambda: d.pdu_write(unit, rng.choice((15, 16))) if long
                           else d.pdu_read(unit))
            adus.append(d.adu(c, unit, pdu, "exc06|reply", delay=rng.randrange(20, 41)))
        d.send(c, t, "pipe8" if count == 8 else "pipe4", adus, timeout=PIPE_TIMEOUT_MS)
        unit = d.unit()
        d.normal(other, t + rng.randrange(10, 61), "pipe_other", unit=unit,
                 make=lambda: d.pdu_read(unit, max_qty=30), delay=rng.randrange(5, 41), think=0)


def _phase_broadcast(d: _Draw) -> None:
    """47 to 50 s: two broadcasts, each followed at once by the other; two reserved unit ids."""
    rng, plan = d.rng, d.plan
    first = rng.randrange(2)
    for i in range(2):
        c = CLIENTS[(first + i) % 2]
        other = CLIENTS[1 - CLIENTS.index(c)]
        t = 47100 + 800 * i
        unit = d.unit()
        while True:                      # coils on both devices; the other client reads them back
            pdu = d.unique(0, lambda: d.pdu_coils(rng.randrange(8, 16)))
            read_back = b"\x01" + pdu[1:5]
            if (unit, read_back) not in d.seen:
                break
        d.seen.add((unit, read_back))
        a = d.adu(c, 0, pdu, "none", delay=0)
        d.send(c, t, "broadcast", [a], nresp=0, timeout=BCAST_LISTEN_MS)
        d.send(other, t + 2, "bcast_follow", [d.adu(other, unit, read_back, "reply",
                                                    delay=rng.randrange(5, 41))])
    reserved = rng.sample(range(248, 256), 2)
    for i, c in enumerate(CLIENTS):
        pdu = d.pdu_read(plan.unit_a)
        d.send(c, 48800 + 500 * i, "reserved", [d.adu(c, reserved[i], pdu, "exc0A")])


def _phase_reconnect(d: _Draw) -> None:
    """50 to 58 s: the panel closes and reconnects 8 times; the SCADA polls."""
    rng = d.rng
    kinds = ["half"] * 4 + ["bus"] * 2 + ["clean"] * 2
    rng.shuffle(kinds)
    for i, kind in enumerate(kinds):
        t = 50200 + 900 * i
        unit = d.unit()
        data, adus, hold = b"", [], 20
        if kind == "half":
            pdu = d.unique(unit, lambda: d.pdu_mixed(unit))
            a = d.adu(PANEL, unit, pdu, "aborted")
            whole = adu(a.tid, unit, pdu)
            data, adus = whole[:rng.randrange(3, len(whole))], [a]
        elif kind == "bus":
            pdu = d.unique(unit, lambda: d.pdu_read(unit))
            a = d.adu(PANEL, unit, pdu, "aborted", delay=rng.randrange(100, 151))
            data, adus, hold = adu(a.tid, unit, pdu), [a], 30
        d.plan.ops[PANEL].append(Op(PANEL, t, 0, OP_ABORT, f"reconn_{kind}", data.hex(), (0, 0), 0, 0,
                                    0, hold, adus))
        d.normal(PANEL, t + 50, "after_reconn", unit=unit,
                 make=lambda: d.pdu_read(unit, max_qty=30), delay=rng.randrange(5, 41), think=10)
    _fill(d, SCADA, 50100, 57900, 300)


def _phase_bad(d: _Draw) -> None:
    """58 to 60 s: protocol id 1 twice, then a length of 300 and of 1."""
    rng = d.rng
    for i in range(2):
        bad_unit, unit = d.unit(), d.unit()
        bad_pdu = d.unique(bad_unit, lambda: d.pdu_read(bad_unit, max_qty=30))
        good_pdu = d.unique(unit, lambda: d.pdu_read(unit, max_qty=30))
        bad = d.adu(PANEL, bad_unit, bad_pdu, "none", rule=False)
        good = d.adu(PANEL, unit, good_pdu, "reply", delay=rng.randrange(5, 21))
        data = adu(bad.tid, bad_unit, bad_pdu, proto=1) + adu(good.tid, unit, good_pdu)
        d.send(PANEL, 58000 + 150 * i, "proto_id", [bad, good], nresp=1, data=data, timeout=300)
    for t, event, length in ((58400, "len300", 300), (59100, "len1", 1)):
        unit = d.unit()
        pdu = d.pdu_read(unit, max_qty=30)
        a = d.adu(PANEL, unit, pdu, "close", rule=False)
        data = adu(a.tid, unit, pdu, length=length)
        d.plan.ops[PANEL].append(Op(PANEL, t, 0, OP_EXPECT_CLOSE, event, data.hex(), (0, 0), 0, 0,
                                    CLOSE_TIMEOUT_MS, 0, [a]))
        d.normal(PANEL, t + 520, "after_reconn", unit=unit,
                 make=lambda: d.pdu_read(unit, max_qty=30), delay=rng.randrange(5, 21), think=10)
    _fill(d, SCADA, 58100, 59800, 300, max_delay=20)


def _cut_replies(d: _Draw) -> None:
    """A drawn third of the replies (normal and slow ones) is sent in two or three parts."""
    plan, rng = d.plan, d.rng
    normal = [r for r in plan.rules if r.action == ACT_NORMAL and r.unit != 0]
    for rule in rng.sample(normal, round(len(normal) / 3)):
        size = reply_len(bytes.fromhex(rule.pdu), plan, rule.unit)
        cuts = sorted(rng.sample(range(1, size), rng.choice((1, 2))))
        rule.cuts = (cuts[0], cuts[1] if len(cuts) > 1 else 0)


def draw(seed: int, level: int = 1) -> Plan:
    if level not in END_MS:
        raise ValueError("level is 1 or 2")
    d = _Draw(seed)
    for phase in (_phase_start, _phase_subset, _phase_twin, _phase_exceptions, _phase_dead, _phase_broken,
                  _phase_b2b, _phase_late, _phase_stall, _phase_pipe, _phase_broadcast,
                  _phase_reconnect, _phase_bad):
        phase(d)
    _cut_replies(d)
    plan = d.plan
    if level == 1:
        plan.level, plan.end_ms = 1, END_MS[1]
        for c in CLIENTS:
            plan.ops[c] = [op for op in plan.ops[c] if op.t_ms < 32000]
        kept = {a.n for _, _, a in plan.requests()}
        plan.rules = [r for r in plan.rules if r.n in kept]
    return plan


def page_key(unit: int, pdu: bytes) -> tuple[int, int, int]:
    """What a device matches a request by."""
    return unit, len(pdu), zlib.crc32(pdu)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="The ColdGate plan of one seed.")
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=1)
    ap.add_argument("--json", action="store_true", help="the whole plan")
    args = ap.parse_args(argv)
    plan = draw(args.seed, args.level)
    if args.json:
        print(json.dumps(plan.to_dict(), indent=1))
        return 0
    print(f"seed {plan.seed} level {plan.level}: units {plan.unit_a} {plan.unit_b}, absent {plan.absent}, "
          f"{len(plan.requests())} requests, {len(plan.rules)} device rules")
    for name, count in plan.counts().items():
        print(f"  {name}: {count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
