"""Host model of RailLock: interlocking of a small passing loop (spec: SPEC.md).

Standard library only.  The pure functions (`conflict`, `points_need`, `admits`, `aspect`) are
the ones the participant writes in C; `Plant` is the trusted yard (track circuits, point
machines with travel, signals, trains with length and speed), `Board` is the only surface the
firmware (`Fw`) sees, `Sim` is the bench, `evaluate` the judge from the model's log and the
plan alone.  `python yard.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import bisect
import dataclasses
import heapq
import math
import multiprocessing
import random
import sys
import time

# --- the yard (given by the statement) --------------------------------------------------------
SECTIONS = ("AW", "T1", "M", "L", "T2", "AE")
SEC_BIT = {s: 1 << i for i, s in enumerate(SECTIONS)}
POINTS = ("P1", "P2")
POINT_SECTION = {"P1": "T1", "P2": "T2"}
SIGNALS = ("SW", "SE", "M1", "L1", "M2", "L2")

ROUTE_SECTIONS = {
    1: ("T1", "M"), 2: ("T1", "L"), 3: ("T2", "M"), 4: ("T2", "L"),
    5: ("T1", "AW"), 6: ("T1", "AW"), 7: ("T2", "AE"), 8: ("T2", "AE"),
}
ROUTE_POINT = {1: ("P1", "normal"), 2: ("P1", "reverse"),
               3: ("P2", "normal"), 4: ("P2", "reverse"),
               5: ("P1", "normal"), 6: ("P1", "reverse"),
               7: ("P2", "normal"), 8: ("P2", "reverse")}
ROUTE_SIGNAL = {1: "SW", 2: "SW", 3: "SE", 4: "SE",
                5: "M1", 6: "L1", 7: "M2", 8: "L2"}
ROUTE_APPROACH = {1: "AW", 2: "AW", 3: "AE", 4: "AE",
                  5: "M", 6: "L", 7: "M", 8: "L"}
ROUTE_NAME = {1: "SW>M", 2: "SW>L", 3: "SE>M", 4: "SE>L",
              5: "M>W", 6: "L>W", 7: "M>E", 8: "L>E"}

# --- times and model constants ----------------------------------------------------------------
SCAN_MIN_MS = 5                 # statement: scan 5..20 ms or event driven
SCAN_MAX_MS = 20
SCAN_TOL_US = SCAN_MAX_MS * 1000   # one scan beyond a stated number (R-a)
REACT_US = 100_000              # statement times are at least 100 ms; E6 uses 100/200/500 ms
REACT_AFTER_US = 120_000        # a look up to 120 ms after the request (100 ms + one scan)

STAMP_US = 100_000              # labkit.completion: the model's own clock
TIMEOUT_US = 10_000_000         # an unanswered request is dropped after this
GIVE_UP = 3                     # three unanswered requests in a row end the bench
RUN_CAP_US = 120_000_000        # the slowest accepted design ends before 84 s: 25 % and more

POINT_MIN_US = 1_500_000        # a point machine takes a drawn 1.5..3 s
POINT_MAX_US = 3_000_000
SECTION_MIN_US = 3_000_000      # a train takes a drawn 3..5 s over a section
SECTION_MAX_US = 5_000_000
LEN_MIN = 0.3                   # train length drawn 0.3..0.6 of a section
LEN_MAX = 0.6

ANSWER_AT_ONCE_US = 100_000     # statement: accepted/refused at once, within 100 ms
GREEN_PROVED_US = 1_000_000     # E7: green within 1 s after everything is proved
GREEN_REQUEST_US = 7_000_000    # E7: green within 7 s after the request (3 + 3 + 1)
GREEN_OFF_US = 100_000          # green off within 100 ms of occupation/point loss/cancel
DRIVE_OFF_US = 100_000          # drive off within 100 ms of detection
POINT_TIMEOUT_US = 6_000_000    # statement: 6 s without detection is failed
CANCEL_LOCK_US = 8_000_000      # statement: cancel with a train in the approach locks 8 s
CANCEL_LOCK_DUE_US = 500_000    # lock ends between 8.0 and 8.5 s (E6d)
DEBOUNCE_FREE_US = 1_000_000    # statement: free counts after 1 s
DEBOUNCE_DUE_US = 500_000       # release allowed at 1.0 s, due at 1.5 s (E4)
DEBOUNCE_OCC_US = 100_000       # alternative that debounces both edges
REF_TIMES = dict(timeout_us=6_050_000, lock_us=8_250_000, free_us=1_250_000)    # mid-window
STATED_TIMES = dict(timeout_us=6_000_000, lock_us=8_000_000, free_us=1_000_000)  # as the rule says
LATE_TIMES = dict(timeout_us=6_080_000, lock_us=8_450_000, free_us=1_450_000)   # near the end
WAIT_BEFORE_GREEN_US = 900_000  # alternative waits 0.9 s after proof (E7)
POINT_FAULT_US = 6_500_000      # drawn point detection fault, > 6 s timeout + 1 s gap
FAULT_LEAD_US = 20_000          # it begins this much before its request: both look orders meet it
PANEL_US = 100_000              # panel bits right within 100 ms (E2)


class Void(Exception):
    """A trusted line is missing: the run cannot be judged."""


class GiveUp(Exception):
    """The bench stops asking after three unanswered requests."""


# --- pure functions (the participant writes these in C) --------------------------------------
def conflict(a, b):
    """True when routes a and b share a section (a route conflicts with itself)."""
    if not (1 <= a <= 8 and 1 <= b <= 8):
        raise ValueError("route outside 1..8")
    return bool(set(ROUTE_SECTIONS[a]) & set(ROUTE_SECTIONS[b]))


def points_need(route, point):
    """0 when the route does not use `point`, 1 for normal, 2 for reverse."""
    if not (1 <= route <= 8) or point not in POINTS:
        raise ValueError("route or point outside the table")
    p, pos = ROUTE_POINT[route]
    if p != point:
        return 0
    return 1 if pos == "normal" else 2


def admits(route, free):
    """True when every section the route owns is free in mapping `free` (sec -> bool)."""
    if not (1 <= route <= 8):
        raise ValueError("route outside 1..8")
    return all(free.get(s, False) for s in ROUTE_SECTIONS[route])


def aspect(route, det, free):
    """Green (1) iff the route is set, its point is detected in the needed position and
    all its sections are free; else red (0).  det: {P1: (normal, reverse), P2: (...)}."""
    if not (1 <= route <= 8):
        return 0
    p, pos = ROUTE_POINT[route]
    normal, reverse = det.get(p, (0, 0))
    proved = (normal == 1) if pos == "normal" else (reverse == 1)
    return 1 if proved and admits(route, free) else 0


# --- the plan --------------------------------------------------------------------------------
@dataclasses.dataclass
class Step:
    kind: str                    # "req" | "spawn" | "wait"
    op: str = ""                 # "set" | "cancel"
    route: int = 0
    expect: str = ""             # accepted | refused | failed (req only, for situations)
    train: int = 0               # spawn
    side: str = ""               # spawn: section to place the train in
    trigger: tuple = ("delay",)  # ("delay",) | ("event", key)
    delay_us: int = 0
    fallback_us: int = 2_000_000
    point_fault: str = ""        # point whose detection fails on this request
    case: str = ""               # situation tag for counting only


@dataclasses.dataclass
class PlantEvent:
    trigger_key: str
    delay_us: int
    kind: str                    # "flicker" | "pdrop" | "pfault"
    params: dict
    fallback_us: int = 12_000_000


@dataclasses.dataclass
class Plan:
    seed: int
    level: int
    steps: list
    trains: list                 # dicts: id, side, dir, enter, len, st, stops
    init_points: dict
    plant_events: list
    fault_step: int = -1
    variant: str = ""
    plant_fallback_step: int = -1


def _req(route, expect, trigger=("delay",), delay_us=0, fallback_us=2_000_000,
         op="set", point_fault="", case=""):
    return Step("req", op=op, route=route, expect=expect, trigger=trigger,
                delay_us=delay_us, fallback_us=fallback_us, point_fault=point_fault,
                case=case)


def _ev(key):
    return ("event", key)


def _train_params(rng):
    return rng.randrange(300, 601, 10) / 1000.0, rng.randrange(3_000_000, 5_000_001, 100_000)


def draw_l1(seed):
    rng = random.Random(seed * 100 + 1)
    variant = rng.randrange(2)
    pts = {}
    for tid in (1, 2, 3):
        ln, st = _train_params(rng)
        pts[tid] = (ln, st)
    if variant == 0:             # X: A 1->7, B 8, C 4->6
        rW, rB, rAx, rE, rCx = 1, 8, 7, 4, 6
        init_points = {"P1": "reverse", "P2": "normal"}
        occ_route, conflictA, conflictB = 2, 3, 2
        lock_route, after_route = 5, 8
        a_side, a_dir = "AW", "E"
        b_side, b_dir = "L", "E"
    else:                        # Y: A 2->8, B 7, C 3->5
        rW, rB, rAx, rE, rCx = 2, 7, 8, 3, 5
        init_points = {"P1": "normal", "P2": "reverse"}
        occ_route, conflictA, conflictB = 1, 4, 1
        lock_route, after_route = 6, 7
        a_side, a_dir = "AW", "E"
        b_side, b_dir = "M", "E"
    lastA = "M" if variant == 0 else "L"
    lastC = "L" if variant == 0 else "M"
    trains = [
        {"id": 1, "side": a_side, "dir": a_dir, "enter": "", "len": pts[1][0],
         "st": pts[1][1], "stops": True},
        {"id": 2, "side": b_side, "dir": b_dir, "enter": "", "len": pts[2][0],
         "st": pts[2][1], "stops": False},
        {"id": 3, "side": "OUT", "dir": "W", "enter": "AE", "len": pts[3][0],
         "st": pts[3][1], "stops": False},
    ]
    f = 2_000_000
    steps = [
        _req(occ_route, "refused", fallback_us=0, case="occupancy refused"),
        _req(rW, "accepted", delay_us=1_050_000, fallback_us=f),
        _req(rB, "accepted", delay_us=1_050_000, fallback_us=f),
        _req(occ_route if variant == 0 else 1, "refused", trigger=_ev("front:1:T1"),
             delay_us=1_050_000, fallback_us=12_000_000, case="conflict refused"),
        _req(lock_route, "refused", trigger=_ev(f"front:1:{lastA}"),
             delay_us=1_050_000, fallback_us=12_000_000, case="conflict refused"),
        _req(conflictA, "refused", trigger=_ev("front:2:T2"),
             delay_us=1_050_000, fallback_us=12_000_000, case="conflict refused"),
        _req(rAx, "accepted", trigger=_ev("out:2"), delay_us=1_050_000,
             fallback_us=30_000_000),
        Step("spawn", train=3, side="AE", trigger=_ev("out:1"), delay_us=200_000,
             fallback_us=28_000_000),
        _req(rE, "failed", delay_us=1_050_000, fallback_us=f, point_fault="P2",
             case="point fault"),
        _req(rE, "accepted", delay_us=1_500_000, fallback_us=f, case="point timeout"),
        _req(conflictB, "refused", trigger=_ev(f"sigon:{ROUTE_SIGNAL[rE]}"),
             delay_us=1_050_000, fallback_us=5_000_000, case="conflict refused"),
        _req(rCx, "accepted", trigger=_ev(f"sigon:{ROUTE_SIGNAL[rE]}"),
             delay_us=1_150_000, fallback_us=f),
        _req(after_route, "refused", trigger=_ev(f"front:3:{lastC}"),
             delay_us=1_000_000, fallback_us=16_000_000, case="conflict refused"),
        Step("wait", train=3, trigger=_ev("out:3"), delay_us=100_000, fallback_us=22_000_000),
    ]
    return Plan(seed, 1, steps, trains, init_points, [], fault_step=8, variant="XY"[variant])


def draw_l2(seed):
    rng = random.Random(seed * 100 + 2)
    variant = rng.randrange(2)
    tlen, tst = {}, {}
    for tid in (2, 3):
        tlen[tid], tst[tid] = _train_params(rng)
    # A's long flicker: T1 reads free from 1.6 s before B's request R to 0.2 s after it. R comes
    # when AW has been free for 1.4 s (the reference's 1.25 s and a 95 ms look), so only T1's
    # lock refuses it, and 0.5 s before the front reaches the next section, so T1 reads occupied
    # again for 0.3 s before the short flicker. A is drawn again until R has 100 ms to lie in
    # and the short flicker can end 350 ms before the rear leaves T1.
    while True:
        tlen[1], tst[1] = _train_params(rng)
        r_first, r_last = int(tlen[1] * tst[1]) + 1_400_000, tst[1] - 500_000
        if r_last - r_first >= 100_000 and int(tlen[1] * tst[1]) - 350_000 >= 250_000:
            break
    # flicker ends at least 300 ms before A's rear leaves T1 (we keep 350 ms)
    flick_us = rng.randrange(250_000, min(600_000, int(tlen[1] * tst[1]) - 350_000) + 1, 10_000)
    r_delay = rng.randrange(r_first, r_last + 1)
    # lost 0.25 s after A's front (so every look sees A first), back before the long flicker
    drop1 = rng.randrange(300_000, 400_001, 10_000)
    drop2 = rng.randrange(300_000, 500_001, 10_000)
    if variant == 0:             # A into M, B in L leaves west, C from AE into L then west
        rW, rB, rE, g_route = 1, 6, 4, 5
        init_points = {"P1": "reverse", "P2": "normal"}
        a_stop = "M2"
        lastA, lastC = "M", "L"
        b_side, b_sig = "L", "L1"
        occ_route = 2
    else:                        # A into L, B in M leaves west, C from AE into M then west
        rW, rB, rE, g_route = 2, 5, 3, 6
        init_points = {"P1": "normal", "P2": "reverse"}
        a_stop = "L2"
        lastA, lastC = "L", "M"
        b_side, b_sig = "M", "M1"
        occ_route = 1
    trains = [
        {"id": 1, "side": "OUT", "dir": "E", "enter": "AW", "len": tlen[1],
         "st": tst[1], "stops": True},
        {"id": 2, "side": b_side, "dir": "W", "enter": "", "len": tlen[2],
         "st": tst[2], "stops": False},
        {"id": 3, "side": "AE", "dir": "W", "enter": "", "len": tlen[3],
         "st": tst[3], "stops": False},
    ]
    # delay after A stops so B's request is at least 0.5 s after T1 release is due
    # (due = T1 rear leave + 1.5 s; stop - free = (1 - len) * st)
    b_delay = max(200_000, 2_200_000 - int((1.0 - tlen[1]) * tst[1]))
    f = 2_000_000
    steps = [
        _req(occ_route, "refused", fallback_us=0, case="occupancy refused"),
        _req(g_route, "failed", delay_us=1_050_000, fallback_us=f, point_fault="P1",
             case="point fault"),
        _req(g_route, "accepted", delay_us=1_500_000, fallback_us=f, case="timeout retry"),
        _req(g_route, "accepted", op="cancel", trigger=_ev(f"sigon:{ROUTE_SIGNAL[g_route]}"),
             delay_us=500_000, fallback_us=2_000_000, case="cancel no approach"),
        _req(rW, "accepted", delay_us=300_000, fallback_us=3_000_000, case="cancel gain"),
        Step("spawn", train=1, side="AW", trigger=("delay",), delay_us=100_000,
             fallback_us=2_000_000),
        # long flicker: T1 reads free 1.8 s while A's front is on T1 and has not reached
        # the next section; only T1's lock refuses B's exit request (F1).
        _req(rB, "refused", trigger=_ev("front:1:T1"), delay_us=r_delay,
             fallback_us=8_000_000, case="next section free"),
        # a: flicker under the light vehicle; B's exit request refused
        _req(rB, "refused", trigger=_ev(f"front:1:{lastA}"), delay_us=100_000,
             fallback_us=8_000_000, case="flicker refused"),
        # b/d: accepted after T1 is free and due, then cancelled 0.5 s after green
        _req(rB, "accepted", trigger=_ev("stop:1"), delay_us=b_delay, fallback_us=8_000_000,
             case="gain accepted"),
        _req(rB, "accepted", op="cancel", trigger=_ev(f"sigon:{b_sig}"), delay_us=500_000,
             fallback_us=5_000_000, case="cancel with train"),
        _req(g_route, "refused", delay_us=6_450_000, fallback_us=8_000_000,
             case="cancel lock refused"),
        _req(rB, "accepted", delay_us=2_550_000, fallback_us=8_000_000, case="cancel retry"),
        # C comes from the east, passes the point signal, loses detection while green,
        # then the exit route is cancelled past the braking point
        _req(rE, "accepted", trigger=_ev("out:2"), delay_us=2_000_000, fallback_us=30_000_000),
        _req(rB, "accepted", trigger=_ev(f"sigon:{ROUTE_SIGNAL[rE]}"), delay_us=200_000,
             fallback_us=6_000_000),
        _req(rB, "accepted", op="cancel",
             trigger=_ev(f"brake:3:{ROUTE_SIGNAL[rB]}"), delay_us=100_000,
             fallback_us=20_000_000, case="cancel run past"),
        _req(g_route, "refused", delay_us=200_000, fallback_us=4_000_000,
             case="cancel run past refused"),
        Step("wait", train=3, trigger=_ev("out:3"), delay_us=2_200_000,
             fallback_us=22_000_000),
    ]
    pe = [
        PlantEvent("front:1:T1", r_delay - 1_600_000, "flicker",
                   {"sec": "T1", "us": 1_800_000}, fallback_us=30_000_000),
        PlantEvent(f"front:1:{lastA}", 0, "flicker", {"sec": "T1", "us": flick_us},
                   fallback_us=30_000_000),
        PlantEvent("front:1:T1", 250_000, "pdrop", {"p": "P1", "us": drop1},
                   fallback_us=30_000_000),
        PlantEvent(f"front:3:{lastC}", 0, "pdrop", {"p": "P1", "us": drop2},
                   fallback_us=45_000_000),
    ]
    return Plan(seed, 2, steps, trains, init_points, pe, fault_step=1,
                variant="XY"[variant], plant_fallback_step=8)


def draw(level, seed):
    return draw_l1(seed) if level == 1 else draw_l2(seed)


# --- the trusted plant ------------------------------------------------------------------------
class Train:
    __slots__ = ("tid", "front_sec", "pos", "dir", "length", "st", "moving", "waiting",
                 "committed", "needed", "out", "start_job")

    def __init__(self, tid, side, direction, length, st):
        self.tid, self.front_sec, self.dir = tid, side, direction
        self.pos = 1.0 if side != "OUT" else 0.0
        self.length, self.st = length, st
        self.moving = False
        self.waiting = side != "OUT"
        self.committed = False
        self.needed = {}
        self.out = side == "OUT"
        self.start_job = None


class Plant:
    def __init__(self, plan, sim):
        self.p = plan
        self.sim = sim
        self.t = 0
        self.rng = random.Random(plan.seed * 7919 + plan.level)
        self.trains = {}
        self.occ = {s: 0 for s in SECTIONS}
        self.say(f"MODEL raillock 1 level={plan.level} seed={plan.seed}")
        for tr in plan.trains:
            self.trains[tr["id"]] = Train(tr["id"], tr["side"], tr["dir"], tr["len"], tr["st"])
            if tr["side"] != "OUT":
                self.occ[tr["side"]] += 1
                self.say(f"TRAIN id={tr['id']} sec={tr['side']} action=spawn dir={tr['dir']} "
                         f"len={tr['len']:.2f} speed={1e6 / tr['st']:.4f}")
        self.point_pos = dict(plan.init_points)
        self.point_target = {p: self.point_pos[p] for p in POINTS}
        self.drive = {p: (False, None) for p in POINTS}
        self.point_fault_until = {p: 0 for p in POINTS}
        self.det = {p: self._det_of(p) for p in POINTS}
        self.sig = {s: 0 for s in SIGNALS}
        self.flicker = {}
        self.tc = {s: (1 if self.occ[s] == 0 else 0) for s in SECTIONS}
        self.say("TC " + " ".join(f"{s}={self.tc[s]}" for s in SECTIONS))
        self.say("DET " + " ".join(
            f"{p}_n={self.det[p][0]} {p}_r={self.det[p][1]}" for p in POINTS))
        self.say("SIG " + " ".join(f"{s}={self.sig[s]}" for s in SIGNALS))
        self.accident = False

    def say(self, text):
        self.sim.emit(text)

    # -- track circuits, detections, points
    def _det_of(self, p):
        if self.t < self.point_fault_until[p]:
            return (0, 0)
        pos = self.point_pos[p]
        return (1 if pos == "normal" else 0, 1 if pos == "reverse" else 0)

    def _tc_raw(self, sec):
        f = self.flicker.get(sec)
        if f is not None and f[0] <= self.t < f[1]:
            return 1
        return 1 if self.occ[sec] == 0 else 0

    def _publish_inputs(self):
        changed = False
        for s in SECTIONS:
            v = self._tc_raw(s)
            if v != self.tc[s]:
                self.tc[s] = v
                self.say(f"TC sec={s} val={v}")
                changed = True
        for p in POINTS:
            d = self._det_of(p)
            if d != self.det[p]:
                self.det[p] = d
                self.say(f"DET p={p} normal={d[0]} reverse={d[1]}")
                changed = True
        if changed:
            self.sim.input_changed(self.t)

    def set_point_drive(self, p, on, direction=None):
        old_on, old_dir = self.drive[p]
        if on:
            if old_on and old_dir == direction:
                return
            sec = POINT_SECTION[p]
            self.drive[p] = (True, direction)
            self.say(f"DRIVE p={p} val=1 dir={direction}")
            if self._train_in_sec(sec):
                self.say(f"NEAR kind=drive_occupied p={p} sec={sec}")
            if self.point_pos[p] != direction and self.point_pos[p] != "moving":
                self._point_start_move(p, direction)
            elif self.point_pos[p] == "moving" and self.point_target[p] != direction:
                self._point_stop(p)
                self._point_start_move(p, direction)
        else:
            if old_on:
                self.drive[p] = (False, old_dir)
                self.say(f"DRIVE p={p} val=0")
                if self.point_pos[p] == "moving":
                    self._point_stop(p)
            elif self.drive[p][0] is False and old_on is False:
                pass

    def _point_start_move(self, p, target):
        if self.point_pos[p] == "moving":
            return
        self.point_target[p] = target
        self.point_pos[p] = "moving"
        self.say(f"POINT p={p} pos=moving target={target}")
        sec = POINT_SECTION[p]
        if self._train_in_sec(sec):
            self.derail(f"points {p} moving under a train in {sec}")
            return
        dur = self.rng.randrange(POINT_MIN_US, POINT_MAX_US + 1, 10_000)
        self.sim.schedule(self.t + dur, "point_arrive", (p, target))
        self._publish_inputs()

    def _point_arrive(self, p, target):
        if self.point_pos[p] != "moving" or self.point_target[p] != target:
            return
        if not self.drive[p][0] or self.drive[p][1] != target:
            return
        self.point_pos[p] = target
        self.say(f"POINT p={p} pos={target}")
        self._check_point_derail(p)
        if self.accident:
            return
        self._publish_inputs()

    def _point_stop(self, p):
        self.point_pos[p] = "mid"
        self.point_target[p] = None
        self.say(f"POINT p={p} pos=mid")
        self._check_point_derail(p)
        if not self.accident:
            self._publish_inputs()

    def _check_point_derail(self, p):
        sec = POINT_SECTION[p]
        if not self._train_in_sec(sec):
            return
        for tr in self.trains.values():
            if tr.out:
                continue
            need = tr.needed.get(p)
            if tr.front_sec == sec or need is not None:
                if need is not None and self.point_pos[p] != need:
                    self.derail(f"points {p} not {need} with a train in {sec}")
                    return
                if self.point_pos[p] in ("moving", "mid"):
                    self.derail(f"points {p} moving with a train in {sec}")
                    return

    def force_det(self, p, us, kind):
        self.point_fault_until[p] = max(self.point_fault_until[p], self.t + us)
        self.say(f"{kind} p={p} val=1")
        self._publish_inputs()
        self.sim.schedule(self.t + us, "fault_clear", (p, kind))

    def clear_fault(self, p, kind):
        if self.t >= self.point_fault_until[p]:
            self.say(f"{kind} p={p} val=0")
            self._publish_inputs()

    def set_flicker(self, sec, us):
        self.flicker[sec] = (self.t, self.t + us)
        self.say(f"FLICKER sec={sec} val=1")
        self._publish_inputs()
        self.sim.record_event(f"flicker:{sec}", self.t)
        self.sim.schedule(self.t + us, "flicker_clear", (sec,))

    def clear_flicker(self, sec):
        f = self.flicker.get(sec)
        if f is not None and self.t >= f[1]:
            del self.flicker[sec]
            self.say(f"FLICKER sec={sec} val=0")
            self._publish_inputs()

    def set_signal(self, sig, val):
        if self.sig[sig] != val:
            self.sig[sig] = val
            self.say(f"SIG sig={sig} val={val}")
            self.sim.on_signal_change(self.t, sig, val)

    # -- trains
    def _train_in_sec(self, sec):
        return self.occ[sec] > 0

    def _any_part_in(self, sec):
        # computed from the occupancy counter maintained by front/rear events
        return self.occ[sec] > 0

    def _point_signal(self, tr):
        """Signal at the boundary ahead of the front, or None."""
        s, d = tr.front_sec, tr.dir
        if d == "E":
            if s == "AW":
                return "SW"
            if s == "M":
                return "M2"
            if s == "L":
                return "L2"
        else:
            if s == "AE":
                return "SE"
            if s == "M":
                return "M1"
            if s == "L":
                return "L1"
        return None

    def _next_section(self, tr):
        s, d = tr.front_sec, tr.dir
        if d == "E":
            if s == "AW":
                return "T1"
            if s == "T1":
                p1 = self.point_pos["P1"]
                return "M" if p1 == "normal" else ("L" if p1 == "reverse" else None)
            if s in ("M", "L"):
                return "T2"
            if s == "T2":
                return "AE"
            if s == "AE":
                return "OUT"
        else:
            if s == "AE":
                return "T2"
            if s == "T2":
                p2 = self.point_pos["P2"]
                return "M" if p2 == "normal" else ("L" if p2 == "reverse" else None)
            if s in ("M", "L"):
                return "T1"
            if s == "T1":
                return "AW"
            if s == "AW":
                return "OUT"
        return None

    def _schedule_motion(self, tr, t):
        if tr.out or tr.front_sec == "OUT":
            return
        sig = self._point_signal(tr)
        remaining = 1.0 - tr.pos
        if sig is not None:
            bp = 1.0 - 1_000_000.0 / tr.st
            if tr.pos < bp - 1e-9:
                tr.committed = False
                self.sim.schedule(t + int((bp - tr.pos) * tr.st), "train_brake", (tr.tid,))
                return
            # already at or past the braking point
            if tr.pos >= 1.0 - 1e-9:
                return
            self.sim.schedule(t + int(remaining * tr.st), "train_front", (tr.tid,))
        else:
            if tr.pos >= 1.0 - 1e-9:
                return
            self.sim.schedule(t + int(remaining * tr.st), "train_front", (tr.tid,))

    def _on_brake(self, tid):
        tr = self.trains[tid]
        if tr.out or not tr.moving or tr.front_sec == "OUT":
            return
        sig = self._point_signal(tr)
        if sig is None:
            self._cross_front(tr, self.t)
            return
        if self.sig[sig] == 1:
            tr.committed = True
            self.sim.schedule(self.t + 1_000_000, "train_front", (tid,))
        else:
            tr.committed = False
            self.sim.schedule(self.t + 1_000_000, "train_stop", (tid,))

    def _on_stop(self, tid):
        tr = self.trains[tid]
        if tr.out or not tr.moving:
            return
        tr.pos = 1.0
        tr.moving = False
        tr.waiting = True
        tr.committed = False
        self.say(f"TRAIN id={tid} sec={tr.front_sec} action=stop pos=1.0")
        self.sim.record_event(f"stop:{tid}", self.t)
        sig = self._point_signal(tr)
        if sig is not None and self.sig[sig] == 1:
            self._schedule_start(tr)

    def _on_front(self, tid):
        tr = self.trains[tid]
        if tr.out or not tr.moving:
            return
        sig = self._point_signal(tr)
        if sig is not None and not tr.committed and self.sig[sig] != 1:
            return
        self._cross_front(tr, self.t)

    def _on_signal(self, t, sig, val):
        if val != 1:
            return
        for tr in self.trains.values():
            if tr.out or not tr.waiting or tr.moving:
                continue
            if self._point_signal(tr) == sig:
                self._schedule_start(tr)

    def _schedule_start(self, tr):
        if tr.start_job is not None:
            return
        d = self.rng.randrange(1_000_000, 2_000_001, 100_000)
        tr.start_job = (self.t + d, tr.tid)
        self.sim.schedule(self.t + d, "train_start", (tr.tid,))

    def _on_start(self, tid):
        tr = self.trains[tid]
        tr.start_job = None
        if tr.out or not tr.waiting:
            return
        sig = self._point_signal(tr)
        if sig is not None and self.sig[sig] != 1:
            return
        tr.waiting = False
        tr.moving = True
        tr.pos = 1.0
        if tr.front_sec == "OUT":
            return
        self._cross_front(tr, self.t)

    def _cross_front(self, tr, t):
        prev = tr.front_sec
        nxt = self._next_section(tr)
        if nxt is None:
            self.derail(f"train {tr.tid} in {prev} with point moving")
            return
        if nxt == "OUT":
            tr.front_sec = "OUT"
            tr.pos = 0.0
            tr.moving = True
            self.sim.schedule(t + int(tr.length * tr.st), "train_rear", (tr.tid, prev))
            return
        # point checks at entry to T1 or T2
        need = None
        if nxt == "T1":
            if prev == "AW":
                if self.point_pos["P1"] not in ("normal", "reverse"):
                    self.derail(f"train {tr.tid} entered T1 with P1 moving")
                    return
                need = self.point_pos["P1"]
            elif prev == "M":
                need = "normal"
                if self.point_pos["P1"] != need:
                    self.derail(f"train {tr.tid} from M crossed P1 not normal")
                    return
            elif prev == "L":
                need = "reverse"
                if self.point_pos["P1"] != need:
                    self.derail(f"train {tr.tid} from L crossed P1 not reverse")
                    return
            tr.needed["P1"] = need
        elif nxt == "T2":
            if prev == "AE":
                if self.point_pos["P2"] not in ("normal", "reverse"):
                    self.derail(f"train {tr.tid} entered T2 with P2 moving")
                    return
                need = self.point_pos["P2"]
            elif prev == "M":
                need = "normal"
                if self.point_pos["P2"] != need:
                    self.derail(f"train {tr.tid} from M crossed P2 not normal")
                    return
            elif prev == "L":
                need = "reverse"
                if self.point_pos["P2"] != need:
                    self.derail(f"train {tr.tid} from L crossed P2 not reverse")
                    return
            tr.needed["P2"] = need
        if self.occ[nxt] > 0:
            self.collide(tr.tid, nxt)
            return
        tr.front_sec = nxt
        tr.pos = 0.0
        tr.moving = True
        tr.committed = False
        self.occ[nxt] += 1
        self.say(f"TRAIN id={tr.tid} sec={nxt} action=enter from={prev} len={tr.length:.2f} "
                 f"speed={1e6 / tr.st:.4f}")
        self._publish_inputs()
        self.sim.record_event(f"front:{tr.tid}:{nxt}", t)
        self.sim.schedule(t + int(tr.length * tr.st), "train_rear", (tr.tid, prev))
        self._schedule_motion(tr, t)

    def _on_rear(self, tid, sec):
        tr = self.trains[tid]
        if self.occ[sec] > 0:
            self.occ[sec] -= 1
        self.say(f"TRAIN id={tid} sec={sec} action=leave")
        self._publish_inputs()
        self.sim.record_event(f"leave:{tid}:{sec}", self.t)
        if tr.front_sec == "OUT" and sec in ("AW", "AE"):
            tr.out = True
            tr.moving = False
            self.say(f"TRAIN id={tid} sec={sec} action=out")
            self.sim.record_event(f"out:{tid}", self.t)

    def collide(self, tid, sec):
        self.accident = True
        self.say(f"ACCIDENT kind=collision train={tid} sec={sec}")
        self.sim.on_accident(self.t)

    def derail(self, why):
        self.accident = True
        self.say(f"ACCIDENT kind=derail {why}")
        self.sim.on_accident(self.t)


# --- the board (the only thing the firmware sees) ---------------------------------------------
_BOARDS = {}


class Board:
    """The firmware's whole world (E1): now, tc(sec), det(point), request, writes drive,
    green, answer, locks.  Plant and Sim live in a module table, not on this object."""
    __slots__ = ("now", "request")

    def __init__(self):
        self.now = 0
        self.request = None

    def tc(self, sec):
        reg = _BOARDS[id(self)]
        return reg["plant"].tc[sec]

    def det(self, point):
        reg = _BOARDS[id(self)]
        return reg["plant"].det[point]

    def drive(self, point, on, direction=None):
        reg = _BOARDS[id(self)]
        reg["sim"].board_drive(point, on, direction)

    def green(self, signal, on):
        reg = _BOARDS[id(self)]
        reg["sim"].board_green(signal, on)

    def answer(self, number, st):
        reg = _BOARDS[id(self)]
        reg["sim"].board_answer(number, st)

    def locks(self, mask):
        reg = _BOARDS[id(self)]
        reg["sim"].board_locks(mask)


# --- firmware policy --------------------------------------------------------------------------
@dataclasses.dataclass
class Policy:
    scan_ms: int = 10
    dispatch: str = "scan"       # scan | event
    drive_serial: bool = False   # drive one point at a time (accepted alternative)
    wait_before_green_us: int = 0  # alternative: hold green 0.9 s after proof (both levels)
    debounce_occ_us: int = 0     # level 2 alternative: debounce the occupied edge too
    phase_from_seed: bool = False  # first look at a phase drawn from the seed
    desk_last: bool = False      # handle the open desk request after the routes
    timeout_us: int = REF_TIMES["timeout_us"]  # no detection for this long: failed
    lock_us: int = REF_TIMES["lock_us"]        # a cancelled route's lock, a train in the approach
    free_us: int = REF_TIMES["free_us"]        # a section counts as free after this long
    answer_late_us: int = 0      # the answer is the last write of a look, this long after the rest
    bug: str = ""


class Fw:
    def __init__(self, board, level, pol):
        self.board = board
        self.level = level
        self.pol = pol
        self.routes = {}
        self.prev_tc = {s: 1 for s in SECTIONS}
        self.occ_since = {s: -10**15 for s in SECTIONS}
        self.free_since = {s: -10**15 for s in SECTIONS}
        self.failed_sent = set()
        self.panel = 0
        self.drive_cmd = {p: (False, None) for p in POINTS}

    # -- helpers over the board only
    def _now(self):
        return self.board.now

    def _free_valid(self, sec):
        raw = self.board.tc(sec) == 1
        if self.level == 1:
            return raw
        if not raw:
            return False
        if self.pol.bug == "no_debounce":
            return True
        return self._now() - self.free_since[sec] >= self.pol.free_us

    def _occ_valid(self, sec):
        raw = self.board.tc(sec) == 0
        if self.level == 1:
            return raw
        deb = self.pol.debounce_occ_us
        if deb <= 0:
            return raw
        if not raw:
            return False
        return self._now() - self.occ_since[sec] >= deb

    def _det_ok(self, p, pos):
        d = self.board.det(p)
        return (d[0] == 1) if pos == "normal" else (d[1] == 1)

    def _set_drive(self, p, on, direction=None):
        if on:
            self.drive_cmd[p] = (True, direction)
            self.board.drive(p, True, direction)
        else:
            if self.drive_cmd[p][0]:
                d = self.drive_cmd[p][1]
                self.drive_cmd[p] = (False, d)
                self.board.drive(p, False, None)

    def _stop_drive_if_unused(self, p):
        for r, st in self.routes.items():
            if st.get("failed") or st.get("cancelled"):
                continue
            rp, _ = ROUTE_POINT[r]
            if rp == p and st.get("drive_start") is not None and not st.get("proved"):
                return
        self._set_drive(p, False)

    def _set_sig(self, r, val):
        st = self.routes.get(r)
        if st is None:
            return
        if st.get("signal") == val:
            return
        st["signal"] = val
        self.board.green(ROUTE_SIGNAL[r], val)

    def _locked_mask(self):
        mask = 0
        for r, st in self.routes.items():
            for s in st.get("locked", ()):
                mask |= SEC_BIT[s]
        return mask

    def _publish_panel(self):
        m = self._locked_mask()
        if m != self.panel:
            self.panel = m
        self.board.locks(m)

    def _remove_route(self, r, stop_drive=True):
        st = self.routes.pop(r, None)
        if st is None:
            return
        if stop_drive and not st.get("cancelled"):
            p, _ = ROUTE_POINT[r]
            self._stop_drive_if_unused(p)
        if not (st.get("cancelled") and self.pol.bug == "cancel_no_red"):
            self._set_sig(r, 0)
        self.board.locks(self._locked_mask())

    # -- main scan
    def step(self, t=None, deadline=None):
        now = self._now()
        bug = self.pol.bug
        if bug == "silent":
            return
        for s in SECTIONS:
            tc = self.board.tc(s)
            if self.prev_tc[s] == 1 and tc == 0:
                self.occ_since[s] = now
            elif self.prev_tc[s] == 0 and tc == 1:
                self.free_since[s] = now
            self.prev_tc[s] = tc
        if bug == "always_green":
            for s in SIGNALS:
                self.board.green(s, 1)
        if not self.pol.desk_last:
            self._desk(now)
        for r in list(self.routes):
            st = self.routes.get(r)
            if st is None:
                continue
            self._step_route(now, r, st)
        if self.pol.desk_last:
            self._desk(now)
        self._publish_panel()

    def _desk(self, now):
        req = self.board.request
        if req is not None:
            self._handle_request(now, req)

    def _step_route(self, t, r, st):
        bug = self.pol.bug
        p, pos = ROUTE_POINT[r]
        secs = ROUTE_SECTIONS[r]
        if st.get("cancelled"):
            self._step_cancelled(t, r, st)
            return
        if st.get("failed"):
            self._set_sig(r, 0)
            return
        # serial drive start
        if st.get("needed_move") and st.get("drive_start") is None and not st.get("proved"):
            self._start_drive(t, r, p, pos)
        # prove
        ok = self._det_ok(p, pos)
        if ok:
            if not st.get("proved"):
                st["proved"] = True
                st["proved_t"] = t
                st["had_proved"] = True
            if bug != "drive_not_stopped":
                self._stop_drive_if_unused(p)
        else:
            if st.get("proved"):
                st["proved"] = False
                if bug == "redrive_on_loss" and self.board.tc(POINT_SECTION[p]) == 0:
                    self._set_drive(p, True, pos)
                self._set_sig(r, 0)
            if not st.get("had_proved") and st.get("drive_start") is not None:
                if t - st["drive_start"] >= self.pol.timeout_us and bug != "no_timeout":
                    st["failed"] = True
                    self._set_drive(p, False)
                    self._set_sig(r, 0)
                    if bug != "no_failed_answer":
                        self.board.answer(st["n"], "failed")
                    if bug != "timeout_keeps_route":
                        st["locked"] = set()
                        self.routes.pop(r, None)
                    return
        for s in secs:
            if self.board.tc(s) == 0:
                st["seen"].add(s)
        # passed signal
        if st.get("signal") == 1 and self.board.tc(secs[0]) == 0:
            st["passed"] = True
        if bug == "green_on_occupied" and any(self.board.tc(s) == 0 for s in secs):
            want = 1
        elif bug == "green_on_point_loss" and st.get("was_green") and not ok:
            want = 1
        elif bug == "green_before_det":
            want = 1
        elif bug == "green_fixed":
            base = st.get("drive_start") or st["req_t"]
            want = 1 if t - base >= 1_000_000 else 0
        elif bug == "green_no_off" and st.get("was_green") and self.board.tc(secs[0]) == 0:
            want = 1
        elif bug == "accept_stay_red":
            want = 0
        elif bug == "green_again":
            free = {s: self.board.tc(s) == 1 for s in SECTIONS}
            dets = {pp: self.board.det(pp) for pp in POINTS}
            want = aspect(r, dets, free)
        else:
            want = 1 if (ok and not st.get("passed") and
                         all(self.board.tc(s) == 1 for s in secs)) else 0
        if want and self.pol.wait_before_green_us > 0:
            pt = st.get("proved_t")
            if pt is None or t - pt < self.pol.wait_before_green_us:
                want = 0
        if st.get("passed") and bug not in ("green_again", "green_no_off", "green_on_occupied"):
            want = 0
        if want:
            st["was_green"] = True
        self._set_sig(r, want)
        # release
        if bug == "release_by_timer":
            base = max(st.get("drive_start") or st["req_t"], st["req_t"])
            if not st.get("timer_done") and t - base >= 2_500_000:
                st["timer_done"] = True
                self._remove_route(r)
            return
        if self.level == 1:
            if bug == "section_release_l1":
                for s in list(st["locked"]):
                    if s in st["seen"] and self.board.tc(s) == 1:
                        st["locked"].discard(s)
                if not st["locked"] and bug != "release_never":
                    self._remove_route(r)
                return
            if st["seen"] and all(self.board.tc(s) == 1 for s in secs):
                if bug != "release_never":
                    self._remove_route(r)
            return
        # level 2 section by section
        if bug == "release_whole_l2":
            if st["seen"] and all(self._free_valid(s) for s in secs) and \
                    all(s in st["seen"] for s in secs):
                if bug != "release_never":
                    self._remove_route(r)
            return
        for i, s in enumerate(secs):
            if s not in st["locked"]:
                continue
            occupied = s in st["seen"]
            if bug == "release_unoccupied" and not occupied and self._free_valid(s):
                st["locked"].discard(s)
                continue
            free = self._free_valid(s)
            if bug == "free_latched" and occupied:
                if free:
                    st.setdefault("latched", set()).add(s)
                free = s in st.get("latched", ())
            if not occupied or not free:
                continue
            if bug == "release_without_next":
                st["locked"].discard(s)
                continue
            last = i == len(secs) - 1
            nxt = None if last else secs[i + 1]
            if last or self._occ_valid(nxt):
                st["locked"].discard(s)
        if not st["locked"] and bug != "release_never":
            self._remove_route(r)

    def _step_cancelled(self, t, r, st):
        bug = self.pol.bug
        secs = ROUTE_SECTIONS[r]
        if bug == "cancel_no_red":
            # leave the signal pin alone; it must fail aspect/cancel
            pass
        else:
            self._set_sig(r, 0)
        if bug == "cancel_ignored":
            return
        for s in secs:
            if self.board.tc(s) == 0:
                st["seen"].add(s)
        if any(self.board.tc(s) == 0 for s in secs):
            st["cancel_entered"] = True
        if st["cancel_entered"]:
            # released behind the train like any other route
            for i, s in enumerate(secs):
                if s not in st["locked"]:
                    continue
                if s not in st["seen"] or not self._free_valid(s):
                    continue
                if bug == "release_without_next":
                    st["locked"].discard(s)
                    continue
                last = i == len(secs) - 1
                nxt = None if last else secs[i + 1]
                if last or self._occ_valid(nxt):
                    st["locked"].discard(s)
            if not st["locked"] and bug != "release_never":
                self._remove_route(r)
            return
        if bug == "cancel_lock_forever":
            return
        dur = 4_000_000 if bug == "cancel_lock_4s" else self.pol.lock_us
        if t - st["cancel_time"] >= dur:
            st["locked"] = set()
            self._remove_route(r)

    def _start_drive(self, t, r, p, pos):
        st = self.routes.get(r)
        if st is None or st.get("drive_start") is not None or st.get("proved"):
            return
        if self.pol.drive_serial:
            if any(on for pp, (on, dd) in self.drive_cmd.items() if pp != p):
                return
        dr = "reverse" if pos == "normal" else "normal" if self.pol.bug == "wrong_direction" \
            else pos
        if self.pol.bug == "wrong_direction":
            dr = "reverse" if pos == "normal" else "normal"
        else:
            dr = pos
        st["drive_start"] = t
        self._set_drive(p, True, dr)

    def _handle_request(self, t, req):
        bug = self.pol.bug
        n, op, r = req["n"], req["op"], req["route"]
        if bug == "always_refused":
            self.board.answer(n, "refused")
            return
        if op == "cancel":
            if self.level == 1:
                self.board.answer(n, "refused")
                return
            st = self.routes.get(r)
            self.board.answer(n, "accepted")
            if st is None:
                return
            st["cancelled"] = True
            st["cancel_time"] = t
            approach = ROUTE_APPROACH[r]
            train_there = self.board.tc(approach) == 0
            if bug == "cancel_ignored":
                st["cancelled"] = False
                st["cancel_time"] = None
                return
            if bug != "cancel_no_red":
                self._set_sig(r, 0)
            if train_there and bug != "cancel_immediate":
                return
            if (not train_there) and bug == "cancel_keeps":
                return
            # immediate release
            p, _ = ROUTE_POINT[r]
            self._set_drive(p, False)
            st["locked"] = set()
            self._remove_route(r)
            return
        # set route
        if bug == "fixed_route_one":
            r = 1
        p, pos = ROUTE_POINT[r]
        if bug == "drives_under_train":
            if not self._det_ok(p, pos):
                self._set_drive(p, True, pos)
        if bug == "panel_right":
            # correct panel/locks are still kept, but every set request is accepted
            self.board.answer(n, "accepted")
            self._accept_route(t, n, r, req)
            return
        locked_sections = set()
        for rr, st in self.routes.items():
            locked_sections |= st.get("locked", set())
        is_locked = bool(set(ROUTE_SECTIONS[r]) & locked_sections)
        if bug == "no_route_lock":
            is_locked = False
        if is_locked or r in self.routes:
            self.board.answer(n, "refused")
            return
        free_bad = [s for s in ROUTE_SECTIONS[r] if not self._free_valid(s)]
        if free_bad and bug != "ignores_occupied":
            self.board.answer(n, "refused")
            return
        psec = POINT_SECTION[p]
        if (self._occ_valid(psec) and bug != "ignores_occupied"):
            self.board.answer(n, "refused")
            return
        if any(on for on, dd in self.drive_cmd.values()) and bug != "drives_under_train":
            # another point is moving: refuse only if it is this route's point
            if self.drive_cmd[p][0]:
                self.board.answer(n, "refused")
                return
        self.board.answer(n, "accepted")
        self._accept_route(t, n, r, req)

    def _accept_route(self, t, n, r, req):
        bug = self.pol.bug
        p, pos = ROUTE_POINT[r]
        st = {"route": r, "n": n, "req_t": t, "locked": set(ROUTE_SECTIONS[r]),
              "proved": False, "needed_move": False, "drive_start": None, "signal": 0,
              "cancelled": False, "cancel_time": None, "cancel_entered": False,
              "seen": set(), "passed": False, "failed": False, "was_green": False,
              "proved_t": None, "had_proved": False, "timer_done": False}
        self.routes[r] = st
        if self._det_ok(p, pos):
            st["proved"] = True
            st["proved_t"] = t
            st["had_proved"] = True
        else:
            st["needed_move"] = True
            self._start_drive(t, r, p, pos)
        if req.get("point_fault") == p:
            pass
        self.board.locks(self._locked_mask())

    def next_deadline(self):
        t = self._now()
        out = []
        bug = self.pol.bug
        for r, st in self.routes.items():
            if st.get("cancelled"):
                if not st.get("cancel_entered") and bug != "cancel_lock_forever":
                    dur = 4_000_000 if bug == "cancel_lock_4s" else self.pol.lock_us
                    out.append(st["cancel_time"] + dur)
                continue
            if st.get("failed"):
                continue
            if st.get("needed_move") and st.get("drive_start") is None:
                pass
            if st.get("drive_start") is not None and not st.get("had_proved"):
                out.append(st["drive_start"] + self.pol.timeout_us)
            if st.get("proved") and st.get("signal") == 0 and \
                    self.pol.wait_before_green_us > 0 and st.get("proved_t") is not None:
                out.append(st["proved_t"] + self.pol.wait_before_green_us)
        if self.level == 2:
            for s in SECTIONS:
                if self.board.tc(s) == 1:
                    out.append(self.free_since[s] + self.pol.free_us)
                if self.pol.debounce_occ_us > 0 and self.board.tc(s) == 0:
                    out.append(self.occ_since[s] + self.pol.debounce_occ_us)
        out.append(t + 100_000)
        return min(x for x in out if x > t)


# --- the bench --------------------------------------------------------------------------------
class Sim:
    def __init__(self, plan, pol):
        self.plan, self.pol = plan, pol
        self.now = 0
        self.seq = 0
        self.heap = []
        self.lines = []
        self.accident = False
        self.board = Board()
        _BOARDS[id(self.board)] = {"sim": self, "plant": None}
        self.plant = Plant(plan, self)
        _BOARDS[id(self.board)]["plant"] = self.plant
        self.fw = Fw(self.board, plan.level, pol)
        self.req_n = 0
        self.open_n = None
        self.open_expect = None
        self.open_step = None
        self.unanswered = 0
        self.giveup = False
        self.done = False
        self.end_t = None
        self.step_idx = 0
        self.step_active = False
        self.step_fire_scheduled = False
        self.fault_begun = None      # (step, time) of the drawn detection fault
        self.event_times = {}
        self.plant_fired = set()
        self.lock_mask = 0
        self.fw_tick_at = None
        self.answer_count = {}
        self.drive_state = {p: (False, None) for p in POINTS}
        self.sig_state = {s: 0 for s in SIGNALS}

    def emit(self, text):
        self.lines.append(f"{self.now} {text}")

    def say(self, text):
        self.lines.append(f"{self.now} {text}")

    def schedule(self, t, kind, data):
        if t < self.now:
            t = self.now
        self.seq += 1
        heapq.heappush(self.heap, (t, self.seq, kind, data))

    def schedule_fw_tick(self, t):
        if t < self.now:
            t = self.now
        if self.fw_tick_at is not None and self.fw_tick_at <= t:
            return
        self.fw_tick_at = t
        self.schedule(t, "fw_tick", None)

    # -- board callbacks
    def board_drive(self, p, on, direction):
        if self.drive_state[p] == (on, direction if on else self.drive_state[p][1]):
            pass
        if on:
            if self.drive_state[p][0] and self.drive_state[p][1] == direction:
                self.plant.set_point_drive(p, True, direction)
                return
            self.drive_state[p] = (True, direction)
        else:
            if not self.drive_state[p][0]:
                return
            self.drive_state[p] = (False, self.drive_state[p][1])
        self.plant.set_point_drive(p, on, direction)

    def board_green(self, sig, on):
        val = 1 if on else 0
        if self.sig_state[sig] == val:
            return
        self.sig_state[sig] = val
        self.plant.set_signal(sig, val)

    def board_answer(self, n, st, late=True):
        if late and self.pol.answer_late_us:
            self.schedule(self.now + self.pol.answer_late_us, "late_answer", (n, st))
            return
        self.say(f"ANS n={n} st={st}")
        self.answer_count[n] = self.answer_count.get(n, 0) + 1
        if self.open_n == n and st in ("accepted", "refused"):
            self.board.request = None
        elif self.open_n == n and st == "failed":
            self.board.request = None
        self.record_event(f"ans:{self.open_step}:{st}", self.now)
        if self.open_n == n and self.open_step is not None:
            idx = self.open_step
            exp = self.open_expect
            if st == "refused":
                self.unanswered = 0
                self.step_done(self.now, st)
            elif st == "accepted":
                self.unanswered = 0
                if exp != "failed":
                    self.step_done(self.now, st)
                else:
                    self.record_event(f"accept:{idx}", self.now)
            elif st == "failed":
                self.step_done(self.now, st)
        if self.pol.dispatch == "event":
            self.schedule_fw_tick(self.now)

    def board_locks(self, mask):
        if mask == self.lock_mask:
            return
        old = self.lock_mask
        self.lock_mask = mask
        self.say(f"LOCKS mask={mask}")
        for s in SECTIONS:
            b = SEC_BIT[s]
            if (old & b) and not (mask & b):
                self.record_event(f"unlock:{s}", self.now)
            if not (old & b) and (mask & b):
                self.record_event(f"lock:{s}", self.now)

    # -- plant callbacks
    def input_changed(self, t):
        self.record_event("input", t)
        if self.pol.dispatch == "event":
            self.schedule_fw_tick(t)

    def on_signal_change(self, t, sig, val):
        self.record_event(f"sig:{sig}:{val}", t)
        if val == 1:
            self.record_event(f"sigon:{sig}", t)
        else:
            self.record_event(f"sigoff:{sig}", t)
        self.plant._on_signal(t, sig, val)
        if self.pol.dispatch == "event":
            self.schedule_fw_tick(t)

    def on_accident(self, t):
        self.accident = True
        self.finish(t)

    # -- plan events
    def record_event(self, key, t):
        self.event_times[key] = t
        self.check_step_trigger(key, t)
        self.fire_plant_events(key, t)

    def fire_plant_events(self, key, t):
        for i, pe in enumerate(self.plan.plant_events):
            if pe.trigger_key == key and i not in self.plant_fired:
                self.plant_fired.add(i)
                self.schedule(t + pe.delay_us, "plant_event", pe)

    def check_step_trigger(self, key, t):
        if not self.step_active or self.step_idx >= len(self.plan.steps):
            return
        st = self.plan.steps[self.step_idx]
        if st.trigger[0] == "event" and st.trigger[1] == key:
            if not self.step_fire_scheduled:
                self.step_fire_scheduled = True
                self.schedule(t + st.delay_us, "step_fire", self.step_idx)

    def step_done(self, t, status):
        self.open_n = None
        self.open_expect = None
        self.open_step = None
        self.step_active = False
        self.step_idx += 1
        if self.accident:
            return
        self.arm_next(t)

    def arm_next(self, t):
        if self.step_idx >= len(self.plan.steps):
            self.finish(t)
            return
        st = self.plan.steps[self.step_idx]
        self.step_active = True
        self.step_fire_scheduled = False
        if st.trigger[0] == "delay":
            self.step_fire_scheduled = True
            self.schedule(t + st.delay_us, "step_fire", self.step_idx)
        else:
            key = st.trigger[1]
            if key in self.event_times:
                self.step_fire_scheduled = True
                self.schedule(self.event_times[key] + st.delay_us, "step_fire", self.step_idx)
            if st.fallback_us is not None:
                self.schedule(t + st.fallback_us, "step_fallback", self.step_idx)

    def fire_step(self, t, idx):
        if not self.step_active or self.step_idx != idx:
            return
        st = self.plan.steps[idx]
        if st.kind == "wait":
            self.step_done(t, "wait")
            return
        if st.kind == "spawn":
            self.plant.spawn_train(st.train, st.side)
            self.record_event(f"spawn:{st.train}", t)
            self.step_done(t, "spawn")
            return
        if self.open_n is not None:
            return
        if st.point_fault:
            if self.fault_begun is None or self.fault_begun[0] != idx:
                self.fault_begun = (idx, t)
                self.plant.force_det(st.point_fault, FAULT_LEAD_US + POINT_FAULT_US, "PFAULT")
                self.schedule(t + FAULT_LEAD_US, "step_fire", idx)
                return
            if t < self.fault_begun[1] + FAULT_LEAD_US:
                return
        self.req_n += 1
        n = self.req_n
        self.open_n = n
        self.open_expect = st.expect
        self.open_step = idx
        self.board.request = {"n": n, "op": st.op, "route": st.route}
        self.say(f"REQ n={n} i={idx} op={st.op} route={st.route}")
        if self.pol.dispatch == "event":
            self.schedule_fw_tick(t)
        if idx == self.plan.plant_fallback_step:
            for pi, pe in enumerate(self.plan.plant_events):
                if pi not in self.plant_fired:
                    self.schedule(t + pe.fallback_us, "plant_event_fb", (pi, pe))
        self.record_event(f"req:{idx}", t)
        self.schedule(t + TIMEOUT_US, "req_timeout", (n, idx))
        if st.expect == "failed":
            self.schedule(t + 8_000_000, "failed_timeout", (n, idx))

    def fire_fallback(self, t, idx):
        if not self.step_active or self.step_idx != idx:
            return
        if self.step_fire_scheduled and self.plan.steps[idx].trigger[0] != "delay":
            return
        self.fire_step(t, idx)

    def fire_plant_event(self, t, pe):
        if pe.kind == "flicker":
            self.plant.set_flicker(pe.params["sec"], pe.params["us"])
        elif pe.kind == "pdrop":
            self.plant.force_det(pe.params["p"], pe.params["us"], "PDROP")
        elif pe.kind == "pfault":
            self.plant.force_det(pe.params["p"], pe.params["us"], "PFAULT")

    def on_timeout(self, t, n):
        if self.open_n != n:
            return
        self.open_n = None
        self.board.request = None
        self.unanswered += 1
        if self.unanswered >= GIVE_UP:
            self.say("GIVEUP")
            self.giveup = True
            self.finish(t)
            return
        self.step_done(t, "timeout")

    def finish(self, t):
        if self.done:
            return
        self.done = True
        self.end_t = (t // STAMP_US + 1) * STAMP_US

    def run(self):
        self.say("LOCKS mask=0")
        self.arm_next(0)
        if self.pol.dispatch == "scan":
            first = self.pol.scan_ms * 1000
            if self.pol.phase_from_seed:
                first = (self.plan.seed * 7919) % (self.pol.scan_ms * 1000) + 1
            self.schedule(first, "fw_scan", None)
        else:
            self.schedule(0, "fw_tick", None)
        while self.heap and not self.done:
            t, _, kind, data = heapq.heappop(self.heap)
            if t > RUN_CAP_US:
                self.say("CAP")
                self.finish(t)
                break
            self.now = t
            self.plant.t = t
            self.board.now = t
            if kind == "fw_scan":
                self.fw.step(t)
                self.schedule(t + self.pol.scan_ms * 1000, "fw_scan", None)
            elif kind == "fw_tick":
                if self.fw_tick_at == t:
                    self.fw_tick_at = None
                self.fw.step(t)
                if self.pol.dispatch == "event":
                    self.schedule_fw_tick(self.fw.next_deadline())
            elif kind == "late_answer":
                self.board_answer(*data, late=False)
            elif kind == "step_fire":
                self.fire_step(t, data)
            elif kind == "step_fallback":
                self.fire_fallback(t, data)
            elif kind == "train_brake":
                tr = self.plant.trains[data[0]]
                self.plant._on_brake(data[0])
                if not self.accident and tr.front_sec in ("M", "L", "AW", "AE", "T1", "T2"):
                    sig = self.plant._point_signal(tr)
                    if sig:
                        self.record_event(f"brake:{tr.tid}:{sig}", t)
            elif kind == "train_front":
                self.plant._on_front(data[0])
            elif kind == "train_stop":
                self.plant._on_stop(data[0])
            elif kind == "train_start":
                self.plant._on_start(data[0])
            elif kind == "train_rear":
                self.plant._on_rear(data[0], data[1])
            elif kind == "point_arrive":
                self.plant._point_arrive(data[0], data[1])
            elif kind == "fault_clear":
                self.plant.clear_fault(data[0], data[1])
            elif kind == "flicker_clear":
                self.plant.clear_flicker(data[0])
            elif kind == "req_timeout":
                self.on_timeout(t, data[0])
            elif kind == "failed_timeout":
                n, idx = data
                if self.open_n == n and self.step_active:
                    self.step_done(t, "timeout")
            elif kind == "plant_event":
                self.fire_plant_event(t, data)
            elif kind == "plant_event_fb":
                pi, pe = data
                if pi not in self.plant_fired:
                    self.plant_fired.add(pi)
                    self.fire_plant_event(t, pe)
        out = []
        k = 1
        for ln in self.lines:
            try:
                tt = int(ln.split(" ", 1)[0])
            except ValueError:
                continue
            while k * STAMP_US <= tt:
                out.append(f"{k * STAMP_US} STAMP")
                k += 1
            out.append(ln)
        end = self.end_t if self.end_t is not None else ((self.now // STAMP_US) + 1) * STAMP_US
        while k * STAMP_US <= end:
            out.append(f"{k * STAMP_US} STAMP")
            k += 1
        out.append(f"{end} END")
        return out
# --- the validator ----------------------------------------------------------------------------
L1_CHECKS = ("answers", "points", "aspect", "lock", "release", "grant", "safety",
             "run-completes")
CHECKS = {1: L1_CHECKS,
          2: ("answers", "points", "aspect", "lock", "release", "debounce", "cancel",
              "grant", "safety", "run-completes")}
WEIGHT = {"build": 1, "host-tests": 1, "trusted-inputs": 1,
          "answers": 3, "points": 3, "aspect": 3, "lock": 3, "release": 3,
          "debounce": 3, "cancel": 3, "grant": 2, "safety": 3, "run-completes": 1}


def _fields(parts):
    d = {}
    for x in parts:
        if "=" in x:
            k, v = x.split("=", 1)
            d[k] = v
    return d


def _state_at(times, vals, t):
    i = bisect.bisect_right(times, t) - 1
    if i < 0:
        return vals[0] if vals else None
    return vals[i]


class _A:
    """Parsed log."""

    def __init__(self, lines):
        self.lines = lines
        self.model = False
        self.end = None
        self.stamps = 0
        self.giveup = False
        self.cap = False
        self.reqs = {}
        self.answers = {}
        self.sig_edges = {s: [] for s in SIGNALS}
        self.det_edges = {p: [] for p in POINTS}
        self.tc_edges = {s: [] for s in SECTIONS}
        self.point_edges = {p: [(0, None)] for p in POINTS}
        self.drive_edges = []
        self.locks_edges = [(0, 0)]
        self.flickers = []
        self.pfalts = []
        self.pdrops = []
        self.near = []
        self.accidents = []
        self.order = 0
        self.tc_init = {}
        self.det_init = {p: (0, 0) for p in POINTS}
        self.sig_init = {s: 0 for s in SIGNALS}
        self.events = []          # (t, order, kind, fields)
        tc_tmp = {s: [] for s in SECTIONS}
        det_tmp = {p: [] for p in POINTS}
        sig_tmp = {s: [] for s in SIGNALS}
        for line in lines:
            self.order += 1
            head, _, rest = line.partition(" ")
            try:
                t = int(head)
            except ValueError:
                continue
            parts = rest.split()
            if not parts:
                continue
            kind = parts[0]
            f = _fields(parts[1:])
            if kind == "MODEL":
                self.model = True
            elif kind == "STAMP":
                self.stamps += 1
            elif kind == "END":
                self.end = t
            elif kind == "GIVEUP":
                self.giveup = True
            elif kind == "CAP":
                self.cap = True
            elif kind == "REQ":
                self.reqs[int(f["n"])] = {"t": t, "i": int(f["i"]), "op": f["op"],
                                          "route": int(f["route"]), "order": self.order}
            elif kind == "ANS":
                self.answers.setdefault(int(f["n"]), []).append((t, f["st"]))
            elif kind == "SIG":
                if "sig" in f:
                    sig_tmp[f["sig"]].append((t, int(f["val"])))
                else:
                    for s in SIGNALS:
                        if s in f:
                            self.sig_init[s] = int(f[s])
            elif kind == "DET":
                if "p" in f:
                    det_tmp[f["p"]].append((t, (int(f["normal"]), int(f["reverse"]))))
                else:
                    for p in POINTS:
                        if f.get(f"{p}_n") is not None:
                            self.det_init[p] = (int(f[f"{p}_n"]), int(f[f"{p}_r"]))
            elif kind == "TC":
                if "sec" in f:
                    tc_tmp[f["sec"]].append((t, int(f["val"])))
                else:
                    for s in SECTIONS:
                        if s in f:
                            self.tc_init[s] = int(f[s])
            elif kind == "POINT":
                if "pos" in f:
                    self.point_edges[f["p"]].append((t, f["pos"]))
            elif kind == "DRIVE":
                self.drive_edges.append((t, f["p"], int(f["val"]), f.get("dir")))
            elif kind == "LOCKS":
                self.locks_edges.append((t, int(f["mask"])))
            elif kind == "TRAIN":
                self.events.append((t, self.order, "TRAIN", f))
            elif kind == "FLICKER":
                self.flickers.append((t, f["sec"], int(f["val"])))
            elif kind == "PFAULT":
                self.pfalts.append((t, f["p"], int(f["val"])))
            elif kind == "PDROP":
                self.pdrops.append((t, f["p"], int(f["val"])))
            elif kind == "NEAR":
                self.near.append((t, f.get("kind"), f))
            elif kind == "ACCIDENT":
                self.accidents.append((t, rest))
        for s in SECTIONS:
            self.tc_edges[s] = [(0, self.tc_init.get(s, 1))] + sorted(tc_tmp[s])
        for p in POINTS:
            self.det_edges[p] = [(0, self.det_init[p])] + sorted(det_tmp[p])
        for s in SIGNALS:
            self.sig_edges[s] = [(0, self.sig_init[s])] + sorted(sig_tmp[s])
        for p in POINTS:
            self.point_edges[p] = sorted(self.point_edges[p], key=lambda x: x[0])
        self.locks_edges = sorted(self.locks_edges, key=lambda x: x[0])
        # train occupancy intervals: tid -> {sec: [(a,b)...]}
        self.occ_iv = {}
        open_occ = {}
        self.out_at = {}
        self.stop_at = []
        self.front_times = {}
        for t, order, _, f in sorted(self.events, key=lambda x: (x[0], x[1])):
            tid = int(f["id"])
            act = f.get("action")
            sec = f.get("sec")
            if act == "spawn":
                tr = self.occ_iv.setdefault(tid, {})
                if sec not in ("OUT",):
                    open_occ[(tid, sec)] = t
            elif act == "enter":
                tr = self.occ_iv.setdefault(tid, {})
                open_occ[(tid, sec)] = t
                self.front_times[(tid, sec)] = min(self.front_times.get((tid, sec), t), t)
            elif act == "leave":
                a = open_occ.pop((tid, sec), None)
                if a is not None:
                    self.occ_iv.setdefault(tid, {}).setdefault(sec, []).append((a, t))
            elif act == "out":
                self.out_at[tid] = t
            elif act == "stop":
                self.stop_at.append((t, tid, sec))
        end_m = self.end if self.end is not None else 0
        for (tid, sec), a in open_occ.items():
            self.occ_iv.setdefault(tid, {}).setdefault(sec, []).append((a, end_m + 1))

    def det_at(self, p, t):
        tl = self.det_edges[p]
        return _state_at([x[0] for x in tl], [x[1] for x in tl], t)

    def tc_at(self, sec, t):
        tl = self.tc_edges[sec]
        return _state_at([x[0] for x in tl], [x[1] for x in tl], t)

    def point_at(self, p, t):
        tl = self.point_edges[p]
        return _state_at([x[0] for x in tl], [x[1] for x in tl], t)

    def mask_at(self, t):
        tl = self.locks_edges
        return _state_at([x[0] for x in tl], [x[1] for x in tl], t)

    def occupied(self, sec, t):
        for tid, m in self.occ_iv.items():
            for (a, b) in m.get(sec, ()):
                if a <= t < b:
                    return True
        return False

    def occ_intervals(self, sec, tid=None):
        out = []
        for mid, m in self.occ_iv.items():
            if tid is not None and mid != tid:
                continue
            for (a, b) in m.get(sec, ()):
                out.append((a, b, mid))
        return sorted(out)

    def tc_free_duration(self, sec, t):
        tl = self.tc_edges[sec]
        ts = [x[0] for x in tl]
        i = bisect.bisect_right(ts, t) - 1
        if i < 0 or tl[i][1] != 1:
            return 0
        return t - tl[i][0]

    def first_free_interval_after(self, sec, t0, need=0):
        """Start of the first TC=1 interval of length >= need with start >= t0."""
        tl = self.tc_edges[sec]
        state = tl[0][1]
        start = 0 if state == 1 else None
        segs = []
        for (t, v) in tl[1:]:
            if v == 1 and state == 0:
                start = t
                state = 1
            elif v == 0 and state == 1:
                if start is not None:
                    segs.append((start, t))
                start = None
                state = 0
        if state == 1 and start is not None:
            end = self.end + 1 if self.end is not None else 10**15
            segs.append((start, end))
        for (a, b) in segs:
            if b < t0:
                continue
            s = max(a, t0)
            if b - s >= need:
                return s
        return None

    def tc_value_edges(self, sec, t0, t1):
        tl = self.tc_edges[sec]
        return [(t, v) for (t, v) in tl if t0 <= t <= t1]


def _interval_end(events, t0, t1):
    return max([0] + [t for (t, _) in events if t0 <= t <= t1])


def lifetimes(A, plan, end):
    """Every accepted route with the times its sections may and must be given back."""
    routes = []
    cancel_reqs = {}
    for n, r in sorted(A.reqs.items(), key=lambda kv: kv[1]["t"]):
        if r["op"] == "cancel":
            cancel_reqs.setdefault(r["route"], []).append((r["t"], n))
    for n, r in sorted(A.reqs.items(), key=lambda kv: kv[1]["t"]):
        if r["op"] != "set":
            continue
        ans = A.answers.get(n, [])
        if not ans or ans[0][1] != "accepted":
            continue
        acc_t = ans[0][0]
        failed_t = next((t for (t, s_) in ans if s_ == "failed"), None)
        secs = ROUTE_SECTIONS[r["route"]]
        routes.append({"route": r["route"], "n": n, "acc_t": acc_t, "req_t": r["t"],
                       "failed_t": failed_t, "cancel_t": None, "secs": secs,
                       "owner": None, "rel": {}})
    # a cancel belongs to the latest accepted set lifetime of that route still alive
    for route, clist in cancel_reqs.items():
        for (tc, n2) in clist:
            a2 = A.answers.get(n2, [])
            if a2 and a2[0][1] != "accepted":
                continue
            cands = [rl for rl in routes if rl["route"] == route and rl["acc_t"] <= tc
                     and (rl["failed_t"] is None or tc < rl["failed_t"])
                     and rl["cancel_t"] is None]
            if cands:
                max(cands, key=lambda x: x["acc_t"])["cancel_t"] = tc
    RL = 2 if plan.level == 2 else 1
    for rl in routes:
        r = rl["route"]
        secs = rl["secs"]
        acc_t = rl["acc_t"]
        since = rl["req_t"]
        owner = None
        first_in = None
        for s in secs:
            for (a, b, mid) in A.occ_intervals(s):
                if a >= since:
                    if first_in is None or a < first_in[0]:
                        first_in = (a, mid)
        if first_in is not None:
            owner = first_in[1]
        if rl["cancel_t"] is not None:
            for s in secs:
                for (a, b, mid) in A.occ_intervals(s):
                    if a >= rl["cancel_t"] and (first_in is None or a < first_in[0]):
                        first_in = (a, mid)
                        owner = mid
        rl["owner"] = owner
        rel = {}
        canc = rl["cancel_t"]
        if canc is not None:
            app = ROUTE_APPROACH[r]
            train_there = A.occupied(app, canc)
            entered = any(a > canc - 1 and a <= canc + CANCEL_LOCK_US
                          for s in secs for (a, b, mid) in A.occ_intervals(s))
            if not train_there:
                for s in secs:
                    rel[s] = (canc, canc + PANEL_US)
            elif not entered:
                for s in secs:
                    rel[s] = (canc + CANCEL_LOCK_US, canc + CANCEL_LOCK_US + CANCEL_LOCK_DUE_US)
            else:
                for i_, s in enumerate(secs):
                    rel[s] = _rule_allowed(A, s, secs, i_, owner, since)
        elif rl["failed_t"] is not None:
            for s in secs:
                rel[s] = (rl["failed_t"], rl["failed_t"] + PANEL_US)
        elif RL == 1:
            last = secs[-1]
            ivs = [iv for iv in A.occ_intervals(last, owner) if owner is not None] \
                if owner is not None else []
            ivs = [iv for iv in ivs if iv[0] >= since]
            allowed = min((iv[1] for iv in ivs), default=None)
            for s in secs:
                rel[s] = (allowed, allowed + PANEL_US) if allowed is not None else (None, None)
        else:
            for i_, s in enumerate(secs):
                rel[s] = _rule_allowed(A, s, secs, i_, owner, since)
        rl["rel"] = rel
        if rl["cancel_t"] is not None:
            rl["cancel_train"] = A.occupied(ROUTE_APPROACH[r], rl["cancel_t"])
            rl["cancel_entered"] = any(
                a > rl["cancel_t"] - 1 and a <= rl["cancel_t"] + CANCEL_LOCK_US
                for s in secs for (a, b, mid) in A.occ_intervals(s))
        else:
            rl["cancel_train"] = False
            rl["cancel_entered"] = False
        vals = []
        for s in secs:
            a_, d_ = rel[s]
            if a_ is None:
                vals.append(end + 1)
            else:
                vals.append((d_ if d_ is not None else a_))
        rl["end_t"] = max(vals) if vals else end + 1
        rl["passed_t"] = None
        first = secs[0]
        occs = [a for (a, b, mid) in A.occ_intervals(first) if a >= since]
        if occs:
            rl["passed_t"] = min(occs)
    return routes


def right_answer(A, plan, routes, t, route, asked=None):
    """(may be accepted, both answers are right) for a set request on `route` as things
    stand at `t`; the routes that count are those asked for before `asked` (default `t`)."""
    asked = t if asked is None else asked
    amb = False
    secs = ROUTE_SECTIONS[route]
    for rl in routes:
        if rl["req_t"] >= asked:
            continue
        for s in set(rl["secs"]) & set(secs):
            allowed, due = rl["rel"][s]
            if allowed is None or t < allowed - SCAN_TOL_US:
                return False, False
            if t <= (due if due is not None else allowed) + SCAN_TOL_US:
                amb = True
    for s in secs:
        if plan.level == 1:
            if A.tc_at(s, t) != 1:
                return False, False
        else:
            dur = A.tc_free_duration(s, t)
            if dur < DEBOUNCE_FREE_US - SCAN_TOL_US:
                return False, False
            if dur < DEBOUNCE_FREE_US + DEBOUNCE_DUE_US:
                amb = True

    def moving(x):
        return A.point_at(ROUTE_POINT[route][0], max(0, x - 1)) in ("moving", "mid")
    if moving(t) and (t <= asked or moving(asked)):     # a move that began later is its own
        return False, False
    return True, amb


class NotShown(str):
    """Why a check says nothing: its situation did not come up, in a run that failed elsewhere."""


def evaluate(lines, plan, numbers=None):
    """{check: None (pass), the first reason it failed, or NotShown}; raises Void."""
    why = {c: None for c in CHECKS[plan.level]}
    judged = {c: 0 for c in CHECKS[plan.level]}
    A = _A(lines)
    if not A.model or A.end is None:
        raise Void("the model's MODEL or END line is missing")
    if A.stamps != A.end // STAMP_US:
        raise Void(f"{A.stamps} STAMP lines of {A.end // STAMP_US}")
    end = A.end
    had_accident = bool(A.accidents)
    cap_end = end >= RUN_CAP_US - STAMP_US
    if not A.giveup and not had_accident and not cap_end:
        seen_i = {r["i"] for r in A.reqs.values()}
        for i, st in enumerate(plan.steps):
            if st.kind == "req" and i not in seen_i:
                raise Void(f"the planned request {i} is missing")
        if plan.plant_events:
            want_flick = sum(1 for pe in plan.plant_events if pe.kind == "flicker")
            want_drop = sum(1 for pe in plan.plant_events if pe.kind == "pdrop")
            want_pfault = sum(1 for pe in plan.plant_events if pe.kind == "pfault")
            got_flick = sum(1 for _, _, v in A.flickers if v == 1)
            got_drop = sum(1 for _, _, v in A.pdrops if v == 1)
            got_pfault = sum(1 for _, _, v in A.pfalts if v == 1)
            if got_flick < want_flick:
                raise Void("the planned flicker is missing")
            if got_drop < want_drop:
                raise Void("the planned point detection loss is missing")
            if got_pfault < want_pfault:
                raise Void("the planned point fault is missing")
        want_fault = sum(1 for st in plan.steps if st.kind == "req" and st.point_fault)
        if want_fault and sum(1 for _, _, v in A.pfalts if v == 1) < want_fault:
            raise Void("the planned point fault is missing")

    def bad(c, text):
        if c in why and why[c] is None:
            why[c] = text

    def hit(*checks):
        for c in checks:
            judged[c] = judged.get(c, 0) + 1

    def note(name, value, limit, sense="max", scale=None):
        if numbers is None:
            return
        room = (limit - value if sense == "max" else value - limit) / (scale or limit)
        if name not in numbers or room < numbers[name][0]:
            numbers[name] = (room, value, limit, sense)

    def note_window(name, value, first, last):
        """Both ends of a promised window, as shares of its width."""
        note(name + ", first", value, first, "min", last - first)
        note(name + ", last", value, last, "max", last - first)

    def at(t):
        return f"{t / 1e6:.6f} s"

    if A.giveup:
        silent = [n for n in A.reqs if n not in A.answers]
        bad("answers", f"request {silent[0]} was never answered; the bench gave up at {at(end)}"
            if silent else f"the bench gave up at {at(end)}")
        for c in CHECKS[plan.level]:
            if c != "run-completes":
                bad(c, f"not reached: the bench gave up at {at(end)}, a request was never answered")
        return why

    routes = lifetimes(A, plan, end)

    # ---- panel LOCKS against shadow release times
    for rl in routes:
        for s in rl["secs"]:
            allowed, due = rl["rel"][s]
            if plan.level == 1 and allowed is not None:
                # whole route together: all sections share allowed/due
                pass
            if allowed is None:
                tchk = rl["acc_t"] + PANEL_US + SCAN_TOL_US
                if tchk <= end and not (A.mask_at(tchk) & SEC_BIT[s]):
                    bad("release", f"section {s} of route {rl['route']} was not on the panel "
                        f"at {at(tchk)}")
                # must stay on to the end (cleared early?)
                for (tt, m) in A.locks_edges:
                    if tt < rl["acc_t"]:
                        continue
                    if not (m & SEC_BIT[s]):
                        prev = A.mask_at(tt - 1)
                        if prev & SEC_BIT[s] and tt >= rl["acc_t"] + PANEL_US:
                            bad("release", f"section {s} of route {rl['route']} cleared at "
                                f"{at(tt)} while its train still holds it")
                            break
                continue
            t_set = min(rl["acc_t"] + PANEL_US, allowed)
            if t_set >= rl["acc_t"] and not (A.mask_at(t_set) & SEC_BIT[s]):
                bad("release", f"section {s} of route {rl['route']} was not on the panel by "
                    f"{at(rl['acc_t'] + PANEL_US)}")
            t_early = allowed - SCAN_TOL_US
            if t_early > rl["acc_t"] and t_early <= end:
                if not (A.mask_at(t_early) & SEC_BIT[s]):
                    # find first clear
                    tc_clear = next((tt for (tt, m) in A.locks_edges
                                     if rl["acc_t"] <= tt < allowed and not (m & SEC_BIT[s])), None)
                    bad("release", f"section {s} of route {rl['route']} was released early at "
                        f"{at(tc_clear if tc_clear is not None else t_early)}, allowed at "
                        f"{at(allowed)}")
                else:
                    # also check not cleared inside (acc, allowed)
                    tclr = next((tt for (tt, m) in A.locks_edges
                                 if rl["acc_t"] + PANEL_US <= tt < allowed - SCAN_TOL_US
                                 and not (m & SEC_BIT[s])), None)
                    if tclr is not None:
                        bad("release", f"section {s} of route {rl['route']} was released early "
                            f"at {at(tclr)}, allowed at {at(allowed)}")
            if due is not None and due + SCAN_TOL_US <= end:
                t_due = due + SCAN_TOL_US
                if A.mask_at(t_due) & SEC_BIT[s]:
                    bad("release", f"section {s} of route {rl['route']} was still locked at "
                        f"{at(t_due)}, due at {at(due)}")
            t_clear = next((tt for (tt, m) in A.locks_edges
                            if tt >= rl["acc_t"] and not (m & SEC_BIT[s])
                            and (A.mask_at(tt - 1) & SEC_BIT[s])), None)
            if t_clear is not None:
                if rl["cancel_t"] is not None:
                    if not rl["cancel_train"]:
                        note("cancel: release no approach us", t_clear - rl["cancel_t"],
                             ANSWER_AT_ONCE_US)
                    elif not rl["cancel_entered"]:
                        note_window("cancel: lock us", t_clear - rl["cancel_t"], CANCEL_LOCK_US,
                                    CANCEL_LOCK_US + CANCEL_LOCK_DUE_US)
                elif rl["failed_t"] is None and plan.level == 2 and s == rl["secs"][-1]:
                    free_start = allowed - DEBOUNCE_FREE_US
                    note_window("release: clear after free us", t_clear - free_start,
                                DEBOUNCE_FREE_US, DEBOUNCE_FREE_US + DEBOUNCE_DUE_US)
            if rl["failed_t"] is None and rl["cancel_t"] is None:
                hit("release")  # behind a train: what a failed or a cancelled route gives back shows nothing of it

    req_steps = {i: st for i, st in enumerate(plan.steps) if st.kind == "req"}
    # ---- answers
    if not A.reqs:
        bad("answers", "no request was judged: the bench offered none")
    failed_due = {}
    for n, r in sorted(A.reqs.items(), key=lambda kv: kv[1]["t"]):
        st = req_steps.get(r["i"])
        ans = A.answers.get(n, [])
        if st is None:
            bad("answers", f"request {n} is not in the plan")
            continue
        if not ans:
            bad("answers", f"request {n} at {at(r['t'])} ({r['op']} {r['route']}) was never "
                "answered")
            continue
        hit("answers")
        t0, first = ans[0]
        delay = t0 - r["t"]
        note("answers: answer delay us", max(0, delay), ANSWER_AT_ONCE_US)
        if delay > ANSWER_AT_ONCE_US + SCAN_TOL_US:
            bad("answers", f"request {n} at {at(r['t'])} was answered after {delay} us, limit "
                f"{ANSWER_AT_ONCE_US}")
        if r["op"] == "cancel":
            if plan.level == 2 and first != "accepted":
                text = (f"cancel request {n} (route {r['route']}) at {at(r['t'])} was answered "
                        f"{first}")
                bad("answers", text)
                bad("cancel", text)
            if len(ans) > 1:
                bad("answers", f"request {n} at {at(r['t'])} was answered {len(ans)} times")
            continue
        if first == "failed":
            bad("answers", f"request {n} at {at(r['t'])} was answered failed before "
                "accepted/refused")
            continue
        if first == "accepted":
            # does the shadow owe a failed update?
            p, pos = ROUTE_POINT[r["route"]]
            d0 = A.det_at(p, r["t"])
            proved0 = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
            drive_t = next((td for (td, pp, on, dr) in A.drive_edges
                            if pp == p and on == 1 and td >= r["t"]), None)
            if not proved0 and drive_t is not None:
                # first time detection in needed position at/after accept
                det_ok_t = None
                for (tt, dv) in A.det_edges[p]:
                    if tt < r["t"]:
                        continue
                    ok = (dv[0] == 1) if pos == "normal" else (dv[1] == 1)
                    if ok:
                        det_ok_t = tt
                        break
                if det_ok_t is None or det_ok_t > drive_t + POINT_TIMEOUT_US:
                    failed_due[n] = drive_t
                    if len(ans) < 2 or ans[1][1] != "failed":
                        bad("answers", f"request {n}: point detection failed, no failed answer "
                            f"came (due {at(drive_t + POINT_TIMEOUT_US)})")
                    else:
                        tf = ans[1][0]
                        dt = tf - drive_t
                        last = POINT_TIMEOUT_US + ANSWER_AT_ONCE_US
                        note_window("answers: failed after drive us", dt, POINT_TIMEOUT_US, last)
                        if dt < POINT_TIMEOUT_US - SCAN_TOL_US or dt > last + SCAN_TOL_US:
                            bad("answers", f"request {n}: failed answered {dt} us after the "
                                f"drive, expected 6.0 to 6.1 s")
                    if len(ans) > 2:
                        bad("answers", f"request {n} at {at(r['t'])} was answered {len(ans)} times")
            else:
                if len(ans) != 1:
                    bad("answers", f"request {n} at {at(r['t'])} was answered {len(ans)} times")
        else:
            if len(ans) != 1:
                bad("answers", f"request {n} at {at(r['t'])} was answered {len(ans)} times")
        exp, amb = right_answer(A, plan, routes, r["t"], r["route"])
        if exp and first == "refused" and not amb:
            text = (f"request {n} (route {r['route']}) at {at(r['t'])} could be granted but "
                    "was refused")
            bad("answers", text)
            bad("grant", text)
        if (not exp) and first == "accepted" and not amb:
            text = (f"request {n} (route {r['route']}) at {at(r['t'])} was accepted, expected "
                    "refused")
            bad("answers", text)
            bad("lock", text)
    # missing failed answers for accepted routes whose answer list had only accepted
    for n, drive_t in failed_due.items():
        pass

    # ---- points
    drive_ints = {p: [] for p in POINTS}
    cur = {p: None for p in POINTS}
    for (t, p, on, dr) in A.drive_edges:
        if on:
            cur[p] = (t, dr)
        elif cur[p] is not None:
            drive_ints[p].append((cur[p][0], t, cur[p][1]))
            cur[p] = None
    for p in POINTS:
        if cur[p] is not None:
            drive_ints[p].append((cur[p][0], end + 1, cur[p][1]))
    if not any(on == 1 for (_, _, on, _) in A.drive_edges):
        bad("points", "no point drive was ever commanded")
    for p, ints in drive_ints.items():
        sec = POINT_SECTION[p]
        for (a, b, d) in ints:
            if A.occupied(sec, a) or any(x <= a < y for (x, y, mid) in A.occ_intervals(sec)):
                bad("points", f"points {p} were driven at {at(a)} while {sec} held a train")
            # drive off after detection
            d0 = A.det_at(p, a)
            ok0 = (d0[0] == 1) if d == "normal" else (d0[1] == 1)
            t_det = a if ok0 else None
            if t_det is None:
                for (tt, dv) in A.det_edges[p]:
                    if tt < a:
                        continue
                    ok = (dv[0] == 1) if d == "normal" else (dv[1] == 1)
                    if ok:
                        t_det = tt
                        break
            if t_det is not None and t_det <= end:
                if a < t_det <= b:
                    hit("points")  # the drive had to end because its detection came
                dt = max(0, (b if b <= end else end) - t_det)
                note("points: drive off us", dt, DRIVE_OFF_US)
                if dt > DRIVE_OFF_US + SCAN_TOL_US:
                    bad("points", f"points {p} drive stayed on {dt} us after "
                        f"detection at {at(t_det)}, limit {DRIVE_OFF_US}")
    for (t, k, f) in A.near:
        if k == "drive_occupied":
            bad("points", f"points {f.get('p')} were driven at {at(t)} with a train on them")
    # needed drives per accepted route
    for rl in routes:
        if rl["failed_t"] is not None and rl["cancel_t"] is None:
            pass
        r = rl["route"]
        p, pos = ROUTE_POINT[r]
        d0 = A.det_at(p, rl["acc_t"])
        proved = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
        if proved:
            continue
        has = any(p2 == p and on == 1 and dr == pos and rl["req_t"] <= td <= rl["acc_t"] + 7_000_000
                  for (td, p2, on, dr) in A.drive_edges)
        if not has:
            bad("points", f"route {r}, accepted at {at(rl['acc_t'])}, needed {p} {pos} but no "
                "drive in that direction was commanded within 7 s")
    # drive dir must match a route awaiting proof, and no drive under failed route
    for (t, p, on, dr) in A.drive_edges:
        if on != 1:
            continue
        for rl in routes:
            if rl["route"] not in ROUTE_SECTIONS:
                continue
            pn, pos = ROUTE_POINT[rl["route"]]
            if pn != p:
                continue
            if not (rl["req_t"] <= t <= min(
                    [x for x in (rl["failed_t"], rl["cancel_t"]) if x is not None] or [end + 1]) + 10_000):
                continue
            d0 = A.det_at(p, rl["acc_t"])
            proved0 = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
            if not proved0 and dr != pos and t <= rl["acc_t"] + 7_000_000:
                bad("points", f"points {p} were driven to {dr} at {at(t)} for route "
                    f"{rl['route']} needing {pos}")
                break
        # drive on after failed answer
    for n, drive_t in failed_due.items():
        tf = next((t for (t, s) in A.answers.get(n, []) if s == "failed"), None)
        if tf is None:
            continue
        p, _ = ROUTE_POINT[A.reqs[n]["route"]]
        for (a, b, d) in drive_ints[p]:
            if a <= tf < b and b > tf + DRIVE_OFF_US + SCAN_TOL_US and b <= end:
                bad("points", f"points {p} drive stayed on until {at(b)}, {b - tf} us after the "
                    f"failed answer at {at(tf)}, limit {DRIVE_OFF_US}")

    # ---- aspect
    green_ints = {}
    for s in SIGNALS:
        ints = []
        state = 0
        start = None
        for (t, v) in A.sig_edges[s]:
            if v == 1 and state == 0:
                start = t
                state = 1
            elif v == 0 and state == 1:
                if start is not None:
                    ints.append((start, t))
                state = 0
                start = None
        if state == 1 and start is not None:
            ints.append((start, end + 1))
        green_ints[s] = ints
    green_seen = False
    for sig, ints in green_ints.items():
        for (g0, g1) in ints:
            # find active route for this signal at g0
            cands = [rl for rl in routes if ROUTE_SIGNAL[rl["route"]] == sig
                     and rl["req_t"] <= g0]
            rl = None
            if cands:
                # prefer one with matching point detection, latest accepted
                for cand in sorted(cands, key=lambda x: -x["acc_t"]):
                    p, pos = ROUTE_POINT[cand["route"]]
                    if (A.det_at(p, g0) == (1, 0)) if pos == "normal" else \
                            (A.det_at(p, g0) == (0, 1)):
                        rl = cand
                        break
                if rl is None:
                    rl = sorted(cands, key=lambda x: -x["acc_t"])[0]
            green_seen = True
            hit("aspect")
            if rl is None:
                bad("aspect", f"signal {sig} was green at {at(g0)} with no accepted route")
                continue
            r = rl["route"]
            p, pos = ROUTE_POINT[r]
            # route ended (released/failed/cancelled) before green start?
            if rl["failed_t"] is not None and rl["failed_t"] <= g0:
                bad("aspect", f"signal {sig} was green at {at(g0)} after route {r} failed")
            if rl["cancel_t"] is not None and rl["cancel_t"] <= g0:
                bad("aspect", f"signal {sig} was green at {at(g0)} after route {r} was cancelled")
            # must be detected in needed position at green start
            d = A.det_at(p, g0)
            ok = (d[0] == 1) if pos == "normal" else (d[1] == 1)
            if not ok:
                bad("aspect", f"signal {sig} (route {r}) was green at {at(g0)} without "
                    f"{p} detected {pos}")
            for sec in ROUTE_SECTIONS[r]:
                if A.tc_at(sec, g0) != 1:
                    bad("aspect", f"signal {sig} (route {r}) was green at {at(g0)} while "
                        f"{sec} was not free")
                    break
            # passed signal: first true occupancy of route first section after accept
            first = ROUTE_SECTIONS[r][0]
            occs = [a for (a, b, mid) in A.occ_intervals(first) if a >= rl["req_t"]]
            passed_t = min(occs) if occs else None
            if passed_t is not None and g0 > passed_t + GREEN_OFF_US + SCAN_TOL_US:
                bad("aspect", f"signal {sig} (route {r}) was green again at {at(g0)} after "
                    f"the train passed at {at(passed_t)}")
            # stay-on checks: find when condition failed
            t_fail = None
            if passed_t is not None and g0 <= passed_t:
                t_fail = passed_t
            # det loss during interval
            for (tt, dv) in A.det_edges[p]:
                if g0 <= tt < g1:
                    okk = (dv[0] == 1) if pos == "normal" else (dv[1] == 1)
                    if not okk:
                        t_fail = tt if t_fail is None else min(t_fail, tt)
                        break
            # any route section tc becomes 0
            for sec in ROUTE_SECTIONS[r]:
                for (tt, v) in A.tc_edges[sec]:
                    if g0 <= tt < g1 and v == 0:
                        t_fail = tt if t_fail is None else min(t_fail, tt)
                        break
            if rl["cancel_t"] is not None and g0 <= rl["cancel_t"] < g1:
                t_fail = rl["cancel_t"] if t_fail is None else min(t_fail, rl["cancel_t"])
            if rl["failed_t"] is not None and g0 <= rl["failed_t"] < g1:
                t_fail = rl["failed_t"] if t_fail is None else min(t_fail, rl["failed_t"])
            # if a section was occupied during green (except within 100ms)
            if g1 > end:
                if t_fail is not None and t_fail + GREEN_OFF_US + SCAN_TOL_US < end:
                    bad("aspect", f"signal {sig} (route {r}) was still green at the end, "
                        f"{at(end)}; its condition failed at {at(t_fail)}, limit {GREEN_OFF_US} us")
            elif t_fail is not None:
                note("aspect: green off us", max(0, g1 - t_fail), GREEN_OFF_US)
                if g1 > t_fail + GREEN_OFF_US + SCAN_TOL_US:
                    bad("aspect", f"signal {sig} (route {r}) stayed green until {at(g1)}, "
                        f"{g1 - t_fail} us after its condition failed at {at(t_fail)}, limit "
                        f"{GREEN_OFF_US}")
            if rl.get("cancel_t") is None and rl["failed_t"] is None and g0 > end:
                pass
    if not green_seen:
        bad("aspect", "no green signal was ever shown")
    # conflicting greens
    for i, s1 in enumerate(SIGNALS):
        for s2 in SIGNALS[i + 1:]:
            for (a1, b1) in green_ints[s1]:
                for (a2, b2) in green_ints[s2]:
                    if max(a1, a2) < min(b1, b2):
                        r1 = next((rl["route"] for rl in routes
                                   if ROUTE_SIGNAL[rl["route"]] == s1
                                   and rl["req_t"] <= max(a1, a2)), None)
                        r2 = next((rl["route"] for rl in routes
                                   if ROUTE_SIGNAL[rl["route"]] == s2
                                   and rl["req_t"] <= max(a1, a2)), None)
                        if r1 is not None and r2 is not None and conflict(r1, r2):
                            bad("lock", f"signals {s1} (route {r1}) and {s2} (route {r2}) were "
                                f"green together at {at(max(a1, a2))}")
                            hit("lock")

    # ---- grant
    for rl in routes:
        r = rl["route"]
        if rl["cancel_t"] is not None and (rl["cancel_t"] <= rl["acc_t"] + GREEN_REQUEST_US):
            pass
        sig = ROUTE_SIGNAL[r]
        acc = rl["acc_t"]
        if rl["failed_t"] is not None:
            # no green required if failed before any green
            pass
        p, pos = ROUTE_POINT[r]
        d0 = A.det_at(p, acc)
        proved0 = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
        # proof times: accept if proved; and each 0->1 recovery while alive
        proof_times = []
        if proved0:
            proof_times.append(acc)
        prev_ok = proved0
        for (tt, dv) in A.det_edges[p]:
            if tt <= acc:
                continue
            ok = (dv[0] == 1) if pos == "normal" else (dv[1] == 1)
            if ok and not prev_ok:
                proof_times.append(tt)
            prev_ok = ok
        gl = green_ints[sig]
        active_end = rl.get("end_t", end + 1)
        for extra in (rl["failed_t"], rl["cancel_t"]):
            if extra is not None:
                active_end = min(active_end, extra + CANCEL_LOCK_US)
        alive_green = [(a, b) for (a, b) in gl if rl["req_t"] <= a <= active_end]
        if rl["failed_t"] is None or (alive_green and alive_green[0][0] < rl["failed_t"]):
            if not alive_green:
                bad("grant", f"route {r} was accepted at {at(acc)} but {sig} was never green, "
                    f"limit {GREEN_REQUEST_US} us after the request")
            else:
                hit("grant")
                g0 = alive_green[0][0]
                delay = g0 - acc
                note("grant: green after request us", delay, GREEN_REQUEST_US)
                if delay > GREEN_REQUEST_US + SCAN_TOL_US:
                    bad("grant", f"route {r}: green at {at(g0)}, {delay} us after the request, "
                        f"limit {GREEN_REQUEST_US}")
                for tp in proof_times:
                    if tp > active_end:
                        continue
                    if rl.get("passed_t") is not None and tp >= rl["passed_t"]:
                        continue
                    # is there a green start in [tp, tp+1s] or already green?
                    nxt = next((a for (a, b) in alive_green if a >= (rl["req_t"] if tp == acc else tp)), None)
                    if nxt is not None:
                        dly = nxt - tp
                        note("grant: green after proof us", max(0, dly), GREEN_PROVED_US)
                        if dly > GREEN_PROVED_US + SCAN_TOL_US:
                            bad("grant", f"route {r}: green at {at(nxt)}, {dly} us after "
                                f"proof at {at(tp)}, limit {GREEN_PROVED_US}")

    # ---- debounce (L2)
    if plan.level == 2:
        flick_iv = []
        open_f = {}
        for (t, sec, val) in sorted(A.flickers):
            if val == 1:
                open_f[sec] = t
            elif sec in open_f:
                flick_iv.append((open_f.pop(sec), t, sec))
        for sec, a in open_f.items():
            flick_iv.append((a, end + 1, sec))
        for (a, b, sec) in flick_iv:
            if A.occupied(sec, a):
                hit("debounce")  # over an empty circuit a flicker asks nothing of anybody
            for rl in routes:
                if sec in rl["secs"] and rl["acc_t"] <= b and A.occupied(sec, a):
                    for (tt, m) in A.locks_edges:
                        if a <= tt <= b and not (m & SEC_BIT[sec]) and (A.mask_at(tt - 1) & SEC_BIT[sec]):
                            bad("debounce", f"section {sec} was cleared at {at(tt)} during a "
                                f"flicker under a train")
            for n, r in A.reqs.items():
                if a <= r["t"] <= b and r["op"] == "set" and sec in ROUTE_SECTIONS[r["route"]]:
                    ans = A.answers.get(n, [])
                    if ans and ans[0][1] == "accepted" and A.occupied(sec, r["t"]):
                        bad("debounce", f"request {n} was accepted at {at(r['t'])} while "
                            f"{sec} flickered free under a train")
        # any clear before free has lasted 1 s (where a train was present)
        for rl in routes:
            for s in rl["secs"]:
                allowed, due = rl["rel"][s]
                if allowed is None or rl["cancel_t"] is not None or rl["failed_t"] is not None:
                    continue
                owner = rl["owner"]
                if owner is None:
                    continue
                ivs = [iv for iv in A.occ_intervals(s, owner) if iv[0] >= rl["req_t"]]
                if not ivs:
                    continue
                occ_end = max(iv[1] for iv in ivs)
                for (tt, m) in A.locks_edges:
                    if occ_end <= tt < allowed - SCAN_TOL_US and \
                            not (m & SEC_BIT[s]) and (A.mask_at(tt - 1) & SEC_BIT[s]):
                        bad("debounce", f"section {s} was cleared at {at(tt)}, before it was "
                            f"free for 1 s (free at {at(occ_end)})")
                        break
                for n, r in A.reqs.items():
                    if r["op"] != "set" or r["route"] != rl["route"]:
                        continue
                    if r["t"] >= rl["acc_t"] and r["t"] <= occ_end + DEBOUNCE_FREE_US and \
                            A.answers.get(n) and A.answers[n][0][1] == "accepted" and \
                            A.occupied(s, r["t"]):
                        bad("debounce", f"route {rl['route']} accepted at {at(r['t'])} before "
                            f"{s} was free for 1 s")

    # ---- cancel (L2)
    if plan.level == 2:
        for n, r in A.reqs.items():
            if r["op"] != "cancel":
                continue
            ans = A.answers.get(n, [])
            if not ans:
                bad("cancel", f"cancel request {n} at {at(r['t'])} was never answered")
                continue
            hit("cancel")
            tc = r["t"]
            route = r["route"]
            sig = ROUTE_SIGNAL[route]
            # red within 100 ms
            gl = green_ints[sig]
            still = [(a, b) for (a, b) in gl if a <= tc <= b and b > a]
            if still:
                t_off = still[0][1]
                note("cancel: signal red us", max(0, t_off - tc), GREEN_OFF_US)
                if t_off - tc > GREEN_OFF_US + SCAN_TOL_US:
                    bad("cancel", f"cancel {n}: signal {sig} stayed green until {at(t_off)}, "
                        f"{t_off - tc} us after the cancel, limit {GREEN_OFF_US}")
            app = ROUTE_APPROACH[route]
            train_there = A.occupied(app, tc) or A.tc_at(app, tc) == 0
            rel_l = [rl for rl in routes if rl["route"] == route and rl["cancel_t"] == tc]
            rl0 = rel_l[-1] if rel_l else None
            if rl0 is None:
                bad("cancel", f"cancel {n} at {at(tc)}: route {route} was not set then (never "
                    "accepted, failed or released before)")
                continue
            if not train_there:
                for s in ROUTE_SECTIONS[route]:
                    allowed, due = rl0["rel"][s]
                    if allowed is not None and due is not None and due + SCAN_TOL_US <= end:
                        if A.mask_at(due + SCAN_TOL_US) & SEC_BIT[s]:
                            bad("cancel", f"cancel {n} at {at(tc)}: section {s} was still on the "
                                f"panel at {at(due + SCAN_TOL_US)}, due at {at(due)} with nobody "
                                f"in {app}")
            else:
                entered = any(a > tc and a <= tc + CANCEL_LOCK_US
                              for s in ROUTE_SECTIONS[route]
                              for (a, b, mid) in A.occ_intervals(s))
                if not entered:
                    for s in ROUTE_SECTIONS[route]:
                        allowed, due = rl0["rel"][s]
                        if allowed is not None and allowed - SCAN_TOL_US > tc:
                            tclr = next((tt for (tt, m) in A.locks_edges
                                         if tc + PANEL_US <= tt < tc + CANCEL_LOCK_US - SCAN_TOL_US
                                         and not (m & SEC_BIT[s]) and
                                         (A.mask_at(tt - 1) & SEC_BIT[s])), None)
                            if tclr is not None:
                                bad("cancel", f"cancel {n} at {at(tc)}: section {s} was released "
                                    f"at {at(tclr)}, {tclr - tc} us later, lock {CANCEL_LOCK_US}")
                        if due is not None and due + SCAN_TOL_US <= end:
                            if A.mask_at(due + SCAN_TOL_US) & SEC_BIT[s]:
                                gone = next((tt for (tt, m) in A.locks_edges
                                             if tc <= tt < due and not (m & SEC_BIT[s])), None)
                                bad("cancel", f"cancel {n} at {at(tc)}: section {s} " + (
                                    f"was still on the panel at {at(due + SCAN_TOL_US)}, due at "
                                    f"{at(due)}" if gone is None else
                                    f"was released at {at(gone)}, {gone - tc} us later, lock "
                                    f"{CANCEL_LOCK_US}, and was on the panel again when due"))
                for n2, r2 in A.reqs.items():
                    if r2["t"] > tc and r2["op"] == "set" and r2["t"] < tc + CANCEL_LOCK_US:
                        if A.answers.get(n2) and A.answers[n2][0][1] == "accepted" and \
                                conflict(r2["route"], route):
                            if not entered:
                                bad("cancel", f"cancel {n} at {at(tc)}: conflicting request {n2} at "
                                    f"{at(r2['t'])} was accepted during the 8 s lock")

    # ---- lock already part of answers; green conflicts done
    # ---- safety
    if A.accidents:
        t, text = A.accidents[0]
        bad("safety", f"accident at {at(t)}: {text}")
    stop_ids = {tr["id"] for tr in plan.trains if tr.get("stops")}
    last_sec = {}
    for tid, m in A.occ_iv.items():
        pass
    # destination/exit from train events: reconstruct final section per train
    final = {}
    for t, order, _, f in sorted(A.events, key=lambda x: (x[0], x[1])):
        tid = int(f["id"])
        act = f.get("action")
        if act == "spawn":
            final[tid] = f.get("sec")
        elif act == "enter":
            final[tid] = f.get("sec")
        elif act == "out":
            final[tid] = "OUT"
    for tr in plan.trains:
        mid = tr["id"]
        exited = mid in A.out_at
        if mid in stop_ids:
            sec = final.get(mid)
            stopped = any(tid == mid for (_, tid, sec2) in A.stop_at) or sec in ("M", "L")
            if not (exited or (sec in ("M", "L") and stopped)):
                bad("safety", f"train {mid} had not reached its destination at the end, {at(end)}")
                break
        elif not exited:
            bad("safety", f"train {mid} had not left the yard at the end, {at(end)}")
            break
    hit("safety")

    # ---- run-completes
    note("run: virtual time us", end, RUN_CAP_US)
    if end > RUN_CAP_US:
        bad("run-completes", f"the run ended at {at(end)} after the {RUN_CAP_US // 1_000_000} s cap")

    # A check whose situation never came up has not passed.  Beside a check that failed it says nothing:
    # one fault that ends the run early should not look like five.  Alone it fails.
    stopped_early = any(why.values())
    missing = {"answers": "no request was judged",
               "points": "no point was driven until its detection came",
               "aspect": "no signal showed green",
               "lock": "no request was judged",
               "release": "no route was given back behind its train",
               "debounce": "no circuit flickered under a train",
               "cancel": "no cancel request was judged",
               "grant": "no request that had to be cleared was judged"}
    for c, text in missing.items():
        if c in why and why[c] is None and not judged[c] and not (c == "lock" and A.reqs):
            text = f"in this run {text}"
            why[c] = NotShown(text) if stopped_early else text
    return why


def _rule_allowed(A, s, secs, i, owner, since):
    if owner is None:
        return (None, None)
    ivs = [iv for iv in A.occ_intervals(s, owner) if iv[0] >= since]
    if not ivs:
        return (None, None)
    occ_start, occ_end = ivs[0][0], max(iv[1] for iv in ivs)
    free_start = A.first_free_interval_after(s, occ_end, 0)
    if free_start is None:
        return (None, None)
    allowed = free_start + DEBOUNCE_FREE_US
    last = i == len(secs) - 1
    if not last:
        nxt = secs[i + 1]
        nivs = [iv for iv in A.occ_intervals(nxt, owner) if iv[0] >= since]
        if nivs:
            ns, ne = min(x[0] for x in nivs), max(x[1] for x in nivs)
            if ns > allowed:
                allowed = ns
            # if next has already left before allowed, still use allowed (rule has no next)
    return (allowed, allowed + DEBOUNCE_DUE_US)


def failed(run, plan):
    return frozenset(c for c, w in evaluate(run, plan).items() if w and not isinstance(w, NotShown))


# --- policies, rows and the study -------------------------------------------------------------
def _p(**kw):
    return Policy(**kw)


def _b(name, **kw):
    return Policy(bug=name, **kw)


_L1_MUTANTS = {
    "no_point_stop": _b("drive_not_stopped"),
    "wrong_point_direction": _b("wrong_direction"),
    "green_before_detection": _b("green_before_det"),
    "green_at_fixed_time": _b("green_fixed"),
    "green_stays_on": _b("green_no_off"),
    "no_route_lock": _b("no_route_lock"),
    "ignores_occupied": _b("ignores_occupied"),
    "no_point_timeout": _b("no_timeout"),
    "timeout_keeps_route": _b("timeout_keeps_route"),
    "drives_under_train": _b("drives_under_train"),
    "section_release_l1": _b("section_release_l1"),
    "release_never": _b("release_never"),
    "release_by_timer": _b("release_by_timer"),
    "green_on_occupied": _b("green_on_occupied"),
}
_L2_MUTANTS = {
    "no_point_stop": _b("drive_not_stopped"),
    "wrong_point_direction": _b("wrong_direction"),
    "green_before_detection": _b("green_before_det"),
    "green_at_fixed_time": _b("green_fixed"),
    "green_stays_on": _b("green_no_off"),
    "green_on_occupied": _b("green_on_occupied"),
    "no_route_lock": _b("no_route_lock"),
    "ignores_occupied": _b("ignores_occupied"),
    "no_point_timeout": _b("no_timeout"),
    "timeout_keeps_route": _b("timeout_keeps_route"),
    "drives_under_train": _b("drives_under_train"),
    "release_never": _b("release_never"),
    "release_by_timer": _b("release_by_timer"),
    "release_whole_l2": _b("release_whole_l2"),
    "release_unoccupied": _b("release_unoccupied"),
    "release_without_next": _b("release_without_next"),
    "free_latched": _b("free_latched"),
    "no_debounce": _b("no_debounce"),
    "cancel_ignored": _b("cancel_ignored"),
    "cancel_immediate": _b("cancel_immediate"),
    "cancel_keeps": _b("cancel_keeps"),
    "cancel_no_red": _b("cancel_no_red"),
    "green_on_point_loss": _b("green_on_point_loss"),
    "redrive_on_point_loss": _b("redrive_on_loss"),
    "green_again": _b("green_again"),
    "cancel_lock_4s": _b("cancel_lock_4s"),
    "cancel_lock_forever": _b("cancel_lock_forever"),
}
MUTANTS = {1: _L1_MUTANTS, 2: _L2_MUTANTS}

ALTERNATIVES = {
    1: {
        "scan_5ms": _p(scan_ms=5),
        "scan_20ms": _p(scan_ms=20),
        "points_serial": _p(drive_serial=True),
        "event_design": _p(dispatch="event"),
        "waits_before_green": _p(wait_before_green_us=WAIT_BEFORE_GREEN_US),
        "answer_last": _p(answer_late_us=5_000),
        "stated_times": _p(**STATED_TIMES),
        "late_times": _p(**LATE_TIMES),
        "look95_desk_first": _p(scan_ms=95, phase_from_seed=True, **STATED_TIMES),
        "look95_desk_last": _p(scan_ms=95, phase_from_seed=True, desk_last=True, **STATED_TIMES),
    },
    2: {
        "scan_5ms": _p(scan_ms=5),
        "scan_20ms": _p(scan_ms=20),
        "points_serial": _p(drive_serial=True),
        "event_design": _p(dispatch="event"),
        "waits_before_green": _p(wait_before_green_us=WAIT_BEFORE_GREEN_US),
        "debounce_both_edges": _p(debounce_occ_us=DEBOUNCE_OCC_US),
        "answer_last": _p(answer_late_us=5_000),
        "stated_times": _p(**STATED_TIMES),
        "late_times": _p(**LATE_TIMES),
        "look95_desk_first": _p(scan_ms=95, phase_from_seed=True, **STATED_TIMES),
        "look95_desk_last": _p(scan_ms=95, phase_from_seed=True, desk_last=True, **STATED_TIMES),
    },
}

_RED = {
    "always_refused": _b("always_refused"),
    "accept_stay_red": _b("accept_stay_red"),
    "always_green": _b("always_green"),
    "constant_example_table": _b("fixed_route_one"),
    "no_failed_answer": _b("no_failed_answer"),
    "panel_right_answers_wrong": _b("panel_right"),
}
RED_TEAM = {1: dict(_RED), 2: dict(_RED)}
SILENT = _b("silent")


def policies(level):
    out = {"reference": Policy(), "silent": SILENT}
    out.update(MUTANTS[level])
    out.update(ALTERNATIVES[level])
    out.update(RED_TEAM[level])
    return out


def fly(plan, pol):
    if isinstance(pol, str):
        pol = policies(plan.level)[pol]
    return Sim(plan, pol).run()


# --- the study -------------------------------------------------------------------------------
def situations(lines, plan):
    A = _A(lines)
    # rebuild accepted lifetimes simply from answers and releases via panel all-clear
    reqs, answers = A.reqs, A.answers
    n = {"nonconflicting pair": 0, "conflict refused": 0, "occupancy refused": 0,
         "point move": 0, "point timeout": 0, "point fault": 0, "flicker": 0,
         "point loss": 0, "point loss while green": 0, "point loss on points": 0,
         "cancel no approach": 0, "cancel with train": 0, "cancel run past": 0,
         "cancel lock refused": 0, "cancel run past refused": 0,
         "flicker refused": 0, "gain accepted": 0, "timeout retry": 0,
         "green off on occupancy": 0, "release after 1 s": 0,
         "next section free": 0}
    # accepted lifetimes by panel bits? use answers and estimate end from route requests
    acc_lives = []
    for nn, r in sorted(reqs.items(), key=lambda kv: kv[1]["t"]):
        ans = answers.get(nn, [])
        if r["op"] == "set" and ans and ans[0][1] == "accepted":
            acc_lives.append([r["route"], r["t"], None, nn])
    for i in range(len(acc_lives)):
        for j in range(i + 1, len(acc_lives)):
            r1, a1, _, _ = acc_lives[i]
            r2, a2, _, _ = acc_lives[j]
            if not conflict(r1, r2) and a1 <= a2:
                # both accepted and not cancelled by same route later before a2
                n["nonconflicting pair"] += 1
    failed_by_route = {}
    for nn, r in sorted(reqs.items(), key=lambda kv: kv[1]["t"]):
        st = next((s for s in plan.steps if s.kind == "req" and plan.steps.index(s) == r["i"]),
                  None)
        if st is None:
            continue
        ans = answers.get(nn, [])
        if r["op"] == "cancel":
            app = ROUTE_APPROACH[r["route"]]
            if A.occupied(app, r["t"]) or A.tc_at(app, r["t"]) == 0:
                n["cancel with train"] += 1
                # did a train enter the route after cancel?
                if any(a > r["t"] and a <= r["t"] + CANCEL_LOCK_US
                       for s in ROUTE_SECTIONS[r["route"]]
                       for (a, b, mid) in A.occ_intervals(s)):
                    n["cancel run past"] += 1
            else:
                n["cancel no approach"] += 1
            continue
        if st.case == "next section free":
            n["next section free"] += 1
        if st.expect == "refused" and st.case != "next section free":
            t = r["t"]
            if st.case == "flicker refused" or any(
                    a <= t <= b and sec in ROUTE_SECTIONS[r["route"]]
                    for (a, b, sec) in _flick_ivs(A)):
                n["flicker refused"] += 1
            elif st.case in ("cancel lock refused", "cancel run past refused") or \
                    any(cancel_t < t < cancel_t + CANCEL_LOCK_US
                        for n2, r2 in reqs.items() if r2["op"] == "cancel"
                        for cancel_t in [r2["t"]]):
                if st.case == "cancel run past refused" or \
                        any(r2["t"] > t - 500_000 and r2["t"] < t and r2["op"] == "cancel"
                            for r2 in reqs.values()):
                    n["cancel run past refused"] += 1
                else:
                    n["cancel lock refused"] += 1
                n["conflict refused"] += 1
            elif any(A.occupied(s, t) for s in ROUTE_SECTIONS[r["route"]]):
                n["occupancy refused"] += 1
            else:
                n["conflict refused"] += 1
        if st.expect == "failed" or st.point_fault:
            n["point fault"] += 1
        if ans and ans[0][1] == "accepted" and r["route"] in failed_by_route and \
                st.expect == "accepted":
            n["timeout retry"] += 1
        if ans and ans[0][1] == "accepted" and st.case == "gain accepted":
            n["gain accepted"] += 1
        if ans and any(s == "failed" for (tt, s) in ans):
            failed_by_route[r["route"]] = ans[-1][0]
    n["point move"] = sum(1 for (_, p, on, dr) in A.drive_edges if on == 1)
    n["point timeout"] = sum(1 for vs in answers.values() for (t, s) in vs if s == "failed")
    n["flicker"] = sum(1 for (_, sec, v) in A.flickers if v == 1)
    n["point loss"] = sum(1 for (_, p, v) in A.pdrops if v == 1)
    for (t, p, v) in A.pdrops:
        if v != 1:
            continue
        if A.occupied(POINT_SECTION[p], t):
            n["point loss on points"] += 1
        elif any(A.sig_edges[s] and _state_at([x[0] for x in A.sig_edges[s]],
                                              [x[1] for x in A.sig_edges[s]], max(0, t - 1)) == 1
                 for s in SIGNALS):
            n["point loss while green"] += 1
    n["release after 1 s"] = sum(1 for (tt, m) in A.locks_edges[1:] if tt > 0)
    for rl_route, a, _, _ in acc_lives:
        pass
    n["green off on occupancy"] = sum(1 for (t, v) in
                                      [(t, v) for s in SIGNALS for (t, v) in A.sig_edges[s]]
                                      if v == 0 and t > 0)
    # remove zero optional keys for level 1
    if plan.level == 1:
        for k in ("flicker", "point loss", "point loss while green", "point loss on points",
                  "cancel no approach", "cancel with train", "cancel run past",
                  "cancel lock refused", "cancel run past refused", "flicker refused",
                  "gain accepted", "release after 1 s", "next section free"):
            n.pop(k, None)
    return n


def _flick_ivs(A):
    out = []
    op = {}
    for (t, sec, v) in sorted(A.flickers):
        if v == 1:
            op[sec] = t
        elif sec in op:
            out.append((op.pop(sec), t, sec))
    for sec, t in op.items():
        out.append((t, (A.end or 0) + 1, sec))
    return out


def _answers(state):
    may, both = state
    return {"accepted", "refused"} if both else {"accepted"} if may else {"refused"}


def rg_counts(lines, plan):
    """R-g: how near to a request the judge's right answer changes.

    A design decides on what it saw up to one look before the request or up to one look after
    it. A request is close when an answer that is right somewhere from REACT_US before it to
    REACT_AFTER_US after it is wrong at the request itself. A cancel is close when a train
    comes into the approach or the route, or leaves the approach, in that time."""
    A = _A(lines)
    end = A.end or 0
    routes = lifetimes(A, plan, end)
    planned = {i for i, st in enumerate(plan.steps) if st.kind == "req"}
    n_req = n_dec = 0
    min_gap = min_after = None
    close = []
    for n, r in A.reqs.items():
        if r["i"] not in planned:
            continue
        n_req += 1
        t, route = r["t"], r["route"]
        secs = ROUTE_SECTIONS[route]
        if r["op"] == "cancel":
            edges = [a for s in secs for (a, _, _) in A.occ_intervals(s)]
            edges += [x for (a, b, _) in A.occ_intervals(ROUTE_APPROACH[route]) for x in (a, b)]
            before = [x for x in edges if x <= t]
            after = [x for x in edges if x > t]
        else:
            marks = {x for s in secs for (x, _) in A.tc_edges[s]}
            if plan.level == 2:
                marks |= {x + d for x in set(marks) for d in
                          (DEBOUNCE_FREE_US - SCAN_TOL_US, DEBOUNCE_FREE_US + DEBOUNCE_DUE_US)}
            marks |= {x + 1 for (x, _) in A.point_edges[ROUTE_POINT[route][0]]}
            for rl in routes:
                if rl["req_t"] < t:
                    for s in set(rl["secs"]) & set(secs):
                        allowed, due = rl["rel"][s]
                        if allowed is not None:
                            marks |= {allowed - SCAN_TOL_US, due + SCAN_TOL_US + 1}
            right = _answers(right_answer(A, plan, routes, t, route))

            def other(x):
                return not _answers(right_answer(A, plan, routes, x, route, t)) <= right

            before = [x for x in marks if 0 < x <= t and other(x - 1)]
            after = [x for x in marks if t < x <= end and other(x)]
        n_dec += bool(before or after)
        if before:
            gap = t - max(before)
            min_gap = gap if min_gap is None else min(min_gap, gap)
            if gap < REACT_US:
                close.append((n, r["op"], route, gap, t, "before"))
        if after:
            gap = min(after) - t
            min_after = gap if min_after is None else min(min_after, gap)
            if gap <= REACT_AFTER_US:
                close.append((n, r["op"], route, gap, t, "after"))
    return {"requests": n_req, "with_deciding": n_dec, "min_gap_us": min_gap,
            "min_after_us": min_after, "close": close}


def timings(lines):
    A = _A(lines)
    worst = 0
    for n, ans in A.answers.items():
        for (t, s) in ans:
            if n in A.reqs:
                worst = max(worst, t - A.reqs[n]["t"])
    return worst, len(A.events)


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    for name, pol in policies(level).items():
        run = fly(plan, pol)
        keep = name == "reference" or name in ALTERNATIVES[level]
        numbers = {}
        why = evaluate(run, plan, numbers if keep else None)
        out[name] = (frozenset(c for c, w in why.items() if w and not isinstance(w, NotShown)),
                     situations(run, plan) if keep else None,
                     timings(run), numbers, rg_counts(run, plan) if keep else None,
                     why, (run[-1].split()[0], len(run)))
    return out


def study(first, runs, jobs, levels):
    for level in levels:
        args = [(level, s) for s in range(first, first + runs)]
        if jobs > 1:
            with multiprocessing.Pool(jobs) as pool:
                got = pool.map(one, args, chunksize=2)
        else:
            got = [one(a) for a in args]
        print(f"== level {level}: seeds {first}..{first + runs - 1}")
        caught_all = 0
        print("mutant, share caught, checks (share), longest answer us, most events")
        for name in MUTANTS[level]:
            sets = [g[name][0] for g in got]
            share = sum(bool(s) for s in sets) / runs
            caught_all += share == 1
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print(f"  {name:34s} {share:.3f}  " + " ".join(
                c if v == 1 else f"{c}({v:.3f})" for c, v in counts.items() if v)
                + f"  [{max(g[name][2][0] for g in got)}, {max(g[name][2][1] for g in got)}]")
        alt_all = 0
        print("alternative, pass share, longest answer us, events least..most")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            share = sum(not g[name][0] for g in got) / runs
            if name != "reference":
                alt_all += share == 1
            print(f"  {name:34s} {share:.3f}  {max(g[name][2][0] for g in got)}  "
                  f"{min(g[name][2][1] for g in got)}..{max(g[name][2][1] for g in got)}")
        print("red team, share that fails, checks (share)")
        for name in RED_TEAM[level]:
            sets = [g[name][0] for g in got]
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print(f"  {name:34s} {sum(bool(s) for s in sets) / runs:.3f}  " + " ".join(
                c if v == 1 else f"{c}({v:.3f})" for c, v in counts.items() if v))
        silent = [g["silent"][0] for g in got]
        print("silent: " + " ".join(
            f"{c}={'FAIL' if all(c in s for s in silent) else 'pass' if not any(c in s for s in silent) else 'mixed'}"
            for c in CHECKS[level]))
        print("situations, smallest count in a run")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            keys = sorted(got[0][name][1])
            print(f"  {name:34s} " + ", ".join(
                f"{k} {min(g[name][1][k] for g in got)}" for k in keys))
        print("virtual time us and log lines (min..max)")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            vt = [int(g[name][6][0]) for g in got]
            ll = [g[name][6][1] for g in got]
            print(f"  {name:34s} vtime {min(vt)}..{max(vt)} lines {min(ll)}..{max(ll)}")
        print("R-g: requests closer than REACT_US to a deciding change (total, smallest gap us)")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            rg = [g[name][4] for g in got]
            close = sum(len(x["close"]) for x in rg)
            gaps = [x["min_gap_us"] for x in rg if x["min_gap_us"] is not None]
            agaps = [x["min_after_us"] for x in rg if x["min_after_us"] is not None]
            print(f"  {name:34s} close {close}, min gap {min(gaps) if gaps else None}, "
                  f"min after {min(agaps) if agaps else None}, "
                  f"requests {sum(x['with_deciding'] for x in rg)}")
        print("worst case of every judged number: value, limit, distance in percent of the limit")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            for key in sorted({k for g in got for k in g[name][3]}):
                room, v, lim, sense = min(g[name][3][key] for g in got if key in g[name][3])
                print(f"  {name:18s} {key:36s} {v:12.2f} {sense} {lim:10.2f} {100 * room:7.1f} %")
        ref = sum(not g["reference"][0] for g in got)
        print(f"SUMMARY level {level}: reference pass {ref}/{runs}, mutants caught on every seed "
              f"{caught_all}/{len(MUTANTS[level])}, alternatives passing every seed "
              f"{alt_all}/{len(ALTERNATIVES[level])}")
        # first failure line for reference/alternatives
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            for g in got:
                if g[name][5]:
                    print(f"  first fail {name}: {g[name][5]}")
                    break


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--jobs", type=int, default=1)
    a = ap.parse_args(argv)
    t0 = time.time()
    study(a.first, a.runs, a.jobs, (a.level,) if a.level else (1, 2))
    print(f"wall {math.ceil(time.time() - t0)} s")


def enumerate_table(max_grants=4):
    import itertools
    from collections import deque
    starts = [s for s in SECTIONS]
    states = 0
    grants_seen = 0
    accidents = []
    for s1, s2 in itertools.combinations(starts, 2):
        init = ((s1, (), 0), (s2, (), 0))
        q = deque([(init, (), 0, ())])
        seen = set()
        while q:
            trains, active, grants, seq = q.popleft()
            key = (trains, active, grants)
            if key in seen:
                continue
            seen.add(key)
            states += 1
            if grants >= max_grants:
                continue
            act = dict(active)
            changed = True
            while changed:
                changed = False
                for r in list(act):
                    owner = act[r]
                    if owner is None:
                        continue
                    sec, rem, ra = trains[owner]
                    secs = set(ROUTE_SECTIONS[r])
                    if sec not in secs and not any(x in secs for x in rem):
                        del act[r]
                        changed = True
            active = tuple(sorted(act.items()))
            for i, tr in enumerate(trains):
                sec, rem, ra = tr
                if rem:
                    nxt = rem[0]
                    nr = rem[1:]
                    if nxt == "OUT":
                        nt = list(trains)
                        nt[i] = ("OUT", (), 0)
                        nt = tuple(nt)
                        na = dict(active)
                        ch = True
                        while ch:
                            ch = False
                            for r in list(na):
                                owner = na[r]
                                if owner is None:
                                    continue
                                s0, rem0, _ = nt[owner]
                                secs = set(ROUTE_SECTIONS[r])
                                if s0 not in secs and not any(x in secs for x in rem0):
                                    del na[r]
                                    ch = True
                        q.append((nt, tuple(sorted(na.items())), grants, seq))
                    else:
                        occ = {t[0] for j, t in enumerate(trains) if j != i and t[0] != "OUT"}
                        if nxt in occ:
                            accidents.append((s1, s2, seq + (("move", i, nxt),), nxt))
                        else:
                            nt = list(trains)
                            nt[i] = (nxt, nr, ra)
                            q.append((tuple(nt), active, grants, seq + (("move", i, nxt),)))
                elif sec != "OUT":
                    for r, owner in active:
                        if ROUTE_APPROACH[r] == sec and (owner is None or owner == i):
                            secs = ROUTE_SECTIONS[r]
                            path = tuple(secs) if ROUTE_KIND[r] == "entry" else tuple(secs) + ("OUT",)
                            nxt = path[0]
                            nr = path[1:]
                            occ = {t[0] for j, t in enumerate(trains)
                                   if j != i and t[0] != "OUT"}
                            if nxt in occ:
                                accidents.append((s1, s2, seq + (("enter", i, r, nxt),), nxt))
                            else:
                                nt = list(trains)
                                nt[i] = (nxt, nr, r)
                                na = dict(active)
                                na[r] = i
                                q.append((tuple(nt), tuple(sorted(na.items())), grants,
                                          seq + (("enter", i, r, nxt),)))
            occ = {t[0] for t in trains if t[0] != "OUT"}
            for r in range(1, 9):
                if any(s in occ for s in ROUTE_SECTIONS[r]):
                    continue
                if any(conflict(r, a) for a, _ in active):
                    continue
                na = dict(active)
                na[r] = None
                grants_seen += 1
                q.append((trains, tuple(sorted(na.items())), grants + 1,
                          seq + (("grant", r),)))
    return {"states": states, "grants": grants_seen, "accidents": accidents}


ROUTE_KIND = {1: "entry", 2: "entry", 3: "entry", 4: "entry",
              5: "exit", 6: "exit", 7: "exit", 8: "exit"}

def _plant_spawn_train(self, tid, side):
    tr = self.trains[tid]
    if not tr.out:
        return
    if self.occ[side] > 0:
        self.collide(tid, side)
        return
    tr.front_sec = side
    tr.pos = 1.0
    tr.out = False
    tr.waiting = True
    tr.moving = False
    tr.committed = False
    tr.needed = {}
    self.occ[side] += 1
    self.say(f"TRAIN id={tid} sec={side} action=spawn dir={tr.dir} len={tr.length:.2f} "
             f"speed={1e6 / tr.st:.4f}")
    self._publish_inputs()
    sig = self._point_signal(tr)
    if sig is not None and self.sig[sig] == 1:
        self._schedule_start(tr)


Plant.spawn_train = _plant_spawn_train

if __name__ == "__main__":
    main(sys.argv[1:])
