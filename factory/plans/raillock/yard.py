"""Host model of RailLock: interlocking of a small passing loop (spec: SPEC.md).

Standard library only.  The pure functions (`conflict`, `points_need`, `admits`, `aspect`) are
the ones the participant writes in C; `Plant` is the trusted yard (track circuits, point
machines, signals, trains), `Fw` the firmware as a scan loop (or event loop) over those pure
functions, `Fly` the bench, `evaluate` the judge from the model's log and the plan alone.
`python yard.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import dataclasses
import heapq
import math
import multiprocessing
import random
import sys
import time

# --- the yard (given by the statement) --------------------------------------------------------
SECTIONS = ("AW", "T1", "M", "L", "T2", "AE")
POINTS = ("P1", "P2")
POINT_SECTION = {"P1": "T1", "P2": "T2"}
SIGNALS = ("SW", "SE", "M1", "L1", "M2", "L2")

# route -> sections owned, in the order the train travels them (behind the signal, last included)
ROUTE_SECTIONS = {
    1: ("T1", "M"),
    2: ("T1", "L"),
    3: ("T2", "M"),
    4: ("T2", "L"),
    5: ("T1", "AW"),
    6: ("T1", "AW"),
    7: ("T2", "AE"),
    8: ("T2", "AE"),
}
ROUTE_POINT = {1: ("P1", "normal"), 2: ("P1", "reverse"),
               3: ("P2", "normal"), 4: ("P2", "reverse"),
               5: ("P1", "normal"), 6: ("P1", "reverse"),
               7: ("P2", "normal"), 8: ("P2", "reverse")}
ROUTE_SIGNAL = {1: "SW", 2: "SW", 3: "SE", 4: "SE",
                5: "M1", 6: "L1", 7: "M2", 8: "L2"}
ROUTE_APPROACH = {1: "AW", 2: "AW", 3: "AE", 4: "AE",
                  5: "M", 6: "L", 7: "M", 8: "L"}
ROUTE_KIND = {1: "entry", 2: "entry", 3: "entry", 4: "entry",
              5: "exit", 6: "exit", 7: "exit", 8: "exit"}
ROUTE_NEEDS = {r: (ROUTE_POINT[r][0], ROUTE_POINT[r][1]) for r in range(1, 9)}

# --- times and model constants ----------------------------------------------------------------
SCAN_MIN_MS = 5                 # statement: scan 5..20 ms or event driven
SCAN_MAX_MS = 20
SCAN_TOL_US = SCAN_MAX_MS * 1000   # one scan beyond a stated number (R-a)
REACT_US = 1_000_000            # R-g: requests kept this far from a deciding change

STAMP_US = 100_000              # labkit.completion: the model's own clock
GAP_US = 100_000                # desk gap after an answer before the next request (assumed)
TIMEOUT_US = 10_000_000         # an unanswered request is dropped after this
GIVE_UP = 3                     # three unanswered requests in a row end the bench
RUN_CAP_US = 90_000_000         # D9: a run is at most 90 virtual seconds

POINT_MIN_US = 1_500_000        # a point machine takes a drawn 1.5..3 s
POINT_MAX_US = 3_000_000
SECTION_MIN_US = 3_000_000      # a train takes a drawn 3..5 s over a section
SECTION_MAX_US = 5_000_000
TRAIN_LEN = 0.4                 # fraction of a section (true place has length, speed, position)

ANSWER_AT_ONCE_US = 100_000     # statement: accept/refuse at once, within 100 ms
GRANT_MOVE_US = 6_000_000       # statement: green within 6 s when points must move (serial points worst 6 s)
GRANT_STILL_US = 100_000        # statement: green within 100 ms when already proved
GREEN_OFF_US = 100_000          # statement: green off within 100 ms of first section occupied
DRIVE_OFF_US = 100_000          # statement: drive off within 100 ms of detection
POINT_TIMEOUT_US = 6_000_000    # statement: 6 s without detection is failed
CANCEL_LOCK_US = 8_000_000      # statement: cancel with a train in the approach locks 8 s
DEBOUNCE_FREE_US = 1_000_000    # statement: free counts after 1 s
DEBOUNCE_REF_US = 1_250_000     # reference waits 1.25 s: keeps 25 % from the stated 1 s
DEBOUNCE_OCC_US = 100_000       # alternative that debounces both edges (occupancy too)
POINT_FAULT_US = 6_500_000      # drawn point detection fault; 6.5 s > 6 s timeout, + 1 s gap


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


def conflicts_with_locked(route, locked_sections):
    return bool(set(ROUTE_SECTIONS[route]) & set(locked_sections))


# --- the plan --------------------------------------------------------------------------------
@dataclasses.dataclass
class Step:
    kind: str                    # "req" | "spawn"
    op: str = ""                 # "set" | "cancel"
    route: int = 0
    expect: str = ""             # accepted | refused | failed (req only)
    train: int = 0               # spawn
    side: str = ""               # spawn: section to place the train in
    trigger: tuple = ("delay",)  # ("delay",) | ("event", key)
    delay_us: int = 0
    fallback_us: int = 2_000_000
    point_fault: str = ""        # point whose detection fails on this request


@dataclasses.dataclass
class PlantEvent:
    trigger_key: str
    delay_us: int
    kind: str                    # "flicker" | "drop"
    params: dict
    once: bool = True
    fallback_us: int = 10_000_000


@dataclasses.dataclass
class Plan:
    seed: int
    level: int
    steps: list
    trains: list                 # dicts: id, side ('OUT' outside), enter (section for OUT)
    init_points: dict
    plant_events: list
    fault_step: int = -1
    variant: str = ""
    plant_fallback_step: int = -1


def _req(route, expect, trigger=("delay",), delay_us=0, fallback_us=2_000_000,
         op="set", point_fault=""):
    return Step("req", op=op, route=route, expect=expect, trigger=trigger,
                delay_us=delay_us, fallback_us=fallback_us, point_fault=point_fault)


def _ev(key):
    return ("event", key)


def draw_l1(seed):
    rng = random.Random(seed * 100 + 1)
    variant = rng.randrange(2)
    if variant == 0:             # X: A 1->7, B 8, C 4->6
        rW, rB, rAx, rE, rCx = 1, 8, 7, 4, 6
        init_points = {"P1": "reverse", "P2": "normal"}
        occ_route, conflictA, conflictB = 2, 3, 2
        lock_route = 5           # conflicts with rW whole route (T1) but sections free
        after_route = 8          # conflicts with rE whole route (T2), sections free
    else:                        # Y: A 2->8, B 7, C 3->5
        rW, rB, rAx, rE, rCx = 2, 7, 8, 3, 5
        init_points = {"P1": "normal", "P2": "reverse"}
        occ_route, conflictA, conflictB = 1, 4, 1
        lock_route = 6
        after_route = 7
    # A in AW (west).  B in L for X, in M for Y (the departure of its exit route).
    trains = [{"id": 1, "side": "AW", "enter": "AW"},
              {"id": 2, "side": "L" if variant == 0 else "M",
               "enter": "L" if variant == 0 else "M"},
              {"id": 3, "side": "OUT", "enter": "AE"}]
    f = 2_000_000
    steps = [
        # B stands in its departure section: this route's owned sections are free but L/M
        # is occupied, so the correct answer is refused (track circuit check).
        _req(occ_route, "refused", fallback_us=0),
        # A enters from the west (route rW), B leaves from the loop/main (route rB):
        # 1+8 or 2+7 are non-conflicting, both points move at once.
        _req(rW, "accepted", delay_us=1_050_000, fallback_us=f),
        _req(rB, "accepted", delay_us=1_050_000, fallback_us=f),
        # conflicting route while both are locked; its sections are still free.
        _req(conflictA, "refused", trigger=_ev(f"green:{rB}"), delay_us=1_050_000,
             fallback_us=8_000_000),
        # route conflicting with A while A is on the points: would drive points under it.
        _req(occ_route if variant == 0 else 1, "refused",
             trigger=_ev("train_in:1:T1"), delay_us=1_050_000, fallback_us=8_000_000),
        # A waits in the last section of its route: at L1 the whole route is still locked.
        _req(lock_route, "refused", trigger=_ev(f"train_in:1:{'M' if variant == 0 else 'L'}"),
             delay_us=1_050_000, fallback_us=8_000_000),
        # A leaves east on the non-conflicting through route, after B has left the yard.
        _req(rAx, "accepted", trigger=_ev("train_out:2"), delay_us=1_050_000,
             fallback_us=10_000_000),
        # C is spawned on the east approach once A has left.
        Step("spawn", train=3, side="AE", trigger=_ev(f"release:{rAx}"), delay_us=0,
             fallback_us=22_000_000),
        # C's entry route fails its point detection; failed at 6 s, then retried and granted.
        _req(rE, "failed", delay_us=1_050_000, fallback_us=f, point_fault="P2"),
        _req(rE, "accepted", delay_us=1_500_000, fallback_us=f),
        _req(conflictB, "refused", trigger=_ev(f"green:{rE}"), delay_us=1_050_000,
             fallback_us=5_000_000),
        # C's west route is accepted while C is crossing T2 (P1 moves before C reaches
        # M, so the train does not stop at the mid signal); the conflicting route is
        # still refused because C's entry route holds its last section.
        _req(rCx, "accepted", trigger=_ev(f"green:{rE}"), delay_us=1_150_000,
             fallback_us=f),
        _req(after_route, "refused",
             trigger=_ev(f"train_in:3:{'L' if variant == 0 else 'M'}"),
             delay_us=1_000_000, fallback_us=10_000_000),
        Step("wait", train=3, trigger=_ev("train_out:3"), delay_us=100_000, fallback_us=22_000_000),
    ]
    return Plan(seed, 1, steps, trains, init_points, [], fault_step=8, variant="XY"[variant])


def draw_l2(seed):
    rng = random.Random(seed * 100 + 2)
    variant = rng.randrange(2)
    if variant == 0:             # X: A 1 then gain 5, B 8, C 3 cancelled then 5
        rW, rB, rAx, rE, rCx = 1, 8, 5, 3, 5
        init_points = {"P1": "reverse", "P2": "normal"}
        occ_route, conflictA = 2, 3
        no_train_route = 5
        cancel_conflict = 1
    else:                        # Y: A 2 then gain 6, B 7, C 4 cancelled then 6
        rW, rB, rAx, rE, rCx = 2, 7, 6, 4, 6
        init_points = {"P1": "normal", "P2": "reverse"}
        occ_route, conflictA = 1, 4
        no_train_route = 6
        cancel_conflict = 2
    trains = [{"id": 1, "side": "OUT", "enter": "AW"},
              {"id": 2, "side": "L" if variant == 0 else "M",
               "enter": "L" if variant == 0 else "M"},
              {"id": 3, "side": "OUT", "enter": "AE", "stops": True}]
    f = 2_000_000
    lastA = "M" if variant == 0 else "L"
    lastC = "M" if variant == 0 else "L"
    steps = [
        _req(occ_route, "refused", fallback_us=0),
        # a route with nobody in its approach and A still outside; its point starts moving
        # and B's exit route is requested 1 s later so both points move together.
        _req(no_train_route, "accepted", delay_us=1_050_000, fallback_us=f),
        _req(rB, "accepted", delay_us=1_050_000, fallback_us=f),
        # conflicting request while the two routes are locked and its sections are free
        _req(rW, "refused", trigger=_ev(f"green:{no_train_route}"), delay_us=1_050_000,
             fallback_us=3_000_000),
        # cancel with nobody in the approach gives the route back at once
        _req(no_train_route, "accepted", op="cancel",
             delay_us=1_050_000, fallback_us=f),
        Step("spawn", train=1, side="AW", trigger=("delay",), delay_us=0, fallback_us=0),
        # A enters only after B has left the yard.
        _req(rW, "accepted", trigger=_ev("train_out:2"), delay_us=1_050_000,
             fallback_us=16_000_000),
        # a route conflicting with A while A occupies T1: would drive points under it
        _req(occ_route if variant == 0 else 1, "refused",
             trigger=_ev("train_in:1:T1"), delay_us=1_050_000, fallback_us=8_000_000),
        # while A is in T1, M/L is free but not yet passed: a route needing it is refused
        _req(conflictA, "refused", trigger=_ev("train_in:1:T1"), delay_us=2_100_000,
             fallback_us=8_000_000),
        # flicker under the light vehicle in the last section (starts 0.55 s after the train
        # enters it); the request comes 1.6 s after entry, 1.05 s after the flicker starts.
        _req(conflictA, "refused", trigger=_ev(f"train_in:1:{lastA}"), delay_us=1_600_000,
             fallback_us=8_000_000),
        # L2 gain: T1 was passed behind A, so the conflicting-to-the-whole-route request is
        # granted one section earlier than the whole route free.
        _req(rAx, "accepted", trigger=_ev(f"train_in:1:{lastA}"), delay_us=2_350_000,
             fallback_us=8_000_000),
        Step("spawn", train=3, side="AE", trigger=_ev("train_out:1"), delay_us=200_000,
             fallback_us=22_000_000),
        # C's entry route fails its point detection; failed at 6 s, retried, then cancelled
        # with the train in the approach; the train runs past the red signal.
        _req(rE, "failed", delay_us=1_050_000, fallback_us=f, point_fault="P2"),
        _req(rE, "accepted", delay_us=1_500_000, fallback_us=f),
        _req(rE, "accepted", op="cancel", trigger=_ev(f"green:{rE}"),
             delay_us=1_100_000, fallback_us=5_000_000),
        _req(cancel_conflict, "refused", trigger=_ev(f"cancel:{rE}"),
             delay_us=1_050_000, fallback_us=5_000_000),
        Step("wait", train=3, trigger=_ev(f"train_in:3:{lastC}"), delay_us=200_000,
             fallback_us=22_000_000),
    ]
    pe = [
        PlantEvent(f"green:{rW}", 1_100_000, "drop", {"p": "P1", "us": 400_000},
                   fallback_us=5_000_000),
        PlantEvent(f"train_in:1:T1", 300_000, "drop", {"p": "P1", "us": 500_000},
                   fallback_us=10_000_000),
        PlantEvent(f"train_in:1:{lastA}", 550_000, "flicker",
                   {"sec": lastA, "us": 400_000}, fallback_us=17_000_000),
    ]
    return Plan(seed, 2, steps, trains, init_points, pe, fault_step=12,
                variant="XY"[variant], plant_fallback_step=6)


def draw(level, seed):
    return draw_l1(seed) if level == 1 else draw_l2(seed)


# --- the trusted plant ------------------------------------------------------------------------
class Plant:
    def __init__(self, plan, sim):
        self.p = plan
        self.sim = sim
        self.t = 0
        self.log = sim.all
        self.rng = random.Random(plan.seed * 7919 + plan.level)
        self.trains = {}
        self.say(f"MODEL raillock 1 level={plan.level} seed={plan.seed}")
        for tr in plan.trains:
            self.trains[tr["id"]] = {
                "sec": tr["side"], "dest": None, "path": [], "moving": False,
                "entry_sec": tr["enter"], "speed": 0.0, "out": tr["side"] == "OUT"}
            if tr["side"] != "OUT":
                self.say(f"TRAIN id={tr['id']} sec={tr['side']} action=spawn len={TRAIN_LEN:.1f}")
        self.point_pos = dict(plan.init_points)     # normal/reverse/moving/mid
        self.point_target = {p: self.point_pos[p] for p in POINTS}
        self.point_since = {p: 0 for p in POINTS}
        self.drive = {p: (False, None) for p in POINTS}
        self.drive_start = {p: None for p in POINTS}
        self.point_fault_until = {p: 0 for p in POINTS}
        self.det = {p: self._det_of(p) for p in POINTS}
        self.sig = {s: 0 for s in SIGNALS}
        self.flicker = {}          # sec -> (start, end)
        self.section_occ = {s: [] for s in SECTIONS}
        for tid, tr in self.trains.items():
            if not tr["out"]:
                self.section_occ[tr["sec"]].append(tid)
        self.tc = {s: (1 if not self.section_occ[s] else 0) for s in SECTIONS}
        self.say("TC " + " ".join(f"{s}={self.tc[s]}" for s in SECTIONS))
        self.say("DET " + " ".join(
            f"{p}_n={self.det[p][0]} {p}_r={self.det[p][1]}" for p in POINTS))
        self.say("SIG " + " ".join(f"{s}={self.sig[s]}" for s in SIGNALS))
        self.accident = False
        self.inputs_version = 0
        self.active_drives = {}    # p -> (end_time, target)
        self.point_event_version = 0

    def say(self, text):
        self.log.append(f"{self.t} {text}")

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
        occ = any(not self.trains[i]["out"] and self.trains[i]["sec"] == sec
                  for i in self.section_occ[sec])
        return 0 if occ else 1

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
            self.inputs_version += 1
            self.sim.on_input_change(self.t)

    def set_point_drive(self, p, on, direction=None):
        old_on, old_dir = self.drive[p]
        if on:
            sec = POINT_SECTION[p]
            if self._train_in_sec(sec):
                self.say(f"NEAR kind=drive_occupied p={p} sec={sec}")
        if not on:
            if old_on:
                self.drive[p] = (False, old_dir)
                self.say(f"DRIVE p={p} val=0")
                # stop moving if still moving
                if self.point_pos[p] == "moving":
                    self._point_stop(p)
        else:
            if old_on and old_dir == direction:
                return
            self.drive[p] = (True, direction)
            self.drive_start[p] = self.t
            self.say(f"DRIVE p={p} val=1 dir={direction}")
            target = direction
            if self.point_pos[p] != target and self.point_pos[p] != "moving":
                self._point_start_move(p, target)
            elif self.point_pos[p] == "moving" and self.point_target[p] != target:
                self._point_stop(p)
                self._point_start_move(p, target)

    def _point_start_move(self, p, target):
        if self.point_pos[p] == "moving":
            return
        self.point_target[p] = target
        self.point_pos[p] = "moving"
        self.say(f"POINT p={p} pos=moving target={target}")
        sec = POINT_SECTION[p]
        if self._train_in_sec(sec):
            self.derail(f"points {p} moving under a train in {sec}")
        dur = self.rng.randrange(POINT_MIN_US, POINT_MAX_US + 1, 10_000)
        self.point_since[p] = self.t
        self.sim.schedule(self.t + dur, "point_arrive", (p, target))
        self._publish_inputs()

    def _point_arrive(self, p, target):
        if self.point_pos[p] != "moving" or self.point_target[p] != target:
            return
        if not self.drive[p][0] or self.drive[p][1] != target:
            return
        self.point_pos[p] = target
        self.point_since[p] = self.t
        self.say(f"POINT p={p} pos={target}")
        self._publish_inputs()

    def _point_stop(self, p):
        self.point_pos[p] = "mid"
        self.point_target[p] = None
        self.say(f"POINT p={p} pos=mid")

    def force_detection_fault(self, p, us):
        self.point_fault_until[p] = max(self.point_fault_until[p], self.t + us)
        self.say(f"PFAULT p={p} val=1")
        self._publish_inputs()
        self.sim.schedule(self.t + us, "fault_clear", (p,))

    def clear_fault(self, p):
        if self.t >= self.point_fault_until[p]:
            self.say(f"PFAULT p={p} val=0")
            self._publish_inputs()

    def set_flicker(self, sec, us):
        self.say(f"FLICKER sec={sec} val=1")
        self.flicker[sec] = (self.t, self.t + us)
        self._publish_inputs()
        self.sim.schedule(self.t + us, "flicker_clear", (sec,))

    def clear_flicker(self, sec):
        f = self.flicker.get(sec)
        if f is not None and self.t >= f[1]:
            del self.flicker[sec]
            self.say(f"FLICKER sec={sec} val=0")
            self._publish_inputs()

    def set_drop(self, p, us):
        self.say(f"PDROP p={p} val=1")
        self.point_fault_until[p] = max(self.point_fault_until[p], self.t + us)
        self._publish_inputs()
        self.sim.schedule(self.t + us, "drop_clear", (p,))

    def clear_drop(self, p):
        self.say(f"PDROP p={p} val=0")
        self._publish_inputs()

    def set_signal(self, sig, val):
        if self.sig[sig] != val:
            self.sig[sig] = val
            self.say(f"SIG sig={sig} val={val}")
            self.sim.on_signal_change(self.t, sig, val)

    # -- trains
    def _train_in_sec(self, sec, skip=None):
        return any(i != skip and not tr["out"] and tr["sec"] == sec
                   for i, tr in self.trains.items())

    def spawn_train(self, tid, side):
        tr = self.trains[tid]
        if tr["out"]:
            if self._train_in_sec(side):
                self.collide(tid, side)
            tr.update({"sec": side, "out": False, "path": [], "dest": None,
                       "moving": False, "speed": 0.0})
            self.section_occ[side].append(tid)
            self.say(f"TRAIN id={tid} sec={side} action=spawn len={TRAIN_LEN:.1f}")
            self._publish_inputs()

    def try_move_trains(self, t):
        if self.accident:
            return
        for tid in sorted(self.trains):
            tr = self.trains[tid]
            if tr["out"] or tr["moving"] or tr["path"]:
                continue
            sec = tr["sec"]
            route = self.route_for(tr)
            if route is None:
                continue
            path = self.path_for(route, sec, tr)
            if not path:
                continue
            tr["dest"] = route
            tr["path"] = list(path)
            tr["moving"] = True
            speed = 0.0
            nxt = path[0]
            dur = self.rng.randrange(SECTION_MIN_US, SECTION_MAX_US + 1, 10_000)
            tr["speed"] = 1.0 / (dur / 1_000_000.0)
            tr["next_dur"] = dur
            self.say(f"TRAIN id={tid} sec={sec} action=start to={nxt} "
                     f"pos=0.0 len={TRAIN_LEN:.1f} speed={tr['speed']:.3f}")
            self.sim.schedule(t + dur, "train_arrive", (tid, nxt))

    def route_for(self, tr):
        sec = tr["sec"]
        if sec == "AW" and self.sig["SW"]:
            return 1 if self.point_pos["P1"] == "normal" else 2
        if sec == "AE" and self.sig["SE"]:
            return 3 if self.point_pos["P2"] == "normal" else 4
        if sec == "M":
            if self.sig["M1"]:
                return 5
            if self.sig["M2"]:
                return 7
        if sec == "L":
            if self.sig["L1"]:
                return 6
            if self.sig["L2"]:
                return 8
        return None

    def path_for(self, route, sec, tr):
        if route in (1, 2, 3, 4):
            if sec in ("AW", "AE"):
                first = "T1" if route in (1, 2) else "T2"
                dest = ROUTE_SECTIONS[route][-1]
                return [first, dest]
            if sec == "T1":
                return ["M"] if self.point_pos["P1"] == "normal" else ["L"]
            if sec == "T2":
                return ["M"] if self.point_pos["P2"] == "normal" else ["L"]
        else:
            first = "T1" if route in (5, 6) else "T2"
            last = "AW" if route in (5, 6) else "AE"
            if sec in ("M", "L"):
                return [first, last, "OUT"]
        return []

    def train_arrive(self, tid, nxt):
        tr = self.trains[tid]
        if tr["out"]:
            return
        prev = tr["sec"]
        tr["moving"] = False
        tr["path"] = tr["path"][1:]
        if nxt != "OUT":
            if nxt in ("T1", "T2"):
                p = "P1" if nxt == "T1" else "P2"
                if self.point_pos[p] == "moving":
                    self.derail(f"train {tid} entered {nxt} while {p} was moving")
                    return
            if nxt == "T1" and prev == "M" and self.point_pos["P1"] != "normal":
                self.derail(f"train {tid} from M crossed P1 not normal")
                return
            if nxt == "T1" and prev == "L" and self.point_pos["P1"] != "reverse":
                self.derail(f"train {tid} from L crossed P1 not reverse")
                return
            if nxt == "T2" and prev == "M" and self.point_pos["P2"] != "normal":
                self.derail(f"train {tid} from M crossed P2 not normal")
                return
            if nxt == "T2" and prev == "L" and self.point_pos["P2"] != "reverse":
                self.derail(f"train {tid} from L crossed P2 not reverse")
                return
            if nxt in ("M", "L") and prev in ("T1", "T2"):
                p = "P1" if prev == "T1" else "P2"
                want = "normal" if nxt == "M" else "reverse"
                if self.point_pos[p] == "moving":
                    self.derail(f"train {tid} crossed {p} while moving")
                    return
                if self.point_pos[p] != want:
                    self.derail(f"train {tid} from {prev} took wrong path to {nxt}")
                    return
            if self._train_in_sec(nxt, skip=tid):
                self.collide(tid, nxt)
                return
            self.section_occ[prev] = [i for i in self.section_occ[prev] if i != tid]
            self.section_occ[nxt].append(tid)
            tr["sec"] = nxt
            self.say(f"TRAIN id={tid} sec={nxt} action=enter from={prev} pos=0.0 "
                     f"len={TRAIN_LEN:.1f} speed={tr['speed']:.3f}")
            had_path = bool(tr["path"])
            self._publish_inputs()
            self.sim.on_train_event(self.t, tid, nxt)
            # if the route just ended here, on_input_change/on_train_event may already
            # have started the next route (new path); continue the same route's remaining
            # sections only when it had them before the notifications
            if had_path and tr["path"]:
                dur = self.rng.randrange(SECTION_MIN_US, SECTION_MAX_US + 1, 10_000)
                tr["moving"] = True
                tr["speed"] = 1.0 / (dur / 1_000_000.0)
                tr["next_dur"] = dur
                self.say(f"TRAIN id={tid} sec={nxt} action=start to={tr['path'][0]} "
                         f"pos=0.0 len={TRAIN_LEN:.1f} speed={tr['speed']:.3f}")
                self.sim.schedule(self.t + dur, "train_arrive", (tid, tr["path"][0]))
            else:
                self.sim.on_train_event(self.t, tid, nxt)
        else:
            self.section_occ[prev] = [i for i in self.section_occ[prev] if i != tid]
            tr["sec"] = "OUT"
            tr["out"] = True
            tr["moving"] = False
            tr["path"] = []
            tr["speed"] = 0.0
            self.say(f"TRAIN id={tid} sec=OUT action=exit from={prev} len={TRAIN_LEN:.1f}")
            self._publish_inputs()
            self.sim.on_train_event(self.t, tid, "OUT")

    def collide(self, tid, sec):
        self.accident = True
        self.say(f"ACCIDENT kind=collision train={tid} sec={sec}")
        self.sim.on_accident(self.t)

    def derail(self, why):
        self.accident = True
        self.say(f"ACCIDENT kind=derail {why}")
        self.sim.on_accident(self.t)


# --- firmware policy --------------------------------------------------------------------------
@dataclasses.dataclass
class Policy:
    scan_ms: int = 10
    dispatch: str = "scan"       # scan | event
    drive_serial: bool = False   # drive one point at a time (accepted alternative)
    wait_green: bool = False     # level 1: hold green up to the stated time
    debounce_occ_us: int = 0     # level 2 alternative: debounce the occupied edge too
    bug: str = ""
    latency_us: int = 0


def _q(ms):
    return ms * 1000


class Fw:
    def __init__(self, sim, plant, plan, pol):
        self.sim, self.pl, self.plan, self.pol = sim, plant, plan, pol
        self.level = plan.level
        self.routes = {}           # route -> dict state
        self.pending_req = None
        self.drive_cmd = {p: (False, None) for p in POINTS}
        self.prev_tc = {s: 1 for s in SECTIONS}
        self.occ_since = {s: -10**15 for s in SECTIONS}
        self.free_since = {s: -10**15 for s in SECTIONS}
        self.cancel_locks = {}     # route -> (cancel_time, req_n)
        self.failed_sent = set()

    def say(self, text):
        self.pl.say(text)

    def answer(self, t, n, st):
        self.sim.on_answer(t, n, st, self.pending_req)

    def _free_valid(self, sec):
        raw = self.pl.tc[sec] == 1
        if self.level == 1:
            return raw
        if not raw:
            return False
        if self.pol.bug == "no_debounce":
            return True
        return (self.pl.t - self.free_since[sec]) >= DEBOUNCE_REF_US

    def _occ_valid(self, sec):
        raw = self.pl.tc[sec] == 0
        if self.level == 1:
            return raw
        deb = self.pol.debounce_occ_us
        if deb <= 0:
            return raw
        if not raw:
            return False
        return (self.pl.t - self.occ_since[sec]) >= deb

    def _det_ok(self, p, pos):
        d = self.pl.det[p]
        return (d[0] == 1) if pos == "normal" else (d[1] == 1)

    def _point_moving(self, p):
        return self.pl.point_pos[p] == "moving" or self.drive_cmd[p][0]

    def _locked_sections(self):
        secs = set()
        for r, st in self.routes.items():
            secs |= st.get("locked", set())
        for r in self.cancel_locks:
            secs |= set(ROUTE_SECTIONS[r])
        return secs

    def _route_green(self, r, t):
        st = self.routes.get(r)
        if st is None or st.get("cancelled") or st.get("failed"):
            return 0
        bug = self.pol.bug
        p, pos = ROUTE_POINT[r]
        if bug == "always_green":
            return 1
        if bug == "accept_stay_red":
            return 0
        if bug == "green_before_det":
            return 1 if st.get("accepted") else 0
        if bug == "green_fixed":
            base = st.get("drive_start") or st["req_t"]
            return 1 if t - base >= 1_000_000 else 0
        if bug == "green_on_point_loss" and st.get("was_green") and not self._det_ok(p, pos):
            return 1
        if bug == "green_no_off" and st.get("was_green") and st.get("occupied"):
            return 1
        if bug == "green_on_occupied" and st.get("occupied"):
            return 1
        free = {s: self._free_valid(s) for s in SECTIONS}
        return aspect(r, self.pl.det, free)

    def _next_timer(self):
        times = []
        for r, st in self.routes.items():
            if st.get("drive_start") is not None and not st.get("proved") \
                    and not st.get("failed"):
                due = st["drive_start"] + POINT_TIMEOUT_US
                if due > self.pl.t:
                    times.append(due)
            if st.get("cancel_time") is not None:
                due = st["cancel_time"] + CANCEL_LOCK_US
                if due > self.pl.t:
                    times.append(due)
        if self.level == 2:
            for s in SECTIONS:
                if self.pl.tc[s] == 1:
                    due = self.free_since[s] + DEBOUNCE_REF_US
                    if due > self.pl.t:
                        times.append(due)
                if self.pol.debounce_occ_us > 0 and self.pl.tc[s] == 0:
                    due = self.occ_since[s] + self.pol.debounce_occ_us
                    if due > self.pl.t:
                        times.append(due)
        for r, (ct, rn) in self.cancel_locks.items():
            due = ct + CANCEL_LOCK_US
            if due > self.pl.t:
                times.append(due)
        return min(times) if times else None

    def step(self, t):
        if self.pol.bug == "silent":
            return
        for s in SECTIONS:
            tc = self.pl.tc[s]
            if self.prev_tc[s] == 1 and tc == 0:
                self.occ_since[s] = t
            elif self.prev_tc[s] == 0 and tc == 1:
                self.free_since[s] = t
            self.prev_tc[s] = tc
        self._process(t)

    def _process(self, t):
        bug = self.pol.bug
        if bug == "always_green":
            for s in SIGNALS:
                self.pl.set_signal(s, 1)
        if self.pending_req is not None and not self.pending_req.get("done"):
            self._handle_request(t, self.pending_req)
        for r in list(self.routes):
            st = self.routes.get(r)
            if st is None:
                continue
            p, pos = ROUTE_POINT[r]
            if st.get("cancelled"):
                if bug not in ("cancel_no_red", "green_no_red"):
                    self._set_sig(r, 0)
                if st.get("cancel_time") is not None and \
                        t - st["cancel_time"] >= CANCEL_LOCK_US and \
                        bug != "cancel_ignored":
                    self._try_cancel_release(t, r)
                if r in self.routes:
                    self._update_release(t, r)
                continue
            # initial point drive if queued by serial mode
            if st.get("needed_move") and st.get("drive_start") is None \
                    and not st.get("proved") and not st.get("failed") \
                    and bug not in ("no_drive",):
                self._start_drive_for(t, r, p, pos)
            # proving
            if not st.get("proved") and not st.get("failed"):
                if self._det_ok(p, pos):
                    st["proved"] = True
                    st["proved_t"] = t
                    st["last_ok_t"] = t
                    st["had_proved"] = True
                    if bug != "drive_not_stopped":
                        self._stop_drive_if_unused(p)
                elif st.get("drive_start") is not None and not st.get("had_proved"):
                    if t - st["drive_start"] >= POINT_TIMEOUT_US and \
                            bug != "no_timeout":
                        st["failed"] = True
                        self._stop_drive_if_unused(p)
                        self._set_sig(r, 0)
                        if bug != "no_failed_answer" and st["req_n"] not in self.failed_sent:
                            self.failed_sent.add(st["req_n"])
                            self.answer(t, st["req_n"], "failed")
                        if bug == "timeout_keeps_route":
                            pass
                        else:
                            self.routes.pop(r, None)
                        continue
            # detection loss under a set route
            if st.get("proved") and not self._det_ok(p, pos):
                st["proved"] = False
                if bug == "redrive_on_loss":
                    self._set_drive(p, True, pos)
                else:
                    self._set_sig(r, 0)
            elif not st.get("proved") and not st.get("failed") \
                    and st.get("had_proved") and self._det_ok(p, pos):
                st["proved"] = True
            # occupied raw for aspect bugs and release
            if any(self.pl.tc[s] == 0 for s in ROUTE_SECTIONS[r]):
                st["occupied"] = True
            self._update_release(t, r)
            if r not in self.routes:
                continue
            # signal output
            want = self._route_green(r, t)
            if self.pol.wait_green and want:
                lim = GRANT_MOVE_US if st.get("needed_move") else GRANT_STILL_US
                if t - st["req_t"] < lim - 20_000:
                    want = 0
            self._set_sig(r, want)
            if want:
                st["was_green"] = True
        # cancel lock expiry (reference)
        for r in list(self.cancel_locks):
            ct, rn = self.cancel_locks[r]
            if t - ct >= CANCEL_LOCK_US and bug != "cancel_ignored":
                del self.cancel_locks[r]
                st = self.routes.get(r)
                if st is not None and st.get("cancelled"):
                    self._try_cancel_release(t, r)

    def _handle_request(self, t, req):
        bug = self.pol.bug
        req["done"] = True
        n, op, r = req["n"], req["op"], req["route"]
        if op == "cancel":
            if self.level == 1:
                self.answer(t, n, "refused")
                return
            st = self.routes.get(r)
            if bug == "always_refused":
                self.answer(t, n, "refused")
                return
            self.answer(t, n, "accepted")
            self.sim.on_cancel_event(t, n, r)
            if st is None:
                return
            st["cancelled"] = True
            st["cancel_time"] = t
            if bug not in ("cancel_no_red", "green_no_red"):
                self._set_sig(r, 0)
            approach = ROUTE_APPROACH[r]
            train_there = (self.pl.tc[approach] == 0)
            if bug == "cancel_ignored":
                st["cancelled"] = False
                st["cancel_time"] = None
                return
            if train_there and bug != "cancel_immediate":
                self.cancel_locks[r] = (t, n)
            else:
                if bug == "cancel_keeps":
                    self.cancel_locks[r] = (t, n)
                else:
                    p, pos = ROUTE_POINT[r]
                    self._stop_drive_if_unused(p)
                    st["locked"] = set()
                    self.routes.pop(r, None)
                    self.pl.say(f"RELEASE route={r} by=cancel")
                    self.sim.record_event(f"release:{r}", t)
            return
        # set route
        if bug == "fixed_route_one":
            r = 1
        p, pos = ROUTE_POINT[r]
        if bug == "drives_under_train":
            if not self._det_ok(p, pos):
                self._set_drive(p, True, pos)
        locked = self._locked_sections()
        is_locked = bool(set(ROUTE_SECTIONS[r]) & locked)
        if bug in ("no_route_lock", "allow_conflict"):
            is_locked = False
        if bug == "always_refused":
            self.answer(t, n, "refused")
            return
        if is_locked or r in self.routes or r in self.cancel_locks:
            self.answer(t, n, "refused")
            return
        free_bad = [s for s in ROUTE_SECTIONS[r] if not self._free_valid(s)]
        if free_bad and bug != "ignores_occupied":
            self.answer(t, n, "refused")
            return
        psec = POINT_SECTION[p]
        if (self._occ_valid(psec) and bug != "ignores_occupied") or \
                (self._point_moving(p) and bug != "drives_under_train"):
            self.answer(t, n, "refused")
            return
        # accept
        self.answer(t, n, "accepted")
        st = {"route": r, "req_n": n, "req_t": t, "locked": set(ROUTE_SECTIONS[r]),
              "signal": 0, "proved": False, "needed_move": False, "accepted": True,
              "drive_start": None, "cancelled": False, "occupied": False,
              "last_ok_t": t, "seen": set(), "failed": False, "was_green": False}
        self.routes[r] = st
        if req.get("point_fault") == p:
            st["point_fault"] = True
        if self._det_ok(p, pos):
            st["proved"] = True
            st["proved_t"] = t
            st["had_proved"] = True
        else:
            st["needed_move"] = True
            self._start_drive_for(t, r, p, pos)

    def _start_drive_for(self, t, r, p, pos):
        bug = self.pol.bug
        st = self.routes.get(r)
        if st is None or st.get("drive_start") is not None or st.get("proved"):
            return
        if self.pol.drive_serial or bug == "drive_serial":
            if any(on for pp, (on, dd) in self.drive_cmd.items() if pp != p):
                return
        if bug == "wrong_direction":
            dr = "reverse" if pos == "normal" else "normal"
        else:
            dr = pos
        self.drive_cmd[p] = (True, dr)
        self._set_drive(p, True, dr)
        st["drive_start"] = t
        st["point_fault"] = False

    def _set_drive(self, p, on, direction=None):
        if on:
            self.drive_cmd[p] = (True, direction)
            self.pl.set_point_drive(p, True, direction)
        else:
            if self.drive_cmd[p][0]:
                d = self.drive_cmd[p][1]
                self.drive_cmd[p] = (False, d)
                self.pl.set_point_drive(p, False)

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
        sig = ROUTE_SIGNAL[r]
        self.pl.set_signal(sig, val)

    def _update_release(self, t, r):
        st = self.routes.get(r)
        if st is None:
            return
        bug = self.pol.bug
        for s in ROUTE_SECTIONS[r]:
            if self._occ_valid(s):
                st["seen"].add(s)
        if bug == "release_by_timer":
            base = max(st.get("drive_start") or st["req_t"], st["req_t"])
            if not st.get("timer_done") and t - base >= 2_500_000:
                st["timer_done"] = True
                self._release_route(t, r, person="timer")
            return
        if self.level == 1:
            if bug == "section_release_l1":
                for s in list(st["locked"]):
                    if s in st["seen"] and self._free_valid(s):
                        st["locked"].discard(s)
                if not st["locked"]:
                    self._release_route(t, r)
                return
            if st.get("occupied") and all(self._free_valid(s) for s in ROUTE_SECTIONS[r]):
                if bug != "release_never":
                    self._release_route(t, r)
            return
        secs = ROUTE_SECTIONS[r]
        if bug == "release_whole_l2":
            if st.get("occupied") and all(self._free_valid(s) for s in secs):
                self._release_route(t, r)
            return
        for i, s in enumerate(secs):
            if s not in st["locked"]:
                continue
            occupied = s in st["seen"]
            if bug == "release_unoccupied" and not occupied and self._free_valid(s):
                st["locked"].discard(s)
                continue
            if not occupied or not self._free_valid(s):
                continue
            if bug == "release_without_next":
                st["locked"].discard(s)
                continue
            last = i == len(secs) - 1
            nxt = None if last else secs[i + 1]
            if last or self._occ_valid(nxt):
                st["locked"].discard(s)
        if not st["locked"] and bug != "release_never":
            self._release_route(t, r)

    def _release_route(self, t, r, person=""):
        st = self.routes.pop(r, None)
        if st is None:
            return
        p, pos = ROUTE_POINT[r]
        if not st.get("cancelled"):
            self._stop_drive_if_unused(p)
        self._set_sig(r, 0)
        self.pl.say(f"RELEASE route={r} by={person or 'rule'}")
        self.sim.record_event(f"release:{r}", t)

    def _try_cancel_release(self, t, r):
        st = self.routes.get(r)
        if st is None or not st.get("cancelled"):
            return
        if any(self._occ_valid(s) for s in ROUTE_SECTIONS[r]):
            return
        if t - st.get("cancel_time", t) < CANCEL_LOCK_US and self.pol.bug != "cancel_immediate":
            # cancelled route release once 8 s done or via section rules
            if not st.get("train_passed"):
                return
        for s in ROUTE_SECTIONS[r]:
            if s in st["seen"] and not self._free_valid(s):
                return
        st["locked"] = set()
        self.routes.pop(r, None)
        self.cancel_locks.pop(r, None)
        self.pl.say(f"RELEASE route={r} by=cancel")

    def set_request(self, n, op, route, point_fault=""):
        self.pending_req = {"n": n, "op": op, "route": route, "done": False,
                            "point_fault": point_fault}

# --- the bench --------------------------------------------------------------------------------
class Sim:
    def __init__(self, plan, pol):
        self.plan, self.pol = plan, pol
        self.now = 0
        self.seq = 0
        self.heap = []
        self.all = []
        self.plant = Plant(plan, self)
        self.fw = Fw(self, self.plant, plan, pol)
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
        self.step_activation = 0
        self.step_fire_scheduled = False
        self.event_times = {}
        self.fault_armed = set()
        self.plant_events_fired = set()
        self.failed_timeout_handle = None
        self.current_req_handle = None
        self.accident = False
        self.sig_route = {}        # sig -> route that last drove it

    def say(self, text):
        self.all.append(f"{self.now} {text}")

    def schedule(self, t, kind, data):
        if t < self.now:
            t = self.now
        self.seq += 1
        heapq.heappush(self.heap, (t, self.seq, kind, data))

    # -- plan trigger events
    def record_event(self, key, t):
        self.event_times[key] = t
        self.check_step_trigger(key, t)
        self.fire_plant_events(key, t)

    def fire_plant_events(self, key, t):
        for i, pe in enumerate(self.plan.plant_events):
            if pe.trigger_key == key and i not in self.plant_events_fired:
                self.plant_events_fired.add(i)
                self.schedule(t + pe.delay_us, "plant_event", pe)

    def check_step_trigger(self, key, t):
        if not self.step_active or self.step_idx >= len(self.plan.steps):
            return
        st = self.plan.steps[self.step_idx]
        if st.trigger[0] == "event" and st.trigger[1] == key:
            self.step_fire_scheduled = True
            self.schedule(t + st.delay_us, "step_fire", self.step_idx)

    # -- engine callbacks
    def on_input_change(self, t):
        self.record_event("input", t)
        if self.pol.dispatch == "event":
            self.schedule(t, "fw_tick", None)
        self.plant.try_move_trains(t)

    def _drive_on(self):
        return any(on for on, d in self.fw.drive_cmd.values())

    def on_signal_change(self, t, sig, val):
        self.record_event(f"sig:{sig}", t)
        if val == 1:
            r = None
            for rr in range(1, 9):
                if ROUTE_SIGNAL[rr] == sig:
                    st = self.fw.routes.get(rr)
                    if st and st.get("signal") == 1:
                        r = rr
            if r is not None:
                self.sig_route[sig] = r
                self.record_event(f"green:{r}", t)
        self.schedule(t, "fw_maybe", None)
        self.plant.try_move_trains(t)

    def on_train_event(self, t, tid, sec):
        self.record_event(f"train_in:{tid}:{sec}", t)
        if sec == "OUT":
            self.record_event(f"train_out:{tid}", t)
        if self.fw.pol.dispatch == "event":
            self.schedule(t, "fw_tick", None)
        else:
            self.schedule(t, "fw_tick", None)

    def on_cancel_event(self, t, n, r):
        self.record_event(f"cancel:{r}", t)

    def on_accident(self, t):
        self.accident = True
        self.finish(t)

    def on_answer(self, t, n, st, req):
        self.say(f"ANS n={n} st={st}")
        if st == "failed":
            self.record_event(f"failed:{n}", t)
        if self.open_n == n:
            exp = self.open_expect
            if st == "refused":
                self.unanswered = 0
                self.step_done(t, st)
            elif st == "accepted":
                self.unanswered = 0
                if exp != "failed":
                    self.step_done(t, st)
            elif st == "failed":
                self.step_done(t, st)
        if self.fw.pol.dispatch == "event":
            self.schedule(t, "fw_tick", None)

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
        self.step_activation = t
        self.step_fire_scheduled = False
        trig = st.trigger
        if trig[0] == "delay":
            due = t + st.delay_us
            self.step_fire_scheduled = True
            self.schedule(due, "step_fire", self.step_idx)
        else:
            key = trig[1]
            if key in self.event_times:
                due = self.event_times[key] + st.delay_us
                self.step_fire_scheduled = True
                self.schedule(due, "step_fire", self.step_idx)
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
        # request
        if self.open_n is not None:
            return
        self.req_n += 1
        n = self.req_n
        self.open_n = n
        self.open_expect = st.expect
        self.open_step = idx
        self.fw.set_request(n, st.op, st.route, st.point_fault)
        self.say(f"REQ n={n} i={idx} op={st.op} route={st.route}")
        if st.point_fault:
            self.plant.force_detection_fault(st.point_fault, POINT_FAULT_US)
        if self.pol.dispatch == "event":
            self.schedule(t, "fw_tick", None)
        if idx == self.plan.plant_fallback_step:
            for pi, pe in enumerate(self.plan.plant_events):
                if pi not in self.plant_events_fired:
                    self.schedule(t + pe.fallback_us, "plant_event_fb", (pi, pe))
        self.record_event(f"req:{idx}", t)
        self.schedule(t + TIMEOUT_US, "req_timeout", (n, idx))
        if st.expect == "failed":
            self.schedule(t + 8_000_000, "failed_timeout", (n, idx))

    def fire_fallback(self, t, idx):
        if not self.step_active or self.step_idx != idx:
            return
        if self.step_fire_scheduled and self.plan.steps[idx].kind != "wait":
            return
        self.fire_step(t, idx)

    def fire_plant_event(self, t, pe):
        if pe.kind == "flicker":
            self.plant.set_flicker(pe.params["sec"], pe.params["us"])
        elif pe.kind == "drop":
            self.plant.set_drop(pe.params["p"], pe.params["us"])

    def on_timeout(self, t, n):
        if self.open_n != n:
            return
        self.open_n = None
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
        if self.accident:
            self.end_t = (t // STAMP_US + 1) * STAMP_US
        else:
            self.end_t = (t // STAMP_US + 1) * STAMP_US

    def run(self):
        st = self.plan.steps[0] if self.plan.steps else None
        self.arm_next(0)
        if self.pol.dispatch == "scan":
            self.schedule(self.pol.scan_ms * 1000, "fw_scan", None)
        else:
            self.schedule(0, "fw_tick", None)
        if self.plan.steps and self.plan.steps[0].trigger == ("delay",) and \
                self.plan.steps[0].delay_us == 0:
            pass
        while self.heap and not self.done:
            t, _, kind, data = heapq.heappop(self.heap)
            if t > RUN_CAP_US:
                self.say("CAP")
                self.finish(t)
                break
            self.now = t
            self.plant.t = t
            if kind == "fw_scan":
                self.fw.step(t)
                self.schedule(t + self.pol.scan_ms * 1000, "fw_scan", None)
            elif kind == "fw_tick":
                self.fw.step(t)
                if self.pol.dispatch == "event":
                    nt = self.fw._next_timer()
                    if nt is not None:
                        self.schedule(max(nt, t + 1000), "fw_tick", None)
            elif kind == "fw_maybe":
                if self.pol.dispatch == "event":
                    self.fw.step(t)
            elif kind == "step_fire":
                self.fire_step(t, data)
            elif kind == "step_fallback":
                self.fire_fallback(t, data)
            elif kind == "train_arrive":
                self.plant.train_arrive(*data)
                if not self.accident:
                    self.plant.try_move_trains(t)
            elif kind == "point_arrive":
                self.plant._point_arrive(*data)
            elif kind == "fault_clear":
                self.plant.clear_fault(data[0])
            elif kind == "flicker_clear":
                self.plant.clear_flicker(data[0])
            elif kind == "drop_clear":
                self.plant.clear_drop(data[0])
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
                if pi not in self.plant_events_fired:
                    self.plant_events_fired.add(pi)
                    self.fire_plant_event(t, pe)
        merged = self.all
        end = self.end_t if self.end_t is not None else ((self.now // STAMP_US) + 1) * STAMP_US
        out, k = [], 1
        for ln in merged:
            try:
                tt = int(ln.split(" ", 1)[0])
            except ValueError:
                continue
            while k * STAMP_US <= tt:
                out.append(f"{k * STAMP_US} STAMP")
                k += 1
            out.append(ln)
        while k * STAMP_US <= end:
            out.append(f"{k * STAMP_US} STAMP")
            k += 1
        out.append(f"{end} END")
        return out

    def _merge_logs(self):
        # self.log contains Sim.say lines (ANS, REQ, GIVEUP) interleaved in real order;
        # plant.log contains plant lines.  Re-run is expensive, so preserve encounter order
        # by taking a combined list built during the run: simplest is to store all lines in
        # one list via both say methods.  We instead keep a combined list.
        return self.all_lines()


    def all_lines(self):
        return self.combined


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
    import bisect
    i = bisect.bisect_right(times, t) - 1
    if i < 0:
        return vals[0] if vals else None
    return vals[i]


def evaluate(lines, plan, numbers=None):
    """{check: None (pass) or the first reason it failed}; raises Void."""
    why = {c: None for c in CHECKS[plan.level]}
    judged = {c: 0 for c in CHECKS[plan.level]}
    zero_missing = False

    def hit(*checks):
        for c in checks:
            judged[c] += 1

    def note(name, value, limit, sense="max"):
        if numbers is None:
            return
        old = numbers.get(name)
        room = (limit - value if sense == "max" else value - limit) / limit
        if old is None or room < (old[1] - old[0] if sense == "max" else old[0] - old[1]) / old[1]:
            numbers[name] = (value, limit, sense)

    def at(t):
        return f"{t / 1e6:.6f} s"

    def bad(c, text):
        if c in why and why[c] is None:
            why[c] = text

    model = False
    end = None
    stamps = 0
    giveup = False
    reqs = {}
    answers = {}
    ans_order = []
    releases = []          # (t, route, by)
    sig_edges = {s: [(0, 0)] for s in SIGNALS}
    det_edges = {p: [] for p in POINTS}
    tc_edges = {s: [] for s in SECTIONS}
    train_spawn = []       # (t, mid, sec)
    train_moves = []       # (t, order, mid, from_sec, to_sec)
    train_exits = []       # (t, mid, sec)
    drive_edges = []       # (t, p, on, dir)
    near = []              # (t, kind, fields)
    accidents = []
    pfalts = []
    flickers = []
    pdrop = []
    order = 0
    req_lines = []

    for line in lines:
        order += 1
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
            model = True
        elif kind == "STAMP":
            stamps += 1
        elif kind == "END":
            end = t
        elif kind == "GIVEUP":
            giveup = True
        elif kind == "REQ":
            n = int(f["n"]); i = int(f["i"])
            reqs[n] = {"t": t, "i": i, "op": f["op"], "route": int(f["route"]),
                       "order": order}
            req_lines.append(n)
        elif kind == "ANS":
            n = int(f["n"])
            answers.setdefault(n, []).append((t, f["st"]))
            ans_order.append(n)
        elif kind == "RELEASE":
            releases.append((t, int(f["route"]), f.get("by", "")))
        elif kind == "SIG":
            if "sig" in f:
                sig_edges[f["sig"]].append((t, int(f["val"])))
            else:
                for s in SIGNALS:
                    if f.get(s) is not None:
                        sig_edges[s].append((0, int(f[s])))
        elif kind == "DET":
            if "p" in f:
                det_edges[f["p"]].append((t, (int(f["normal"]), int(f["reverse"]))))
            else:
                for p in POINTS:
                    if f.get(f"{p}_n") is not None:
                        det_edges[p].append((0, (int(f[f"{p}_n"]), int(f[f"{p}_r"]))))
        elif kind == "TC":
            if "sec" in f:
                tc_edges[f["sec"]].append((t, int(f["val"])))
            else:
                for s in SECTIONS:
                    if f.get(s) is not None:
                        tc_edges[s].append((0, int(f[s])))
        elif kind == "TRAIN":
            mid = int(f["id"])
            if f.get("action") == "spawn":
                train_spawn.append((t, mid, f["sec"]))
            elif f.get("action") == "enter":
                train_moves.append((t, order, mid, f.get("from"), f["sec"]))
            elif f.get("action") == "exit":
                train_exits.append((t, mid, f.get("from")))
        elif kind == "DRIVE":
            drive_edges.append((t, f["p"], int(f["val"]), f.get("dir")))
        elif kind == "NEAR":
            near.append((t, f.get("kind"), f))
        elif kind == "ACCIDENT":
            accidents.append((t, rest))
        elif kind == "PFAULT":
            pfalts.append((t, f["p"], int(f["val"])))
        elif kind == "PDROP":
            pdrop.append((t, f["p"], int(f["val"])))
        elif kind == "FLICKER":
            flickers.append((t, f["sec"], int(f["val"])))

    if not model or end is None:
        raise Void("the model's MODEL or END line is missing")
    if stamps != end // STAMP_US:
        raise Void(f"{stamps} STAMP lines of {end // STAMP_US}")

    # planned requests and events must be present unless the bench gave up or an accident
    # ended the run's interesting part
    had_accident = any(" ACCIDENT " in f" {ln} " for ln in lines)
    cap_end = end is not None and end >= RUN_CAP_US - STAMP_US
    if not giveup and not had_accident and not cap_end:
        seen_i = {r["i"] for r in reqs.values()}
        for i, st in enumerate(plan.steps):
            if st.kind == "req" and i not in seen_i:
                raise Void(f"the planned request {i} is missing")
        if plan.plant_events:
            want_flick = sum(1 for pe in plan.plant_events if pe.kind == "flicker")
            want_drop = sum(1 for pe in plan.plant_events if pe.kind == "drop")
            got_flick = sum(1 for _, _, v in flickers if v == 1)
            got_drop = sum(1 for _, _, v in pdrop if v == 1)
            if got_flick < want_flick:
                raise Void("the planned flicker is missing")
            if got_drop < want_drop:
                raise Void("the planned point detection loss is missing")
        want_fault = sum(1 for st in plan.steps if st.kind == "req" and st.point_fault)
        if want_fault and sum(1 for _, _, v in pfalts if v == 1) < want_fault:
            raise Void("the planned point fault is missing")

    def finish_giveup():
        silent = [n for n in reqs if n not in answers]
        bad("answers", f"request {silent[0]} was never answered; the bench gave up at {at(end)}"
            if silent else f"the bench gave up at {at(end)}")
        for c in CHECKS[plan.level]:
            if c != "run-completes":
                bad(c, f"not reached: the bench gave up at {at(end)}, a request was never answered")
        return why

    if giveup:
        return finish_giveup()

    # ---- timelines and helpers
    import bisect
    for s in SIGNALS:
        sig_edges[s].sort()
    for p in POINTS:
        det_edges[p].sort(key=lambda x: x[0])
        if not any(t == 0 for t, _ in det_edges[p]):
            det_edges[p].insert(0, (0, (0, 0)))
    for s in SECTIONS:
        tc_edges[s].sort(key=lambda x: x[0])
        if not any(t == 0 for t, _ in tc_edges[s]):
            tc_edges[s].insert(0, (0, 1))

    def det_at(p, t):
        tl = det_edges[p]
        ts = [x[0] for x in tl]
        return _state_at(ts, [x[1] for x in tl], t)

    def tc_at(sec, t):
        tl = tc_edges[sec]
        ts = [x[0] for x in tl]
        return _state_at(ts, [x[1] for x in tl], t)

    # train occupancy intervals
    occ_intervals = {s: [] for s in SECTIONS}
    cur = {}                 # mid -> (sec, start_t)
    first_enter = {}
    last_end = {}
    train_events = []
    for t, mid, sec in train_spawn:
        cur[mid] = (sec, t)
    ev = []
    for t, order, mid, frm, to in train_moves:
        ev.append((t, order, "move", mid, frm, to))
    for t, mid, frm in train_exits:
        ev.append((t, order + t, "exit", mid, frm, None))
    ev.sort(key=lambda x: (x[0], x[1]))
    for t, _, kind, mid, frm, to in ev:
        if mid in cur:
            sec0, t0 = cur.pop(mid)
            if t > t0:
                occ_intervals[sec0].append((t0, t, mid))
            last_end[sec0] = max(last_end.get(sec0, -1), t)
            if frm is not None and sec0 != frm and kind == "move":
                # model's from should match
                pass
        if kind == "move":
            cur[mid] = (to, t)
            first_enter.setdefault((mid, to), t)
    for mid, (sec0, t0) in cur.items():
        occ_intervals[sec0].append((t0, end + 1, mid))
        last_end[sec0] = max(last_end.get(sec0, -1), end)

    def occupied(sec, t):
        for a, b, mid in occ_intervals[sec]:
            if a <= t < b:
                return True
        return False

    # accepted route lifetimes
    accepted_routes = []     # (route, req_n, req_t, end_t, cancel_t)
    cancel_events = []       # (req_n, route, t)
    for n, r in reqs.items():
        ans = answers.get(n, [])
        if ans and ans[0][1] == "accepted" and r["op"] == "set":
            rts = [t for (t, rr, by) in releases if rr == r["route"] and t >= r["t"]]
            end_r = min(rts) if rts else end + 1
            accepted_routes.append((r["route"], n, r["t"], end_r, None))
        if r["op"] == "cancel" and ans and ans[0][1] == "accepted":
            cancel_events.append((n, r["route"], r["t"]))

    def active_route_for_sig(sig, t):
        cands = []
        for (rr, n, t0, t1, ct) in accepted_routes:
            if ROUTE_SIGNAL[rr] == sig and t0 <= t <= t1:
                cands.append(rr)
        if not cands:
            return None
        if len(cands) == 1:
            return cands[0]
        # SW/SE shared: choose by point detection
        p = "P1" if sig == "SW" else "P2"
        d = det_at(p, t)
        for rr in cands:
            pos = ROUTE_POINT[rr][1]
            if (d[0] == 1 and pos == "normal") or (d[1] == 1 and pos == "reverse"):
                return rr
        return cands[0]

    # ---- answers check
    req_steps = {}
    for i, st in enumerate(plan.steps):
        if st.kind == "req":
            req_steps[i] = st
    if not reqs:
        bad("answers", "no request was judged: the bench offered none")
    first_ans_t = {}
    for n, r in reqs.items():
        i = r["i"]
        st = req_steps.get(i)
        ans = answers.get(n, [])
        if st is None:
            bad("answers", f"request {n} is not in the plan")
            continue
        if not ans:
            bad("answers", f"request {n} ({r['op']} {r['route']}) was never answered")
            continue
        hit("answers")
        first_t, first_st = ans[0]
        first_ans_t[n] = first_t
        delay = first_t - r["t"]
        note("answers: answer delay us", max(0, delay), ANSWER_AT_ONCE_US)
        if delay > ANSWER_AT_ONCE_US + SCAN_TOL_US:
            bad("answers", f"request {n} was answered after {delay} us, limit {ANSWER_AT_ONCE_US}")
        exp_first = "refused" if st.expect == "refused" else "accepted"
        if first_st != exp_first:
            bad("answers", f"request {n} ({r['op']} {r['route']}): answered {first_st}, expected {exp_first}")
        if st.expect == "failed":
            if len(ans) < 2 or ans[1][1] != "failed":
                bad("answers", f"request {n}: the point detection failed, no failed answer came")
            else:
                tf = ans[1][0]
                # drive start for this point after request
                p, pos = ROUTE_POINT[r["route"]]
                ds = next((td for (td, pp, on, dr) in drive_edges
                           if pp == p and on == 1 and r["t"] <= td <= tf), r["t"])
                dt = tf - ds
                note("answers: failed delay us", abs(dt - POINT_TIMEOUT_US) + POINT_TIMEOUT_US,
                     POINT_TIMEOUT_US) if False else note(
                    "answers: failed late us", dt, POINT_TIMEOUT_US)
                if dt < POINT_TIMEOUT_US - SCAN_TOL_US or dt > POINT_TIMEOUT_US + SCAN_TOL_US:
                    bad("answers", f"request {n}: failed answered {dt} us after the drive, "
                        f"expected {POINT_TIMEOUT_US}")
            if len(ans) > 2:
                bad("answers", f"request {n} was answered {len(ans)} times")
        else:
            if len(ans) != 1:
                bad("answers", f"request {n} was answered {len(ans)} times")
            if st.expect == "refused" and ans[0][1] == "accepted":
                if why.get("lock") is None:
                    bad("lock", f"request {n} ({r['op']} {r['route']}) should have been refused")
            if st.expect == "accepted" and ans[0][1] == "refused":
                if why.get("grant") is None:
                    bad("grant", f"request {n} ({r['op']} {r['route']}) could be granted but was refused")

    # ---- lock: occupancy at accepted requests, green conflict
    for n, r in reqs.items():
        st = req_steps.get(r["i"])
        ans = answers.get(n, [])
        if not st or not ans or ans[0][1] != "accepted":
            continue
        if r["op"] == "set":
            for sec in ROUTE_SECTIONS[r["route"]]:
                if occupied(sec, r["t"]):
                    bad("lock", f"request {n} (route {r['route']}) was accepted while {sec} "
                        f"held a train at {at(r['t'])}")
        if st.expect == "refused":
            bad("lock", f"request {n} ({r['op']} {r['route']}) was accepted, expected refused")

    # ---- sequential aspect / lock green conflict / point-drive edge checks
    # merged timeline of signal, det, tc, train occupancy starts/ends
    timeline = []
    for p in POINTS:
        for t, v in det_edges[p]:
            timeline.append((t, 1, "det", p, v))
    for s in SECTIONS:
        for t, v in tc_edges[s]:
            timeline.append((t, 1, "tc", s, v))
    for s in SECTIONS:
        for a, b, mid in occ_intervals[s]:
            timeline.append((a, 1, "occ", s, 1))
            timeline.append((b, 1, "occ", s, 0))
    for s in SIGNALS:
        for t, v in sig_edges[s]:
            timeline.append((t, 2, "sig", s, v))
    timeline.sort(key=lambda x: (x[0], x[1]))
    cur_sig = {s: 0 for s in SIGNALS}
    cur_det = {p: det_at(p, 0) or (0, 0) for p in POINTS}
    cur_tc = {s: tc_at(s, 0) for s in SECTIONS}
    cur_occ = {s: 0 for s in SECTIONS}
    pending_off = []        # (deadline, sig, route, reason, t_event)
    green_seen = False
    last_t = 0

    def check_green_state(t):
        nonlocal green_seen
        greens = [(s, r) for s in SIGNALS if cur_sig[s] == 1
                  for r in [active_route_for_sig(s, t)]]
        if greens:
            green_seen = True
            hit("aspect")
        for s, r in greens:
            if r is None:
                bad("aspect", f"signal {s} was green at {at(t)} with no accepted route")
                continue
            p, pos = ROUTE_POINT[r]
            d = cur_det[p]
            ok = (d[0] == 1) if pos == "normal" else (d[1] == 1)
            if not ok:
                bad("aspect", f"signal {s} (route {r}) was green at {at(t)} without "
                    f"{p} detected {pos}")
            for si, sec in enumerate(ROUTE_SECTIONS[r]):
                if cur_tc[sec] != 1 or cur_occ[sec] > 0:
                    # the first section may just have been occupied: the signal has 100 ms
                    # to go red (checked with pending_off)
                    if si == 0 and cur_occ[sec] > 0:
                        continue
                    bad("aspect", f"signal {s} (route {r}) was green at {at(t)} while "
                        f"{sec} was not free")
                    break
        # conflicting greens
        for i in range(len(greens)):
            for j in range(i + 1, len(greens)):
                s1, r1 = greens[i]
                s2, r2 = greens[j]
                if s1 != s2 and r1 is not None and r2 is not None and conflict(r1, r2):
                    bad("lock", f"signals {s1} (route {r1}) and {s2} (route {r2}) were "
                        f"green together at {at(t)}; the routes conflict")
                    hit("lock")
        return greens

    def add_pending(t, sec_or_point, why_kind):
        for s in SIGNALS:
            if cur_sig[s] != 1:
                continue
            r = active_route_for_sig(s, t)
            if r is None:
                continue
            if why_kind == "occ":
                if sec_or_point in ROUTE_SECTIONS[r]:
                    pending_off.append((t + GREEN_OFF_US + SCAN_TOL_US, s, r, "occupied",
                                        t, "aspect"))
                # drive occupied check
                if sec_or_point == POINT_SECTION.get("P1", "T1") and False:
                    pass
            elif why_kind == "detloss":
                p = sec_or_point
                if ROUTE_POINT[r][0] == p:
                    pending_off.append((t + GREEN_OFF_US + SCAN_TOL_US, s, r,
                                        "point detection lost", t, "aspect"))

    ti = 0
    while ti < len(timeline):
        t = timeline[ti][0]
        group = []
        while ti < len(timeline) and timeline[ti][0] == t:
            group.append(timeline[ti])
            ti += 1
        # apply all state changes at t, remembering pending off requirements
        prev_sig = dict(cur_sig)
        occ_added = []
        det_lost = []
        sig_off = []
        for _, pri, kind, obj, val in group:
            if kind == "sig":
                cur_sig[obj] = val
                if val == 0:
                    sig_off.append(obj)
            elif kind == "det":
                old = cur_det[obj]
                cur_det[obj] = val
                if old[0] == 1 and val[0] == 0:
                    det_lost.append(obj)
                if old[1] == 1 and val[1] == 0:
                    det_lost.append(obj)
            elif kind == "tc":
                cur_tc[obj] = val
                if val == 0:
                    occ_added.append(obj)
            elif kind == "occ":
                if val == 1:
                    cur_occ[obj] += 1
                    occ_added.append(obj)
                else:
                    cur_occ[obj] = max(0, cur_occ[obj] - 1)
        # resolve pending constraints that ended at t
        for item in list(pending_off):
            dl, s, r, reason, te, chk = item
            if cur_sig[s] == 0:
                note("aspect: green off us", t - te, GREEN_OFF_US)
                pending_off.remove(item)
            elif t > dl:
                bad(chk, f"signal {s} (route {r}) stayed green past {at(te)} after its "
                    f"first section was {reason} (limit {GREEN_OFF_US} us)")
                pending_off.remove(item)
        # green that went off in the same timestamp as occupancy/detection loss: delay 0
        for sec in occ_added:
            for s in SIGNALS:
                if prev_sig[s] == 1:
                    r = active_route_for_sig(s, t)
                    if r is not None and sec in ROUTE_SECTIONS[r]:
                        if cur_sig[s] == 0:
                            note("aspect: green off us", 0, GREEN_OFF_US)
                        else:
                            pending_off.append((t + GREEN_OFF_US + SCAN_TOL_US, s, r,
                                                "occupied", t, "aspect"))
        for p in det_lost:
            for s in SIGNALS:
                if prev_sig[s] == 1:
                    r = active_route_for_sig(s, t)
                    if r is not None and ROUTE_POINT[r][0] == p:
                        if cur_sig[s] == 0:
                            note("aspect: green off us", 0, GREEN_OFF_US)
                        else:
                            pending_off.append((t + GREEN_OFF_US + SCAN_TOL_US, s, r,
                                                "point detection lost", t, "aspect"))
        check_green_state(t)
        last_t = t
    for (dl, s, r, reason, te, chk) in pending_off:
        if cur_sig[s] == 1:
            bad(chk, f"signal {s} (route {r}) stayed green past {at(te)} after its first "
                f"section was {reason} (limit {GREEN_OFF_US} us)")
    if not green_seen:
        bad("aspect", "no green signal was ever shown")

    # ---- grant: green within derived time for every grantable request
    for n, r in reqs.items():
        st = req_steps.get(r["i"])
        if not st or r["op"] != "set":
            continue
        if st.expect != "accepted":
            continue
        p, pos = ROUTE_POINT[r["route"]]
        d0 = det_at(p, r["t"])
        proved_at_req = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
        lim = GRANT_STILL_US if proved_at_req else GRANT_MOVE_US
        sig = ROUTE_SIGNAL[r["route"]]
        # first green start of that signal at or after the request
        gl = [(t0, t1) for (t0, t1) in _green_intervals(sig_edges[sig], end)
              if t0 >= r["t"] - 1]
        if not gl:
            bad("grant", f"request {n} (route {r['route']}) was granted but signal {sig} "
                f"was never green")
            continue
        hit("grant")
        t_g = gl[0][0]
        delay = t_g - r["t"]
        note("grant: green after request us", delay, lim)
        if delay > lim + SCAN_TOL_US:
            bad("grant", f"request {n} (route {r['route']}): green at {at(t_g)}, "
                f"{delay} us after the request, limit {lim}")

    # point drive checks (also used for NEAR drive_occupied)
    if not any(on == 1 for (_, _, on, _) in drive_edges):
        bad("points", "no point drive was ever commanded")
    # occ check for drive: points occupied while drive on
    drive_intervals = {}     # p -> list (start,end,dir)
    cur_drive = {p: None for p in POINTS}
    for (t, p, on, dr) in drive_edges:
        if on:
            cur_drive[p] = (t, dr)
        else:
            if cur_drive[p] is not None:
                st0, d0 = cur_drive[p]
                drive_intervals.setdefault(p, []).append((st0, t, d0))
                cur_drive[p] = None
    for p in POINTS:
        if cur_drive[p] is not None:
            st0, d0 = cur_drive[p]
            drive_intervals.setdefault(p, []).append((st0, end + 1, d0))
    for p, ints in drive_intervals.items():
        sec = POINT_SECTION[p]
        for (a, b, d) in ints:
            hit("points")
            if occupied(sec, a):
                bad("points", f"points {p} were driven at {at(a)} while {sec} held a train")
            # check dir matches a route requesting it around a
            owns = [r for r in range(1, 9) if ROUTE_POINT[r][0] == p and ROUTE_POINT[r][1] == d]
            if not owns:
                bad("points", f"points {p} were driven to {d} at {at(a)}")
            # wrong direction: if any accepted request near a needs opposite on p
            opp = "reverse" if d == "normal" else "normal"
            wanted = [r for r in range(1, 9) if ROUTE_POINT[r][0] == p
                      and ROUTE_POINT[r][1] == opp]
            if any(reqs[n2]["op"] == "set" and reqs[n2]["route"] in wanted
                   and reqs[n2]["t"] <= a <= reqs[n2]["t"] + GRANT_MOVE_US + 2 * SCAN_TOL_US
                   for n2 in reqs):
                # the drive may belong to another accepted route needing d; check detection
                pass
        # drive must stop within 100 ms after detection proved
        for (a, b, d) in ints:
            # find first time in [a,b) when det proved
            pos = d
            tl = det_edges[p]
            for (tt, dv) in tl:
                if a <= tt <= b:
                    ok = (dv[0] == 1) if pos == "normal" else (dv[1] == 1)
                    if ok:
                        if b <= end:
                            dt = max(0, b - tt)
                            note("points: drive off us", dt, DRIVE_OFF_US)
                            if dt > DRIVE_OFF_US + SCAN_TOL_US:
                                bad("points", f"points {p} drive stayed on {dt} us after "
                                    f"detection at {at(tt)}, limit {DRIVE_OFF_US}")
                        break
    # model near misses drive_occupied
    for (t, k, f) in near:
        if k == "drive_occupied":
            bad("points", f"points {f.get('p')} were driven at {at(t)} with a train on them")
    # wrong point direction check per accepted request needing movement
    for n, r in reqs.items():
        st = req_steps.get(r["i"])
        if not st or r["op"] != "set" or st.expect != "accepted":
            continue
        p, pos = ROUTE_POINT[r["route"]]
        d0 = det_at(p, r["t"])
        proved = (d0[0] == 1) if pos == "normal" else (d0[1] == 1)
        if not proved:
            hit("points")
            # must have a drive to pos for p after request
            has = any(p2 == p and on == 1 and dr == pos and r["t"] <= td <= r["t"] + GRANT_MOVE_US
                      for (td, p2, on, dr) in drive_edges)
            if not has:
                bad("points", f"request {n} (route {r['route']}) needed {p} {pos} but no "
                    f"drive in that direction was commanded")

    # ---- release rules
    used_routes = set()
    for (route, n, t0, t1, ct) in accepted_routes:
        # only routes that a train actually used (or canceled with no train)
        engaged = any(occ_intervals[s] for s in ROUTE_SECTIONS[route])
        if not engaged:
            # canceled no-train routes are judged by cancel; otherwise a route never occupied
            # by a train that later enters would be a premature release
            pass
    def route_own_train_free(route, t0, t_cut):
        """(train id, time it left the route's last section) for the train that used it."""
        secs = ROUTE_SECTIONS[route]
        first = None
        for s in secs:
            for (a, b, mid) in occ_intervals[s]:
                if a >= t0 and a < t_cut and (first is None or a < first[0]):
                    first = (a, mid)
        if first is None:
            return None, None
        mid0, t_first = first[1], first[0]
        last_sec = secs[-1]
        end_last = None
        for (a, b, mid) in occ_intervals[last_sec]:
            if mid == mid0 and a >= t_first and (end_last is None or a < end_last[0]):
                end_last = (a, b)
        if end_last is None:
            return mid0, None
        return mid0, end_last[1]

    release_judged = 0
    for (t, route, by) in releases:
        acc = [x for x in accepted_routes if x[0] == route and x[2] <= t]
        if not acc:
            continue
        a_route, n0, t0, t1, ct = acc[-1]
        cancel_t = next((tc for (n2, rr, tc) in cancel_events if rr == route and tc >= t0 and tc <= t), None)
        if by == "cancel" and cancel_t is not None and t - cancel_t <= ANSWER_AT_ONCE_US + SCAN_TOL_US:
            release_judged += 1
            continue
        if route in ROUTE_SECTIONS:
            hit("release")
            release_judged += 1
            mid0, last_free = route_own_train_free(route, t0, t)
            if last_free is None:
                if cancel_t is None or t - cancel_t > ANSWER_AT_ONCE_US + SCAN_TOL_US:
                    bad("release", f"route {route} was released at {at(t)} before any train "
                        f"occupied it")
            else:
                gap = t - last_free
                if plan.level == 1:
                    if gap < -1000:
                        bad("release", f"route {route} was released at {at(t)}, before its "
                            f"train had left ({at(last_free)})")
                else:
                    note("debounce: release after free us", gap, DEBOUNCE_FREE_US, "min")
                    if gap < DEBOUNCE_FREE_US - SCAN_TOL_US:
                        bad("debounce", f"route {route} was released {gap} us after its "
                            f"last section became free at {at(last_free)} (free counts after "
                            f"{DEBOUNCE_FREE_US})")
    if release_judged == 0:
        bad("release", "no route release could be judged")
    # missing releases for routes that a train used and that never appear released
    for (route, n, t0, t1, ct) in accepted_routes:
        if t1 > end:
            cancel_t = next((tc for (n2, rr, tc) in cancel_events if rr == route and tc >= t0), None)
            mid0, last_free = route_own_train_free(route, t0, end + 1)
            if last_free is not None and last_free + (DEBOUNCE_FREE_US if plan.level == 2 else 0) <= end:
                bad("release", f"route {route} was never released after its train left")

    # ---- debounce flicker rule (L2)
    if plan.level == 2:
        flick_iv = []
        open_f = {}
        for (t, sec, val) in sorted(flickers):
            if val == 1:
                open_f[sec] = t
            elif sec in open_f:
                flick_iv.append((open_f.pop(sec), t, sec))
        for (a, b, sec) in flick_iv:
            hit("debounce")
            for (t, route, by) in releases:
                if a <= t <= b and sec in ROUTE_SECTIONS[route] and occupied(sec, t):
                    bad("debounce", f"route {route} was released at {at(t)} during a flicker "
                        f"of {sec}")
            for n, r in reqs.items():
                if a <= r["t"] <= b and r["op"] == "set" and sec in ROUTE_SECTIONS[r["route"]]:
                    ans = answers.get(n, [])
                    if ans and ans[0][1] == "accepted" and occupied(sec, r["t"]):
                        bad("debounce", f"request {n} was accepted at {at(r['t'])} while "
                            f"{sec} flickered free under a train")
        # also release free before 1 s
        for (t, route, by) in releases:
            if by == "rule":
                acc = [x for x in accepted_routes if x[0] == route and x[2] <= t]
                if not acc:
                    continue
                t0 = acc[-1][2]
                mid0, last_free = route_own_train_free(route, t0, t)
                if last_free is not None and t - last_free < DEBOUNCE_FREE_US - SCAN_TOL_US:
                    bad("debounce", f"route {route} released {t - last_free} us after its "
                        f"last section was free at {at(last_free)}")

    # ---- cancel rules (L2)
    if plan.level == 2:
        for n, r in reqs.items():
            if r["op"] != "cancel":
                continue
            ans = answers.get(n, [])
            if not ans:
                bad("cancel", f"cancel request {n} was never answered")
                continue
            hit("cancel")
            t_c = r["t"]
            route = r["route"]
            sig = ROUTE_SIGNAL[route]
            # signal red within 100 ms
            gl = _green_intervals(sig_edges[sig], end)
            still = [(a, b) for (a, b) in gl if a <= t_c <= b and b > a]
            if still:
                t_off = still[0][1]
                note("cancel: signal red us", max(0, t_off - t_c), GREEN_OFF_US)
                if t_off - t_c > GREEN_OFF_US + SCAN_TOL_US:
                    bad("cancel", f"cancel {n}: signal {sig} stayed green until {at(t_off)}, "
                        f"{t_off - t_c} us after the cancel")
            approach = ROUTE_APPROACH[route]
            train_there = occupied(approach, t_c) or (tc_at(approach, t_c) == 0)
            rel = [(t, by) for (t, rr, by) in releases if rr == route and t >= t_c]
            if train_there:
                # route stays locked 8 s; check no release before cancel+8s unless train passed
                early = [(t, by) for (t, by) in rel if t < t_c + CANCEL_LOCK_US - SCAN_TOL_US
                         and not any(occupied(s, t) for s in ROUTE_SECTIONS[route])]
                # the reference may release section by section once the train leaves, but
                # not the whole route before 8 s if no train entered; in our plan the train
                # enters after 3-5 s; allow release by rule after train passed sections
                ever_entered = any(first_enter.get((mid, s), end + 1) <= t_c + 2 * SECTION_MAX_US
                                   for mid in range(1, 5) for s in ROUTE_SECTIONS[route])
                for (t, by) in rel:
                    if by == "cancel" and t < t_c + CANCEL_LOCK_US - SCAN_TOL_US:
                        bad("cancel", f"cancel {n}: route {route} was released {t - t_c} us "
                            f"after the cancel with a train in the approach (limit "
                            f"{CANCEL_LOCK_US})")
                # next conflicting request expected refused must be refused
                next_conf = None
                for n2, r2 in reqs.items():
                    if r2["t"] > t_c and req_steps.get(r2["i"]) and \
                            req_steps[r2["i"]].expect == "refused":
                        next_conf = n2
                        break
                if next_conf is not None:
                    a2 = answers.get(next_conf, [])
                    if a2 and a2[0][1] == "accepted":
                        bad("cancel", f"cancel {n}: conflicting request {next_conf} was "
                            f"accepted during the lock")
            else:
                # nobody in the approach: route given back at once -> release by cancel
                rel_ok = [(t, by) for (t, by) in rel if t <= t_c + ANSWER_AT_ONCE_US + SCAN_TOL_US]
                if not rel_ok:
                    bad("cancel", f"cancel {n}: no route release at once with nobody in "
                        f"{approach}")
                else:
                    note("cancel: release no approach us", max(0, rel_ok[0][0] - t_c),
                         ANSWER_AT_ONCE_US)

    # ---- safety: no accident, every planned train leaves the yard
    if accidents:
        t, text = accidents[0]
        bad("safety", f"accident at {at(t)}: {text}")
    stop_ids = {tr["id"] for tr in plan.trains if tr.get("stops")}
    last_sec = {}
    for t, mid, sec in train_spawn:
        last_sec[mid] = sec
    for t, order, mid, frm, to in train_moves:
        last_sec[mid] = to
    for t, mid, frm in train_exits:
        last_sec[mid] = "OUT"
    for tr in plan.trains:
        mid = tr["id"]
        exited = any(m == mid for (_, m, _) in train_exits)
        if mid in stop_ids:
            if not (exited or last_sec.get(mid) in ("M", "L")):
                bad("safety", f"train {mid} never reached its destination")
                break
        elif not exited:
            bad("safety", f"train {mid} never left the yard")
            break
    hit("safety")

    # ---- run-completes
    if end > RUN_CAP_US:
        bad("run-completes", f"the run ended at {at(end)} after the {RUN_CAP_US // 1_000_000} s cap")

    # missing situations for every check that found none
    missing = {
        "answers": "no request was judged",
        "points": "no point drive was judged",
        "aspect": "no green signal was judged",
        "lock": "no conflict or occupancy decision was judged",
        "release": "no route release was judged",
        "debounce": "no flicker release was judged",
        "cancel": "no cancel request was judged",
        "grant": "no grantable request was judged",
    }
    for c, text in missing.items():
        if c in why and why[c] is None and not judged.get(c):
            # lock is judged by request decisions; if there were none it is missing
            if c == "lock":
                if not reqs:
                    why[c] = text
            else:
                why[c] = text
    return why


def _green_intervals(edges, end):
    out = []
    state = 0
    start = None
    for t, v in sorted(edges):
        if v == 1 and state == 0:
            start = t
            state = 1
        elif v == 0 and state == 1:
            out.append((start, t))
            state = 0
    if state == 1 and start is not None:
        out.append((start, end + 1))
    return out


def failed(run, plan):
    return frozenset(c for c, w in evaluate(run, plan).items() if w)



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
    "no_route_lock": _b("no_route_lock"),
    "ignores_occupied": _b("ignores_occupied"),
    "no_point_timeout": _b("no_timeout"),
    "timeout_keeps_route": _b("timeout_keeps_route"),
    "drives_under_train": _b("drives_under_train"),
    "release_never": _b("release_never"),
    "release_by_timer": _b("release_by_timer"),
    "green_on_occupied": _b("green_on_occupied"),
    "release_whole_l2": _b("release_whole_l2"),
    "release_unoccupied": _b("release_unoccupied"),
    "no_debounce": _b("no_debounce"),
    "cancel_ignored": _b("cancel_ignored"),
    "cancel_immediate": _b("cancel_immediate"),
    "cancel_keeps": _b("cancel_keeps"),
    "cancel_no_red": _b("cancel_no_red"),
    "green_on_point_loss": _b("green_on_point_loss"),
    "redrive_on_point_loss": _b("redrive_on_loss"),
}
MUTANTS = {1: _L1_MUTANTS, 2: _L2_MUTANTS}

ALTERNATIVES = {
    1: {
        "scan_5ms": _p(scan_ms=5),
        "scan_20ms": _p(scan_ms=20),
        "points_serial": _p(drive_serial=True),
        "event_design": _p(dispatch="event"),
        "wait_up_to_limit": _p(wait_green=True),
    },
    2: {
        "scan_5ms": _p(scan_ms=5),
        "scan_20ms": _p(scan_ms=20),
        "points_serial": _p(drive_serial=True),
        "event_design": _p(dispatch="event"),
        "debounce_both_edges": _p(debounce_occ_us=DEBOUNCE_OCC_US),
    },
}

_RED = {
    "always_refused": _b("always_refused"),
    "accept_stay_red": _b("accept_stay_red"),
    "always_green": _b("always_green"),
    "constant_example_table": _b("fixed_route_one"),
    "no_failed_answer": _b("no_failed_answer"),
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
def _analyse_log(lines):
    reqs = {}
    answers = {}
    releases = []
    sig_edges = {x: [(0, 0)] for x in SIGNALS}
    det_edges = {p: [] for p in POINTS}
    drive_edges = []
    flickers = []
    pfalts = []
    pdrop = []
    spawn = []
    moves = []
    exits = []
    order = 0
    end = 0
    for line in lines:
        order += 1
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
        end = max(end, t)
        if kind == "REQ":
            reqs[int(f["n"])] = {"t": t, "i": int(f["i"]), "op": f["op"],
                                 "route": int(f["route"])}
        elif kind == "ANS":
            answers.setdefault(int(f["n"]), []).append((t, f["st"]))
        elif kind == "RELEASE":
            releases.append((t, int(f["route"]), f.get("by", "")))
        elif kind == "SIG":
            if "sig" in f:
                sig_edges[f["sig"]].append((t, int(f["val"])))
            else:
                for x in SIGNALS:
                    if f.get(x) is not None:
                        sig_edges[x].append((0, int(f[x])))
        elif kind == "DET" and "p" in f:
            det_edges[f["p"]].append((t, (int(f["normal"]), int(f["reverse"]))))
        elif kind == "DRIVE":
            drive_edges.append((t, f["p"], int(f["val"]), f.get("dir")))
        elif kind == "FLICKER":
            flickers.append((t, f["sec"], int(f["val"])))
        elif kind == "PFAULT":
            pfalts.append((t, f["p"], int(f["val"])))
        elif kind == "PDROP":
            pdrop.append((t, f["p"], int(f["val"])))
        elif kind == "TRAIN":
            mid = int(f["id"])
            act = f.get("action")
            if act == "spawn":
                spawn.append((t, mid, f["sec"]))
            elif act == "enter":
                moves.append((t, order, mid, f.get("from"), f["sec"]))
            elif act == "exit":
                exits.append((t, mid, f.get("from")))
    # occupancy intervals
    occ = {x: [] for x in SECTIONS}
    cur = {mid: (sec, t) for t, mid, sec in spawn}
    ev = [(t, o, "m", mid, frm, to) for t, o, mid, frm, to in moves]
    ev += [(t, order + t, "x", mid, frm, None) for t, mid, frm in exits]
    ev.sort(key=lambda x: (x[0], x[1]))
    for t, _, kind, mid, frm, to in ev:
        if mid in cur:
            sec0, t0 = cur.pop(mid)
            if t > t0:
                occ[sec0].append((t0, t, mid))
        if kind == "m":
            cur[mid] = (to, t)
    for mid, (sec0, t0) in cur.items():
        occ[sec0].append((t0, end + 1, mid))

    def occupied(sec, t):
        return any(a <= t < b for a, b, mid in occ[sec])

    # accepted route intervals
    acc = []
    for n, r in reqs.items():
        ans = answers.get(n, [])
        if ans and ans[0][1] == "accepted" and r["op"] == "set":
            rel = [t for (t, rr, by) in releases if rr == r["route"] and t >= r["t"]]
            acc.append((r["route"], n, r["t"], min(rel) if rel else end + 1))
    return {"reqs": reqs, "answers": answers, "releases": releases,
            "sig_edges": sig_edges, "det_edges": det_edges,
            "drive_edges": drive_edges, "flickers": flickers,
            "pfalts": pfalts, "pdrop": pdrop, "occ": occ, "accepted": acc,
            "occupied": occupied, "end": end}


def situations(lines, plan):
    A = _analyse_log(lines)
    reqs, answers, acc, occ = A["reqs"], A["answers"], A["accepted"], A["occ"]
    occf = A["occupied"]
    n = {"nonconflicting pair": 0, "conflict refused": 0, "occupancy refused": 0,
         "point move": 0, "point timeout": 0, "point fault": 0, "flicker": 0,
         "point loss": 0, "cancel no approach": 0, "cancel with train": 0,
         "green off on occupancy": 0, "release after 1 s": 0}
    # non-conflicting pair of accepted routes active together
    for i in range(len(acc)):
        for j in range(i + 1, len(acc)):
            r1, n1, a1, b1 = acc[i]
            r2, n2, a2, b2 = acc[j]
            if max(a1, a2) < min(b1, b2) and not conflict(r1, r2):
                n["nonconflicting pair"] += 1
    req_steps = {i: st for i, st in enumerate(plan.steps) if st.kind == "req"}
    for i, st in enumerate(plan.steps):
        if st.kind != "req":
            continue
        if st.op == "cancel":
            sec = ROUTE_APPROACH[st.route]
            # find the request line of this step
            tt = next((r["t"] for r in reqs.values() if r["i"] == i), None)
            if tt is not None:
                if occf(sec, tt):
                    n["cancel with train"] += 1
                else:
                    n["cancel no approach"] += 1
            continue
        if st.expect == "refused":
            tt = next((r["t"] for r in reqs.values() if r["i"] == i), None)
            if tt is None:
                continue
            active_conf = any(r["route"] == st.route or True for r in reqs.values())
            for (r, nn, a, b) in acc:
                if a <= tt <= b and conflict(r, st.route):
                    n["conflict refused"] += 1
                    break
            for r in reqs.values():
                if r["i"] == i:
                    tt = r["t"]
                    if any(occf(sec, tt) for sec in ROUTE_SECTIONS[st.route]):
                        n["occupancy refused"] += 1
                    break
        if st.point_fault:
            n["point fault"] += 1
    n["point move"] = sum(1 for (_, p, on, dr) in A["drive_edges"] if on == 1)
    n["point timeout"] = sum(1 for vs in answers.values() for (t, s) in vs if s == "failed")
    n["flicker"] = sum(1 for (_, sec, v) in A["flickers"] if v == 1)
    n["point loss"] = sum(1 for (_, p, v) in A["pdrop"] if v == 1)
    n["release after 1 s"] = sum(1 for (_, r, by) in A["releases"] if by == "rule")
    # green off when a route's first section became occupied
    for (r, nn, a, b) in acc:
        sec0 = ROUTE_SECTIONS[r][0]
        if any(a <= x < b for x, y, mid in occ[sec0]):
            n["green off on occupancy"] += 1
    if plan.level == 1:
        for k in ("flicker", "point loss", "cancel no approach", "cancel with train",
                  "release after 1 s"):
            n.pop(k, None)
    return n


def rg_counts(lines, plan):
    """Requests closer than REACT_US to a change that decides them, and the smallest gap."""
    A = _analyse_log(lines)
    reqs, answers, releases, occ = A["reqs"], A["answers"], A["releases"], A["occ"]
    accepted = A["accepted"]
    # deciding events: (t, kind, route or section/point)
    lock_acc = [(t, "acc", r) for (r, n, t, t1) in accepted]
    lock_rel = [(t, "rel", r) for (t, r, by) in releases]
    for nn, ans in answers.items():
        if any(st == "failed" for (tt, st) in ans) and nn in reqs:
            tf = next(tt for (tt, st) in ans if st == "failed")
            lock_rel.append((tf, "fail", reqs[nn]["route"]))
    cancels = [(r["t"], "can", r["route"]) for r in reqs.values() if r["op"] == "cancel"]
    train_ev = []
    for sec, ivs in occ.items():
        for (a, b, mid) in ivs:
            train_ev.append((a, "occ", sec))
            if b <= A["end"]:
                train_ev.append((b, "occ", sec))
    point_ev = []
    for (t, p, on, dr) in A["drive_edges"]:
        point_ev.append((t, p))
    for p, ed in A["det_edges"].items():
        for (t, v) in ed:
            point_ev.append((t, p))
    for (t, p, v) in A["pfalts"] + A["pdrop"]:
        point_ev.append((t, p))
    for (t, sec, v) in A["flickers"]:
        point_ev.append((t, sec))

    flick_ev = [(t, sec) for (t, sec, v) in A["flickers"] if v == 1]

    def deciding_for(r, step, t):
        times = []
        if r["op"] == "cancel":
            route = r["route"]
            for (rr, nn, a, b) in accepted:
                if rr == route and a < t:
                    times.append(a)
            for (tt, rr, by) in releases:
                if rr == route and tt < t:
                    times.append(tt)
            app = ROUTE_APPROACH[route]
            for (tt, kind, sec) in train_ev:
                if sec == app and tt < t:
                    times.append(tt)
            return max(times) if times else None
        route = r["route"]
        p = ROUTE_POINT[route][0]
        # lock changes that can decide this request: conflicting routes (or same route)
        for (tt, kind, rr) in lock_acc + lock_rel + cancels:
            if tt < t and (rr == route or conflict(rr, route)):
                times.append(tt)
        for (tt, kind, rr) in cancels:
            # the 8 s lock follows a cancel only when a train is in the approach;
            # with nobody there the route is given back at once (R7)
            if kind == "can" and (rr == route or conflict(rr, route)) \
                    and A["occupied"](ROUTE_APPROACH[rr], tt) \
                    and tt + CANCEL_LOCK_US < t:
                times.append(tt + CANCEL_LOCK_US)
        p_sec = POINT_SECTION[p]
        if step.expect == "accepted":
            rel_secs = set(ROUTE_SECTIONS[route]) | {p_sec}
        else:
            rel_secs = set(sec for sec in ROUTE_SECTIONS[route]
                           if A["occupied"](sec, t))
            if A["occupied"](p_sec, t):
                rel_secs.add(p_sec)
            for (tt, sec) in flick_ev:
                if sec in ROUTE_SECTIONS[route] and tt < t and A["occupied"](sec, t):
                    rel_secs.add(sec)
        for (tt, kind, sec) in train_ev:
            if sec in rel_secs and tt < t:
                times.append(tt)
        for (tt, sec) in flick_ev:
            if sec in rel_secs and tt < t:
                times.append(tt)
        # the point's detection/fault events only decide a request when its drive is on
        drive_on = False
        for (tt, pp, on, dr) in A["drive_edges"]:
            if pp == p and tt < t:
                drive_on = (on == 1)
        if drive_on:
            for (tt, pp) in point_ev:
                if pp == p and tt < t:
                    times.append(tt)
        return max(times) if times else None

    n_req = 0
    n_dec = 0
    min_gap = None
    close = []
    for n, r in reqs.items():
        if r["i"] not in {i for i, st in enumerate(plan.steps) if st.kind == "req"}:
            continue
        st = plan.steps[r["i"]]
        n_req += 1
        td = deciding_for(r, st, r["t"])
        if td is None:
            continue
        n_dec += 1
        gap = r["t"] - td
        if min_gap is None or gap < min_gap:
            min_gap = gap
        if gap < REACT_US:
            close.append((n, r["op"], r["route"], gap, td, r["t"]))
    return {"requests": n_req, "with_deciding": n_dec, "min_gap_us": min_gap,
            "close": close}


def timings(lines):
    worst, t0, steps = 0, 0, 0
    for s in lines:
        p = s.split()
        if len(p) < 2:
            continue
        if p[1] == "REQ":
            t0 = int(p[0])
        elif p[1] == "ANS":
            worst = max(worst, int(p[0]) - t0)
        elif p[1] == "TRAIN":
            steps += 1
    return worst, steps


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    for name, pol in policies(level).items():
        run = fly(plan, pol)
        keep = name == "reference" or name in ALTERNATIVES[level]
        numbers = {}
        why = evaluate(run, plan, numbers if keep else None)
        out[name] = (frozenset(c for c, w in why.items() if w),
                     situations(run, plan) if keep else None,
                     timings(run), numbers, rg_counts(run, plan) if keep else None)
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
        print("red team, share that fails, checks failed on every seed")
        for name in RED_TEAM[level]:
            sets = [g[name][0] for g in got]
            every = [c for c in CHECKS[level] if all(c in s for s in sets)]
            print(f"  {name:34s} {sum(bool(s) for s in sets) / runs:.3f}  {' '.join(every)}")
        silent = [g["silent"][0] for g in got]
        print("silent: " + " ".join(
            f"{c}={'FAIL' if all(c in s for s in silent) else 'pass' if not any(c in s for s in silent) else 'mixed'}"
            for c in CHECKS[level]))
        print("situations, smallest count in a run")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            keys = sorted(got[0][name][1])
            print(f"  {name:34s} " + ", ".join(
                f"{k} {min(g[name][1][k] for g in got)}" for k in keys))
        print("R-g: requests closer than 1 s to a deciding change (total, smallest gap us)")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            rg = [g[name][4] for g in got]
            close = sum(len(x["close"]) for x in rg)
            gaps = [x["min_gap_us"] for x in rg if x["min_gap_us"] is not None]
            print(f"  {name:34s} close {close}, min gap {min(gaps) if gaps else None}, "
                  f"requests {sum(x['with_deciding'] for x in rg)}")
        print("worst case of every judged number: value, limit, distance in percent of the limit")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            for key in sorted({k for g in got for k in g[name][3]}):
                room, v, lim, sense = min(
                    ((lim - v if sense == "max" else v - lim) / lim, v, lim, sense)
                    for v, lim, sense in (g[name][3][key] for g in got if key in g[name][3]))
                print(f"  {name:18s} {key:36s} {v:12.2f} {sense} {lim:10.2f} {100 * room:7.1f} %")
        ref = sum(not g["reference"][0] for g in got)
        print(f"SUMMARY level {level}: reference pass {ref}/{runs}, mutants caught on every seed "
              f"{caught_all}/{len(MUTANTS[level])}, alternatives passing every seed "
              f"{alt_all}/{len(ALTERNATIVES[level])}")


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


if __name__ == "__main__":
    main(sys.argv[1:])


def enumerate_table(max_grants=4):
    """Enumerate every grant sequence (up to max_grants) with two trains moving between
    grants: a train waits for its route's signal, traverses the route's sections, and stops
    in the last section of an entry route or leaves the yard after an exit route.  Returns
    {states, sequences, accidents}: a collision or wrong-point derailment is an accident."""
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
            # release routes whose owner has left all of its sections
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
            # move one train one step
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
                            if ROUTE_KIND[r] == "entry":
                                path = tuple(secs)
                            else:
                                path = tuple(secs) + ("OUT",)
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
            # grant a new route whose sections are free and which conflicts with no active one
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
