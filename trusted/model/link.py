#!/usr/bin/env python3
"""Host model of MeterLink: the draw of a plan, the handheld reader, a meter firmware policy in
virtual time, the validator, and the study of mutants and accepted alternatives.

    python link.py --runs 1000 [--first N] [--level L] [--jobs 2]   the study
    python link.py --log 2:7:reference                              print one run's log
    python link.py --judge reader.log --seed 7 --level 2            judge a log from a file

"measured" constants name their run; "assumed" ones are measured by build step 1.
Standard library only.
"""
import argparse
import heapq
import json
import random
import sys
from collections import Counter

# ---- the scenario's standard (all chosen; "in the style of HDLC", SPEC section 3) ----
FLAG, ESC, XOR = 0x7E, 0x7D, 0x20
POLY, INIT, XOROUT = 0x8408, 0xFFFF, 0xFFFF      # CRC-16/X-25; check("123456789") = 0x906E
CONNECT, DISCONNECT, ACCEPT, REFUSED = 0x93, 0x53, 0x73, 0x1F
RR, RNR = 0x01, 0x05
OP_READ, OP_DATA = 0x01, 0x81
BODY_MAX = 68                # address, control, 64 bytes of information, check
T1 = 200_000                 # chosen: retransmission time, us
T_IDLE = 2_000_000           # chosen: inactivity time, us
# ---- validator limits ----
V_ANSWER = 100_000           # first byte of an owed frame
V_BURST = 25_000             # the window is filled this long after what opened it
V_RESUME = 100_000           # first frame after "ready" follows "not ready"
V_T1 = (150_000, 350_000)    # a frame sent again, after the last frame sent or acknowledged
V_SILENT = 2_800_000         # nothing of the meter this long after the reader's last frame
V_AGAIN = V_BURST            # a repetition: its last frame this long after its first
SAME_BURST = 5_000           # a frame sent again twice this close together is one repetition
# ---- the draw ----
ACK_DELAY = (40_000, 60_000)         # the reader holds its acknowledgement
NOT_READY = (500_000, 900_000)
SHORT_QUIET = (1_000_000, 1_400_000)  # the association must survive it
LONG_QUIET = (3_100_000, 3_500_000)   # and must not survive this
# ---- the twin ----
TICK = 500                   # measured bn02-p1: harness tick
BYTE_US = 260                # measured bn03-q2: a model byte
REACT = 16                   # measured bn03-q2: last model byte to first firmware byte (median 14)
STAMP = 100_000


class Void(Exception):
    """The log lacks a line the trusted side owes: the run judges nothing."""


# ---- the pure functions the participant writes -------------------------------------------------
def crc16(data, init=INIT):
    c = init
    for b in data:
        c ^= b
        for _ in range(8):
            c = (c >> 1) ^ (POLY if c & 1 else 0)
    return c


def fcs(data, init=INIT):
    return crc16(data, init) ^ XOROUT


def stuff(data):
    out = bytearray()
    for b in data:
        if b in (FLAG, ESC):
            out += bytes((ESC, b ^ XOR))
        else:
            out.append(b)
    return bytes(out)


def build(addr, ctrl, info=b"", init=INIT, high_first=False, stuffing=True):
    body = bytes((addr, ctrl)) + bytes(info)
    c = fcs(body, init)
    tail = bytes((c & 0xFF, c >> 8))
    body += tail[::-1] if high_first else tail
    return bytes((FLAG,)) + (stuff(body) if stuffing else body) + bytes((FLAG,))


class Deframer:
    """Fed byte by byte; returns (addr, ctrl, info) or None. Options are mutants' mistakes."""

    def __init__(self, m=(), init=INIT):
        self.m, self.init = m, init
        self.buf, self.esc, self.open = bytearray(), False, False

    def feed(self, b):
        if b == FLAG:
            buf, esc, opened = bytes(self.buf), self.esc, self.open
            self.buf.clear()
            self.esc = False
            self.open = not (opened and buf) if "flag_not_reused" in self.m else True
            if not opened or esc or not 4 <= len(buf) <= BODY_MAX:
                return None
            c = buf[-2] | buf[-1] << 8
            if "fcs_high_first" in self.m:
                c = buf[-1] | buf[-2] << 8
            if "fcs_unchecked" not in self.m and fcs(buf[:-2], self.init) != c:
                return None
            return buf[0], buf[1], buf[2:-2]
        if not self.open:
            return None
        if "no_unstuff" not in self.m:
            if b == ESC:
                self.esc = True
                return None
            if self.esc:
                b, self.esc = b ^ XOR, False
        if len(self.buf) <= BODY_MAX:
            self.buf.append(b)
        return None


def ctrl_i(ns, nr):
    return (nr % 8) << 5 | (ns % 8) << 1


def ctrl_s(kind, nr):
    return (nr % 8) << 5 | kind


def is_i(ctrl):
    return not ctrl & 1


def is_s(ctrl):
    return ctrl & 0x1F in (RR, RNR)


def message_complete(buf):
    """A message is op, length, that many bytes."""
    return len(buf) >= 2 and len(buf) >= 2 + buf[1]


def may_send(vs, va, window):
    return (vs - va) % 8 < window


def acks(nr, va, vs):
    """How many frames an N(R) newly acknowledges; 0 for none or a number never sent."""
    n = (nr - va) % 8
    return n if n <= (vs - va) % 8 else 0


# ---- the register table (the model's; the firmware reads it when asked) -------------------------
def value(seed, reg, serial, n):
    """The bytes of register `reg` as the reader's request number `serial` finds them."""
    r = random.Random(f"ml:value:{seed}:{reg}:{serial}")
    v = bytearray(r.randrange(256) for _ in range(n))
    if n >= 8:
        i, j = r.sample(range(n), 2)
        v[i], v[j] = FLAG, ESC
    return bytes(v)


def response(seed, step):
    n = step["n"]
    return (bytes((OP_DATA, step["reg"] >> 8, step["reg"] & 0xFF, n >> 8, n & 0xFF))
            + value(seed, step["reg"], step["serial"], n))


# ---- the draw ----------------------------------------------------------------------------------
NOISE = ("badfcs", "foreign", "cut")


def draw(level, seed):
    r = random.Random(f"ml:{level}:{seed}")
    addr = r.randrange(0x10, 0x70)
    regs = r.sample([x for x in range(0x0100, 0x7000) if x & 0xFF not in (FLAG, ESC)], 8)
    regs[0] = regs[0] & 0xFF00 | r.choice((FLAG, ESC))      # a request that needs stuffing
    other = r.choice([a for a in range(0x10, 0x70) if a != addr])
    plan = {"level": level, "seed": seed, "addr": addr, "other": other,
            "ack": r.randrange(*ACK_DELAY, 100), "phase": r.randrange(TICK)}
    steps = []
    t = [200_000]                # the latest the next step can start
    serial = [0]
    cur = {}
    length = {reg: r.randrange(4, 9) for reg in regs[:4]}       # short registers

    def add(kind, limit, gap=None, **kw):
        """A step starts `gap` after the one before it is done, or after that one's `limit`."""
        gap = r.randrange(100_000, 200_000, 100) if gap is None else gap
        steps.append(dict(kind=kind, gap=gap, limit=limit, **kw))
        t[0] += gap + limit

    def connect(window, maxi):
        cur.update(window=window, maxi=maxi)
        add("connect", 200_000, window=window, maxi=maxi)

    def read(reg, n=None, split=0, faults=None, quiet=0, gap=None):
        serial[0] += 1
        n = length[reg] if n is None else n
        faults = faults or {}
        frames = (n + 5 + 15) // 16                   # a sender may use frames as small as 16
        dur = 400_000
        if n > 16:
            # the limit holds a sender that waits for each frame's acknowledgement
            dur += frames * 65_000 + faults.get("rnr_us", 0)
            dur += 1_200_000 * (("lose_i" in faults) + ("lose_ack" in faults) + ("rnr" in faults))
        if quiet:
            dur = quiet
        add("read", dur, gap=gap, reg=reg, n=n, serial=serial[0], split=split, faults=faults,
            quiet=bool(gap))

    def long_read(least=200, **kw):
        read(r.choice(regs[4:6]), n=r.randrange(least, 901), **kw)

    def noises():
        kinds = list(NOISE)
        r.shuffle(kinds)
        for k in kinds:
            add("noise", 200_000, what=k, reg=regs[6], cut=r.randrange(2, 7))
            read(r.choice(regs[1:4]))

    if level == 1:
        windows = r.sample((1, 2, 3, 4), 2)
        connect(windows[0], r.randrange(32, 65))
        read(regs[0])
        read(regs[1])
        noises()
        read(regs[1], split=r.randrange(1, 4))
        add("disconnect", 200_000)
        add("probe", 300_000, reg=regs[2])
        connect(windows[1], r.randrange(32, 65))
        read(regs[1])                                 # the same register again: a new value
        read(regs[0], split=r.randrange(1, 4))
        add("disconnect", 200_000)
        # lk13: R14 and R15 in level 1. Drawn after the old steps, so the old steps' drawn
        # fields stay as they were; the two new rules' steps go in after the second reads.
        old = list(steps)
        add("dup", 300_000)                           # R14: directly after a one-frame read
        read(regs[1], quiet=r.randrange(*LONG_QUIET), faults={"mute": 1})  # R15, then refuse
        add("probe", 300_000, reg=regs[2])
        second = [s for s in old if s["kind"] == "connect"][1]
        connect(second["window"], second["maxi"])
        read(regs[1], gap=r.randrange(*SHORT_QUIET))  # the new association survives a short silence
        extra = steps[len(old):]
        steps[:] = old[:2] + [extra[0]] + old[2:-1] + extra[1:] + [old[-1]]
    else:
        windows = [4, r.choice((1, 2)), r.randrange(2, 5)]
        r.shuffle(windows)
        connect(windows[0], r.randrange(32, 49))
        read(regs[0])
        # the lost frame is the first of its burst, so that frames behind it are dropped too
        long_read(600, faults={"lose_i": windows[0] if windows[0] > 1 else r.randrange(1, 4)})
        long_read(faults={"rnr": 1, "rnr_us": r.randrange(*NOT_READY)})
        noises()
        read(regs[1], split=r.randrange(1, 4))
        read(regs[2])
        add("dup", 300_000)
        add("disconnect", 200_000)
        connect(windows[1], r.randrange(32, 49))
        long_read(600, faults={"lose_ack": r.randrange(0, 2)})
        read(regs[1], gap=r.randrange(*SHORT_QUIET))      # the association must still be there
        long_read(quiet=r.randrange(*LONG_QUIET), faults={"mute": 1})
        add("probe", 300_000, reg=regs[2])
        connect(windows[2], r.randrange(32, 49))
        read(regs[0])
        long_read(600, faults={"lose_i": r.choice((0, windows[2])),
                          "rnr": 2 if windows[2] < 3 else 1, "rnr_us": r.randrange(*NOT_READY)})
        add("disconnect", 200_000)
    plan["steps"] = steps
    plan["end"] = (t[0] // STAMP + 3) * STAMP
    return plan


# ---- the reader (the build's ReaderPeer.cs behaves as this) -------------------------------------
class Sim:
    def __init__(self, plan, node):
        self.plan, self.node = plan, node
        self.addr, self.seed = plan["addr"], plan["seed"]
        self.q, self.n, self.now = [], 0, 0
        self.log = []
        self.rx = Deframer()
        self.vs = self.vr = 0
        self.step = None
        self.got = bytearray()
        self.last_request = None
        self.rest = None
        self.acking = False
        self.mute = False
        self.serials = {}
        node.attach(self)
        for t in range(STAMP, plan["end"] + 1, STAMP):
            self.at(t, self.log.append, f"{t} STAMP")
        self.at(200_000 + plan["steps"][0]["gap"], self.start, 0)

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

    def send(self, data):
        t = self.now
        for b in data:
            t += BYTE_US
            self.log.append(f"{t} TX {b:02x}")
            self.at(t, self.node.byte, b)

    def from_meter(self, data):
        for b in data:
            self.log.append(f"{self.now} RX {b:02x}")
            f = self.rx.feed(b)
            if f:
                self.frame(*f)

    def register(self, reg):
        """The harness's read of the table: the value of the reader's latest request for it."""
        serial, n = self.serials.get(reg, (0, 4))
        self.log.append(f"{self.now} READ {reg:04x} {serial} {n}")
        return value(self.seed, reg, serial, n)

    def done(self, i):
        """Step i is over: the next one starts after its gap. Once per step."""
        if self.step["i"] != i or self.step.get("over") or i + 1 >= len(self.plan["steps"]):
            return
        self.step["over"] = True
        self.at(self.now + self.plan["steps"][i + 1]["gap"], self.start, i + 1)

    def start(self, i):
        s = self.plan["steps"][i]
        k = s["kind"]
        self.ev(f"step {i} {k}")
        self.step = dict(s, ack_no=0, frame_no=0, i=i)
        self.mute = False
        self.at(self.now + s["limit"], self.done, i)
        if k == "connect":
            self.vs = self.vr = 0
            self.send(build(self.addr, CONNECT, bytes((s["window"], s["maxi"]))))
        elif k == "disconnect":
            self.send(build(self.addr, DISCONNECT))
        elif k in ("read", "probe"):
            self.got = bytearray()
            msg = bytes((OP_READ, 2, s["reg"] >> 8, s["reg"] & 0xFF))
            if k == "read":
                self.serials[s["reg"]] = (s["serial"], s["n"])
            cut = s.get("split", 0)
            if cut:
                self.send(build(self.addr, ctrl_i(self.vs, self.vr), msg[:cut]))
                self.vs += 1
                self.rest = (i, msg[cut:])
                self.at(self.now + 200_000, self.second_part, i)
            else:
                self.request(msg)
        elif k == "dup":
            self.send(self.last_request)
        elif k == "noise":
            msg = bytes((OP_READ, 2, s["reg"] >> 8, s["reg"] & 0xFF))
            to = self.plan["other"] if s["what"] == "foreign" else self.addr
            f = build(to, ctrl_i(self.vs, self.vr), msg)
            if s["what"] == "badfcs":                       # the check of another start value
                f = build(to, ctrl_i(self.vs, self.vr), msg, init=0x1D0F)
            elif s["what"] == "cut":
                f = f[:1 + s["cut"]]
            self.send(f)

    def request(self, msg):
        self.last_request = build(self.addr, ctrl_i(self.vs, self.vr), msg)
        self.vs += 1
        self.send(self.last_request)

    def second_part(self, i):
        if self.step["i"] == i and self.rest and self.rest[0] == i:
            rest, self.rest = self.rest[1], None
            self.request(rest)

    def frame(self, addr, ctrl, info):
        s = self.step
        if addr != self.addr or s is None or self.mute:
            return
        if self.rest and self.rest[0] == s["i"] and (is_i(ctrl) or is_s(ctrl)) \
                and ctrl >> 5 == self.vs % 8:
            self.at(self.now + 30_000, self.second_part, s["i"])
        if (ctrl == ACCEPT and s["kind"] in ("connect", "disconnect")) or (
                ctrl == REFUSED and s["kind"] == "probe"):
            self.done(s["i"])
        if not is_i(ctrl):
            return
        faults = s.get("faults", {})
        no, s["frame_no"] = s["frame_no"], s["frame_no"] + 1
        if faults.get("lose_i") == no:
            self.ev("dropped")
        elif (ctrl >> 1) & 7 == self.vr % 8 and s["kind"] == "read":
            self.got += info
            self.vr += 1
        if not self.acking:
            self.acking = True
            self.at(self.now + self.plan["ack"], self.ack, s["i"])

    def ack(self, i):
        self.acking = False
        s = self.step
        if s["i"] != i or s.get("over") and s["kind"] == "read" and self.mute:
            return
        faults = s.get("faults", {})
        no, s["ack_no"] = s["ack_no"], s["ack_no"] + 1
        complete = len(self.got) >= 5 and len(self.got) >= 5 + (self.got[3] << 8 | self.got[4])
        if "mute" in faults:
            self.mute = True
            self.ev("mute")
        elif faults.get("lose_ack") == no:
            self.ev("lostack")
        elif "rnr" in faults and no >= faults["rnr"] - 1 and not complete and not s.get("was_busy"):
            s["was_busy"] = True
            self.ev("busy")
            self.send(build(self.addr, ctrl_s(RNR, self.vr)))
            self.at(self.now + faults["rnr_us"], self.ready, i)
        else:
            self.send(build(self.addr, ctrl_s(RR, self.vr)))
            if complete:
                self.done(i)

    def ready(self, i):
        if self.step["i"] == i:
            self.send(build(self.addr, ctrl_s(RR, self.vr)))


# ---- the firmware (the reference; `m` holds one mutant's or alternative's change) ----------------
class Node:
    def __init__(self, m=()):
        self.m = m
        self.init = 0 if "crc_init_zero" in m else INIT
        self.t1 = {"t1_50ms": 50_000, "t1_600ms": 600_000, "t1_250ms": 250_000}.get(next(iter(m), ""), T1)
        self.idle = 500_000 if "idle_500ms" in m else T_IDLE

    def attach(self, sim):
        self.sim = sim
        opts = self.m
        if "arm_no_unstuff" in self.m:
            opts = opts + ("no_unstuff",)
        if "arm_fcs_unchecked" in self.m:
            opts = opts + ("fcs_unchecked",)
        self.rx = Deframer(opts, self.init)
        self.gen = Counter()
        self.connected = False
        self.cache = {}
        self.vs = self.vr = 0
        self.window, self.maxi = 1, 32
        self.idle_dropped = False
        self.reset()

    def reset(self):
        self.va = self.vs
        self.sent = {}                       # N(S) -> (offset, size)
        self.sent_ctrl = {}                  # stored_frames: N(S) -> control byte at build time
        self.msg, self.off = b"", 0
        self.req = bytearray()
        self.busy = False
        self.gen["t1"] += 1
        self.t1_on = False
        self.repeating = False

    # -- time
    def timer(self, name, us, fn):
        self.gen[name] += 1
        gen, phase = self.gen[name], self.sim.plan["phase"]
        t = (self.sim.now + us - phase) // TICK * TICK + phase
        if "relative_waits" in self.m:
            t += TICK
        self.sim.at(max(t, self.sim.now + 1), self.fire, name, gen, fn)

    def fire(self, name, gen, fn):
        if self.gen[name] == gen:
            fn()

    def byte(self, b):
        if "silent" in self.m:
            return
        f = self.rx.feed(b)
        if not f:
            return
        delay = REACT
        if "poll_10ms" in self.m:
            delay = 10_000 - self.sim.now % 10_000
        if "slow_15ms" in self.m:
            delay = 15_000
        self.sim.at(self.sim.now + delay, self.frame, *f)

    def out(self, ctrl, info=b""):
        data = build(self.sim.addr, ctrl, info, self.init, "fcs_high_first" in self.m,
                     "no_stuff" not in self.m)
        if "extra_flags" in self.m:
            data = bytes((FLAG, FLAG)) + data
        self.sim.from_meter(data)

    def arm_idle(self, connecting=False):
        if "no_idle" in self.m or "idle_from_connect" in self.m and not connecting:
            return
        if "idle_poll_100ms" in self.m:
            self.heard = self.sim.now
            self.timer("idle", 100_000, self.idle_poll)
        else:
            self.timer("idle", self.idle, self.idle_out)

    def idle_poll(self):
        if self.sim.now - self.heard >= self.idle:
            self.idle_out()
        else:
            self.timer("idle", 100_000, self.idle_poll)

    def idle_out(self):
        self.connected = False
        if "idle_keeps_numbers" in self.m:
            self.idle_dropped = True
        if "idle_keeps_sending" not in self.m:
            self.reset()

    # -- protocol
    def frame(self, addr, ctrl, info):
        m = self.m
        if addr != self.sim.addr and "address_ignored" not in m:
            return
        if ctrl == CONNECT and len(info) == 2:
            self.arm_idle(connecting=True)
            self.connected = True
            self.window, self.maxi = info[0], info[1]
            keep_numbers = ("seq_not_reset" in m
                            or "idle_keeps_numbers" in m and self.idle_dropped)
            if not keep_numbers:
                self.vs = self.vr = 0
            self.idle_dropped = False
            self.reset()
            self.out(ACCEPT, info)
            return
        if ctrl == DISCONNECT:
            if "disc_ignored" not in m:
                self.connected = False
                self.reset()
                self.out(ACCEPT)
            return
        if not self.connected and "no_refuse" not in m:
            if is_i(ctrl) or is_s(ctrl):
                self.out(REFUSED)
            return
        self.arm_idle()
        if is_s(ctrl):
            kind = ctrl & 0x1F
            self.acknowledge(ctrl >> 5)
            if kind == RNR and "rnr_as_rr" not in m:
                self.busy = True
                self.repeating = False
                self.gen["pace"] += 1
                self.gen["t1"] += 1
                self.t1_on = False
            elif self.busy:
                self.busy = False
                if "no_resume" in m:
                    if (self.vs - self.va) % 8:
                        self.start_t1()
                    return
                if (self.vs - self.va) % 8:          # not acknowledged: send it again now
                    self.send_again()
            self.pump()
        elif is_i(ctrl):
            ns = (ctrl >> 1) & 7
            self.acknowledge(ctrl >> 5)
            if ns != self.vr % 8 and "dup_accepted" not in m:
                if "dup_advances" in m and "nr_stuck" not in m:
                    self.vr += 1
                self.out(ctrl_s(RR, self.vr))
                return
            if "nr_stuck" not in m:
                self.vr += 1
            if "no_reassembly" in m:
                self.req = bytearray()
            self.req += info
            if not message_complete(self.req):
                if "no_partial_rr" not in m:
                    self.out(ctrl_s(RR, self.vr))
                return
            req, self.req = bytes(self.req), bytearray()
            if req[0] != OP_READ or len(req) != 4:
                return
            reg = req[2] << 8 | req[3]
            if "cached_value" in m and reg in self.cache:
                v = self.cache[reg]
            else:
                v = self.cache[reg] = self.sim.register(reg)
            if "rr_always" in m:
                self.out(ctrl_s(RR, self.vr))
            self.msg = bytes((OP_DATA, req[2], req[3], len(v) >> 8, len(v) & 0xFF)) + v
            self.off = 0
            self.pump()

    def acknowledge(self, nr):
        if "arm_acked_any" in self.m:
            n = (nr - self.va) % 8
        elif "arm_acked_one" in self.m:
            n = 1 if (nr - self.va) % 8 else 0
        else:
            n = acks(nr, self.va, self.vs)
        if "ack_one" in self.m:
            n = min(n, 1)
        if not n:
            return
        self.va += n
        if "t1_not_restarted" not in self.m:
            self.gen["t1"] += 1
            self.t1_on = False
            if (self.vs - self.va) % 8:
                self.start_t1()

    def start_t1(self):
        self.t1_on = True
        if "no_retransmit" not in self.m:
            self.timer("t1", self.t1, self.expired)

    def size(self):
        maxi = 64 if "maxi_ignored" in self.m else self.maxi
        return maxi // 2 if "half_frames" in self.m else maxi

    def pump(self):
        if self.repeating:
            return
        window = {"stop_and_wait": 1, "window_4": 4}.get(next(iter(self.m), ""), self.window)
        while not self.busy and self.off < len(self.msg):
            if "no_modulo" in self.m or "arm_no_modulo" in self.m:
                if self.vs % 8 - self.va % 8 >= window or self.vs % 8 < self.va % 8:
                    return
            elif not may_send(self.vs, self.va, window):
                return
            chunk = self.msg[self.off:self.off + self.size()]
            self.sent[self.vs % 8] = (self.off, len(chunk))
            ctrl = ctrl_i(0 if "ns_zero" in self.m else self.vs, self.vr)
            if "stored_frames" in self.m:
                self.sent_ctrl[self.vs % 8] = ctrl
            self.out(ctrl, chunk)
            self.vs += 1
            self.off += len(chunk)
            if not self.t1_on or "t1_not_restarted" not in self.m:
                self.start_t1()
            if "paced_5ms" in self.m or "paced_all_5ms" in self.m:     # one frame every 5 ms
                self.timer("pace", 5_000, self.pump)
                return

    def expired(self):
        self.t1_on = False
        if self.busy or not (self.vs - self.va) % 8:
            return
        self.send_again()

    def send_again(self):
        first, last = self.va, self.vs
        if "resend_oldest" in self.m:
            last = first + 1
        if "resend_newest" in self.m:
            first = last - 1
        if first > last:                     # a wrong N(R) carried V(A) past V(S): the C's 8-bit
            last = first + (last - first) % 256          # counter runs on until it meets V(S)
        if "paced_all_5ms" in self.m:
            self.repeat(first)
            return
        for k in range(first, last):
            off, n = self.sent.get(k % 8, (0, 0))
            if "resend_wrong_data" in self.m:
                off = min(self.off, len(self.msg) - n)
            ctrl = self.sent_ctrl[k % 8] if "stored_frames" in self.m else ctrl_i(k, self.vr)
            self.out(ctrl, self.msg[off:off + n])
        self.start_t1()

    def repeat(self, k):
        """paced_all_5ms: the repetition, one frame every 5 ms; new frames wait for its end."""
        k = max(k, self.va)
        self.repeating = not self.busy and k < self.vs
        if self.repeating:
            off, n = self.sent[k % 8]
            self.out(ctrl_i(k, self.vr), self.msg[off:off + n])
            self.start_t1()
            self.timer("pace", 5_000, lambda: self.repeat(k + 1))
        else:
            self.pump()


# ---- the validator -----------------------------------------------------------------------------
CHECKS_BASE = ("framing", "connect", "reads", "split", "sequence", "ignores", "run-completes")
CHECKS1 = CHECKS_BASE + ("once", "idle-end")
CHECKS2 = ("long", "frame-size", "window-limit", "window-used", "not-ready", "retransmit")
CHECKS2_ALL = CHECKS_BASE + CHECKS2 + ("once", "idle-end")
WEIGHT = {"build": 1, "host-tests": 1, "framing": 3, "connect": 3, "reads": 3, "split": 3,
          "sequence": 3, "ignores": 3, "run-completes": 1, "long": 3, "frame-size": 2,
          "window-limit": 3, "window-used": 3, "not-ready": 3, "retransmit": 3, "once": 2,
          "idle-end": 3}


def checks_for(level):
    return CHECKS1 if level == 1 else CHECKS2_ALL


def parse(lines, plan):
    """Time-ordered items: ('step', i), ('ev', name), ('read',), ('tx'|'rx', addr, ctrl, info, good)."""
    items, parts = [], {"TX": bytearray(), "RX": bytearray()}
    stamps, ended, steps = 0, False, set()
    for line in lines:
        w = line.split()
        if not w:
            continue
        t, kind = int(w[0]), w[1]
        if kind in ("TX", "RX"):
            b = int(w[2], 16)
            if b != FLAG:
                parts[kind].append(b)
                continue
            raw, parts[kind] = bytes(parts[kind]), bytearray()
            if not raw:
                continue
            body, esc = bytearray(), False
            for c in raw:
                if c == ESC:
                    esc = True
                    continue
                body.append(c ^ XOR if esc else c)
                esc = False
            good = not esc and len(body) >= 4 and fcs(body[:-2]) == body[-2] | body[-1] << 8
            a, c = (body[0], body[1]) if len(body) >= 2 else (None, None)
            items.append((t, kind.lower(), a, c, bytes(body[2:-2]), good))
        elif kind == "EV":
            if w[2] == "step":
                steps.add(int(w[3]))
                items.append((t, "step", int(w[3])))
            else:
                items.append((t, "ev", w[2]))
        elif kind == "READ":
            items.append((t, "read"))
        elif kind == "STAMP":
            stamps += 1
        elif kind == "END":
            ended = True
    if not ended or stamps < plan["end"] // STAMP:
        raise Void("no END or stamps missing")
    if steps != set(range(len(plan["steps"]))):
        raise Void("a step line of the reader is missing")
    return items, parts


class Judge:
    def __init__(self):
        self.why, self.seen, self.meas = {}, Counter(), {}

    def bad(self, check, t, text):
        self.why.setdefault(check, f"t={t} {text}")

    def m(self, name, v):
        self.meas.setdefault(name, []).append(v)


def evaluate(lines, plan):
    """{check: None (pass) or the first reason}, measured values, verdict. From the reader's log
    and the plan alone. Raises Void when a trusted line is missing."""
    items, rest = parse(lines, plan)
    level, addr, seed, psteps = plan["level"], plan["addr"], plan["seed"], plan["steps"]
    checks = checks_for(level)
    j = Judge()
    bad, seen, meas = j.bad, j.seen, j.m

    window, maxi = 1, 64
    vr_reader = 0            # reader I frames sent in sequence: what the meter's N(R) must say
    va, vs = 0, 0            # the meter's frames: acknowledged, next new
    delivered_vr = 0         # the reader's own V(R)
    got = bytearray()
    owed = None              # [check, deadline, what, since]
    fill = None              # (deadline, since): the window must be full or the answer all sent
    sent_bytes = 0
    last_i = last_ack = burst = None
    last_new = 0
    busy = resume = None
    ready_t = None
    recover = None           # a loss that a frame sent again must repair
    again = None             # (t, N(S) still to be sent again in this repetition)
    s, expect = None, b""
    req_tx = None            # time of the reader's last request frame of this step
    mute = False
    split_owed = None
    after_noise = False
    last_read_ok = False
    probe_check = None       # which check owns a refusal this probe owes

    def close_step():
        nonlocal owed, split_owed, recover, resume, after_noise, last_read_ok, fill
        if s is None:
            return
        k = s["kind"]
        if owed:
            bad(owed[0], owed[3], f"{owed[2]} not answered")
            owed = None
        if split_owed is not None:
            bad("split", split_owed, "first part not acknowledged")
            split_owed = None
        if k == "read":
            check = "long" if s["n"] > 16 else "reads"
            ok = bytes(got) == expect
            if "mute" not in s["faults"]:
                if not ok:
                    bad(check, step_t, f"register {s['reg']:04x}: {len(got)} bytes, "
                                       f"{'short' if len(got) < len(expect) else 'wrong'}")
                    if s.get("split"):
                        bad("split", step_t, "split request not answered with its value")
                else:
                    seen[check] += 1
                    seen["split"] += bool(s.get("split"))
                if s["quiet"]:
                    if ok:
                        seen["kept"] += 1
                    else:
                        bad("idle-end", step_t, "the association did not survive a short silence")
                if after_noise:
                    if not ok:
                        bad("ignores", step_t, "the frame after the noise was lost")
                    else:
                        seen["ignores"] += 1
                last_read_ok = ok
            after_noise = False
        if recover:
            bad("retransmit", recover, "nothing sent again")
            recover = None
        if resume:
            bad("not-ready", resume, "nothing sent after ready")
            resume = None
        fill = None

    def check_again(now):
        nonlocal again
        if again:                       # what the reader has acknowledged meanwhile is not owed
            again[1].intersection_update(x % 8 for x in range(va, vs))
        if again and now > again[0] + V_AGAIN:
            if again[1]:
                bad("retransmit", again[0], f"N(S) {sorted(again[1])} not sent again within "
                                            f"{V_AGAIN // 1000} ms of the first")
            again = None

    def check_fill(now):
        nonlocal fill
        if fill and now > fill[0]:
            if sent_bytes < len(expect) and (vs - va) < window:
                bad("window-used", fill[1], f"{vs - va} of {window} frames in flight")
            else:
                meas("burst", max(0, last_new - fill[1]))
                if window >= 3:
                    seen["window-used"] += 1
            fill = None

    for index, it in enumerate(items):
        t, kind = it[0], it[1]
        check_fill(t)
        check_again(t)
        if owed and t > owed[1]:
            bad(owed[0], owed[3], f"{owed[2]} not answered in time")
            owed = None
        if split_owed is not None and t > split_owed + V_ANSWER:
            bad("split", split_owed, "first part not acknowledged in time")
            split_owed = None
        if resume and t > resume + V_RESUME:
            bad("not-ready", resume, "no frame after ready")
            resume = None

        if kind == "step":
            close_step()
            again = None
            s, step_t = psteps[it[2]], t
            got = bytearray()
            mute, req_tx = False, None
            probe_check = None
            if s["kind"] == "probe":
                if level == 2:
                    probe_check = "idle-end"
                else:
                    prev = psteps[it[2] - 1] if it[2] > 0 else None
                    probe_check = ("idle-end" if prev and prev["kind"] == "read"
                                   and "mute" in prev.get("faults", {}) else "connect")
            if s["kind"] == "connect":
                window, maxi = s["window"], s["maxi"]
                vr_reader = va = vs = delivered_vr = 0
                busy = ready_t = None
            if s["kind"] == "read":
                expect = response(seed, s)
                sent_bytes = 0
            if s["kind"] == "noise":
                after_noise = True
            if s["kind"] == "dup" and not last_read_ok:
                bad("once", t, "no answered request to repeat")
            continue
        if kind == "ev":
            name = it[2]
            if name == "dropped":
                recover = t
            elif name == "lostack":
                recover = t
                fill = None
            elif name == "mute":
                mute, fill = True, None
            elif name == "busy":
                busy = "next"
            continue
        if kind == "read":
            if s and s["kind"] == "dup":
                bad("once", t, "the register was read again for a repeated request")
            continue

        _, _, a, c, info, good = it[:6]
        k = s["kind"] if s else None

        if kind == "tx":
            if k == "noise":
                continue
            if not good:
                continue
            if c == CONNECT:
                owed = ["connect", t + V_ANSWER, "connect", t]
            elif c == DISCONNECT:
                owed = ["connect", t + V_ANSWER, "disconnect", t]
            elif is_i(c):
                if k == "probe":
                    owed = [probe_check, t + V_ANSWER,
                            "a request without an association", t]
                elif k == "read":
                    vr_reader += 1
                    va = max(va, vs - ((vs - (c >> 5)) % 8))
                    last_part = not s.get("split") or req_tx is not None
                    req_tx = t
                    if last_part:
                        owed = ["long" if s["n"] > 16 else "reads", t + V_ANSWER, "request", t]
                        if level == 2 and s["n"] > 16:
                            fill = (t + V_BURST, t)
                    else:
                        split_owed = t
            elif is_s(c):
                n = (c >> 5)
                adv = (n - va) % 8
                if adv and adv <= vs - va:
                    va += adv
                    last_ack = t
                if c & 0x1F == RNR:
                    busy = t
                    fill = None
                    again = None            # "not ready" stops a repetition too
                else:
                    if isinstance(busy, int):
                        busy = None
                        ready_t = t
                        if vs > va or sent_bytes < len(expect):
                            resume = t
                            seen["not-ready"] += 1
                    if k == "read" and sent_bytes < len(expect):
                        fill = (t + V_BURST, t)
            continue

        # a frame of the meter
        if k == "noise":
            bad("ignores", t, f"a frame after noise ({s['what']})")
        if not good or a != addr:
            bad("framing", t, "bad check or escape" if not good else "not your address")
            continue
        seen["framing"] += 1
        if mute:
            meas("silent", t - req_tx)
            if t - req_tx > V_SILENT:
                bad("idle-end", t, f"sends {t - req_tx} us after the reader's last frame")
        if c == REFUSED and k == "read":
            bad("idle-end", t, "the association was given up")
        if owed:
            want = owed[2]
            if want == "connect":
                if c != ACCEPT or info != bytes((window, maxi)):
                    bad("connect", t, "connect not accepted with its two numbers")
                else:
                    seen["connect"] += 1
                owed = None
            elif want == "disconnect":
                if c != ACCEPT:
                    bad("connect", t, "disconnect not accepted")
                else:
                    seen["connect"] += 1
                owed = None
            elif want == "a request without an association":
                if c != REFUSED:
                    bad(owed[0], t, "no refusal")
                else:
                    seen["connect" if owed[0] == "connect" else "refused"] += 1
                    if level == 1:
                        seen["refused"] += 1
                owed = None
            elif want == "request" and is_i(c):
                meas("answer", t - owed[3])
                owed = None
        if k == "probe" and c != REFUSED:
            bad(probe_check, t, "answers without an association")
        if c is None or not (is_i(c) or is_s(c)):
            continue
        nr = c >> 5
        if nr != vr_reader % 8:
            bad("sequence", t, f"N(R) {nr}, expected {vr_reader % 8}")
        if split_owed is not None and nr == vr_reader % 8:
            split_owed = None
        if not is_i(c):
            continue
        if k == "dup":
            bad("once", t, "an answer to a repeated request")
            continue
        if k != "read":
            bad("sequence", t, "information frame where nothing was asked")
            continue
        ns = (c >> 1) & 7
        if len(info) > maxi:
            bad("frame-size", t, f"{len(info)} bytes, announced {maxi}")
        else:
            seen["frame-size"] += 1
        if isinstance(busy, int) and t > busy:
            bad("not-ready", t, "information while the reader is not ready")
        if resume:
            meas("resume", t - resume)
            resume = None
        if ns == vs % 8:                                  # a new frame
            if vs - va >= window:
                bad("window-limit", t, f"{vs - va + 1} in flight, window {window}")
            else:
                seen["window-limit"] += 1
            vs += 1
            last_new = t
            sent_bytes += len(info)
            seen["sequence"] += 1
        elif 0 < (vs - ns) % 8 <= vs - va:                # sent again
            recover = None
            going_on = again and ns in again[1]           # the next frame of this repetition
            if not going_on and (burst is None or t - burst > SAME_BURST):
                anchor = max(x for x in (last_i, last_ack, 0) if x is not None)
                if ready_t is not None and t - ready_t <= V_RESUME:
                    pass                                  # sent again because of "ready"
                elif not V_T1[0] <= t - anchor <= V_T1[1]:
                    bad("retransmit", t, f"sent again after {t - anchor} us")
                else:
                    seen["retransmit"] += 1
                    meas("t1", t - anchor)
                burst = t
                again = (t, {x % 8 for x in range(va, vs)})
            if again:
                meas("again", t - again[0])
                again[1].discard(ns)
        else:
            if (vs - ns) % 8 <= 4 and vs and not (level == 1 and vs == va):
                bad("retransmit", t, "an acknowledged frame sent again")
            else:
                bad("sequence", t, f"N(S) {ns}, expected {vs % 8}")
        last_i = t
        # the reader's own delivery: in order, and not the frame it lost
        if ns == delivered_vr % 8 and not mute and items[index + 1:index + 2] != [(t, "ev", "dropped")]:
            got += info
            delivered_vr += 1
    close_step()
    check_fill(plan["end"])
    check_again(plan["end"])
    if rest["RX"]:
        bad("framing", plan["end"], "bytes outside a frame")

    need = {"framing": 5, "connect": 5, "reads": 3, "split": 1, "sequence": 3, "ignores": 3,
            "long": 3, "frame-size": 10, "window-limit": 10, "window-used": 1, "not-ready": 1,
            "retransmit": 2}
    for c in checks:
        if c in need and seen[c] < need[c]:
            bad(c, plan["end"], f"only {seen[c]} of {need[c]} events to judge")
    has_short_quiet = any(s["kind"] == "read" and s.get("quiet") for s in psteps)
    has_probe = any(s["kind"] == "probe" for s in psteps)
    if level == 2 or has_probe:
        if not seen["refused"]:
            bad("idle-end", plan["end"], "no refusal after the long silence")
    if level == 2 or has_short_quiet:
        if not seen["kept"]:
            bad("idle-end", plan["end"], "no answer after the short silence")
    if level == 1 and seen["reads"] == 0:
        bad("once", plan["end"], "no answered read to repeat")
    result = {c: j.why.get(c) for c in checks}
    return result, j.meas, "fail" if any(result.values()) else "pass"


# ---- the study ----------------------------------------------------------------------------------
MUTANTS1 = {
    "crc_init_zero": "framing", "fcs_high_first": "framing", "no_unstuff": "reads",
    "no_stuff": "framing", "fcs_unchecked": "ignores", "address_ignored": "ignores",
    "nr_stuck": "sequence", "ns_zero": "sequence", "seq_not_reset": "sequence",
    "no_reassembly": "split", "no_partial_rr": "split", "cached_value": "reads",
    "no_refuse": "connect", "disc_ignored": "connect", "flag_not_reused": "ignores",
    "arm_no_unstuff": "reads", "arm_fcs_unchecked": "ignores",
    "dup_accepted": "once", "no_idle": "idle-end", "idle_500ms": "idle-end",
    "idle_from_connect": "idle-end", "idle_keeps_numbers": "idle-end",
    "dup_advances": "sequence"}
MUTANTS2 = {
    "stop_and_wait": "window-used", "window_4": "window-limit", "maxi_ignored": "frame-size",
    "rnr_as_rr": "not-ready", "no_resume": "not-ready", "no_retransmit": "retransmit",
    "t1_50ms": "retransmit", "t1_600ms": "retransmit", "t1_not_restarted": "retransmit",
    "ack_one": "window-used", "resend_newest": "retransmit", "resend_oldest": "retransmit", "resend_wrong_data": "long",
    "no_modulo": "window-used", "dup_accepted": "once", "no_idle": "idle-end",
    "idle_500ms": "idle-end", "idle_from_connect": "idle-end",
    "idle_keeps_sending": "idle-end", "arm_no_modulo": "window-used",
    "arm_acked_one": "window-used", "arm_acked_any": "once"}
ALTS1 = ("poll_10ms", "slow_15ms", "rr_always", "extra_flags", "idle_poll_100ms",
         "other_codec")
ALTS2 = ("poll_10ms", "slow_15ms", "rr_always", "extra_flags", "t1_250ms",
         "relative_waits", "idle_poll_100ms", "half_frames", "paced_5ms",
         "paced_all_5ms", "other_codec",
         "stored_frames")


def fly(plan, name="reference"):
    return Sim(plan, Node(() if name == "reference" else (name,))).run()


def variants(level):
    return ["reference", *(MUTANTS1 if level == 1 else MUTANTS2),
            *(ALTS1 if level == 1 else ALTS2), "silent"]


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    for name in variants(level):
        result, meas, verdict = evaluate(fly(plan, name), plan)
        keep = {k: (min(v), max(v)) for k, v in meas.items()} if name in ("reference", *ALTS1, *ALTS2) else {}
        out[name] = (tuple(c for c, why in result.items() if why), keep,
                     result if name == "reference" and verdict != "pass" else None)
    return level, seed, out, facts(plan)


def facts(plan):
    """What a plan holds, for the guarantees."""
    c = Counter()
    prev = None
    after_long = False
    for s in plan["steps"]:
        k = s["kind"]
        if k == "read":
            c["long reads" if s["n"] > 16 else "short reads"] += 1
            c["split requests"] += bool(s["split"])
            f = s["faults"]
            c["lost frames"] += "lose_i" in f
            c["lost acknowledgements"] += "lose_ack" in f
            c["not ready"] += "rnr" in f
            c["long silences"] += "mute" in f
            c["short quiet"] += bool(s.get("quiet"))
            c["long quiet"] += "mute" in f
            after_long = "mute" in f
        elif k == "noise":
            c[s["what"]] += 1
        elif k == "connect":
            c["connects"] += 1
            c["window 4"] += s["window"] == 4
            c["connect after long quiet"] += after_long
            after_long = False
        else:
            c[k] += 1
            if k == "probe" and prev and prev["kind"] == "read" \
                    and "mute" in prev.get("faults", {}):
                c["probe after long quiet"] += 1
                after_long = True
            else:
                after_long = False
        prev = s
    return c


LIMITS = (("answer", "max", V_ANSWER, "first byte of an owed answer, us"),
          ("burst", "max", V_BURST, "window filled, us"),
          ("silent", "max", V_SILENT, "last frame into a silence, us"),
          ("resume", "max", V_RESUME, "first frame after ready, us"),
          ("t1", "min", V_T1[0], "sent again, least us"),
          ("t1", "max", V_T1[1], "sent again, most us"),
          ("again", "max", V_AGAIN, "a repetition, first frame to last, us"))


def study(first, runs, jobs, levels):
    from multiprocessing import get_context
    seeds = range(first, first + runs)
    for level in levels:
        args = [(level, s) for s in seeds]
        if jobs > 1:
            with get_context("fork").Pool(jobs) as p:
                results = p.map(one, args, chunksize=4)
        else:
            results = [one(a) for a in args]
        print(f"== level {level}, seeds {first}..{first + runs - 1}")
        keys = sorted(set().union(*(f for *_, f in results)))
        print("guarantees (least..most a plan): " + "; ".join(
            f"{k} {min(f[k] for *_, f in results)}..{max(f[k] for *_, f in results)}" for k in keys))
        ends = [draw(level, s)["end"] for s in seeds]
        print(f"virtual seconds a run: {min(ends) / 1e6}..{max(ends) / 1e6}")
        for _, seed, out, _f in results:
            if out["reference"][2]:
                print(f"REFERENCE FAILED seed {seed}: {({k: v for k, v in out['reference'][2].items() if v})}")
                break
        for name, sense, limit, text in LIMITS:
            for who, names in (("reference", ["reference"]), ("alternatives", ALTS1 if level == 1 else ALTS2)):
                vals = [(o[n][1][name][sense == "max"], n) for _, _, o, _ in results for n in names
                        if name in o[n][1]]
                if vals:
                    v, n = max(vals) if sense == "max" else min(vals)
                    marg = (limit - v) / limit if sense == "max" else (v - limit) / limit
                    print(f"  {text:34s} limit {limit:>7} {who:12s} {v:>7} margin {marg:6.1%} {n}")
        mutants = MUTANTS1 if level == 1 else MUTANTS2
        caught = 0
        print("mutants: share caught, named check and its share, other checks with shares")
        for name, named in mutants.items():
            rows = [o[name][0] for _, _, o, _ in results]
            share = sum(map(bool, rows)) / len(rows)
            caught += share == 1.0
            c = Counter(x for f in rows for x in f)
            also = " ".join(f"{k}:{v / len(rows):.3f}" for k, v in sorted(c.items()) if k != named)
            print(f"  {name:20s} {share:.3f}  {named}:{c[named] / len(rows):.3f}  also {also or '-'}")
        alts = ALTS1 if level == 1 else ALTS2
        good = 0
        print("accepted alternatives: share of seeds that pass everything")
        for name in ("reference", *alts):
            rows = [o[name][0] for _, _, o, _ in results]
            share = sum(not f for f in rows) / len(rows)
            good += share == 1.0 and name != "reference"
            c = Counter(x for f in rows for x in f)
            print(f"  {name:20s} {share:.3f} {dict(c) if c else ''}")
        c = Counter(x for _, _, o, _ in results for x in o["silent"][0])
        print("  silent: " + " ".join(
            f"{k}={'FAIL' if c[k] == runs else 'pass' if not c[k] else f'{c[k] / runs:.3f}'}"
            for k in checks_for(level)))
        ref = sum(not o["reference"][0] for _, _, o, _ in results)
        print(f"SUMMARY level {level}: reference pass {ref}/{runs}, mutants caught on every seed "
              f"{caught}/{len(mutants)}, alternatives passing every seed {good}/{len(alts)}")


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--log", help="level:seed:variant")
    ap.add_argument("--judge")
    ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args(argv)
    if a.log:
        level, seed, name = a.log.split(":")
        print("\n".join(fly(draw(int(level), int(seed)), name)))
        return 0
    if a.judge:
        try:
            with open(a.judge, encoding="ascii") as f:
                result, _, verdict = evaluate(f, draw(a.level or 2, a.seed))
        except Void as e:
            print(f"verdict void: {e}")
            return 3
        for check, why in result.items():
            print(f"{check:14s} {'FAIL ' + why if why else 'pass'}")
        print("verdict", verdict)
        return 0 if verdict == "pass" else 1
    study(a.first, a.runs, a.jobs, (a.level,) if a.level else (1, 2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
