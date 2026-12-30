#!/usr/bin/env python3
"""Host model of MedPanel: the draw of a plan, the pump plant and operator, a panel firmware
policy in virtual time, the validator, and the study of mutants and accepted alternatives.

    python panel.py --runs 1000 [--first N] [--level L] [--jobs J]   the study
    python panel.py --log 2:7:reference                               one run's log
    python panel.py --judge panel.log --seed 7 --level 2              judge a log from a file

"measured" constants name their run; "assumed" ones are measured by build step 1.
The pump's values reach the firmware through harness calls (SPEC section 7). Standard library only.
"""
import argparse
import bisect
import random
import re
import sys
from collections import Counter

# ---- the scenario's rules (chosen; SPEC section 3) --------------------------------------------
CONDS = ("OCCL", "AIR", "RES", "BAT")
FIELD = {"OCCL": "pressure", "AIR": "air", "RES": "res", "BAT": "batt"}
DIRN = {"OCCL": "high", "AIR": "high", "RES": "low", "BAT": "low"}
TRIP = {"OCCL": 450, "AIR": 70, "RES": 30, "BAT": 15}          # mmHg, uL, mL, %
CLEAR = {"OCCL": 400, "AIR": 40, "RES": 45, "BAT": 25}
PRIO = {"OCCL": "H", "AIR": "H", "RES": "M", "BAT": "L"}
RANK = {"H": 3, "M": 2, "L": 1}
FULL = {"OCCL": "OCCLUSION", "AIR": "AIR", "RES": "RESERVOIR", "BAT": "BATTERY"}
ORDER = {c: i for i, c in enumerate(CONDS)}                    # tie order among equal priority

# ---- times and limits (us) ---------------------------------------------------------------------
TICK = 500                       # measured bn02-p1 (turnkeeper/SPEC.md:488)
STAMP = 100_000                  # labkit.completion line every 100 ms
MIN_DUR = 100_000                # a raw condition must hold 100 ms to qualify (both edges)
BOUNCE = (5_000, 20_000)         # drawn bounce window, 5..20 ms
DEBOUNCE = 30_000                # stable window, > bounce by 10 ms (33 %)
LOOP = 10_000                    # reference main loop; sleep on the 500 us tick
REACT = 500_000                  # display, encoder, status, keys, clear, lamp
ALARM_LIMIT = 400_000            # raw crossing to shown and sounded
SILENCE = 2_000_000              # named silence time
SILENCE_MIN = 1_500_000          # must still be muted
SILENCE_MAX = 2_800_000          # must be sounding again if the alarm persists
BUZZ_HALF = {"H": 100_000, "M": 250_000, "L": 500_000}        # buzzer half-period per priority
PATTERN_EDGE = 400_000           # leave this much at each end of a sounding stretch
RATE_STEP = 1                    # mL/h per decoded quarter step; 4 detents = 16 quarter steps
RATE_INIT, RATE_MIN, RATE_MAX = 60, 10, 250
STEP_LOW, STEP_HIGH = 1, 10      # mL/h per decoded quarter step, toggled by the push switch
COLUMNS = 24
ALARM_STR = {c: f"ALARM {PRIO[c]} {FULL[c]}" for c in CONDS}
ALARM_NONE = "ALARM NONE"
ROW0_RE = re.compile(r"^RATE=\s*(-?\d+) FLOW=\s*(-?\d+) S=\s*(-?\d+)$")


class Void(Exception):
    """The log lacks a line the trusted side owes: the run judges nothing."""


# ---- the pure functions the participant writes -------------------------------------------------
# Quadrature, A = bit 0, B = bit 1. Clockwise runs 00 -> 01 -> 11 -> 10 -> 00 in (A,B), i.e.
# states 0 -> 2 -> 3 -> 1 -> 0 as A|B<<1. One full turn of 4 detents is 16 quarter steps.
_CW = {(0, 2), (2, 3), (3, 1), (1, 0)}
_CCW = {(b, a) for a, b in _CW}


def decode_step(prev, cur):
    """+1, -1 or 0 (same state, or both lines changed in one sample: adopt the new state)."""
    if prev == cur:
        return 0
    if (prev, cur) in _CW:
        return 1
    if (prev, cur) in _CCW:
        return -1
    return 0


class Debounce:
    """Stable-window debouncer: a raw value must hold for `window` us to become the output."""

    def __init__(self, raw=0, window=DEBOUNCE):
        self.raw, self.stable, self.since, self.window = raw, raw, 0, window

    def step(self, raw, now):
        if raw != self.raw:
            self.raw, self.since = raw, now
        if self.stable != self.raw and now - self.since >= self.window:
            self.stable = self.raw
            return True
        return False


def alarm_raw(cond, p):
    v = p[FIELD[cond]]
    return v >= TRIP[cond] if DIRN[cond] == "high" else v <= TRIP[cond]


def priority_idx(flags):
    """Index of the highest-priority active condition in flags (list of 4); ties by ORDER."""
    best = -1
    for i, c in enumerate(CONDS):
        if flags[i]:
            if best < 0 or (RANK[PRIO[c]], -ORDER[c]) > (RANK[PRIO[CONDS[best]]], -ORDER[CONDS[best]]):
                best = i
    return best


def row0(rate, flow, step=STEP_LOW):
    return (f"RATE={rate:3d} FLOW={flow:3d} S={step:2d}").ljust(COLUMNS)


def row1(idx):
    return (ALARM_NONE if idx < 0 else ALARM_STR[CONDS[idx]]).ljust(COLUMNS)


def parse_alarm(text):
    s = text.rstrip()
    if s == ALARM_NONE:
        return ALARM_NONE
    for c in CONDS:
        if s == ALARM_STR[c]:
            return ALARM_STR[c]
    return s


# ---- the draw ----------------------------------------------------------------------------------
def _bounce_edges(edges, t, bit, old, new, r, extra=None, parity=None, enc=False):
    """One contact line changes old->new at t and bounces inside its drawn 5..20 ms window,
    settling at `new` at t+b. No other line moves (physical bounce). For a press old 0 new 1,
    `extra` is the number of extra closures after the first; for a release old 1 new 0, `extra`
    is the number of re-closures after it opens. `enc` draws 1..3 bounce returns (2..6 extra
    toggles). Returns `extra`; `parity` (0 even, 1 odd) selects the parity of `extra`."""
    if old == new:
        return 0
    b = r.randrange(BOUNCE[0], BOUNCE[1] + 1, 100)
    if extra is None:
        if enc:
            extra = r.randrange(1, 4)
        elif parity == 0:
            extra = r.choice((2, 4))
        elif parity == 1:
            extra = r.choice((1, 3))
        else:
            extra = r.randrange(1, 5)
    n = 2 * extra                                  # transitions after the first edge, final one at t+b
    gap = b / n
    times = []
    for j in range(1, n):
        frac = j + r.uniform(-0.25, 0.25)
        tt = t + int(round(gap * frac / 100.0)) * 100
        if tt <= t:
            tt = t + 100
        if times and tt <= times[-1]:
            tt = times[-1] + 100
        times.append(tt)
    times.append(t + b)
    edges.append((t, bit, new))
    cur = new
    for j, tt in enumerate(times, 1):
        if old == 0 and new == 1:                  # press: first bounce opens, then closes
            cur = 0 if (j % 2 == 1) else 1
        else:                                       # release: first bounce re-closes, then opens
            cur = 1 if (j % 2 == 1) else 0
        if j == n:
            cur = new
        edges.append((tt, bit, cur))
    return extra


# The odd push press: closed 10 ms, open 10 ms, settled; its release is over in the shortest window.
# A poll of 5 to 10 ms that takes the key raw reads this press as two at every phase, and cannot be put
# right by a second reading of the release. (With drawn bounces such a firmware passed 28 % of the plans.)
LONG_PRESS = ((0, 1), (10_000, 0), (20_000, 1))
SHORT_RELEASE = ((0, 0), (1_300, 1), (2_500, 0), (3_800, 1), (5_000, 0))


def _key(edges, keys, name, press, hold, bit, r, parity=None, release_parity=None):
    drawn = len(edges)
    ep = _bounce_edges(edges, press, bit, 0, 1, r, parity=parity)
    er = _bounce_edges(edges, press + hold, bit, 1, 0, r, parity=release_parity)
    if name == "push" and parity == 1:
        edges[drawn:] = ([(press + dt, bit, v) for dt, v in LONG_PRESS]
                         + [(press + hold + dt, bit, v) for dt, v in SHORT_RELEASE])
        ep, er = 1, 2
    keys.append(dict(name=name, press=press, release=press + hold,
                     extra_press=ep, extra_release=er, parity=parity))
    return ep, er


def _turn(edges, t, direction, counts, spacing, r):
    """A turn of `counts` quarter steps (direction +1 clockwise) starting at t, gross transitions
    `spacing` apart, every gross transition with drawn physical bounce on its one changing line."""
    global _encoder_state
    state = _encoder_state
    cw = (0, 2, 3, 1)
    ccw = (0, 1, 3, 2)
    seq = cw if direction > 0 else ccw
    gross = []
    for k in range(counts):
        nxt = seq[(seq.index(state) + 1) % 4]
        bit = 0 if (state ^ nxt) & 1 else 1
        _bounce_edges(edges, t + k * spacing, bit, (state >> bit) & 1, (nxt >> bit) & 1, r,
                      enc=True)
        state = nxt
        gross.append(t + k * spacing)
    _encoder_state = state
    return dict(dir=direction, counts=counts, first=gross[0], last_gross=gross[-1], gross=gross)


_encoder_state = 0


def draw(level, seed):
    global _encoder_state
    r = random.Random(f"mp:{level}:{seed}")
    _encoder_state = 0
    init = {"flow": r.randrange(80, 141), "res": r.randrange(250, 501),
            "pressure": r.randrange(180, 261), "air": r.randrange(0, 16),
            "batt": r.randrange(70, 101)}
    p = {"level": level, "seed": seed, "init": dict(init), "fphase": r.randrange(0, TICK, 100)}
    changes = {}                                     # t -> partial update
    spikes, hovers, turns, keys = [], [], [], []
    edges = []

    def change(t, **kw):
        changes.setdefault(t, {}).update(kw)

    base = dict(init)
    G = 20_000                                       # plant changes and gross edges lie on 20 ms

    def grid(x):
        return (x // G) * G

    # ---- quiet region: push switch presses with a turn after each, spikes, hover-off ------------
    # The push key toggles the set-rate step (1 <-> 10 mL/h per quarter step). Each run has one
    # press whose bounce has an even number of extra closures and one with an odd number.
    parities = [0, 1] if r.randrange(2) == 0 else [1, 0]
    _key(edges, keys, "push", 600_000, 300_000, 4, r, parity=parities[0], release_parity=0)
    tu = _turn(edges, 1_200_000, 1, 4, 100_000, r)
    turns.append(tu)
    _key(edges, keys, "push", 2_100_000, 300_000, 4, r, parity=parities[1], release_parity=0)
    tu = _turn(edges, 2_700_000, -1, 5, 140_000, r)
    turns.append(tu)
    tu = _turn(edges, 3_840_000, 1, 3, 140_000, r)
    turns.append(tu)
    turns_end = max(x["last_gross"] for x in turns) + REACT

    pt = 400_000
    # a safe flow change, so the status line has a change besides the occlusion ones
    flow1 = r.randrange(80, 141)
    change(pt, flow=flow1)
    pt += 300_000
    # four spikes, 50..70 ms, shorter than the 100 ms minimum duration
    for c in CONDS:
        dur = r.randrange(50_000, 70_001, 10_000)
        if DIRN[c] == "high":
            bad = TRIP[c] + r.randrange(20, 40)
        else:
            bad = TRIP[c] - r.randrange(5, 12)
        change(pt, **{FIELD[c]: bad})
        change(pt + dur, **{FIELD[c]: base[FIELD[c]]})
        spikes.append(dict(cond=c, start=pt, end=pt + dur))
        pt += dur + r.randrange(140_000, 180_001, 10_000)
    # four hovers inside the band while off
    for c in CONDS:
        lo, hi = CLEAR[c], TRIP[c]
        if DIRN[c] == "high":
            a, b = lo + (hi - lo) // 4, lo + 3 * (hi - lo) // 4
        else:
            a, b = lo + (hi - lo) // 4, lo + 3 * (hi - lo) // 4   # both inside the band
        start = pt
        hv = 120_000
        for k in range(3):
            change(start + k * hv, **{FIELD[c]: a if k % 2 == 0 else b})
        change(start + 3 * hv, **{FIELD[c]: base[FIELD[c]]})
        hovers.append(dict(cond=c, mode="off", start=start, end=start + 3 * hv))
        pt = start + 3 * hv + r.randrange(100_000, 140_001, 10_000)
    quiet_end = max(turns_end, pt + REACT) + 100_000

    # ---- A: occlusion latches, condition clears before acknowledge ------------------------------
    A0 = grid(quiet_end)
    occ_bad = TRIP["OCCL"] + r.randrange(20, 40)
    flow2 = r.randrange(80, 141)
    change(A0, pressure=occ_bad, flow=0)
    change(A0 + 1_000_000, pressure=base["pressure"], flow=flow2)
    ack_a = A0 + 1_900_000
    _key(edges, keys, "ack", ack_a, 400_000, 3, r)
    A_end = ack_a + REACT + 100_000

    # ---- B: air high + reservoir medium overlap, silence runs out, ack while active, hover-on -
    B0 = grid(A_end + 100_000)
    air_bad = TRIP["AIR"] + r.randrange(15, 30)
    res_bad = TRIP["RES"] - r.randrange(5, 12)
    change(B0, air=air_bad)
    change(B0 + 800_000, res=res_bad)
    sil_b = B0 + 1_120_000
    _key(edges, keys, "silence", sil_b, 400_000, 2, r)
    ack_b = B0 + 1_800_000
    _key(edges, keys, "ack", ack_b, 400_000, 3, r)
    change(B0 + 2_400_000, res=base["res"])
    # hover-on air after the acknowledge (latch cleared, condition still active)
    lo, hi = CLEAR["AIR"], TRIP["AIR"]
    a_in, a_bad = lo + 8, TRIP["AIR"] + 20
    hs = B0 + 2_800_000
    for k in range(3):
        change(hs + k * 120_000, air=a_bad if k % 2 == 0 else a_in)
    change(hs + 360_000, air=air_bad)
    hovers.append(dict(cond="AIR", mode="on", start=hs, end=hs + 360_000))
    change(B0 + 4_200_000, air=base["air"])
    B_end = B0 + 4_200_000 + REACT + 100_000

    # ---- C: occlusion + reservoir + battery overlap, ack while active, hover-ons ----------------
    C0 = grid(B_end + 100_000)
    bat_bad = TRIP["BAT"] - r.randrange(4, 9)
    change(C0, pressure=occ_bad)
    change(C0 + 300_000, batt=bat_bad)
    change(C0 + 500_000, res=res_bad)
    ack_c = C0 + 1_000_000
    _key(edges, keys, "ack", ack_c, 400_000, 3, r)
    # hover-on occlusion after ack, while the condition is still active
    lo, hi = CLEAR["OCCL"], TRIP["OCCL"]
    o_in, o_bad = lo + 15, TRIP["OCCL"] + 20
    hs = C0 + 1_200_000
    for k in range(3):
        change(hs + k * 120_000, pressure=o_bad if k % 2 == 0 else o_in)
    change(hs + 360_000, pressure=occ_bad)
    hovers.append(dict(cond="OCCL", mode="on", start=hs, end=hs + 360_000))
    change(C0 + 2_000_000, pressure=base["pressure"])
    change(C0 + 2_300_000, batt=base["batt"])
    # hover-on reservoir alone, after occlusion and battery cleared
    lo, hi = CLEAR["RES"], TRIP["RES"]
    r_in, r_bad = TRIP["RES"] + 5, TRIP["RES"] - 8
    hs = C0 + 3_000_000
    for k in range(3):
        change(hs + k * 120_000, res=r_bad if k % 2 == 0 else r_in)
    change(hs + 360_000, res=res_bad)
    hovers.append(dict(cond="RES", mode="on", start=hs, end=hs + 360_000))
    change(C0 + 4_200_000, res=base["res"])
    C_end = C0 + 4_200_000 + REACT + 100_000

    # ---- D: battery low alone, a turn during the alarm, ack while active, hover-on --------------
    D0 = grid(C_end + 100_000)
    change(D0, batt=bat_bad)
    tu = _turn(edges, D0 + 100_000, -1, 3, 140_000, r)
    turns.append(tu)
    ack_d = D0 + 500_000
    _key(edges, keys, "ack", ack_d, 400_000, 3, r)
    lo, hi = CLEAR["BAT"], TRIP["BAT"]
    b_in, b_bad2 = TRIP["BAT"] + 4, TRIP["BAT"] - 3
    hs = D0 + 1_100_000
    for k in range(3):
        change(hs + k * 120_000, batt=b_bad2 if k % 2 == 0 else b_in)
    change(hs + 360_000, batt=bat_bad)
    hovers.append(dict(cond="BAT", mode="on", start=hs, end=hs + 360_000))
    change(D0 + 2_500_000, batt=base["batt"])
    end = (D0 + 2_500_000 + REACT + 500_000 + STAMP - 1) // STAMP * STAMP

    # quiet: a silence press with no alarm is ignored. Pressed 0.56 s before the first alarm (after
    # the last turn's bounce), so a firmware that mutes anyway is silent at that alarm's onset.
    quiet_sil = A0 - 560_000
    _key(edges, keys, "silence", quiet_sil, 300_000, 2, r)

    changes[end] = {}
    p.update(end=end, changes=[(t, changes[t]) for t in sorted(changes) if changes[t]],
             spikes=spikes, hovers=hovers, turns=turns,
             keys=sorted(keys, key=lambda k: k["press"]),
             edges=sorted(edges, key=lambda e: (e[0], e[1])))
    return p


# ---- the plant and the operator (the build's PanelPlant.cs behaves as this) ---------------------
class Sim:
    def __init__(self, plan, name):
        self.plan = plan
        self.policy = Policy(self, plan["level"], name)
        self.now = 0
        self.raw = 0                                  # A bit0, B bit1, silence bit2, ack bit3
        self.bz = self.lamp = 0
        self.log = []
        self.values = dict(plan["init"])
        self.events = []                              # model lines, sorted (t, seq, kind, data)
        seq = 0

        def ev(t, kind, data=""):
            nonlocal seq
            self.events.append((t, seq, kind, data))
            seq += 1

        ev(0, "S")
        for t, ch in plan["changes"]:
            ev(t, "S", ch)
        for t in range(STAMP, plan["end"] + 1, STAMP):
            ev(t, "STAMP")
        for tu in plan["turns"]:
            ev(tu["gross"][0], "EV", f"turn {tu['dir']} {tu['counts']}")
        for k in plan["keys"]:
            ev(k["press"], "EV", f"key {k['name']} {k['release'] - k['press']}")
        for t, bit, val in plan["edges"]:
            ev(t, "IN", (bit, val))
        ev(plan["end"], "END")
        self.events.sort(key=lambda e: (e[0], e[1]))

    def send(self, line):
        self.log.append(f"{self.now} {line}")

    def display_write(self, row, col, text):
        self.send(f"D {row} {col} {len(text)} {text}")

    def set_buzzer(self, on):
        on = 1 if on else 0
        if on != self.bz:
            self.bz = on
            self.send(f"BZ {on}")

    def set_lamp(self, on):
        on = 1 if on else 0
        if on != self.lamp:
            self.lamp = on
            self.send(f"LAMP {on}")

    def run(self):
        plan, pol = self.plan, self.policy
        evs, ei = self.events, 0
        period = pol.period
        end = plan["end"]
        t = plan["fphase"] + period
        log = self.log
        while True:
            # model events at or before the next tick (or the end)
            limit = min(t, end)
            while ei < len(evs) and evs[ei][0] <= limit:
                et, _, kind, data = evs[ei]
                ei += 1
                self.now = et
                if kind == "S":
                    if data:
                        self.values.update(data)
                    v = self.values
                    log.append(f"{et} S {v['flow']} {v['res']} {v['pressure']} {v['air']} {v['batt']}")
                elif kind == "EV":
                    log.append(f"{et} EV {data}")
                elif kind == "IN":
                    bit, val = data
                    if val:
                        self.raw |= 1 << bit
                    else:
                        self.raw &= ~(1 << bit)
                    log.append(f"{et} IN {bit} {val}")
                    if pol.irq:
                        pol.edge(et)
                elif kind == "STAMP":
                    log.append(f"{et} STAMP")
                elif kind == "END":
                    log.append(f"{et} END")
            if t > end:
                break
            self.now = t
            pol.step(t)
            t += period
        return log


# ---- the firmware policy (reference, mutants, alternatives, silent) -----------------------------
LOOP_ALT = {"poll_5ms": 5_000, "irq_edges": 5_000, "loop_800ms": 800_000,
            "poll_120ms": 120_000}


class Policy:
    def __init__(self, sim, level, name):
        self.sim, self.level = sim, level
        m = set() if name in ("reference",) else {name}
        self.m, self.name = m, name
        self.silent = "silent" in m
        self.level2 = level == 2
        self.raw_poll = name == "raw_poll"       # full-table encoder raw, polled
        self.raw_irq = name == "raw_irq"         # full-table encoder raw, on edges
        self.edge_a = name == "edge_a_rising"    # rising edge of A only, B as direction (raw)
        self.key_irq = name == "key_edge_nodeb"  # keys raw in the edge callback
        self.key_poll = name == "key_poll_nodeb"  # keys raw sampled at the 10 ms loop
        self.irq = name in ("irq_edges", "raw_irq", "edge_a_rising", "key_edge_nodeb")
        self.period = LOOP_ALT.get(name, LOOP)
        self.win = 50_000 if "debounce_50ms" in m else (5_000 if "debounce_5ms" in m else DEBOUNCE)
        self.lockout = "edge_lockout" in m
        self.full = "full_redraw" in m
        self.partial = "partial_writes" in m
        self.rate = RATE_INIT
        self.rate_step = STEP_LOW
        self.disp = [" " * COLUMNS, " " * COLUMNS]
        self.dab = Debounce(0, self.win)
        self.dsil = Debounce(0, self.win)
        self.dack = Debounce(0, self.win)
        self.dpush = Debounce(0, self.win)
        self.lock = {}                                # edge_lockout: channel -> until
        self.prev_ab_raw = 0
        self.prev_a_raw = 0
        self.prev_key_raw = 0
        # L2 state
        self.active = {c: False for c in CONDS}
        self.latch = {c: False for c in CONDS}
        self.pbad = {c: None for c in CONDS}
        self.psafe = {c: None for c in CONDS}
        self.suppress = {c: False for c in CONDS}
        self.mute_until = -1
        self.ack_quiet = False                         # ack_mutes: quiet until the next onset
        self.bz_on = 0
        self.bz_next = 0
        self.bz_top = None
        self.silence_dur = (1_800_000 if "silence_1800ms" in m else
                            500_000 if "silence_short" in m else SILENCE)
        # L1 state
        self.sticky = None
        self.detent_acc = 0
        self.status_flow0 = sim.plan["init"]["flow"]

    # -- helpers
    def edge(self, t):
        if self.silent:
            return
        if self.key_irq:
            self.process_key_edges(t)
        elif self.raw_irq:
            self.process_raw_ab(t)
        elif self.edge_a:
            self.process_edge_a(t)
        elif self.irq:
            self.process_inputs(t)

    def step(self, now):
        if self.silent:
            return
        self.process_inputs(now)
        p = self.sim.values
        if self.level2:
            self.step_l2(now, p)
        else:
            self.step_l1(now, p)

    def _debounced(self, ch, d, val, now):
        """One debounced channel step; returns (prev, new) on an accepted change else (None, None)."""
        if self.lockout:
            if ch in self.lock:
                if now >= self.lock[ch]:
                    del self.lock[ch]
                    if val != d.stable:
                        prev = d.stable
                        d.raw = d.stable = val
                        d.since = now
                        return prev, val
                return None, None
            elif val != d.stable:
                self.lock[ch] = now + d.window
            return None, None
        prev = d.stable
        changed = d.step(val, now)
        if changed and d.stable != prev:
            return prev, d.stable
        return None, None

    def process_inputs(self, now):
        raw = self.sim.raw
        # encoder
        if self.raw_poll:
            self.process_raw_ab(now)
        elif not (self.raw_irq or self.edge_a):
            ab = raw & 3
            prev, new = self._debounced("ab", self.dab, ab, now)
            if prev is not None:
                self.on_encoder_change(prev, new, now)
        # keys
        if self.key_poll:
            self.process_raw_keys(now)
        elif not self.key_irq:
            sil, ack, push = (raw >> 2) & 1, (raw >> 3) & 1, (raw >> 4) & 1
            for ch, d, val in (("sil", self.dsil, sil), ("ack", self.dack, ack),
                               ("push", self.dpush, push)):
                prev, new = self._debounced(ch, d, val, now)
                if prev is not None:
                    self.on_key(ch, prev, new, now)

    def process_raw_ab(self, now):
        val = self.sim.raw & 3
        prev = self.prev_ab_raw
        if val != prev:
            self.prev_ab_raw = val
            self.on_encoder_change(prev, val, now)

    def process_edge_a(self, now):
        val = self.sim.raw & 3
        a, b = val & 1, (val >> 1) & 1
        if self.prev_a_raw == 0 and a == 1:
            self.apply_count(1 if b else -1, now)
        self.prev_a_raw = a

    def process_key_edges(self, now):
        cur = (self.sim.raw >> 2) & 7
        prev = self.prev_key_raw
        for i, name in ((0, "sil"), (1, "ack"), (2, "push")):
            if not ((prev >> i) & 1) and ((cur >> i) & 1):
                self.on_key(name, 0, 1, now)
        self.prev_key_raw = cur

    def process_raw_keys(self, now):
        self.process_key_edges(now)

    def on_encoder_change(self, prev, val, now):
        if prev == val:
            return
        delta = decode_step(prev, val)
        if delta == 0:
            return
        if "decode_half" in self.m and not ((prev ^ val) & 1):
            return
        self.apply_count(delta, now)

    def apply_count(self, delta, now):
        m = self.m
        if delta == 0:
            return
        if "decode_reversed" in m:
            delta = -delta
        if "decode_detent_only" in m:
            self.detent_acc += delta
            if abs(self.detent_acc) < 4:
                return
            sign = 1 if self.detent_acc > 0 else -1
            self.detent_acc -= 4 * sign
            delta = sign
        if "ignores_turn_in_alarm" in m and self.alarm_shown():
            return
        step = 4 if "rate_step_4" in m else self.rate_step
        self.rate = max(RATE_MIN, min(RATE_MAX, self.rate + delta * step))

    def on_key(self, name, prev, val, now):
        m = self.m
        if name == "push":
            if prev == 0 and val == 1 and "push_ignored" not in m:
                self.rate_step = STEP_HIGH if self.rate_step == STEP_LOW else STEP_LOW
        elif name == "sil" and self.level2:
            if prev == 0 and val == 1 and not "silence_ignored" in m:
                if self.annunciated_any() or "silence_when_quiet" in m:
                    self.mute_until = (10 ** 12 if "silence_never_resounds" in m
                                       else now + self.silence_dur)
        elif name == "ack" and self.level2:
            if prev == 0 and val == 1:
                if "ack_ignored" in m or "latch_never_cleared" in m:
                    return
                self.ack_quiet = "ack_mutes" in m
                if "ack_ends_silence" in m:
                    self.mute_until = -1
                for c in CONDS:
                    self.latch[c] = False
                    if "ack_drops_active" in m and self.active[c]:
                        self.active[c] = False
                        self.suppress[c] = True

    def annunciated(self):
        m = self.m
        return [((self.active[c] or self.latch[c]) and
                 not ("alarm_only_occlusion" in m and c != "OCCL")) for c in CONDS]

    def annunciated_any(self):
        return any(self.annunciated())

    def alarm_shown(self):
        if self.level2:
            return self.annunciated_any()
        return any(alarm_raw(c, self.sim.values) for c in CONDS)

    def top_index(self, flags):
        if "priority_lowest" in self.m:
            best, br = -1, 99
            for i, c in enumerate(CONDS):
                if flags[i]:
                    if RANK[PRIO[c]] < br:
                        br, best = RANK[PRIO[c]], i
            return best
        return priority_idx(flags)

    # -- level 1: read the knob, show the state
    def step_l1(self, now, p):
        flags = [alarm_raw(c, p) for c in CONDS]
        idx = self.top_index(flags)
        m = self.m
        if "alarm_none" in m:
            idx = -1
        if "alarm_sticky" in m:
            if idx >= 0:
                self.sticky = idx
            elif self.sticky is not None:
                idx = self.sticky
        if "alarm_name_swap" in m and idx >= 0 and CONDS[idx] == "AIR":
            idx = CONDS.index("OCCL")
        self.emit(now, p, idx)

    # -- level 2: alarms that behave
    def step_l2(self, now, p):
        m = self.m
        min_dur = 0 if "no_min_duration" in m else (20_000 if "min_duration_20" in m else MIN_DUR)
        for c in CONDS:
            v = p[FIELD[c]]
            if "threshold_at_clear" in m:
                bad = v <= CLEAR[c] if DIRN[c] == "low" else v >= CLEAR[c]
                safe = (v >= CLEAR[c]) if DIRN[c] == "low" else (v <= CLEAR[c])
            else:
                bad = v <= TRIP[c] if DIRN[c] == "low" else v >= TRIP[c]
                safe = v >= CLEAR[c] if DIRN[c] == "low" else v <= CLEAR[c]
            if "no_hysteresis" in m:
                safe = not bad
            if "ack_drops_active" in m and self.suppress[c] and not bad:
                self.suppress[c] = False
            if self.suppress[c]:
                continue
            if not self.active[c]:
                if bad:
                    if self.pbad[c] is None:
                        self.pbad[c] = now
                    if now - self.pbad[c] >= min_dur:
                        self.active[c] = True
                        self.latch[c] = True
                        self.ack_quiet = False
                        self.pbad[c] = self.psafe[c] = None
                else:
                    self.pbad[c] = None
                    self.psafe[c] = None
            else:
                if safe:
                    if self.psafe[c] is None:
                        self.psafe[c] = now
                    if now - self.psafe[c] >= min_dur:
                        self.active[c] = False
                        self.pbad[c] = self.psafe[c] = None
                        if "no_latch" in m:
                            self.latch[c] = False
                else:
                    self.psafe[c] = None
        flags = self.annunciated()
        idx = self.top_index(flags)
        if "alarm_none" in m:
            idx_disp = -1
        else:
            idx_disp = idx
        if "silence_hides_alarm" in m and now < self.mute_until:
            idx_disp = -1
        # buzzer and lamp
        sound = idx >= 0 and now >= self.mute_until
        if idx < 0:
            self.bz_on = 0
            self.bz_next = 0
            self.bz_top = None
        elif now < self.mute_until:
            self.bz_on = 0
            self.bz_next = 0
            self.bz_top = None
        else:
            top = CONDS[idx]
            half = 100_000 if "buzzer_same_period" in m else BUZZ_HALF[PRIO[top]]
            if self.bz_top != top or self.bz_next == 0:
                self.bz_top = top
                self.bz_on = 1
                self.bz_next = now + half
            elif now >= self.bz_next:
                if "buzzer_steady" not in m:
                    self.bz_on = 1 - self.bz_on
                self.bz_next += half
                if self.bz_next <= now:
                    self.bz_next = now + half
        if "buzzer_never" in m or self.ack_quiet:
            self.bz_on = 0
        self.emit(now, p, idx_disp, bz=self.bz_on, ann=any(flags), lamp_idx=idx)

    def emit(self, now, p, idx, bz=None, ann=False, lamp_idx=None):
        m = self.m
        flow = self.status_flow0 if "flow_stuck" in m else p["flow"]
        r0 = row0(self.rate, flow, self.rate_step)
        if "rate_zero" in m:
            r0 = row0(0, flow, self.rate_step)
        r1 = row1(idx)
        if self.level2:
            if "lamp_never" in m:
                lamp = 0
            elif "lamp_follows_buzzer" in m:
                lamp = 1 if bz else 0
            else:
                lamp = 1 if ann else 0
            self.sim.set_buzzer(bz)
            self.sim.set_lamp(lamp)
        old = self.disp
        changed = (r0 != old[0], r1 != old[1])
        if not any(changed):
            return
        for row, new in ((0, r0), (1, r1)):
            if not (changed[row] or self.full):
                continue
            ou = old[row]
            if self.partial:
                spans, i = [], 0
                while i < COLUMNS:
                    if new[i] != ou[i]:
                        j = i
                        while j < COLUMNS and new[j] != ou[j]:
                            j += 1
                        spans.append((i, new[i:j]))
                        i = j
                    else:
                        i += 1
                for col, s in spans:
                    self.sim.display_write(row, col, s)
            else:
                self.sim.display_write(row, 0, new)
            self.disp[row] = new


# ---- the validator -----------------------------------------------------------------------------
CHECKS1 = ("encoder", "step", "status", "alarm", "priority", "run-completes")
CHECKS2 = ("encoder", "step", "status", "onset", "priority", "hysteresis", "spike", "latch", "ack",
           "silence", "resound", "buzzer", "lamp", "run-completes")
WEIGHT = {"build": 1, "host-tests": 1,
          "encoder": 3, "step": 3, "status": 2, "alarm": 3, "priority": 2, "run-completes": 1,
          "onset": 3, "hysteresis": 3, "spike": 2, "latch": 3, "ack": 3, "silence": 3,
          "resound": 2, "buzzer": 2, "lamp": 1}


class Judge:
    def __init__(self):
        self.why, self.seen, self.meas = {}, Counter(), {}

    def bad(self, check, t, text):
        self.why.setdefault(check, f"t={t} {text}")

    def m(self, name, v):
        if v > self.meas.get(name, -1):
            self.meas[name] = v


def parse(lines, plan):
    """Parse the model's log. Raises Void when a trusted line is missing."""
    S, D, BZ, LAMP = [], [], [], []
    stamps, ended, n_in, evs = 0, False, 0, Counter()
    for line in lines:
        w = line.split()
        if len(w) < 2:
            continue
        t, kind = int(w[0]), w[1]
        if kind == "S":
            S.append((t, (int(w[2]), int(w[3]), int(w[4]), int(w[5]), int(w[6]))))
        elif kind == "D":
            parts = line.split(" ", 5)
            D.append((t, int(parts[2]), int(parts[3]), parts[5]))
        elif kind == "BZ":
            BZ.append((t, int(w[2])))
        elif kind == "LAMP":
            LAMP.append((t, int(w[2])))
        elif kind == "EV":
            if w[2] == "turn":
                evs[("turn", int(w[3]), int(w[4]))] += 1
            elif w[2] == "key":
                evs[("key", w[3], int(w[4]))] += 1
        elif kind == "IN":
            n_in += 1
        elif kind == "STAMP":
            stamps += 1
        elif kind == "END":
            ended = True
    if not ended or stamps < plan["end"] // STAMP:
        raise Void("no END or stamps missing")
    if n_in != len(plan["edges"]):
        raise Void("input edges missing")
    if not S or S[0][0] != 0 or len(S) < len(plan["changes"]) + 1:
        raise Void("pump state lines missing")
    want = Counter()
    for tu in plan["turns"]:
        want[("turn", tu["dir"], tu["counts"])] += 1
    for k in plan["keys"]:
        want[("key", k["name"], k["release"] - k["press"])] += 1
    if any(evs[k] < v for k, v in want.items()):
        raise Void("an operator event line is missing")
    return S, D, BZ, LAMP


def _intervals(S, end, cond, mode):
    """Intervals [on, off) where cond is raw-bad (mode 'raw') or qualified active (mode 'active')."""
    segs = []
    for i, (t, v) in enumerate(S):
        t1 = S[i + 1][0] if i + 1 < len(S) else end
        if t1 > t:
            segs.append((t, t1, v))
    idx = {"flow": 0, "res": 1, "pressure": 2, "air": 3, "batt": 4}[FIELD[cond]]
    out = []
    if mode == "raw":
        for t0, t1, v in segs:
            val = v[idx]
            bad = val <= TRIP[cond] if DIRN[cond] == "low" else val >= TRIP[cond]
            if bad:
                if out and out[-1][1] == t0:
                    out[-1] = (out[-1][0], t1)
                else:
                    out.append((t0, t1))
        return out
    active, pbad, psafe, on = False, None, None, None
    for t0, t1, v in segs:
        val = v[idx]
        bad = val <= TRIP[cond] if DIRN[cond] == "low" else val >= TRIP[cond]
        safe = val >= CLEAR[cond] if DIRN[cond] == "low" else val <= CLEAR[cond]
        if not active:
            if bad:
                if pbad is None:
                    pbad = t0
                if t0 + MIN_DUR <= t1 or t1 - pbad >= MIN_DUR:
                    pass
                if max(t0, pbad + MIN_DUR) < t1:
                    active, on = True, pbad + MIN_DUR
                    pbad = psafe = None
            else:
                pbad = psafe = None
        if active:
            if safe:
                if psafe is None:
                    psafe = t0
                if max(t0, psafe + MIN_DUR) < t1:
                    off = psafe + MIN_DUR
                    out.append((on, off))
                    active, on, pbad, psafe = False, None, None, None
            else:
                psafe = None
    if active and on is not None:
        out.append((on, end))
    return out


def _at(intervals, t):
    for a, b in intervals:
        if a <= t < b:
            return True
    return False


def _union_at(conds_intervals, t):
    return any(_at(iv, t) for iv in conds_intervals)


def _highest(flags):
    return priority_idx(flags)


def _annunciated_intervals(S, end, plan, rules):
    """Per condition, the intervals during which it is annunciated (active or latched) under the
    reference rules, with acknowledges at their physical press time."""
    active = [_intervals(S, end, c, "active") for c in CONDS]
    acks = sorted(k["press"] for k in plan["keys"] if k["name"] == "ack")
    out = {}
    for ci, c in enumerate(CONDS):
        pts = []
        for a, b in active[ci]:
            pts.append((a, 1, "on"))
            pts.append((b, 0, "off"))
        for a in acks:
            pts.append((a, 2, "ack"))
        pts.sort(key=lambda x: (x[0], x[1]))
        act = lat = False
        cur = None
        ivs = []
        for t, _, kind in pts:
            was = act or lat
            if kind == "on":
                act = lat = True
            elif kind == "off":
                act = False
            else:
                lat = False
            now = act or lat
            if now != was:
                if now:
                    cur = t
                else:
                    if cur is not None and t > cur:
                        ivs.append((cur, t))
                    cur = None
        if cur is not None and cur < end:
            ivs.append((cur, end))
        out[c] = ivs
    return out


def evaluate(lines, plan):
    """{check: None or reason}, measured values, verdict. From the model's log and plan alone."""
    S, D, BZ, LAMP = parse(lines, plan)
    level, end = plan["level"], plan["end"]
    checks = CHECKS1 if level == 1 else CHECKS2
    j = Judge()
    bad, seen, meas = j.bad, j.seen, j.meas

    # display state timelines: alarm line (row 1) and row 0, from write records
    row = [" " * COLUMNS, " " * COLUMNS]
    alarm_ch, row0_ch = [], []
    last_a, last_r = None, None
    for t, r, col, text in D:
        if 0 <= r < 2 and 0 <= col <= COLUMNS:
            cur = row[r]
            n = min(len(text), max(0, COLUMNS - col))
            row[r] = cur[:col] + text[:n] + cur[col + n:]
            if r == 1:
                val = row[1].rstrip()
                if val != last_a:
                    alarm_ch.append((t, val))
                    last_a = val
            else:
                val = row[0]
                if val != last_r:
                    row0_ch.append((t, val))
                    last_r = val

    def alarm_at(t):
        i = bisect.bisect_right(alarm_ch, (t, "\xff")) - 1
        s = alarm_ch[i][1] if i >= 0 else ""
        return parse_alarm(s) if s else s

    def row0_at(t):
        i = bisect.bisect_right(row0_ch, (t, "\xff")) - 1
        return row0_ch[i][1] if i >= 0 else ""

    def rate_flow_at(t):
        s = row0_at(t)
        m = ROW0_RE.match(s.rstrip())
        return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else (None, None, None)

    def bz_at(t):
        i = bisect.bisect_right(BZ, (t, 9)) - 1
        return BZ[i][1] if i >= 0 else 0

    def sounding_at(t, half):
        """On, or in the off half of the pattern: an ON edge follows within a half-period and 25 %.
        (An edge before t does not count: it can be the OFF edge of a wrong mute.)"""
        return bz_at(t) == 1 or any(v == 1 and t < x <= t + half * 5 // 4 for x, v in BZ)

    def lamp_at(t):
        i = bisect.bisect_right(LAMP, (t, 9)) - 1
        return LAMP[i][1] if i >= 0 else 0

    def alarm_changes_in(t0, t1):
        return [(t, v) for t, v in alarm_ch if t0 < t <= t1]

    # ---- run-completes: the model's own lines already parsed; no firmware duty
    # ---- encoder, step (push switch) and status
    pushes = sorted((k for k in plan["keys"] if k["name"] == "push"), key=lambda k: k["press"])
    exp_step = STEP_LOW
    for kp in pushes:
        exp_step = STEP_HIGH if exp_step == STEP_LOW else STEP_LOW
        tq = kp["press"] + REACT
        if tq < end:
            rate, flow, step = rate_flow_at(tq)
            if step != exp_step:
                bad("step", tq, f"step {step}, expected {exp_step} after push press")
            else:
                seen["step"] += 1
                for tt, txt in row0_ch:
                    if tt >= kp["press"] and f"S={exp_step:2d}" in txt:
                        meas["step"] = max(meas.get("step", 0), tt - kp["press"])
                        break
    if seen["step"] < len(pushes):
        bad("step", end, f"only {seen['step']} of {len(pushes)} push presses judged")

    exp_rate = RATE_INIT
    step_at_turn = STEP_LOW
    pi = 0
    rt = sorted(plan["turns"], key=lambda x: x["first"])
    for k, tu in enumerate(rt):
        while pi < len(pushes) and pushes[pi]["press"] < tu["first"]:
            step_at_turn = STEP_HIGH if step_at_turn == STEP_LOW else STEP_LOW
            pi += 1
        exp_rate = max(RATE_MIN, min(RATE_MAX,
                       exp_rate + tu["dir"] * tu["counts"] * step_at_turn))
        tq = tu["last_gross"] + REACT
        if k + 1 < len(rt) and tq >= rt[k + 1]["first"]:
            tq = rt[k + 1]["first"] - 10_000
        rate, flow, step = rate_flow_at(tq)
        if rate != exp_rate:
            bad("encoder", tq, f"rate {rate}, expected {exp_rate}")
        elif step != step_at_turn:
            bad("step", tq, f"step {step}, expected {step_at_turn} at turn settle")
        else:
            seen["encoder"] += 1
            for tt, txt in row0_ch:
                if tt >= tu["first"] and f"RATE={exp_rate:3d} FLOW=" in txt:
                    meas["turn"] = max(meas.get("turn", 0), tt - tu["last_gross"])
                    break
    # a turn during an alarm leaves the alarm line as it was just before the turn
    if level == 2:
        for tu in rt:
            if tu["first"] > plan["keys"][0]["press"]:
                pass
        # handled by alarm/onset checks; the rule is also that the rate moved (above)

    # true flow timeline from the log
    flow_changes = []
    prev = S[0][1][0]
    for t, v in S:
        if v[0] != prev:
            flow_changes.append((t, v[0]))
            prev = v[0]
    for tc, fv in flow_changes:
        tq = tc + REACT
        if tq < end:
            _, flow, _step = rate_flow_at(tq)
            if flow != fv:
                bad("status", tq, f"flow {flow}, expected {fv}")
            else:
                seen["status"] += 1
                for tt, txt in row0_ch:
                    if tt >= tc and f"FLOW={fv:3d}" in txt:
                        meas["status"] = max(meas.get("status", 0), tt - tc)
                        break

    # ---- alarm conditions from the true pump states
    raw = [_intervals(S, end, c, "raw") for c in CONDS]
    act = [_intervals(S, end, c, "active") for c in CONDS]
    keys = plan["keys"]
    acks = [k["press"] for k in keys if k["name"] == "ack"]
    sil_presses = [k["press"] for k in keys if k["name"] == "silence"]

    if level == 1:
        # alarm: every condition shown alone within REACT of crossing; clears when none hold
        for ci, c in enumerate(CONDS):
            others = [iv for cj in CONDS if cj != c for iv in raw[CONDS.index(cj)]]
            for a, b in raw[ci]:
                # subtract the union of other raw intervals from [a,b]
                cuts = sorted((max(a, x), min(b, y)) for x, y in others if x < b and y > a)
                segs, cur = [], a
                for x, y in cuts:
                    if x > cur:
                        segs.append((cur, x))
                    cur = max(cur, y)
                if cur < b:
                    segs.append((cur, b))
                for t0, t1 in segs:
                    if t1 - t0 >= ALARM_LIMIT:
                        tq = t0 + ALARM_LIMIT
                        got = alarm_at(tq)
                        if got != ALARM_STR[c]:
                            bad("alarm", tq, f"{got}, expected {ALARM_STR[c]}")
                        else:
                            seen["alarm"] += 1
                            if alarm_at(t0) == ALARM_STR[c]:
                                meas["alarm"] = max(meas.get("alarm", 0), 0)
                            else:
                                for tt, vv in alarm_ch:
                                    if tt >= t0 and parse_alarm(vv) == ALARM_STR[c]:
                                        meas["alarm"] = max(meas.get("alarm", 0), tt - t0)
                                        break
                        break
                else:
                    continue
                break
        # clears: windows where nothing holds for at least REACT
        pts = sorted({0, end} | {x for iv in raw for a, b in iv for x in (a, b)})
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if b - a >= ALARM_LIMIT and not any(_at(iv, (a + b) // 2) for iv in raw):
                tq = a + ALARM_LIMIT
                if alarm_at(tq) != ALARM_NONE:
                    bad("alarm", tq, f"{alarm_at(tq)} shown with no condition")
                else:
                    seen["alarm_clear"] = seen.get("alarm_clear", 0) + 1
        # priority: windows where two or more hold
        pts = sorted({0, end} | {x for iv in raw for a, b in iv for x in (a, b)})
        for i in range(len(pts) - 1):
            a, b = pts[i], pts[i + 1]
            if b - a < ALARM_LIMIT:
                continue
            mid = (a + b) // 2
            flags = [_at(iv, mid) for iv in raw]
            if sum(flags) >= 2:
                tq = a + ALARM_LIMIT
                want = ALARM_STR[CONDS[_highest(flags)]]
                got = alarm_at(tq)
                if got != want:
                    bad("priority", tq, f"{got}, expected {want}")
                else:
                    seen["priority"] += 1
        if seen.get("alarm_clear", 0) < 2:
            bad("alarm", end, "no clear window judged")
        if seen["alarm"] < 4:
            bad("alarm", end, f"only {seen['alarm']} of 4 single conditions shown")
        if seen["priority"] < 2:
            bad("priority", end, f"only {seen['priority']} of 2 overlaps judged")
        result = {c: j.why.get(c) for c in checks}
        return result, meas, "fail" if any(result.values()) else "pass"

    # ---- level 2
    ann = _annunciated_intervals(S, end, plan, None)

    def expected_at(t):
        flags = [_at(ann[c], t) for c in CONDS]
        idx = _highest(flags)
        return ALARM_NONE if idx < 0 else ALARM_STR[CONDS[idx]], idx >= 0

    def half_at(t):
        idx = _highest([_at(ann[c], t) for c in CONDS])
        return BUZZ_HALF[PRIO[CONDS[idx]]] if idx >= 0 else 0

    # only a press that finds something annunciated silences; the quiet one mutes nothing
    sil_presses = [sp for sp in sil_presses if expected_at(sp)[1]]

    # onset: each condition's first qualified onset, shown and sounded within ALARM_LIMIT of the
    # raw trip crossing that started it
    for ci, c in enumerate(CONDS):
        if not act[ci]:
            bad("onset", end, f"{c} never active")
            continue
        on_t = act[ci][0][0]
        # the raw crossing that led to it: latest raw start at or before on_t - MIN_DUR
        trip_t = max((a for a, b in raw[ci] if a <= on_t - MIN_DUR + 1), default=on_t - MIN_DUR)
        limit = trip_t + ALARM_LIMIT
        want, _ = expected_at(on_t + 1)
        got = None
        for t, v in alarm_ch:
            if on_t <= t <= limit:
                got = parse_alarm(v)
                break
        if got is None:
            got = alarm_at(limit)
        if got != want:
            bad("onset", limit, f"{got}, expected {want} at {c} onset")
        else:
            seen["onset"] += 1
            for tt, vv in alarm_ch:
                if tt >= trip_t and parse_alarm(vv) == want:
                    meas["alarm"] = max(meas.get("alarm", 0), tt - trip_t)
                    break
        # buzzer on within the limit
        on_bz = any(v == 1 for t, v in BZ if trip_t <= t <= limit) or bz_at(limit) == 1
        for tt, v in BZ:
            if tt >= trip_t and v == 1:
                meas["buzzer_on"] = max(meas.get("buzzer_on", 0), tt - trip_t)
                break
        # silenced at this onset? none of the onsets below is inside a silence press window
        muted = any(sp <= limit <= sp + SILENCE_MIN for sp in sil_presses)
        if not on_bz and not muted:
            bad("onset", limit, f"buzzer not on within {ALARM_LIMIT} us of {c} crossing")
    if seen["onset"] < 4:
        bad("onset", end, f"only {seen['onset']} of 4 onsets judged")

    # priority: overlap windows where 3 or more / 2 annunciated with different priority
    marks = sorted({0, end} | {x for c in CONDS for iv in ann[c] for x in iv} | set(acks))
    for i in range(len(marks) - 1):
        a, b = marks[i], marks[i + 1]
        if b - a < ALARM_LIMIT + 200_000:
            continue
        mid = a + (b - a) // 2
        flags = [_at(ann[c], mid) for c in CONDS]
        if sum(flags) >= 2 and len({PRIO[c] for c, f in zip(CONDS, flags) if f}) >= 2:
            tq = a + (REACT if a in acks else ALARM_LIMIT)
            want, _ = expected_at(tq)
            got = alarm_at(tq)
            if got != want:
                bad("priority", tq, f"{got}, expected {want}")
            else:
                seen["priority"] += 1
    if seen["priority"] < 2:
        bad("priority", end, f"only {seen['priority']} priority instants judged")

    # hysteresis: hover-off windows show no alarm; hover-on windows show the condition throughout
    for h in plan["hovers"]:
        c, a, b = h["cond"], h["start"], h["end"]
        if h["mode"] == "off":
            # quiet window: no alarm line change to anything but NONE
            for t, v in alarm_changes_in(a, b + REACT):
                if v != ALARM_NONE and t <= b + REACT:
                    pass
            for tq in (a + REACT, b):
                if tq > b:
                    continue
                got = alarm_at(min(tq, b))
                if got != ALARM_NONE:
                    bad("hysteresis", tq, f"{got} during hover-off of {c}")
            if alarm_at(b + REACT) != ALARM_NONE:
                bad("hysteresis", b + REACT, f"{alarm_at(b + REACT)} after hover-off of {c}")
            else:
                seen["hysteresis"] += 1
        else:
            want = ALARM_STR[c]
            tq = a + 40_000
            ok = True
            while tq <= b:
                if alarm_at(tq) != want:
                    bad("hysteresis", tq, f"{alarm_at(tq)}, expected {want} during hover-on of {c}")
                    ok = False
                    break
                tq += 20_000
            if ok:
                for t, v in alarm_changes_in(a + 20_000, b):
                    if v != want:
                        bad("hysteresis", t, f"{v}, expected {want} during hover-on of {c}")
                        ok = False
                        break
            if ok:
                seen["hysteresis"] += 1
    if seen["hysteresis"] < 8:
        bad("hysteresis", end, f"only {seen['hysteresis']} of 8 hovers judged")

    # spike: no alarm in the quiet region around each spike (spike start .. end + 1 s)
    last_spike_end = max(sp["end"] for sp in plan["spikes"])
    for sp in plan["spikes"]:
        t0, t1 = sp["start"], sp["end"] + 1_000_000
        got_any = False
        for tq in range(t0, min(t1, last_spike_end + 1_000_000), 20_000):
            if alarm_at(tq) != ALARM_NONE:
                bad("spike", tq, f"{alarm_at(tq)} after a {sp['end'] - sp['start']} us spike of {sp['cond']}")
                got_any = True
                break
        if not got_any:
            seen["spike"] += 1
    if seen["spike"] < 4:
        bad("spike", end, f"only {seen['spike']} of 4 spikes judged")

    # latch: occlusion clears before its acknowledge in block A; still shown and sounding
    occ_r = raw[CONDS.index("OCCL")]
    occ_a = act[CONDS.index("OCCL")]
    # block A: first occlusion active interval, clears before first ack
    if occ_a:
        a_on, a_off = occ_a[0]
        ack1 = acks[0]
        tq = a_off + REACT
        if tq < ack1:
            if alarm_at(tq) != ALARM_STR["OCCL"]:
                bad("latch", tq, f"{alarm_at(tq)} after occlusion cleared, expected latched OCCLUSION")
            elif not sounding_at(tq, half_at(tq)) and not any(sp <= tq < sp + SILENCE for sp in sil_presses):
                bad("latch", tq, "buzzer silent while a latched alarm is held")
            else:
                seen["latch"] += 1
        tq2 = ack1 + REACT
        if alarm_at(tq2) != ALARM_NONE:
            bad("latch", tq2, f"{alarm_at(tq2)} after acknowledge of a cleared alarm")
    else:
        bad("latch", end, "no occlusion episode")
    if seen["latch"] < 1:
        bad("latch", end, "latch episode not judged")

    # ack: at each acknowledge, after REACT the expected annunciated set holds.
    for ka in keys:
        if ka["name"] != "ack":
            continue
        tq = ka["press"] + REACT
        if tq >= end:
            continue
        want, anyalarm = expected_at(tq)
        got = alarm_at(tq)
        if got != want:
            bad("ack", tq, f"{got}, expected {want} after acknowledge")
        else:
            seen["ack"] += 1
            if alarm_at(ka["press"]) != want:
                for tt, vv in alarm_ch:
                    if tt >= ka["press"] and parse_alarm(vv) == want:
                        meas["ack"] = max(meas.get("ack", 0), tt - ka["press"])
                        break
        if anyalarm:
            if not sounding_at(tq, half_at(tq)) and not any(sp <= tq < sp + SILENCE for sp in sil_presses):
                bad("ack", tq, "buzzer off after an acknowledge that leaves an active alarm")
        elif bz_at(tq) != 0:
            bad("ack", tq, "buzzer on after the last alarm was acknowledged")
    if seen["ack"] < 4:
        bad("ack", end, f"only {seen['ack']} of 4 acknowledges judged")

    # silence and resound: the silence press in block B while AIR persists
    for sp in sil_presses:
        t_mute = sp + REACT
        if t_mute >= end:
            continue
        # only the press that finds an alarm
        if alarm_at(sp) == ALARM_NONE:
            continue
        if any(v == 1 for t, v in BZ if sp < t <= t_mute):
            pass
        if bz_at(sp) == 1:
            for tt, v in BZ:
                if tt >= sp and v == 0:
                    meas["silence_on"] = max(meas.get("silence_on", 0), tt - sp)
                    break
        if bz_at(sp + 1_400_000) != 0:
            bad("silence", sp + 1_400_000, "buzzer sounded inside the silence time")
        else:
            for t, v in BZ:
                if sp + REACT < t <= sp + SILENCE_MIN and v == 1:
                    bad("silence", t, "buzzer on while silenced")
                    break
            else:
                seen["silence"] += 1
        # display and lamp keep the alarm while silenced
        want = expected_at(sp + 1_400_000)[0]
        if alarm_at(sp + 1_400_000) != want:
            bad("silence", sp + 1_400_000, f"display {alarm_at(sp + 1_400_000)} while silenced")
        elif lamp_at(sp + 1_400_000) != 1:
            bad("silence", sp + 1_400_000, "lamp off while silenced")
        # resound by SILENCE_MAX if the alarm persists
        if _at(ann["AIR"], sp + SILENCE_MAX):
            on = [t for t, v in BZ if sp + SILENCE_MIN <= t <= sp + SILENCE_MAX and v == 1]
            if not on:
                bad("resound", sp + SILENCE_MAX, "buzzer did not sound again after the silence")
            else:
                seen["resound"] += 1
                meas["resound"] = max(meas.get("resound", 0), on[0] - sp)
    if seen["silence"] < 1:
        bad("silence", end, "the silence press was not judged")
    if seen["resound"] < 1:
        bad("resound", end, "silence expiry not judged")

    # buzzer pattern per priority in constant-priority non-silenced sounding stretches
    for c in CONDS:
        ivs = ann[c]
        for a, b in ivs:
            # stretch where c is the highest annunciated and not silenced
            marks2 = sorted({a, b} | {x for cj in CONDS for u, v in ann[cj] for x in (u, v) if a < x < b}
                            | {sp for sp in sil_presses if a < sp < b})
            for i in range(len(marks2) - 1):
                u, v = marks2[i], marks2[i + 1]
                mid = (u + v) // 2
                flags = [_at(ann[cj], mid) for cj in CONDS]
                if _highest(flags) != CONDS.index(c):
                    continue
                if any(sp <= mid < sp + SILENCE for sp in sil_presses):
                    continue
                if v - u < PATTERN_EDGE * 2:
                    continue
                lo, hi = u + PATTERN_EDGE, v - PATTERN_EDGE
                edges = [t for t, val in BZ if lo < t < hi]
                if not edges:
                    continue
                half = BUZZ_HALF[PRIO[c]]
                ok = True
                for t, val in BZ:
                    if u <= t < v and not (lo < t < hi) and t < u + PATTERN_EDGE:
                        pass
                # edge spacing and the level at the sampled edges
                allb = BZ
                for x, y in zip(edges, edges[1:]):
                    meas["buzzer"] = max(meas.get("buzzer", 0), abs(y - x - half) / half * 100)  # per cent
                    if not (half * 0.75 <= y - x <= half * 1.25):
                        bad("buzzer", y, f"{y - x} us between edges, {PRIO[c]} is {half}")
                        ok = False
                        break
                # the buzzer must actually toggle in the stretch, not stay on
                if len(edges) < 2:
                    bad("buzzer", hi, f"fewer than 2 edges in a {PRIO[c]} sounding stretch")
                    ok = False
                if ok:
                    seen["buzzer"] += 1
    for p, need in (("H", 1), ("M", 1), ("L", 1)):
        pass
    if seen["buzzer"] < 4:
        bad("buzzer", end, f"only {seen['buzzer']} of 4 priority stretches judged")

    # lamp: on while any alarm is annunciated including latched and silenced, off when none
    for c in CONDS:
        for a, b in ann[c]:
            tq = a + REACT
            if tq < b and alarm_at(tq) != ALARM_NONE:
                if lamp_at(tq) != 1:
                    bad("lamp", tq, "lamp off while an alarm is annunciated")
                else:
                    seen["lamp"] += 1
            tb = b + REACT
            if tb < end and alarm_at(tb) == ALARM_NONE:
                if lamp_at(tb) != 0:
                    bad("lamp", tb, "lamp on with no alarm")
                else:
                    seen["lamp"] += 1
    if seen["lamp"] < 3:
        bad("lamp", end, f"only {seen['lamp']} lamp instants judged")

    result = {c: j.why.get(c) for c in checks}
    return result, meas, "fail" if any(result.values()) else "pass"


# ---- the study ----------------------------------------------------------------------------------
ALT_COMMON = ("poll_5ms", "full_redraw", "debounce_50ms", "irq_edges", "partial_writes",
              "edge_lockout", "raw_poll", "raw_irq", "debounce_5ms")
MUTANTS1 = {
    "decode_reversed": "encoder", "decode_half": "encoder", "decode_detent_only": "encoder",
    "edge_a_rising": "encoder", "poll_120ms": "encoder", "rate_step_4": "encoder",
    "ignores_turn_in_alarm": "encoder", "rate_zero": "encoder",
    "push_ignored": "step", "key_edge_nodeb": "step", "key_poll_nodeb": "step",
    "loop_800ms": "encoder", "flow_stuck": "status",
    "alarm_none": "alarm", "alarm_sticky": "alarm", "alarm_name_swap": "alarm",
    "priority_lowest": "priority"}
MUTANTS2 = {
    "decode_reversed": "encoder", "decode_half": "encoder", "decode_detent_only": "encoder",
    "edge_a_rising": "encoder", "poll_120ms": "encoder", "rate_step_4": "encoder",
    "ignores_turn_in_alarm": "encoder", "rate_zero": "encoder",
    "push_ignored": "step", "key_edge_nodeb": "step", "key_poll_nodeb": "step",
    "flow_stuck": "status",
    "alarm_none": "onset", "no_hysteresis": "hysteresis", "threshold_at_clear": "hysteresis",
    "no_min_duration": "spike", "min_duration_20": "spike", "no_latch": "latch",
    "latch_never_cleared": "latch", "ack_ignored": "ack", "ack_drops_active": "ack",
    "priority_lowest": "priority", "silence_ignored": "silence",
    "silence_never_resounds": "resound", "silence_short": "silence",
    "silence_hides_alarm": "silence", "silence_when_quiet": "onset",
    "ack_ends_silence": "silence", "ack_mutes": "ack", "buzzer_never": "onset", "buzzer_steady": "buzzer",
    "buzzer_same_period": "buzzer", "lamp_never": "lamp", "lamp_follows_buzzer": "lamp",
    "loop_800ms": "onset"}
ALTS1 = ALT_COMMON
ALTS2 = ALT_COMMON + ("silence_1800ms",)


def fly(plan, name="reference"):
    return Sim(plan, name).run()


def variants(level):
    return ["reference", *(MUTANTS1 if level == 1 else MUTANTS2),
            *(ALTS1 if level == 1 else ALTS2), "silent"]


def facts(plan):
    c = Counter()
    c["turns"] = len(plan["turns"])
    c["turns cw"] = sum(t["dir"] > 0 for t in plan["turns"])
    c["turns ccw"] = sum(t["dir"] < 0 for t in plan["turns"])
    c["fast turns"] = sum(
        any(b - a == 100_000 for a, b in zip(t["gross"], t["gross"][1:])) for t in plan["turns"])
    c["spikes"] = len(plan["spikes"])
    c["hovers off"] = sum(h["mode"] == "off" for h in plan["hovers"])
    c["hovers on"] = sum(h["mode"] == "on" for h in plan["hovers"])
    c["keys ack"] = sum(k["name"] == "ack" for k in plan["keys"])
    c["keys silence"] = sum(k["name"] == "silence" for k in plan["keys"])
    c["keys push"] = sum(k["name"] == "push" for k in plan["keys"])
    c["push even extra closures"] = sum(
        k["name"] == "push" and k["extra_press"] % 2 == 0 for k in plan["keys"])
    c["push odd extra closures"] = sum(
        k["name"] == "push" and k["extra_press"] % 2 == 1 for k in plan["keys"])
    c["bounces"] = len(plan["edges"])
    c["fastest edge gap"] = min(
        (b - a for x in plan["turns"] for a, b in zip(x["gross"], x["gross"][1:])), default=0)
    # true qualified conditions from the plan's pump schedule, for the guarantees
    vals = dict(plan["init"])
    S = [(0, (vals["flow"], vals["res"], vals["pressure"], vals["air"], vals["batt"]))]
    for t, ch in plan["changes"]:
        vals.update(ch)
        S.append((t, (vals["flow"], vals["res"], vals["pressure"], vals["air"], vals["batt"])))
    end = plan["end"]
    act = [_intervals(S, end, c, "active") for c in CONDS]
    c["conditions raised"] = sum(bool(iv) for iv in act)
    acks = sorted(k["press"] for k in plan["keys"] if k["name"] == "ack")
    sil = [k["press"] for k in plan["keys"] if k["name"] == "silence"]
    c["clears before ack"] = sum(
        1 for iv in act for a, b in iv if not any(a <= x <= b for x in acks) and any(x > b for x in acks))
    c["silence runs out"] = sum(
        1 for sp in sil if any(a <= sp + SILENCE_MAX < b or (a < sp + SILENCE_MAX and b > sp + SILENCE_MAX)
                               for iv in act for a, b in iv) and
        any(a <= sp <= b for iv in act for a, b in iv))
    # connected stretches with two or more conditions active
    marks = sorted({0, end} | {x for iv in act for a, b in iv for x in (a, b)})
    ov, inside = 0, False
    for i in range(len(marks) - 1):
        mid = (marks[i] + marks[i + 1]) // 2
        if sum(_at(iv, mid) for iv in act) >= 2:
            if not inside:
                ov += 1
                inside = True
        else:
            inside = False
    c["overlaps"] = ov
    return c


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    keep = ("reference", *(ALTS1 if level == 1 else ALTS2))
    for name in variants(level):
        result, meas, verdict = evaluate(fly(plan, name), plan)
        out[name] = (tuple(c for c, why in result.items() if why),
                     result if name == "reference" and verdict != "pass" else None,
                     meas if name in keep else None)
    return level, seed, out, facts(plan)


LIMITS = (("alarm onset", ALARM_LIMIT), ("display/keys", REACT))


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
            if out["reference"][1]:
                print(f"REFERENCE FAILED seed {seed}: {({k: v for k, v in out['reference'][1].items() if v})}")
                break
        alts = ALTS1 if level == 1 else ALTS2
        LIM = (("alarm", "max", ALARM_LIMIT, "alarm shown, us from crossing"),
               ("buzzer_on", "max", ALARM_LIMIT, "buzzer on, us from crossing"),
               ("turn", "max", REACT, "turn shown, us from last gross edge"),
               ("step", "max", REACT, "step shown, us from push press"),
               ("status", "max", REACT, "flow shown, us from flow change"),
               ("ack", "max", REACT, "alarm after acknowledge, us"),
               ("silence_on", "max", REACT, "silence mutes, us from key press"),
               ("resound", "max", SILENCE_MAX, "buzzer returns, us from key press"))
        for key, sense, limit, text in LIM:
            for who, names in (("reference", ["reference"]), ("alternative", alts)):
                vals = [(o[n][2].get(key), n) for _, _, o, _ in results for n in names
                        if o[n][2] and key in o[n][2]]
                if vals:
                    v, n = max(vals)
                    print(f"  margin {text:40s} limit {limit:>8} {who:11s} {v:>8} "
                          f"margin {(limit - v) / limit:6.1%} {n}")
        mutants = MUTANTS1 if level == 1 else MUTANTS2
        caught = 0
        print("mutants: share caught, named check and its share, other checks with shares")
        for name, named in mutants.items():
            rows = [o[name][0] for _, _, o, _ in results]
            share = sum(map(bool, rows)) / len(rows)
            caught += share == 1.0
            c = Counter(x for f in rows for x in f)
            also = " ".join(f"{k}:{v / len(rows):.3f}" for k, v in sorted(c.items()) if k != named)
            print(f"  {name:22s} {share:.3f}  {named}:{c[named] / len(rows):.3f}  also {also or '-'}")
        alts = ALTS1 if level == 1 else ALTS2
        good = 0
        print("accepted alternatives: share of seeds that pass everything")
        for name in ("reference", *alts):
            rows = [o[name][0] for _, _, o, _ in results]
            share = sum(not f for f in rows) / len(rows)
            good += share == 1.0 and name != "reference"
            c = Counter(x for f in rows for x in f)
            print(f"  {name:22s} {share:.3f} {dict(c) if c else ''}")
        c = Counter(x for _, _, o, _ in results for x in o["silent"][0])
        print("  silent: " + " ".join(
            f"{k}={'FAIL' if c[k] == runs else 'pass' if not c[k] else f'{c[k] / runs:.3f}'}"
            for k in (CHECKS1 if level == 1 else CHECKS2)))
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