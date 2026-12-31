#!/usr/bin/env python3
"""Host model of TurnKeeper: the draw of a plan, every other station of the bus, a firmware policy
in virtual time, the validator, and the study of mutants and accepted alternatives.

    python bus.py --runs 1000 [--first N] [--jobs 2]     the study
    python bus.py --judge bus.log --plan plan.txt        judge a log from a file
    python bus.py --frames-only bus.log --ts 5           frame rules on a log without a plan (bn01)
    python bus.py --log 1:7:reference                    print the log of one run (level:seed:variant)

This is TurnKeeper's model. Copied from the factory hub's factory/plans/turnkeeper/bus.py at hub
commit a9245ae7 (2026-12-28 02:34) and changed here for what build step 1 (bn03) measured and for
the decisions D2 and D3 of bn04; the hub's copy is history.

"measured" constants name their run; "assumed" ones are still assumed. Standard library only.
"""
import argparse
import heapq
from bisect import bisect_left, bisect_right
import json
import random
import sys
from collections import Counter

# ---- the scenario's standard (all chosen; "in the style of MS/TP", mstp-probe/MSTP-FACTS.md) ----
MAX_MASTER = 15              # chosen: highest master address (the standard allows 127)
NO_TOKEN = 500_000           # chosen (facts T1): silence after which the token is lost, us
SLOT = 10_000                # chosen (facts T2)
USAGE_LO, USAGE_HI = 25_000, 30_000   # chosen, P1 bn02-p1: the wait the statement asks for
USE_LIMIT = 15_000           # chosen (facts T4): first byte after a token or a poll
REPLY_LIMIT = 250_000        # chosen (facts T5): reply or Reply Postponed
NPOLL = 50                   # chosen (facts C1)
SLOW_READ = 300_497          # measured, bn03-q2: request to READ of a slow point, median of 100
# ---- validator limits (wider than the statement by the clock's grain, see SPEC section 3) ----
V_WAIT = (18_000, 42_000)    # retry and search, measured natural range 19.5 to 35.5 ms (bn02-p1)
V_SLOT = (-4_000, 6_000)     # around the slot's start; natural -0.3 to +0.5 ms (bn01-q2a)
V_POLL_TOKENS = (16, 70)     # tokens between two maintenance polls
V_FOUND_TOKENS = 300         # tokens received from a join to the joiner's first token
V_SOLE_FOUND = 7_000_000     # the same when the node is alone, us
V_OUTBOX_SOLE = 600_000      # a queued message when alone, us
V_OUTBOX_TOKENS = 6          # tokens received that may pass with a report waiting (counted)
V_DEFERRED_TOKENS = 6        # and with a slow answer ready, both levels (counted; bn08 D1)
KEEP_GAP = (2_000, 12_000)   # drawn gap inside a frame that must be kept
DROP_GAP = (130_000, 200_000)    # and one that must drop it (bn02-p1 p2: both directions visible)
# ---- the twin ----
TICK = 500                   # measured: harness tick (bn01)
BYTE_US = 260                # assumed by the model (38400 baud, 10 bits)
REACT = 16                   # measured bn01-q2a: last model byte to first firmware byte, us
TX_BYTES_PER_US = 4          # measured, bn03-q2: a 21-byte frame is handed over in 5 us
OUTBOX_INSTR = (22, 33)      # measured, bn03-q2: instructions of an outbox read, nothing due and a
                             # report due: under 1 us at 168 MHz, so the model charges no time
THINK = (3_000, 6_000)       # model masters' delay before they act (chosen)
STAMP = 100_000

TOKEN, PFM, PFM_REPLY, DER, DATA, POSTPONED = 0, 1, 2, 5, 6, 7
PARSE_GAP = 50_000           # the validator ends an unfinished frame of any sender after this
READ_OP, REPLY_OP, REPORT_OP = 0x01, 0x81, 0x10


# ---- the pure functions the participant writes -------------------------------------------------
def _table(poly):
    out = []
    for i in range(256):
        c = i
        for _ in range(8):
            c = (c >> 1) ^ (poly if c & 1 else 0)
        out.append(c)
    return out


HTAB, DTAB = _table(0x81), _table(0x8408)


def header_crc(data, start=0xFF):
    for b in data:
        start = HTAB[start ^ b]
    return start


def data_crc(data, start=0xFFFF):
    for b in data:
        start = (start >> 8) ^ DTAB[(start ^ b) & 0xFF]
    return start


def build(ftype, dst, src, data=b"", hstart=0xFF, hspan=5, hi_first=False):
    head = bytes((ftype, dst, src, len(data) >> 8, len(data) & 0xFF))
    out = b"\x55\xff" + head + bytes((header_crc(head[:hspan], hstart) ^ 0xFF,))
    if data:
        c = data_crc(data) ^ 0xFFFF
        tail = (c & 0xFF, c >> 8)
        out += bytes(data) + bytes(tail[::-1] if hi_first else tail)
    return out


class Rx:
    """The receive machine, fed byte by byte with the byte's time. Returns a frame or None.
    The options are the mistakes of the mutants; the defaults are the standard."""

    def __init__(self, drop_us=60_000, m=()):
        self.drop_us, self.m = drop_us, m
        self.buf, self.last, self.skip, self.prev = bytearray(), 0, 0, 0

    def feed(self, b, t):
        buf = self.buf
        if (buf or self.skip) and self.drop_us and t - self.last > self.drop_us:
            buf.clear()
            self.skip = 0
        self.last = t
        prev, self.prev = self.prev, b
        if "resync_inside_data" in self.m and b == 0xFF and prev == 0x55 and (self.skip or len(buf) >= 8):
            buf[:] = b"\x55\xff"
            self.skip = 0
            return None
        if self.skip:               # the rest of a frame too long to keep, counted not stored
            self.skip -= 1
            return None
        if not buf:
            if b == 0x55:
                buf.append(b)
            return None
        if len(buf) == 1 and b != 0xFF:
            if b != 0x55:
                buf.clear()
            return None
        buf.append(b)
        if len(buf) < 8:
            return None
        length = buf[6] if "length_one_byte" in self.m else (buf[5] << 8 | buf[6])
        if len(buf) == 8:
            span = 7 if "header_span_wrong" not in self.m else 6
            start = 0 if "header_start_wrong" in self.m else 0xFF
            chk = header_crc(buf[2:span], start)
            if "header_unchecked" not in self.m and chk ^ 0xFF != buf[7]:
                buf.clear()
                return None
            if length > 64:
                self.skip, length = length + 2, -1
                buf.clear()
                return None
        if len(buf) < (length + 10 if length else 8):
            return None
        data = bytes(buf[8:8 + length])
        if length and "data_unchecked" not in self.m and data_crc(buf[8:]) != 0xF0B8:
            if "hangs_on_bad_data" in self.m:
                self.drop_us, self.skip = 0, 10 ** 9
            buf.clear()
            return None
        f = (buf[2], buf[3], buf[4], data)
        buf.clear()
        return f


def next_address(a, ts):
    a = (a + 1) % (MAX_MASTER + 1)
    return (a + 1) % (MAX_MASTER + 1) if a == ts else a


def slot_start(ts):
    return NO_TOKEN + SLOT * ts


# ---- the draw ----------------------------------------------------------------------------------
NOISE = ("badhdr", "baddata", "badpoll", "broadcast", "other", "embedded", "otherpoll")


def draw(level, seed):
    r = random.Random(f"tk:{level}:{seed}")
    ts = r.randint(2, 4)
    a = ts + 2
    b = a + r.choice((2, 3))
    c = r.randint(b + 1, 13)
    plan = {"level": level, "seed": seed, "ts": ts, "ns": a, "masters": [a, b, c],
            "think": {}, "events": [], "phase": r.randrange(TICK)}
    ev = plan["events"]
    for addr in (a, b, c):
        plan["think"][str(addr)] = r.randrange(*THINK, 100)

    def at(t0, t1, kind, **kw):
        ev.append(dict(t=r.randrange(t0, t1), kind=kind, **kw))

    def request(t0, t1, slow=False):
        at(t0, t1, "req", point=r.randrange(0x80, 0xF0) if slow else r.randrange(1, 0x70),
           gap=0, seq=0)

    def keep(t0, t1):
        at(t0, t1, "keep", point=r.randrange(1, 0x70), gap=r.randrange(*KEEP_GAP),
           cut=r.randrange(3, 13), seq=0)

    def cut(t0, t1):
        at(t0, t1, "cut", gap=r.randrange(*DROP_GAP), cut=r.randrange(3, 12))

    def report(t0, t1, n=1):
        t = r.randrange(t0, t1)
        for _ in range(n):
            ev.append(dict(t=t, kind="out", dst=255,
                           data=[REPORT_OP, r.randrange(256), r.randrange(256)]))

    def noises(t0, t1):
        kinds = list(NOISE)
        r.shuffle(kinds)
        step = (t1 - t0) // len(kinds)
        for i, k in enumerate(kinds):
            at(t0 + i * step, t0 + (i + 1) * step, "noise", what=k)

    if level == 1:
        noises(300_000, 5_500_000)      # ahead of the last requests and reports
        # bn07: the slow point is part of level 1.  Three slow requests: one in the first
        # request slot, with a poll drawn 90..150 ms into its 300.5 ms read (the ring gives it a
        # token there too); and two from one requester at 4.1..4.4 s (chain True/False), with
        # the fifth report queued 200 ms after the pair's instant, after their frames arrived and
        # before their READ, so it waits through their read as their replies hold the token.
        t_slow = r.randrange(300_000, 600_000)
        at(t_slow, t_slow + 1, "req", point=r.randrange(0x80, 0xF0), gap=0, seq=0)
        t_poll = t_slow + r.randrange(90_000, 150_000)
        for i in range(1, 4):            # three fast requests in the old slots 2..4
            request(300_000 + i * 1_000_000, 1_100_000 + i * 1_000_000)
        t_pair = r.randrange(4_100_000, 4_400_000)
        p1 = r.randrange(0x80, 0xF0)
        p2 = r.randrange(0x80, 0xEF)
        if p2 >= p1:
            p2 += 1
        for chain, point in ((True, p1), (False, p2)):
            ev.append(dict(t=t_pair, kind="req", point=point, gap=0, seq=0, chain=chain))
        for i in range(3):
            keep(600_000 + i * 1_800_000, 1_400_000 + i * 1_800_000)
            cut(1_500_000 + i * 1_800_000, 2_100_000 + i * 1_800_000)
            if i == 0:
                at(t_poll, t_poll + 1, "pollme")
            else:
                at(900_000 + i * 2_000_000, 1_900_000 + i * 2_000_000, "pollme")
        for i in range(4):
            report(400_000 + i * 1_200_000, 1_300_000 + i * 1_200_000)
        ev.append(dict(t=t_pair + 200_000, kind="out", dst=255,
                       data=[REPORT_OP, r.randrange(256), r.randrange(256)]))
        report(6_400_000, 6_600_000, 2)
        plan["end"] = 8_000_000
    else:
        noises(300_000, 2_200_000)
        request(300_000, 700_000)
        request(700_000, 1_100_000, slow=True)
        keep(1_100_000, 1_400_000)
        cut(1_400_000, 1_700_000)
        at(1_700_000, 2_000_000, "pollme")
        report(300_000, 900_000)
        report(1_600_000, 1_900_000, 2)
        at(2_400_000, 2_600_000, "die", who=a)
        at(3_400_000, 3_800_000, "join", who=ts + 3)
        for t in (4_200_000, 5_500_000, 7_000_000):
            request(t, t + 400_000)
        request(5_000_000, 5_200_000, slow=True)
        report(4_600_000, 5_000_000)
        at(10_500_000, 10_700_000, "lose", who=c)
        # two slow requests close together: two answers owed at once
        t = r.randrange(11_600_000, 11_900_000)
        for chain in (True, False):   # one requester, both in one holding of the token
            ev.append(dict(t=t, kind="req", point=r.randrange(0x80, 0xF0), gap=0, seq=0, chain=chain))
        report(11_600_000, 11_900_000, 2)
        at(12_800_000, 13_000_000, "lose", who=ts + 3)
        request(13_800_000, 14_100_000)
        at(14_600_000, 14_900_000, "killall")
        report(16_000_000, 16_400_000)
        report(17_000_000, 17_400_000)
        new = r.choice([x for x in range(MAX_MASTER + 1) if x != ts])
        plan["think"][str(new)] = r.randrange(*THINK, 100)
        plan["think"][str(ts + 3)] = r.randrange(*THINK, 100)
        at(17_500_000, 18_500_000, "join", who=new)
        plan["end"] = 26_000_000
    ev.sort(key=lambda e: e["t"])
    seq = 0
    for e in ev:
        if "seq" in e:
            seq += 1
            e["seq"] = seq
    return plan


# ---- every other station (the build's BusPeer.cs behaves as this) ------------------------------
class Sim:
    """Simplifications against the facts table: a model master knows its successor (the next member
    above it, or the firmware's address) and never polls for new masters; it does not wait for a
    reply beyond the request's own; when its successor stays silent after one retry it passes over
    it; it makes a lost token in its slot by a poll. A joiner makes no token until it has had one."""

    def __init__(self, plan, node):
        self.plan, self.ts = plan, plan["ts"]
        self.q, self.n, self.now = [], 0, 0
        self.log = []
        self.masters = set(plan["masters"])        # alive and member of the ring
        self.present = set()                       # alive, not yet member (joined)
        self.pending = [e for e in plan["events"] if e["kind"] in ("req", "keep", "cut", "noise", "pollme")]
        self.out = [e for e in plan["events"] if e["kind"] == "out"]
        self.last = 0                              # last byte on the bus
        self.epoch = 0                             # any new frame cancels what a model master planned
        self.reads = 0
        self.watch_gen = 0
        self.doomed_all = None
        self.node = node
        node.attach(self)
        for e in plan["events"]:
            if e["kind"] in ("die", "lose", "join", "killall"):
                self.at(e["t"], self._planned, e)
        for t in range(STAMP, plan["end"] + 1, STAMP):
            self.at(t, self.log.append, f"{t} STAMP")
        self.die_after, self.lose = set(), set()
        self.watch()
        self.at(100_000, self.take, min(self.masters))

    def at(self, t, fn, *a):
        self.n += 1
        heapq.heappush(self.q, (t, self.n, fn, a))

    def run(self):
        end = self.plan["end"]
        while self.q and self.q[0][0] <= end:
            self.now, _, fn, a = heapq.heappop(self.q)
            fn(*a)
        self.log.append(f"{end} END")
        return self.log

    def ev(self, text):
        self.log.append(f"{self.now} EV {text}")

    def _planned(self, e):
        k = e["kind"]
        if k == "die":
            self.die_after.add(e["who"])
        elif k == "lose":
            self.lose.add(e["who"])
        elif k == "join":
            self.present.add(e["who"])
            self.ev(f"join {e['who']}")
        else:
            self.doomed_all = self.now
            self.at(self.now + 1_000_000, self._kill_all)

    def _kill_all(self):
        if self.doomed_all is not None:
            self.doomed_all = None
            self.masters.clear()
            self.present.clear()
            self.die_after.clear()
            self.lose.clear()
            self.epoch += 1
            self.ev("killall")

    # -- frames
    def send(self, who, data, after=None, raw=False):
        """A model station puts bytes on the bus, BYTE_US each; the last arrives at t1."""
        t0 = self.now + BYTE_US
        t1 = self.now + len(data) * BYTE_US
        self.epoch += 1
        self.log.append(f"{t0} TXF {who} {data.hex()} {t1}")
        self.at(t0, self.node.first_byte, t0)
        self.at(t1, self._arrived, who, data, t0, after)

    def _arrived(self, who, data, t0, after):
        self.last = self.now
        self.node.bytes(data, t0)
        if len(data) >= 8 and data[2] == TOKEN and data[3] != self.ts and header_crc(data[2:8]) == 0x55:
            dst = data[3]
            if dst in self.masters:
                self.after(self.plan["think"].get(str(dst), 4000), self.take, dst)
        if after:
            after()

    def from_node(self, data):
        """The firmware's bytes: instant, logged, seen by the model when the frame is complete."""
        t0 = max(self.now, self.node_free)
        t1 = t0 + (len(data) - 1) // TX_BYTES_PER_US
        self.node_free = t1 + 1
        self.log.append(f"{t0} RXF {data.hex()} {t1}")
        self.last = t1
        self.epoch += 1
        rx = Rx()
        f = None
        for b in data:
            f = rx.feed(b, t1) or f
        if f is None:
            return
        ftype, dst, src, _ = f
        alive = self.masters | self.present
        if dst not in alive:
            return
        think = self.plan["think"].get(str(dst), 4000)
        if ftype == PFM:
            self.after(think, self.send, dst, build(PFM_REPLY, src, dst))
        elif ftype == TOKEN:
            self.present.discard(dst)
            self.masters.add(dst)
            self.after(think, self.take, dst)
        elif ftype in (DATA, POSTPONED) and self.waiting == dst:
            self.waiting = None
            if self.chain:
                self.chain = False
                self.after(think, self.take, dst)
            elif self.keep_token:      # both reads finish while nobody else has the token
                self.keep_token = False
                self.later(340_000, self.hand_on, dst)
            else:
                self.after(think, self.hand_on, dst)

    waiting = None
    chain = False
    keep_token = False
    node_free = 0

    def after(self, us, fn, *a):
        epoch = self.epoch

        def go():
            if self.epoch == epoch:
                fn(*a)
        self.at(self.now + us, go)

    def later(self, us, fn, *a):
        self.at(self.now + us, fn, *a)

    # -- the masters
    def successor(self, a):
        ring = sorted(self.masters | {self.ts})
        return next((x for x in ring if x > a), ring[0])

    def take(self, s):
        if s not in self.masters:
            return
        if s in self.lose:
            self.lose.discard(s)
            self.send(s, build(DATA, 255, s, b"\x20\x00"), lambda: self.gone(s, "lost"))
            return
        ev = next((e for e in self.pending if e["t"] <= self.now), None)
        if ev is None:
            self.hand_on(s)
            return
        self.pending.remove(ev)
        getattr(self, "ev_" + ev["kind"])(s, ev)

    def gone(self, s, why):
        self.masters.discard(s)
        self.ev(f"{why} {s}")

    def hand_on(self, s):
        if s not in self.masters:
            return
        nxt = self.successor(s)
        self.pass_token(s, nxt, False)

    def pass_token(self, s, nxt, retried):
        if nxt == s:
            self.later(20_000, self.hand_on, s)
            return

        def watch():
            sent, epoch = self.now, self.epoch

            def check():
                if s not in self.masters or self.epoch != epoch or self.last > sent:
                    return
                if not retried:
                    self.pass_token(s, nxt, True)
                else:
                    self.pass_token(s, self.successor(nxt), False)
            self.later(USAGE_LO, check)
            if nxt == self.ts:
                if self.doomed_all is not None:
                    self.ev("killall-token")
                    self._kill_all()

        self.send(s, build(TOKEN, nxt, s), watch)
        if s in self.die_after:
            self.die_after.discard(s)
            self.gone(s, "die")

    def watch(self):
        """The model masters' lost-token timers: the lowest alive member makes the token."""
        def check():
            if self.masters:
                s = min(self.masters)
                if self.now - self.last >= slot_start(s):
                    self.ev(f"regen {s}")
                    nxt = self.successor(s)
                    self.send(s, build(PFM, (s + 1) % (MAX_MASTER + 1), s),
                              lambda: self.later(USAGE_LO, self.pass_token, s, nxt, False))
                    self.later(slot_start(s), check)
                    return
                self.at(max(self.last + slot_start(s), self.now + 1000), check)
                return
            self.later(100_000, check)
        self.at(slot_start(1), check)

    # -- planned things a master does with its token
    def _request(self, s, ev, dst):
        data = bytes((READ_OP, ev["point"], ev["seq"]))
        return build(DER, dst, s, data)

    def _wait_reply(self, s):
        self.waiting = s
        epoch = self.epoch

        def timeout():
            if self.waiting == s and self.epoch == epoch:
                self.waiting = None
                self.hand_on(s)
        self.later(REPLY_LIMIT + 20_000, timeout)

    def ev_req(self, s, ev):
        self.chain = ev.get("chain")
        if "chain" in ev and not ev["chain"]:
            self.keep_token = True
        self.ev(f"req {ev['seq']} {ev['point']} {s}")
        self.send(s, self._request(s, ev, self.ts), lambda: self._wait_reply(s))

    def ev_keep(self, s, ev):
        f = self._request(s, ev, self.ts)
        k = min(ev["cut"], len(f) - 1)
        self.ev(f"keep {ev['seq']} {ev['point']} {s}")

        def rest():
            self.send(s, f[k:], lambda: self._wait_reply(s))
        self.send(s, f[:k], lambda: self.later(ev["gap"] - BYTE_US, rest))

    def ev_cut(self, s, ev):
        f = build(DER, self.ts, s, bytes((READ_OP, 1, 0)))
        self.ev("cut")

        def poll():
            self.ev("cutpoll")
            self.send(s, build(PFM, self.ts, s), lambda: self.later(30_000, self.hand_on, s))
        self.send(s, f[:ev["cut"]], lambda: self.later(ev["gap"] - BYTE_US, poll))

    def ev_pollme(self, s, ev):
        self.send(s, build(PFM, self.ts, s), lambda: self.later(30_000, self.hand_on, s))

    def ev_noise(self, s, ev):
        what, ts = ev["what"], self.ts
        other = 15 if s != 15 else 14
        if what in ("badhdr", "badpoll"):
            f = bytearray(build(TOKEN if what == "badhdr" else PFM, ts, s))
            f[7] ^= 0x5A
        elif what == "baddata":
            f = bytearray(build(DER, ts, s, bytes((READ_OP, 2, 0))))
            f[-1] ^= 0x5A
        elif what == "broadcast":
            f = build(DER, 255, s, bytes((READ_OP, 3, 0)))
        elif what == "other":
            f = build(DER, other, s, bytes((READ_OP, 4, 0)))
        elif what == "embedded":
            body = bytes(60) + build(TOKEN, ts, s) + bytes(232)
            f = build(DATA, other, s, body)
        else:
            f = build(PFM, other, s)
        self.ev(f"noise {what}")
        self.send(s, bytes(f), lambda: self.later(40_000, self.hand_on, s))

    # -- the harness's registers
    def point_read(self, point):
        self.reads += 1
        value = (point * 977 + self.reads * 7919 + self.plan["seed"] * 131) & 0x7FFF
        self.log.append(f"{self.now} READ {point} {value}")
        return value

    def outbox(self):
        if self.out and self.out[0]["t"] <= self.now:
            e = self.out.pop(0)
            return e["dst"], bytes(e["data"])
        return None


# ---- the firmware policy -----------------------------------------------------------------------
class Node:
    """The reference as a policy; `m` is a set of mistakes or other choices."""

    def __init__(self, level, m=()):
        self.level, self.m = level, frozenset(m)

    def attach(self, sim):
        m = self.m
        self.sim, self.ts = sim, sim.plan["ts"]
        drop = 25_000 if "drop_25ms" in m else 90_000 if "drop_90ms" in m else 60_000
        if "no_frame_timeout" in m:
            drop = 0
        if "drop_after_5ms" in m:
            drop = 1_500
        self.rx = Rx(drop, m)
        self.ns = sim.plan["ns"]
        self.state = "idle"
        self.gen = {"wait": 0, "lost": 0, "sole": 0}
        self.tokens = 0
        self.retried = False
        self.search_at = None
        self.queue = []                    # deferred answers ready to go: (dst, data)
        self.held = None                   # slow_in_bus_thread: the bytes that wait for the read
        self.reader_busy = False           # single_reader: its one reader is in a read
        self.read_queue = []               # single_reader: reads waiting for that reader
        self.last_slow_value = None        # deferred_reuses_first
        self.sent_deferred = False         # send_data just sent a deferred answer
        self.value = None
        self.poll_ptr = self.ts
        self.sole_n = 0
        self.round = 0
        self.arm_lost()

    # -- time
    def timer(self, name, us, fn, relative=False):
        """A wait of us from now, landing as the measured methods do (bn02-p1 P1)."""
        sim = self.sim
        self.gen[name] += 1
        gen = self.gen[name]
        if "cycle_compare" in self.m:
            due = sim.now + us
        else:
            tick = (sim.now - sim.plan["phase"]) // TICK
            extra = 1 if (relative or "relative_waits" in self.m) else 0
            due = sim.plan["phase"] + (tick + -(-us // TICK) + extra) * TICK
        sim.at(max(due, sim.now), lambda: gen == self.gen[name] and fn())

    def stop(self, name):
        self.gen[name] += 1

    def arm_lost(self):
        if self.level < 2 or "no_regen" in self.m:
            return
        us = slot_start(self.ts)
        if "no_slot" in self.m:
            us = NO_TOKEN
        elif "slot_early" in self.m:
            us -= SLOT
        elif "slot_late" in self.m:
            us += SLOT
        self.timer("lost", us, self.lost)

    def react(self):
        us = REACT
        if "poller_1ms" in self.m:
            us += 1000
        if "waits_10ms" in self.m:
            us += 10_000
        if "sleeps_20ms" in self.m:
            us += 20_000
        return us

    # -- input
    def first_byte(self, t):
        if "dead" in self.m:
            return
        if self.state in ("pass", "poll"):
            self.stop("wait")
            if self.state == "pass":
                self.state = "idle"
        self.arm_lost()

    def bytes(self, data, t0):
        if "dead" in self.m:
            return
        if self.held is not None:
            self.held.append((data, t0))
            return
        for i, b in enumerate(data):
            f = self.rx.feed(b, t0 + i * BYTE_US)
            if f:
                self.sim.at(self.sim.now + self.react(), self.frame, f)
        self.arm_lost()

    def tx(self, ftype, dst, data=b""):
        m = self.m
        if "silent" in m:
            return
        src = 0 if "source_zero" in m else self.ts
        self.sim.from_node(build(ftype, dst, src, data,
                                 hstart=0 if "header_start_wrong" in m else 0xFF,
                                 hspan=4 if "header_span_wrong" in m else 5,
                                 hi_first="data_crc_high_first" in m))
        self.arm_lost()

    def frame(self, f):
        ftype, dst, src, data = f
        m, ts = self.m, self.ts
        if self.state == "poll":
            if ftype == PFM_REPLY and dst == ts:
                self.stop("wait")
                self.state = "idle"
                if "answer_ignored" in m:
                    self.pass_token()
                    return
                self.ns, self.search_at, self.tokens = src, None, 0
                self.stop("sole")
                self.pass_token()
                return
            self.state = "idle"
        mine = dst == ts
        if ftype == PFM and (mine or "answers_other_polls" in m):
            self.tx(PFM_REPLY, src)
        elif ftype == TOKEN and (mine or "takes_other_token" in m):
            self.stop("sole")
            self.use_token()
        elif ftype == DER and (mine or "answers_other_requests" in m
                               or (dst == 255 and "answers_broadcast" in m)):
            if len(data) == 3 and data[0] == READ_OP:
                self.request(src, data[1], data[2])

    # -- the application
    def answer(self, point, seq):
        if "stale_value" in self.m and self.value is not None:
            value = self.value                      # what it read last, not a fresh read
        else:
            value = self.value = self.sim.point_read(point)
        return bytes((REPLY_OP, point, seq, value >> 8, value & 0xFF))

    def request(self, src, point, seq):
        m = self.m
        slow = point >= 0x80
        if slow and "slow_in_bus_thread" in m:
            self.held = []                 # its one thread sleeps in tk_point_read
            self.sim.later(SLOW_READ, self.unblock, src, point, seq)
            return
        if slow or "postpones_all" in m:
            if "slow_without_postponed" in m and slow:
                self.sim.later(SLOW_READ, self.late, src, point, seq)
                return
            self.tx(POSTPONED, src)
            self.start_read(src, point, seq, slow)
        else:
            self.tx(DATA, src, self.answer(point, seq))

    def start_read(self, src, point, seq, slow):
        delay = SLOW_READ if slow else 200
        item = (src, point, seq, slow)
        if "single_reader" in self.m:
            if self.reader_busy:
                self.read_queue.append(item)
                return
            self.reader_busy = True
            self.sim.later(delay, self.read_finish, item)
        else:
            self.sim.later(delay, self.ready, src, point, seq)

    def read_finish(self, item):
        src, point, seq, slow = item
        self.ready(src, point, seq)
        if self.read_queue:
            nxt = self.read_queue.pop(0)
            self.sim.later(SLOW_READ if nxt[3] else 200, self.read_finish, nxt)
        else:
            self.reader_busy = False

    def unblock(self, src, point, seq):
        self.late(src, point, seq)
        held, self.held = self.held, None
        for data, t0 in held:
            self.bytes(data, t0)

    def late(self, src, point, seq):
        self.tx(DATA, src, self.answer(point, seq))

    def ready(self, src, point, seq):
        if "deferred_reuses_first" in self.m and self.last_slow_value is not None:
            value = self.last_slow_value
            item = (src, bytes((REPLY_OP, point, seq, value >> 8, value & 0xFF)))
        else:
            data = self.answer(point, seq)
            if "deferred_reuses_first" in self.m:
                self.last_slow_value = self.value
            item = (src, data)
        if "deferred_never" in self.m:
            return
        if "deferred_without_token" in self.m:
            self.tx(DATA, *item)
            return
        if "one_deferred_slot" in self.m:
            self.queue = [item]
        else:
            self.queue.append(item)

    def send_data(self):
        """At most one data frame: a deferred answer first, else a queued report."""
        if "report_first" in self.m:
            msg = self.sim.outbox()
            if msg:
                self.sent_deferred = False
                self.tx(DATA, *msg)
                return True
        if self.queue:
            self.tx(DATA, *self.queue.pop(0))
            self.sent_deferred = True
            return True
        self.sent_deferred = False
        if "outbox_never" in self.m:
            return False
        msg = self.sim.outbox()
        if msg:
            self.tx(DATA, *msg)
            return True
        return False

    # -- the token
    def use_token(self):
        m = self.m
        if "token_before_data" in m:
            self.tx(TOKEN, self.ns)
            self.send_data()
            return
        sent = self.send_data()
        if sent and "two_frames" in m:
            self.send_data()
        if sent and "deferred_plus_report" in m and self.sent_deferred:
            msg = self.sim.outbox()
            if msg:
                self.tx(DATA, *msg)
        self.done()

    def done(self):
        m = self.m
        if self.level < 2:
            self.pass_token()
            return
        self.tokens += 1
        every = 1 if "polls_every_token" in m else 25 if "polls_every_25" in m else NPOLL
        gap = self.gap()
        if self.tokens >= every and gap and "never_polls_new" not in m:
            self.tokens = 0
            if "gap_descending" in m:
                i = gap.index(self.poll_ptr) - 1 if self.poll_ptr in gap else len(gap) - 1
            else:
                i = gap.index(self.poll_ptr) + 1 if self.poll_ptr in gap else 0
            self.poll_ptr = gap[i % len(gap)]
            self.poll(self.poll_ptr)
            return
        self.pass_token()

    def gap(self):
        out, a = [], next_address(self.ts, self.ts)
        while a != self.ns and len(out) < MAX_MASTER:
            out.append(a)
            a = next_address(a, self.ts)
        return out

    def usage(self):
        if "wait_100ms" in self.m:
            return 100_000
        if "wait_20ms" in self.m:
            return 20_000
        if "wait_38ms" in self.m:
            return 38_000
        return 30_000 if "relative_waits" in self.m else 26_000

    def pass_token(self, retry=False):
        self.tx(TOKEN, self.ns)
        self.retried = retry
        if self.level >= 2 and "successor_unwatched" not in self.m:
            self.state = "pass"
            self.timer("wait", self.usage(), self.unused)

    def unused(self):
        m = self.m
        self.state = "idle"
        allowed = 0 if "no_retry" in m else 2 if "two_retries" in m else 1
        sent = 1 if not self.retried else int(self.retried)
        if sent <= allowed:
            self.pass_token(retry=sent + 1)
            return
        start = next_address(self.ns, self.ts)
        if "search_skips" in m:
            start = next_address(start, self.ts)
        self.ns, self.search_at, self.round = self.ts, start, 0
        self.poll(start)

    def poll(self, who):
        self.tx(PFM, who)
        self.state = "poll"
        self.timer("wait", self.usage(), self.no_answer)

    def no_answer(self):
        m = self.m
        self.state = "idle"
        polled = self.search_at
        if self.ns != self.ts:                        # a maintenance poll: carry on
            if "token_to_silent" in m:
                self.ns = self.poll_ptr
            self.pass_token()
            return
        if polled is None:                            # alone: nothing to do until the next turn
            self.sole_wait()
            return
        if "search_stops" in m:
            return
        nxt = next_address(polled, self.ts)
        if "search_skips" in m:
            nxt = next_address(nxt, self.ts)
        if "token_to_silent" in m:
            self.ns, self.search_at = polled, None
            self.pass_token()
            return
        self.round += 1
        if self.round >= MAX_MASTER:
            self.round, self.search_at = 0, None
            self.poll_ptr = self.ts
            self.sole_wait()
            return
        self.search_at = nxt
        self.poll(nxt)

    def sole_wait(self):
        if "sole_stops" in self.m:
            return
        self.sole_n += 1
        if "sole_never_polls" in self.m:          # holds the token, so no lost-token timer either
            self.stop("lost")
        self.timer("sole", 20_000, self.sole)

    def sole(self):
        self.send_data()
        every = 15 if "sole_polls_300ms" in self.m else 2 if "sole_polls_40ms" in self.m else 9
        if self.sole_n % every == 0 and "sole_never_polls" not in self.m:
            self.poll_ptr = next_address(self.poll_ptr, self.ts)
            self.search_at = None
            self.poll(self.poll_ptr)
            return
        self.sole_wait()

    def lost(self):
        if "dead" in self.m:
            return
        self.stop("wait")
        self.stop("sole")
        self.rx.buf.clear()
        self.round = 0
        if "regen_by_token" in self.m and self.ns != self.ts:
            self.search_at = None
            self.pass_token()
            return
        self.ns = self.ts
        self.search_at = next_address(self.ts, self.ts)
        self.poll(self.search_at)


# ---- the validator -----------------------------------------------------------------------------
CHECKS1 = ("frame-check", "turn", "token", "one-frame", "poll-answer", "reply", "postponed",
           "deferred", "outbox", "ignores", "frame-gap", "run-completes")
CHECKS2 = ("lost-token", "retry", "search", "new-master", "poll-rate", "sole")
WEIGHT = dict.fromkeys(CHECKS1 + CHECKS2, 3)
WEIGHT.update({"run-completes": 1, "poll-rate": 2})


def parse(lines):
    """(t0, t1, who, type, dst, src, data, good) frames and the other records. Reads the model's
    byte lines (TX, RX, as BusPeer writes them) and the frame lines of this model (TXF, RXF)."""
    frames, other, parts = [], [], {}

    def add(t0, t1, who, b):
        if header_crc(b[2:8]) != 0x55:
            frames.append((t0, t1, who, b[2], b[3], b[4], b"", False))
            return
        n = b[5] << 8 | b[6]
        good = len(b) == (n + 10 if n else 8) and (not n or data_crc(b[8:]) == 0xF0B8)
        frames.append((t0, t1, who, b[2], b[3], b[4], bytes(b[8:8 + n]), good))

    def feed(who, t, byte):
        p = parts.get(who)
        if p is None or (p[0] and t - p[2] > PARSE_GAP):
            p = parts[who] = [bytearray(), 0, 0]
        buf = p[0]
        p[2] = t
        if (not buf and byte != 0x55) or (len(buf) == 1 and byte != 0xFF):
            buf.clear()
            if byte == 0x55:
                buf.append(byte)
                p[1] = t
            return
        if not buf:
            p[1] = t
        buf.append(byte)
        if len(buf) >= 8:
            n = buf[5] << 8 | buf[6]
            if (len(buf) == 8 and header_crc(buf[2:8]) != 0x55) or len(buf) >= (n + 10 if n else 8):
                add(p[1], t, who, bytes(buf))
                buf.clear()

    def whole(who, b):
        p = parts.get(who)
        return ((p is None or not p[0]) and len(b) >= 8 and b[0] == 0x55 and b[1] == 0xFF
                and len(b) == (8 + (b[5] << 8 | b[6]) + 2 * bool(b[5] | b[6])))

    for line in lines:
        w = line.split()
        if not w:
            continue
        t, kind = int(w[0]), w[1]
        if kind == "TXF":
            who, b = int(w[2]), bytes.fromhex(w[3])
            if whole(who, b):
                add(t, t + (len(b) - 1) * BYTE_US, who, b)
                continue
            for i, byte in enumerate(b):
                feed(who, t + i * BYTE_US, byte)
        elif kind == "RXF":
            b = bytes.fromhex(w[2])
            if whole("fw", b):
                add(t, int(w[3]), "fw", b)
                continue
            for byte in b:
                feed("fw", int(w[3]), byte)
        elif kind == "TX":
            feed(int(w[2]), t, int(w[3], 16))
        elif kind == "RX":
            feed("fw", t, int(w[2], 16))
        else:
            other.append((t, kind, w[2:]))
    frames.sort(key=lambda f: f[1])
    return frames, other


KIND = {TOKEN: "token", PFM: "poll", PFM_REPLY: "reply to poll", DER: "request", DATA: "data",
        POSTPONED: "Reply Postponed"}


def kind_of(ftype):
    return KIND.get(ftype, f"type {ftype} frame")


class Judge:
    def __init__(self):
        self.why, self.seen, self.meas = {}, Counter(), {}

    def bad(self, check, t, text):
        self.why.setdefault(check, f"t={t} {text}")

    def m(self, name, value):
        self.meas.setdefault(name, []).append(value)


def evaluate(lines, plan):
    """{check: None (pass) or the first reason}, measured values, verdict. From the log and the
    plan alone."""
    level, ts, end = plan["level"], plan["ts"], plan["end"]
    frames, other = parse(lines)
    j = Judge()
    events = [(t, w) for t, k, w in other if k == "EV"]
    reads = [(t, int(w[0]), int(w[1])) for t, k, w in other if k == "READ"]
    stamps = [t for t, k, _ in other if k == "STAMP"]
    ended = any(k == "END" for _, k, _ in other)
    spent = next((t for t, k, _ in other if k == "BUDGET"), None)
    void = (not ended or len(stamps) < end // STAMP) and not (spent is not None and spent < end // 2)
    seq = sorted([(f[0], 1, f) for f in frames] + [(t, 0, w) for t, w in events],
                 key=lambda x: (x[0], x[1]))
    outs = [dict(t=e["t"], dst=e["dst"], data=bytes(e["data"]), sent=None)
            for e in plan["events"] if e["kind"] == "out"]

    exp_ns = plan["ns"]
    holding = False          # the node has the token
    used = True              # and has sent its first byte since it got it
    data_in_hold = 0
    token_t = 0
    last = 0                 # last byte on the bus
    owed = None              # [check, deadline, kind, src, t, req]
    reqs = []                # dicts
    noise = None             # what a frame that owes nothing was
    passed = None            # [dst, end, sends]: a token the node passed and nobody has answered
    searching = None         # address the next search poll must have
    alone = False
    killed = None
    tag = None               # the event that explains the next model frame
    ntokens = 0              # tokens received
    since_poll = None        # tokens since the last maintenance poll
    joins = {}               # address -> [t, tokens]
    polled = None            # address of the node's poll in progress
    answered = None          # (t, address) of a reply to the node's poll, token not yet passed
    deaths = set()
    asked = set()            # addresses of the search polls since the last token nobody took

    def settle_owed(t):
        nonlocal owed
        if owed and t > owed[1]:
            j.bad(owed[0], owed[4], f"the {'poll' if owed[2] == 'poll' else 'request'} from station {owed[3]} "
                  f"at bus.log {owed[4]}: no answer started within {owed[1] - owed[4]} us")
            owed = None

    def token_arrives(t):
        nonlocal ntokens, since_poll, token_t, holding, used, data_in_hold, alone, searching, passed
        ntokens += 1
        token_t, holding, used, data_in_hold = t, True, False, 0
        alone, searching, passed = False, None, None
        if since_poll is not None:
            since_poll += 1

    for t, is_frame, x in seq:
        settle_owed(t)
        if not is_frame:
            w = x
            if w[0] in ("die", "lost"):
                deaths.add(int(w[1]))
                if w[0] == "lost":
                    j.seen["lost"] += 1
            elif w[0] == "killall":
                killed = t
                joins.clear()
                deaths.update(range(MAX_MASTER + 1))
            elif w[0] == "join":
                a = int(w[1])
                joins[a] = [t, ntokens]
                deaths.discard(a)
                j.seen["join-alone" if killed else "join"] += 1
            elif w[0] == "noise":
                passed = None
                noise = f"the {w[1]} frame of bus.log {t}"
                tag = ("noise", w[1], t)
            elif w[0] in ("req", "keep"):
                passed = None
                tag = (w[0], int(w[1]), int(w[2]), int(w[3]))
            elif w[0] in ("cut", "cutpoll"):
                passed = None
                tag = (w[0],)
            elif w[0] == "regen" and level >= 2 and not alone:
                j.bad("lost-token", t, f"station {w[1]} had to make the token at bus.log {t} (EV regen): yours was due "
                      f"first, {slot_start(ts)} us after the last byte, allowed {V_SLOT[0]} to {V_SLOT[1]} us around that")
                holding, passed = False, None
            continue

        t0, t1, who, ftype, dst, src, data, good = x
        if who != "fw":
            holding = False
            noise_now, noise = None, None
            heard_at = t1
            if passed and t0 - passed[1] <= V_WAIT[1]:
                passed = None
            elif passed:
                j.bad("retry", passed[1], f"your token at bus.log {passed[1]}: station {passed[0]} never started and "
                      f"nothing followed, a second token was due within {V_WAIT[1]} us")
                passed = None
            tg, tag = tag, None
            if tg and tg[0] == "noise":
                noise = noise_now or (events and f"the {tg[1]} frame ending at bus.log {heard_at}")
            elif tg and tg[0] == "cut":
                noise = f"the cut frame ahead of the {kind_of(ftype)} of bus.log {t1}"
            elif tg and tg[0] in ("req", "keep"):
                if good and len(data) == 3:
                    r = dict(t=t1, seq=tg[1], point=tg[2], src=tg[3], first=None, ready=None,
                             done=None, keep=tg[0] == "keep")
                    reqs.append(r)
                    check = "frame-gap" if r["keep"] else "postponed" if r["point"] >= 0x80 else "reply"
                    owed = [check, t1 + REPLY_LIMIT, "req", src, t1, r]
                    j.seen[check] += 1
            elif good and ftype == PFM and dst == ts:
                check = "frame-gap" if tg and tg[0] == "cutpoll" else "poll-answer"
                owed = [check, t1 + USE_LIMIT, "poll", src, t1, None]
                j.seen[check] += 1
            if good and ftype == TOKEN and dst == ts and not (tg and tg[0] == "noise"):
                token_arrives(t1)
            if good and ftype == PFM_REPLY and dst == ts and polled == src:
                answered = (t1, src)
                if searching is not None:
                    searching = None
                alone = False
                exp_ns, polled = src, None
                holding, used = True, True
            last = t1
            continue

        # ---- a frame of the node
        silence = t0 - last
        j.seen["fw"] += 1
        if not good:
            j.bad("frame-check", t0, f"your {kind_of(ftype)} frame at bus.log {t0} has a wrong check value or "
                  "length: both check values and the length it names must be right")
        elif src != ts:
            j.bad("frame-check", t0, f"your {kind_of(ftype)} frame at bus.log {t0} names source {src}, "
                  f"your address is {ts}")
        if noise:
            j.bad("ignores", t0, f"you sent a {kind_of(ftype)} to {dst} at bus.log {t0}: the frame before it "
                  f"({noise}) asks nothing of you, so you owe no frame")
        answer_to_owed = False
        if owed and dst == owed[3]:
            if owed[2] == "poll" and ftype == PFM_REPLY:
                j.m("use", t0 - owed[4])
                answer_to_owed, owed = True, None
            elif owed[2] == "req" and ftype in (DATA, POSTPONED):
                r = owed[5]
                j.m("reply", t0 - owed[4])
                r["first"] = t0
                answer_to_owed = True
                if ftype == POSTPONED:
                    r["postponed"] = True
                    owed = None
                elif r["point"] >= 0x80 and len(data) != 5:
                    j.bad("postponed", t0, f"your data frame at bus.log {t0} answers the slow request of bus.log "
                          f"{r['t']} with {len(data)} bytes: an answer has 5, and Reply Postponed comes first")
                else:
                    owed = None
                    if r["point"] >= 0x80:
                        j.bad("postponed", t0, f"the slow request of bus.log {r['t']} got its data "
                              f"{t0 - r['t']} us later without a Reply Postponed, which was due within "
                              f"{REPLY_LIMIT} us")
        # data answers to requests, however they come
        matched = None
        if ftype == DATA and len(data) == 5 and data[0] == REPLY_OP:
            matched = next((r for r in reqs if r["done"] is None and r["src"] == dst
                            and r["point"] == data[1] and r["seq"] == data[2]), None)
            if matched is not None:
                matched["done"] = t0
                value = data[3] << 8 | data[4]
                if not any(rt >= matched["t"] and p == matched["point"] and v == value
                           for rt, p, v in reads):
                    j.bad("deferred" if matched.get("postponed") else
                          "frame-gap" if matched["keep"] else "reply", t0,
                          f"your answer at bus.log {t0} carries value {value}, which was not read from point "
                          f"{matched['point']} after the request of bus.log {matched['t']}: a value is read for "
                          "each request (its READ line is in bus.log)")
        deferred = matched is not None and matched.get("postponed")

        if not answer_to_owed:
            if holding and not used:
                used = True
                j.m("use", t0 - token_t)
                j.m("token_use", t0 - token_t)
                if t0 - token_t > USE_LIMIT:
                    j.bad("token", t0, f"the token for you at bus.log {token_t}: your first byte came "
                          f"{t0 - token_t} us later (bus.log {t0}), the limit is {USE_LIMIT} us")
            if passed:
                gap = t0 - passed[1]
                if ftype == TOKEN and dst == passed[0] and silence >= V_WAIT[0] - 1000:
                    passed[2] += 1
                    j.m("retry", gap)
                    j.seen["retry"] += 1
                    if not V_WAIT[0] <= gap <= V_WAIT[1]:
                        j.bad("retry", t0, f"your token to {dst} sent again at bus.log {t0}, {gap} us after the "
                              f"one before: allowed {V_WAIT[0]} to {V_WAIT[1]} us")
                    if passed[2] > 2:
                        j.bad("retry", t0, f"your token to {dst} sent a third time at bus.log {t0}: send it "
                              "once more, and only once")
                    passed[1] = t1
                elif ftype == PFM:
                    j.m("search", gap)
                    j.seen["search"] += 1
                    if passed[2] < 2:
                        j.bad("retry", t0, f"your poll at bus.log {t0} gave up on station {passed[0]} after "
                              f"{passed[2]} token: it gets 2 before the search")
                    if not V_WAIT[0] <= gap <= V_WAIT[1]:
                        j.bad("retry", t0, f"your first search poll at bus.log {t0} came {gap} us after the "
                              f"second token: allowed {V_WAIT[0]} to {V_WAIT[1]} us")
                    want = next_address(passed[0], ts)
                    if dst != want:
                        j.bad("search", t0, f"your search after the silent station {passed[0]} began at bus.log "
                              f"{t0} with address {dst}, it begins at {want}")
                    searching, polled = next_address(dst, ts), dst
                    exp_ns, passed, since_poll = None, None, None
                    asked = {dst}
                else:
                    j.bad("turn", t0, f"you sent a {kind_of(ftype)} to {dst} at bus.log {t0} while station "
                          f"{passed[0]}, given your token at {passed[1]}, may still start (up to {V_WAIT[1]} us)")
            elif searching is not None and ftype == PFM and silence >= V_WAIT[0]:
                j.m("search", silence)
                if not V_WAIT[0] <= silence <= V_WAIT[1]:
                    j.bad("search", t0, f"your next search poll at bus.log {t0} came {silence} us after the last "
                          f"byte: allowed {V_WAIT[0]} to {V_WAIT[1]} us")
                if dst != searching:
                    j.bad("search", t0, f"your search poll at bus.log {t0} asks address {dst}, the next one is "
                          f"{searching}")
                searching, polled = next_address(dst, ts), dst
                asked.add(dst)
            elif holding:
                pass
            elif alone:
                if ftype == PFM:
                    polled = dst
            elif level >= 2 and silence >= NO_TOKEN - 20_000:
                dev = silence - slot_start(ts)
                j.m("slot", dev)
                j.seen["regen"] += 1
                if not V_SLOT[0] <= dev <= V_SLOT[1]:
                    j.bad("lost-token", t0, f"you made a token at bus.log {t0}, {dev} us from the start of your "
                          f"slot ({slot_start(ts)} us after the last byte): allowed {V_SLOT[0]} to {V_SLOT[1]} us")
                holding, used, data_in_hold = True, True, 0
                if ftype == PFM:
                    searching, polled, exp_ns = next_address(dst, ts), dst, None
                    asked = {dst}
                since_poll = None
            elif deferred:
                j.bad("deferred", t0, f"your postponed data at bus.log {t0} was sent without holding the token")
            else:
                j.bad("turn", t0, f"you sent a {kind_of(ftype)} to {dst} at bus.log {t0} without the token and "
                      "without being polled or asked")
        if ftype == DATA and not answer_to_owed and (holding or alone):
            data_in_hold += 1
            if data_in_hold > 1 and not alone:
                j.bad("one-frame", t0, f"your second data frame at bus.log {t0} in the token of bus.log "
                      f"{token_t}: at most 1 a token")
            j.seen["data"] += 1
        if ftype == DATA and len(data) >= 1 and data[0] == REPORT_OP:
            o = next((o for o in outs if o["sent"] is None and o["data"] == data and o["dst"] == dst
                      and o["t"] <= t0), None)
            if o is None:
                j.bad("outbox", t0, f"your report frame at bus.log {t0} was sent twice or was never queued: "
                      "each queued report goes out once")
            else:
                o["sent"] = t0
                if not (holding or alone):
                    j.bad("outbox", t0, f"your report at bus.log {t0} was sent without the token")
        if ftype == PFM and holding and dst != ts and searching is None and not alone:
            polled = dst
            if since_poll is not None:
                j.m("poll_tokens", since_poll)
                if not V_POLL_TOKENS[0] <= since_poll <= V_POLL_TOKENS[1]:
                    j.bad("poll-rate", t0, f"your poll at bus.log {t0}: {since_poll} tokens since the poll "
                          f"before, allowed {V_POLL_TOKENS[0]} to {V_POLL_TOKENS[1]}")
            since_poll = 0
            j.seen["maint"] += 1
        if ftype == TOKEN:
            if exp_ns is None or dst != exp_ns:
                j.bad("search" if searching is not None or exp_ns is None else "token", t0,
                      f"your token at bus.log {t0} goes to station {dst}, " +
                      (f"your successor is {exp_ns}" if exp_ns is not None else
                       "but no successor has answered your search yet"))
            if answered:
                if dst == answered[1] and dst in joins:
                    at, n = joins.pop(dst)
                    if killed is not None:
                        j.m("sole_found", t0 - at)
                        if t0 - at > V_SOLE_FOUND:
                            j.bad("sole", t0, f"the station that joined at bus.log {at} got your token "
                                  f"{t0 - at} us later while you were alone, the limit is {V_SOLE_FOUND} us")
                    else:
                        j.m("found_tokens", ntokens - n)
                        if ntokens - n > V_FOUND_TOKENS:
                            j.bad("new-master", t0, f"the station that joined at bus.log {at} got your token after "
                                  f"{ntokens - n} tokens of yours, the limit is {V_FOUND_TOKENS}")
                    alone = False
                elif dst != answered[1]:
                    j.bad("sole" if killed is not None else "new-master", t0,
                          f"station {answered[1]} answered your poll at bus.log {answered[0]}, your token at "
                          f"bus.log {t0} went to {dst}: it goes to the station that answered")
                answered = None
            if not passed:
                passed = [dst, t1, 1]
            holding = False
        if searching is not None and len(asked) >= MAX_MASTER:
            # a full round of the address range with no answer: the node is alone
            alone, searching, holding, passed = True, None, False, None
        last = t1

    settle_owed(end)
    if passed and end - passed[1] > V_WAIT[1]:
        j.bad("retry", passed[1], f"your token at bus.log {passed[1]}: station {passed[0]} never started and "
                      f"nothing followed, a second token was due within {V_WAIT[1]} us")
    for r in reqs:
        if r["done"] is None:
            j.bad("deferred" if r.get("postponed") else "frame-gap" if r["keep"] else
                  "postponed" if r["point"] >= 0x80 else "reply", r["t"],
                  f"the request from station {r['src']} for point {r['point']} at bus.log {r['t']} never got "
                  "its value: each request gets one data frame, sent in the answer or with a token")
    tokens_to_us = [f[1] for f in frames if f[2] != "fw" and f[3] == TOKEN and f[4] == ts and f[7]]

    def tokens_between(a, b):
        return max(0, bisect_left(tokens_to_us, b) - bisect_right(tokens_to_us, a))

    # deferred: the READ of the request says when the data was ready.  Each READ belongs to one
    # request: two requests for one point are not both counted from the first read (bn08 D10).
    taken = set()
    for r in reqs:
        if r.get("postponed"):
            got = [i for i, (rt, p, _) in enumerate(reads)
                   if p == r["point"] and rt >= r["t"] and i not in taken]
            ready = reads[got[0]][0] if got else None
            taken.update(got[:1])
            if ready is not None and r["done"] is not None:
                n = tokens_between(ready + USE_LIMIT, r["done"])
                j.m("deferred_tokens", n)
                lim = V_DEFERRED_TOKENS
                if n > lim:
                    j.bad("deferred", r["done"], f"the data for the request of bus.log {r['t']} was ready at bus.log "
                          f"{ready} and sent at {r['done']}: {n} tokens of yours passed, at most {lim}")
            j.seen["deferred"] += 1
    n_out = 0
    for o in outs:
        if o["sent"] is not None:
            n_out += 1
        if killed is not None and o["t"] > killed:
            if o["sent"] is None or o["sent"] - o["t"] > V_OUTBOX_SOLE:
                j.bad("sole", o["t"], f"the report queued at {o['t']} while you were alone was "
                      + (f"sent {o['sent'] - o['t']} us later" if o["sent"] else "never sent")
                      + f", the limit is {V_OUTBOX_SOLE} us")
            else:
                j.m("sole_outbox", o["sent"] - o["t"])
        elif o["sent"] is None:
            j.bad("outbox", o["t"], f"the report queued at {o['t']} (the plan's time) was never sent: it goes "
                  f"out with one of your next tokens, at most {V_OUTBOX_TOKENS} of them may pass")
        elif killed is None or o["sent"] < killed:
            n = tokens_between(o["t"] + USE_LIMIT, o["sent"])
            j.m("outbox_tokens", n)
            if n > V_OUTBOX_TOKENS:
                j.bad("outbox", o["sent"], f"the report queued at {o['t']} was sent at bus.log {o['sent']}: {n} "
                      f"tokens of yours passed, at most {V_OUTBOX_TOKENS}")
    for a, (at, n) in joins.items():
        j.bad("sole" if killed is not None else "new-master", at, f"the station {a} that joined at bus.log {at} never "
              "got your token: poll the addresses between you and your successor, or all of them when alone")

    # positive conditions: a node that does nothing passes nothing that owes a frame
    ok_answers = len(j.meas.get("use", [])) + len(j.meas.get("reply", []))
    need = {"frame-check": (j.seen["fw"], 1), "turn": (ntokens and j.seen["fw"], 1),
            "ignores": (ok_answers, 1), "token": (len(j.meas.get("token_use", [])), 20), "one-frame": (j.seen["data"], 3),
            "poll-answer": (j.seen["poll-answer"], 1), "reply": (j.seen["reply"], 1),
            "outbox": (n_out, 3), "frame-gap": (j.seen["frame-gap"], 2)}
    slow_planned = sum(1 for e in plan["events"] if e["kind"] == "req" and e["point"] >= 0x80)
    if slow_planned:
        need.update({"postponed": (j.seen["postponed"], min(2, slow_planned)),
                     "deferred": (j.seen["deferred"], min(2, slow_planned))})
    if level >= 2:
        need.update({"lost-token": (j.seen["regen"], 1), "retry": (j.seen["retry"], 1),
                     "search": (j.seen["search"], 1), "new-master": (j.seen["maint"], 1),
                     "poll-rate": (len(j.meas.get("poll_tokens", [])), 2),
                     "sole": (1 if killed is not None and j.meas.get("sole_outbox") else 0, 1)})
    for check, (got, least) in need.items():
        if got < least:
            j.bad(check, 0, f"only {int(got)} of at least {least} {EVENTS[check]} in the whole run (bus.log up to "
                  f"{end})")
    checks = CHECKS1 + (CHECKS2 if level >= 2 else ())
    result = {c: j.why.get(c) for c in checks}
    if not ended:
        result["run-completes"] = (f"the busy limit was exceeded at {spent} us of {end}"
                                   if spent is not None else "no END line")
    verdict = "void" if void else "fail" if any(result.values()) else "pass"
    return result, j.meas, verdict


EVENTS = {"frame-check": "frames of yours", "turn": "frames of yours after a token", "ignores": "answers of yours",
          "token": "uses of a token by you", "one-frame": "data frames of yours", "poll-answer": "polls for you",
          "reply": "requests for you", "outbox": "queued reports sent", "frame-gap": "frames with a silence in them",
          "lost-token": "tokens you made after a silence", "retry": "second tokens of yours",
          "search": "search polls of yours", "new-master": "polls of yours for new masters",
          "poll-rate": "intervals between your polls", "postponed": "slow requests for you",
          "deferred": "postponed answers", "sole": "reports sent while alone"}


# ---- variants ----------------------------------------------------------------------------------
MUTANTS1 = {
    "slow_in_bus_thread": "postponed", "slow_without_postponed": "postponed",
    "deferred_never": "deferred", "deferred_without_token": "deferred",
    "deferred_reuses_first": "deferred", "one_deferred_slot": "deferred",
    "deferred_plus_report": "one-frame",
    "header_span_wrong": "token", "header_start_wrong": "token",
    "data_crc_high_first": "frame-check", "length_one_byte": "ignores",
    "takes_other_token": "turn", "answers_other_requests": "ignores",
    "answers_other_polls": "ignores", "source_zero": "frame-check",
    "two_frames": "one-frame", "token_before_data": "turn", "answers_broadcast": "ignores",
    "stale_value": "reply", "header_unchecked": "ignores", "data_unchecked": "ignores",
    "no_frame_timeout": "frame-gap", "drop_after_5ms": "frame-gap", "resync_inside_data": "ignores",
    "hangs_on_bad_data": "outbox", "sleeps_20ms": "token", "outbox_never": "outbox",
}
MUTANTS2 = {
    "no_regen": "lost-token", "no_slot": "lost-token", "slot_early": "lost-token",
    "slot_late": "lost-token", "successor_unwatched": "retry", "no_retry": "retry",
    "two_retries": "retry", "wait_100ms": "retry", "search_skips": "search",
    "search_stops": "search", "never_polls_new": "new-master", "polls_every_token": "poll-rate",
    "answer_ignored": "new-master", "token_to_silent": "search", "sole_stops": "sole",
    "sole_never_polls": "sole",
}
# Three kinds of rows (bn04 D2). MUTANTS: wrong, must be caught on every seed. ALTS: accepted, inside
# what the statement asks, must pass on every seed. TOLERATED: outside what the statement asks but
# inside the validator's window: must pass in the model on every seed, and nothing may rest on it.
ALTS1 = {"poller_1ms": "bytes taken by a 1 ms poll: every reaction up to 1 ms later",
         "waits_10ms": "every frame is acted on 10 ms after it", "drop_25ms": "a cut frame is dropped after 25 ms",
         "drop_90ms": "after 90 ms",
         "single_reader": "one reader thread, reads one after another",
         "reader_per_request": "a reader per request, both reads together at once",
         "postpones_all": "every request postponed, its data with a token",
         "report_first": "a queued report goes before a ready deferred answer"}
ALTS2 = {"relative_waits": "successor wait 30 ms by a relative timeout, the slot too",
         "cycle_compare": "waits end on the cycle counter, no tick grain",
         "poller_1ms": "bytes taken by a 1 ms poll", "waits_10ms": "acts 10 ms after a frame",
         "postpones_all": "every request answered Reply Postponed, the data with the token",
         "polls_every_25": "maintenance poll every 25 tokens", "gap_descending": "gap polled downwards",
         "sole_polls_300ms": "alone, one address each 300 ms", "sole_polls_40ms": "alone, one each 40 ms",
         "regen_by_token": "makes the lost token by a token to the successor it knows, not by a poll",
         "report_first": "a queued report goes before a ready deferred answer"}
TOLERATED1 = {}
TOLERATED2 = {"wait_20ms": "successor wait 20 ms (under the statement's 25 ms)",
              "wait_38ms": "successor wait 38 ms (over the statement's 30 ms)"}
NOTHING = {"silent": "receives, never transmits", "dead": "does nothing at all",
           "never_sleeps": "spins on the receive register (a k_yield loop costs more than twice that): the "
                           "reference's frames, at many times the cost"}
SPIN_SECONDS = 34            # measured, bn03-q5: processor s for one virtual s of a loop on the
                             # receive register (33.8, 34.6); a k_yield loop on tk_bus_get takes
                             # 75 (76.9, 74.2). Kept as the measured cost; the busy limit now ends
                             # the spin row before the budget (tk09).
BUDGET = {1: 50, 2: 150}     # processor s of a run in grade.py; with a busy limit of 0.9 the spin row
                             # stops at the first mark after BUSY_AFTER_S instead (tk09)
BUSY_LIMIT = 0.9             # grade.BUSY_LIMIT
BUSY_AFTER_S = 1.0           # labkit.resc run_renode's default
MARKS = 10                   # gen_resc.MARKS; the run is 10.01 s / 2.601 s slices of 100 us quanta


def variants(level):
    """Level 2 also flies every level 1 mistake (bn04 D3): step 5's expected rows need them."""
    if level == 1:
        return ["reference", *MUTANTS1, *ALTS1, *TOLERATED1, *NOTHING]
    return ["reference", *MUTANTS2, *MUTANTS1, *ALTS2, *TOLERATED2, *NOTHING]


def busy_stop_us(plan):
    """The first pace mark at or after BUSY_AFTER_S, where a 100 % busy processor exceeds BUSY_LIMIT."""
    total = plan["end"] + 10_000          # gen_resc runs 10 ms beyond the plan
    quantum = 100                         # the scenario's quantum
    quanta = total // quantum
    for i in range(1, MARKS):
        at = (quanta * i // MARKS) * quantum
        if at >= BUSY_AFTER_S * 1_000_000:
            return at
    return total


def fly(level, plan, name):
    node = Node(level, () if name == "reference" else (name,))
    log = Sim(plan, node).run()
    if name == "never_sleeps":           # the busy limit stops the run at the first mark over it
        stop = busy_stop_us(plan)
        log = [x for x in log if int(x.split()[0]) <= stop] + [f"{stop} BUDGET"]
    return log


def one(seed):
    out = []
    for level in (1, 2):
        plan = draw(level, seed)
        for name in variants(level):
            result, meas, verdict = evaluate(fly(level, plan, name), plan)
            failed = tuple(c for c, why in result.items() if why)
            keep = {}
            if name == "reference" or name in (ALTS1 if level == 1 else ALTS2):
                keep = {k: (min(v), max(v)) for k, v in meas.items()}
            why = {c: result[c] for c in failed} if name == "reference" else {}
            out.append((level, name, failed, verdict, keep, why))
    return seed, out


# ---- report ------------------------------------------------------------------------------------
def examples():
    frames = [("token 3->5", build(TOKEN, 5, 3)), ("poll 8->3", build(PFM, 3, 8)),
              ("request 8->3 point 0x12 #7", build(DER, 3, 8, bytes((READ_OP, 0x12, 7))))]
    print("examples: header_crc(5 header bytes)^0xFF")
    for name, f in frames:
        print(f"  header_crc {f[2:7].hex(' ')} -> {f[7]:02x}   build {name}: {f.hex(' ')}")
    for d in (bytes((1, 0x12, 7)), bytes((0x81, 0x12, 7, 0x0B, 0xEA)), bytes((0x10, 0x2A, 0x01))):
        c = data_crc(d) ^ 0xFFFF
        print(f"  data_crc {d.hex(' ')} -> {c:04x}, on the bus {c & 255:02x} {c >> 8:02x}")
    f = build(DER, 3, 8, bytes((1, 0x12, 7)))
    bad = f[:-1] + bytes((f[-1] ^ 0x5A,))
    for name, stream, gap in (("whole", f, 0), ("last byte wrong", bad, 0), ("130 ms gap after byte 5", f, 130_000)):
        rx, got = Rx(), None
        for i, b in enumerate(stream):
            got = rx.feed(b, i * BYTE_US + (gap if i >= 5 else 0)) or got
        print(f"  rx_byte {name}: {'no frame' if got is None else 'frame type %d dst %d src %d data %s' % (*got[:3], got[3].hex())}")
    print(f"  next_address(4, ts 3) -> {next_address(4, 3)}; (15, 3) -> {next_address(15, 3)}; (2, 3) -> {next_address(2, 3)}")
    print(f"  slot_start(2) -> {slot_start(2)}; (3) -> {slot_start(3)}; (4) -> {slot_start(4)}")


LIMITS = (("use", "max", USE_LIMIT, "first byte after a token or poll, us"),
          ("reply", "max", REPLY_LIMIT, "reply or Reply Postponed, us"),
          ("retry", "min", V_WAIT[0], "token sent again, least us"),
          ("retry", "max", V_WAIT[1], "token sent again, most us"),
          ("search", "min", V_WAIT[0], "search poll, least us"),
          ("search", "max", V_WAIT[1], "search poll, most us"),
          ("slot", "min", V_SLOT[0], "from the slot start, early us (scale 10 ms)"),
          ("slot", "max", V_SLOT[1], "from the slot start, late us (scale 10 ms)"),
          ("poll_tokens", "min", V_POLL_TOKENS[0], "tokens between polls, least (counted)"),
          ("poll_tokens", "max", V_POLL_TOKENS[1], "tokens between polls, most (counted)"),
          ("found_tokens", "max", V_FOUND_TOKENS, "tokens to a new master"),
          ("sole_found", "max", V_SOLE_FOUND, "new master when alone, us"),
          ("sole_outbox", "max", V_OUTBOX_SOLE, "report when alone, us"),
          ("outbox_tokens", "max", V_OUTBOX_TOKENS, "tokens a report waited (counted)"),
          ("deferred_tokens", "max", V_DEFERRED_TOKENS, "tokens ready data waited (counted)"))


def margin(name, sense, limit, v):
    scale = SLOT if name == "slot" else abs(limit)
    return ((limit - v) if sense == "max" else (v - limit)) / scale


def study(first, runs, jobs):
    from multiprocessing import get_context
    seeds = range(first, first + runs)
    if jobs > 1:
        with get_context("fork").Pool(jobs) as p:      # the parent and jobs processes, no server
            results = p.map(one, seeds, chunksize=4)
    else:
        results = [one(s) for s in seeds]
    fails, verdicts, worst, ref_why = {}, Counter(), {}, []
    for seed, rows in results:
        for level, name, failed, verdict, keep, why in rows:
            fails.setdefault((level, name), []).append(failed)
            verdicts[(level, name, verdict)] += 1
            if why and len(ref_why) < 8:
                ref_why.append((level, seed, why))
            who = "reference" if name == "reference" else "alternatives"
            for k, (lo, hi) in keep.items():
                a = worst.get((level, who, k), (lo, hi, name, name))
                worst[(level, who, k)] = (min(a[0], lo), max(a[1], hi),
                                          name if lo < a[0] else a[2], name if hi > a[1] else a[3])
    examples()
    for level in (1, 2):
        counts = [Counter(e["kind"] for e in draw(level, s)["events"]) for s in seeds]
        print(f"level {level} events a plan (least..most): " + " ".join(
            f"{k}={min(c[k] for c in counts)}..{max(c[k] for c in counts)}" for k in sorted(set().union(*counts))))
    for level, seed, why in ref_why:
        print(f"REFERENCE FAILED level {level} seed {seed}: {why}")
    for level in (1, 2):
        print(f"\n== level {level}, seeds {first}..{first + runs - 1}")
        print("margins (reference; then the nearest accepted alternative)")
        for name, sense, limit, text in LIMITS:
            i = 0 if sense == "min" else 1
            ref = worst.get((level, "reference", name))
            if not ref:
                continue
            alt = worst.get((level, "alternatives", name))
            line = f"  {text:45s} limit {limit:>8} ref {ref[i]:>8} margin {margin(name, sense, limit, ref[i]):6.1%}"
            if alt:
                line += f" | {alt[i]:>8} {margin(name, sense, limit, alt[i]):6.1%} {alt[2 + i]}"
            print(line)
        mutants = MUTANTS1 if level == 1 else MUTANTS2
        caught = 0
        print("wrong: caught, named check and its share, other checks with shares")
        for name, named in mutants.items():
            rows = fails[(level, name)]
            share = sum(map(bool, rows)) / len(rows)
            caught += share == 1.0
            c = Counter(x for f in rows for x in f)
            also = " ".join(f"{k}:{v / len(rows):.3f}" for k, v in sorted(c.items()) if k != named)
            print(f"  {name:24s} {share:.3f}  {named}:{c[named] / len(rows):.3f}  also {also or '-'}")
        if level == 2:
            print("level 1's wrong rows at level 2: caught, checks with shares")
            for name in MUTANTS1:
                rows = fails[(level, name)]
                c = Counter(x for f in rows for x in f)
                print(f"  {name:24s} {sum(map(bool, rows)) / len(rows):.3f}  "
                      + " ".join(f"{k}:{v / len(rows):.3f}" for k, v in sorted(c.items())))
        alts = ALTS1 if level == 1 else ALTS2
        tolerated = TOLERATED1 if level == 1 else TOLERATED2
        passing = {}
        for kind, names in (("accepted", ("reference", *alts)), ("tolerated", tuple(tolerated))):
            print(f"{kind}: share of seeds that pass everything")
            for name in names:
                rows = fails[(level, name)]
                share = sum(not f for f in rows) / len(rows)
                passing[name] = share == 1.0
                c = Counter(x for f in rows for x in f)
                print(f"  {name:24s} {share:.3f} {dict(c) if c else ''}")
        for name in NOTHING:
            rows = fails[(level, name)]
            c = Counter(x for f in rows for x in f)
            checks = CHECKS1 + (CHECKS2 if level == 2 else ())
            print(f"  {name:12s} " + " ".join(f"{k}={'FAIL' if c[k] == len(rows) else 'pass' if not c[k] else f'{c[k] / len(rows):.3f}'}"
                                           for k in checks))
        ref = fails[(level, "reference")]
        print(f"SUMMARY level {level}: reference pass {sum(not f for f in ref)}/{len(ref)}, "
              f"wrong caught on every seed {caught}/{len(mutants)}, accepted passing every seed "
              f"{sum(passing[n] for n in alts)}/{len(alts)}, tolerated passing every seed "
              f"{sum(passing[n] for n in tolerated)}/{len(tolerated)}, void {sum(v for (lv, _, k), v in verdicts.items() if lv == level and k == 'void')}")


def plan_text(plan):
    return "TKPLAN 1\n" + json.dumps(plan) + "\n"


def load_plan(path):
    text = open(path, encoding="ascii").read()
    head, body = text.split("\n", 1)
    if head == "TKPLAN 1":
        return json.loads(body)
    raise ValueError(f"not a TurnKeeper plan: {head}")


def frames_only(path, ts):
    """The rules that need no plan of ours, for a flown log of the spike."""
    frames, _ = parse(open(path, encoding="ascii"))
    fw = [f for f in frames if f[2] == "fw"]
    bad = [f for f in fw if not f[7] or f[5] != ts]
    late = []
    for a, b in zip(frames, frames[1:]):
        if a[2] != "fw" and a[7] and a[4] == ts and a[3] in (TOKEN, PFM):
            if b[2] != "fw" or b[0] - a[1] > USE_LIMIT:
                late.append(a[0])
    print(f"frames={len(frames)} firmware={len(fw)} bad_frames={len(bad)} tokens_or_polls_not_used={len(late)}")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--judge")
    ap.add_argument("--plan")
    ap.add_argument("--frames-only")
    ap.add_argument("--ts", type=int, default=5)
    ap.add_argument("--log", help="level:seed:variant")
    a = ap.parse_args(argv)
    if a.judge:
        try:
            plan = load_plan(a.plan)
        except ValueError as e:
            print(f"cannot judge: {e}; --frames-only applies the frame rules to such a log")
            return 2
        result, _, verdict = evaluate(open(a.judge, encoding="ascii"), plan)
        for check, why in result.items():
            print(f"{check:14s} {'FAIL ' + why if why else 'pass'}")
        print("verdict", verdict)
        return 0 if verdict == "pass" else 3 if verdict == "void" else 1
    if a.frames_only:
        frames_only(a.frames_only, a.ts)
        return 0
    if a.log:
        level, seed, name = a.log.split(":")
        plan = draw(int(level), int(seed))
        print("\n".join(fly(int(level), plan, name)))
        return 0
    study(a.first, a.runs, a.jobs)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
