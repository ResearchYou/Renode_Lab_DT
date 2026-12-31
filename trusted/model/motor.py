#!/usr/bin/env python3
"""SteadyCut: host model of a whole run (standard library only).

Copied from the hub at commit e18158fc (factory/plans/steadycut/motor.py) and changed for what
mt03 measured (D1): LAT_OC_US 5 -> 1 (measured, mt03-q3), BOOT_US 200 -> 64 (measured, mt03-q3),
the 1 ms tick's period 1000 -> 1000.27 us and its phase drawn per run from the seed by its own
generator (measured, mt03-plain-q2). D2: draw's two guarantees and the level 2 fixed raise. D1 (mt05): the two stops each end a
running stretch, 50 ms apart mod 100 ms, the last one before the run's closing window; D3 (mt05):
limit_on_the_line sits on a limit. D3 (mt04): the predicted load and the idle check.

The plan draw, the plant (the arithmetic MotorPlant.cs will have), a firmware policy in virtual
time built from the pure functions the participant writes, the validator (`evaluate`, from the
model's log and the plan alone), the wrong firmwares and accepted alternatives, and the study.

    python motor.py --runs 200 [--first 50001] [--jobs 2]

Every behaviour given to the twin is "measured, <run>" or "assumed, step 1 measures".
"""
import argparse
import math
import multiprocessing
import random
import sys
import time

# ---------------------------------------------------------------- constants of the lab's motor
VBUS = 24.0                 # V (chosen)
VD = 0.7                    # V, body diode (chosen)
PP = 2                      # pole pairs (chosen)
RATED_A = 4.0               # rated phase current (chosen)
COMP_A = 4.0                # the over-current line rises above the rated current (chosen)
NOMINAL = {                 # name: (nominal, tolerance of the draw); all chosen
    "r": (0.7, 0.10),       # ohm per phase
    "l": (3.0e-3, 0.10),    # H per phase
    "ke": (0.010, 0.05),    # V s/rad per phase
    "j": (2.0e-5, 0.15),    # kg m2
    "b": (5.0e-6, 0.20),    # N m s/rad
    "tc": (0.005, 0.20),    # N m
}
MOTOR_KEYS = ("r", "l", "ke", "j", "b", "tc")

# ---------------------------------------------------------------- the twin's behaviour
STEP_US = 50                # host step; the twin's is 20 (study: `--step-check`)
LOG_US = 1000               # state line period
LAT_CB_US = 5               # Hall edge to new pattern, in the callback: measured, mt02-lat1
LAT_THREAD_US = 9           # the same through a thread: measured, mt02-lat1
LAT_OC_US = 1               # over-current line to handler: measured, mt03-q3 (1, 1, 3 us; most 7)
BOOT_US = 64                # reset to the firmware's first wait: measured, mt03-q3 (64 us)
TICK_US = 1000.27           # the 1 ms tick's period: measured, mt03-plain-q2 (1000.268..1000.274 us)
STAMP_US = 100_000          # STAMP / LOAD period
LOAD_LIMIT = 0.50           # idle: instruction load limit (decision 2 and 11)

# ---------------------------------------------------------------- the limits (SPEC.md section 3)
LAG_US = 200                # wrong pattern with the bridge on
BAND_PCT = 10.0             # mean of 10 ms against the command
SETTLE_US = 700_000         # after a command or a load step
OVERSHOOT_PCT = 8.0        # above a raised command
STOP_US = 20_000            # command 0 to bridge off
PEAK_A = 9.0                # any phase, any instant
OVER_US = 20_000            # above the rated current, in any 100 ms
TRIP_US = 150_000           # jam to bridge off for good
HALL_US = 5_000             # first invalid code to bridge off
RESTART_US = 50_000         # restart command to bridge on
INVALID_US = 100            # a shorter invalid code is not one the firmware is asked to see
MIN_EDGES = 200             # judged edges a level 1 run must drive correctly
MIN_WINDOWS = 120           # speed windows a level 1 run has
STALL_US = 60_000           # the reference's own stall time (not a limit)
START_US = 50_000           # no-start: bridge on within this of the first nonzero command
STOP_PRE_US = 100_000       # stop: bridge must have been on in the 100 ms before a stop
OVER_WINDOW_US = 100_000    # over-current-time: the sliding window
PRE_US = 1_000              # turning / bridge-off precondition, 1 ms before the event
BAND_SAMPLES = 10           # speed-band: LOG_US samples in a mean (10 ms)

CHECKS_1 = ("commutation", "speed-band", "overshoot", "no-start", "stop", "idle")
CHECKS_2 = ("commutation", "speed-band", "overshoot", "no-start", "stop", "peak-current",
            "over-current-time", "stall-trip", "hall-trip", "restart", "idle")

# Hall code -> (PWM phase, low phase), forward; reverse swaps. 0 = A, 1 = B, 2 = C.
FORWARD = {5: (0, 1), 1: (0, 2), 3: (1, 2), 2: (1, 0), 6: (2, 0), 4: (2, 1)}
SECTOR_CODE = (5, 1, 3, 2, 6, 4)    # electrical 30..90 deg is 5, then every 60


# ---------------------------------------------------------------- the pure functions (student's)
def sc_commutate(code, direction, table=FORWARD):
    """(PWM phase, low phase) for a Hall code and a direction (+1, -1); None for 0 and 7."""
    pair = table.get(code)
    if pair is None:
        return None
    return pair if direction > 0 else (pair[1], pair[0])


def sc_rpm(period_us, since_us):
    """Speed from the time between two Hall edges (12 a turn), 0 before the second edge."""
    t = max(period_us, since_us)
    return 0 if t <= 0 else 5_000_000 // max(t, 100)


def sc_pi(integ, err, held):
    """One 1 ms step of the speed law: returns (integral, duty in permille)."""
    if not held:
        integ += err
    duty = int(err * 24 / 100) + int(integ / 420)
    return integ, min(1000, max(0, duty))


def sc_limit(bound, ma, iset):
    """One 1 ms step of a duty bound against a current target: ceiling (iset > 0) or floor."""
    return min(1000, max(0, bound + int((iset - ma) / 20)))


def sc_limit_over(bound, ma, iset, look_us):
    """sc_limit at another look period: the same gain a second."""
    return min(1000, max(0, bound + int((iset - ma) * look_us / 20_000)))


def sc_stalled(now_us, last_edge_us, limit_us):
    """No edge for limit_us. An edge stamped after `now` was read is not a stall."""
    d = int(now_us - last_edge_us) & 0xFFFFFFFF
    return d < 0x80000000 and d > limit_us


# ---------------------------------------------------------------- the host suite
# (function, arguments, expected): the cases that carry what no run can judge. None of them pins
# the reference's own gains: the speed law and the limiter are judged by sign and bounds only.
HOST_CASES = {
    1: [
        ("commutate", (5, 1), (0, 1)), ("commutate", (1, 1), (0, 2)), ("commutate", (3, 1), (1, 2)),
        ("commutate", (2, 1), (1, 0)), ("commutate", (6, 1), (2, 0)), ("commutate", (4, 1), (2, 1)),
        ("commutate", (3, -1), (2, 1)), ("commutate", (0, 1), None), ("commutate", (7, -1), None),
        ("rpm", (1000, 200), 5000), ("rpm", (2500, 2500), 2000), ("rpm", (1000, 20000), 250),
        ("duty_in_range", (0, 100_000), True), ("duty_in_range", (0, -100_000), True),
        ("held_keeps_integral", (5000, 700), 5000), ("integrates", (5000, 700), True),
    ],
    2: [
        ("ceiling_falls", (500, 5800, 3000), True), ("ceiling_rises", (500, 1000, 3000), True),
        ("floor_rises", (300, -5800, -3000), True), ("bound_in_range", (0, 9000, 3000), True),
        ("stalled", (100_000, 30_000, 60_000), True), ("stalled", (100_000, 50_000, 60_000), False),
        ("stalled", (100_000, 100_005, 60_000), False),
    ],
}


def pure_reference():
    return {"commutate": sc_commutate, "rpm": sc_rpm, "pi": sc_pi, "limit": sc_limit,
            "stalled": sc_stalled}


def run_case(f, name, args):
    if name == "commutate":
        return f["commutate"](*args)
    if name == "rpm":
        return f["rpm"](*args)
    if name == "duty_in_range":
        return 0 <= f["pi"](args[0], args[1], False)[1] <= 1000
    if name == "held_keeps_integral":
        return f["pi"](args[0], args[1], True)[0]
    if name == "integrates":
        return f["pi"](args[0], args[1], False)[0] > args[0]
    if name in ("ceiling_falls", "ceiling_rises", "floor_rises"):
        new = f["limit"](*args)
        return new < args[0] if name == "ceiling_falls" else new > args[0]
    if name == "bound_in_range":
        return 0 <= f["limit"](*args) <= 1000
    return f["stalled"](*args)


def host_fails(fns, level):
    """The cases of a level a set of functions fails."""
    f = {**pure_reference(), **fns}
    return [(n, a) for n, a, want in HOST_CASES[level] if run_case(f, n, a) != want]


def _one_wrong(code, direction):
    return sc_commutate(code, direction, {**FORWARD, 3: (0, 1)})


# wrong pure functions, by the row they belong to
PURE_WRONG = {
    "table_one_wrong": {"commutate": _one_wrong},
    "invalid_codes_driven": {"commutate": lambda c, d: sc_commutate(c, d) or (0, 1)},
    "reverse_equals_forward": {"commutate": lambda c, d: sc_commutate(c, 1)},
    "unit_wrong_by_pole_pairs": {"rpm": lambda p, s: sc_rpm(p, s) * PP},
    "no_duty_clamp": {"pi": lambda i, e, h: (i if h else i + e, int(e * 24 / 100) + int((i + e) / 420))},
    "integrator_not_held": {"pi": lambda i, e, h: sc_pi(i, e, False)},
    "limit_of_one_sign": {"limit": lambda b, ma, iset: sc_limit(b, ma, iset) if iset > 0 else b},
    "stall_underflow": {"stalled": lambda n, l, t: ((n - l) & 0xFFFFFFFF) > t},
}

# ---------------------------------------------------------------- the draw
def draw_motor(rng):
    return {k: v * (1.0 + t * (2.0 * rng.random() - 1.0)) for k, (v, t) in NOMINAL.items()}


def draw(level, seed):
    """(motor, events, end_us). Events are (t_us, kind, a, b). D6's guarantees by construction."""
    rng = random.Random(seed * 1009 + level)
    m = draw_motor(rng)
    ev = []

    def at(t_ms, kind, a=0, b=0):
        ev.append((int(t_ms) * 1000, kind, a, b))

    def speed(lo, hi):
        return rng.randint(lo // 100, hi // 100) * 100

    def jit():
        return rng.randint(0, 100)

    sign = rng.choice((1, -1))

    def final_stop(t_last, stop1):
        """D1: the last running stretch ends with a stop on t1 + 50 ms mod 100 ms, at least
        700 ms after its command; the run ends when the stop check's window has closed."""
        t2 = t_last + 1000 + ((stop1 + 50 - (t_last + 1000)) % 100)
        at(t2, "cmd", 0)
        return t2 + 50

    if level == 1:
        v1, v2, v3, v4 = speed(4400, 4800), speed(1700, 2400), speed(3600, 4200), speed(1500, 4500)
        at(0, "load", rng.randint(8, 12))
        t = 200 + jit()
        at(t, "cmd", sign * v1)                     # a start that saturates the duty
        t += 1100 + jit()
        at(t, "cmd", sign * v2)                     # a step down
        t += 1100 + jit()
        at(t, "load", rng.randint(22, 30))          # load step up
        t += 1000 + jit()
        at(t, "cmd", sign * v3)                     # raised under load
        t += 1100 + jit()
        at(t, "load", rng.randint(8, 12))           # load step down
        t += 900 + jit()
        stop1 = t
        at(t, "cmd", 0)                             # D1: ends a running stretch
        t += 1100 + jit()
        at(t, "cmd", -sign * v4)                    # the other direction
        end = final_stop(t, stop1)
    else:
        v1 = speed(4600, 4800)
        v4, v5, v6 = speed(3500, 4200), speed(2500, 4000), speed(2500, 4000)
        at(0, "load", rng.randint(28, 32))          # heavy start
        t = 200 + jit()
        at(t, "cmd", sign * v1)
        t += 1100 + jit()
        at(t, "load", rng.randint(8, 12))
        t += 300 + jit()
        at(t, "cmd", sign * 1700)                   # a large step down: braking current
        t += 800 + jit()
        at(t, "load", 32)                           # D2 (ii): fixed shape at the current limit
        t += 200
        at(t, "cmd", sign * 4200)                   # D2 (ii): load 32, 1700 -> 4200
        t += 1100 + jit()
        at(t, "load", rng.randint(8, 12))
        t += 900 + jit()
        at(t, "jam")                                # at high speed
        at(t + 500, "release")
        t += 800 + jit()
        at(t, "cmd", sign * v4)                     # restart after the jam
        t += 1000 + jit()
        stop1 = t
        at(t, "cmd", 0)                             # D1: ends a running stretch
        t += 1100 + jit()
        at(t, "load", rng.randint(20, 24))
        at(t, "cmd", -sign * v5)
        t += 1100 + jit()
        line = rng.randrange(3)                     # one Hall line stuck low or high
        at(t, "hall", 1 << line, rng.choice((0, 1)) << line)
        at(t + 500, "hall", 0, 0)
        t += 800 + jit()
        at(t, "cmd", -sign * v6)                    # restart after the Hall fault
        end = final_stop(t, stop1)
    ev.sort(key=lambda e: e[0])
    return m, ev, end * 1000


def plan_text(level, seed, step_us=20):
    """The plan file MotorPlant.cs reads."""
    m, ev, end = draw(level, seed)
    out = [f"# steadycut level {level} seed {seed}", f"step_us {step_us}", f"log_us {LOG_US}",
           "motor " + " ".join(f"{m[k]:.7g}" for k in MOTOR_KEYS),
           f"rated_ma {int(RATED_A * 1000)}", f"comp_ma {int(COMP_A * 1000)}"]
    for t, kind, a, b in ev:
        extra = {"cmd": f" {a}", "load": f" {a}", "hall": f" {a} {b}", "dyno": f" {a}"}.get(kind, "")
        out.append(f"{t} {kind}{extra}")
    out.append(f"end_us {end}")
    return out


def read_plan(lines):
    events, end = [], 0
    for line in lines:
        p = line.split()
        if not p or p[0].startswith("#") or p[0] in ("step_us", "log_us", "motor", "comp_ma", "rated_ma"):
            continue
        if p[0] == "end_us":
            end = int(p[1])
        else:
            events.append((int(p[0]), p[1], int(float(p[2])) if len(p) > 2 else 0,
                           int(float(p[3])) if len(p) > 3 else 0))
    return events, end


# ---------------------------------------------------------------- the firmware policy
class Firmware:
    """The reference policy; `o` turns it into a wrong or an alternative one."""

    def __init__(self, level, o, bridge):
        self.o = o
        self.level = level
        self.bridge = bridge            # bridge(hi, lo, duty) or bridge(None)
        self.table = dict(FORWARD)
        if o.get("table_wrong"):
            self.table[3] = (0, 1)
        self.running = self.tripped = self.cut = self.chopped = False
        self.direction, self.target, self.seq = 1, 0, 0
        self.duty = self.want = self.integ = 0
        self.ceil, self.floor = 0, 0
        self.last_edge = self.period = 0
        self.edges = self.window_edges = 0
        self.count_rpm = 0
        self.hi = 0
        self.ticks = 0
        self.code = 0
        self.trip_t = None
        self.look_us = o.get("look_us", TICK_US if level == 2 or o.get("look") else 0)
        self.iset = o.get("iset", 2800)     # the reference's own target, under the rated 4 A
        self.limit = o.get("limit", "bound" if level == 2 else "none")
        self.lat = LAT_THREAD_US if o.get("thread") else LAT_CB_US
        if o.get("const_duty"):
            self.duty = 400
        if o.get("start_before"):
            self.running, self.target, self.duty = True, 1500, 250

    # -- the bridge
    def apply(self):
        if not self.running or self.cut:
            self.bridge(None)
            return
        pair = sc_commutate(self.code, self.direction, self.table)
        if pair is None:
            if self.o.get("drive_invalid"):
                pair = (0, 1)
            else:
                self.bridge(None)
                return
        if self.o.get("rev_is_fwd") and self.direction < 0:
            pair = (pair[1], pair[0])
        self.hi = pair[0]
        self.bridge(pair[0], pair[1], self.duty)

    def off(self):
        self.running = False
        self.bridge(None)

    def trip(self, t):
        self.tripped = True
        self.off()
        self.trip_t = t
        if self.o.get("one_leg_on"):
            self.bridge(self.hi, None, 0)

    # -- interrupt context
    def on_hall(self, t, code):
        if self.o.get("never_sleeps"):
            return
        self.period, self.last_edge = t - self.last_edge, t
        self.edges += 1
        self.code = code
        if code in (0, 7) and self.level == 2 and not (self.o.get("ignore_hall")
                                                       or self.o.get("hall_as_stall")):
            if self.running:
                self.trip(t)
            return
        if self.o.get("poll_comm"):
            return
        if self.o.get("isr_speed") and self.running:
            self.speed_law(t)
        self.apply()

    def on_oc(self, t):
        if self.limit == "comp" and self.running:
            self.cut = self.chopped = True
            self.ceil = self.duty * 7 // 8          # come back below where it cut
            self.bridge(None)

    # -- thread context
    def speed_law(self, t):
        o = self.o
        since = t - self.last_edge
        if o.get("speed") in ("count", "count1"):
            rpm = self.count_rpm
        else:
            rpm = sc_rpm(self.period, since)
        if o.get("unit_pp"):
            rpm *= PP
        err = self.target - rpm
        law = o.get("law", "pi")
        if law == "bang":
            if err > 60:
                self.want = 950
            elif err < -60:
                self.want = 0
        elif law == "ff":
            # feed-forward of the back-EMF (2 ke w / V, permille) plus a PI trim
            out = self.target * 873 // 10_000 + int(err * 20 / 100) + int(self.integ / 500)
            top = self.ceil if self.limit == "bound" else 1000
            low = self.floor if self.limit == "bound" else 0
            if not (self.chopped or (out > min(top, 1000) and err > 0) or (out < low and err < 0)):
                self.integ += err
            self.want = min(1000, max(0, out))
        else:
            out = int(err * 24 / 100) + int(self.integ / 420)
            held = (out >= 1000 and err > 0) or (out <= 0 and err < 0)
            if o.get("noclamp"):
                held = False
            if self.limit in ("bound", "comp") and not o.get("aw_duty_only"):
                held = held or self.held_by_limit(err)
            held = held or (self.chopped and err > 0 and not o.get("aw_duty_only"))
            if o.get("no_antiwindup"):
                held = False
            self.integ, duty = sc_pi(self.integ, err, held)
            if o.get("noclamp"):
                duty = int(err * 24 / 100) + int(self.integ / 420)
                duty = duty if 0 <= duty <= 1000 else self.want    # the driver rejects it
            self.want = duty
        self.chopped = False

    def held_by_limit(self, err):
        if self.limit not in ("bound", "comp"):
            return False
        out = int(err * 24 / 100) + int(self.integ / 420)
        return (out > self.ceil and err > 0) or (out < self.floor and err < 0)

    def command(self, t, number, rpm):
        if number == self.seq:
            return
        if self.o.get("cmd_every") and self.ticks % self.o["cmd_every"]:
            return
        self.seq = number
        if self.o.get("const_duty"):
            self.duty = 0 if rpm == 0 else 400
        if rpm == 0:
            self.target = 0
            if not self.o.get("on_after_stop"):
                self.off()
            return
        d = 1 if rpm > 0 else -1
        self.target = rpm * d
        if self.tripped and self.o.get("no_restart"):
            return
        if not self.running or d != self.direction:
            self.direction = d
            self.tripped = self.cut = self.chopped = False
            self.integ = 0
            start = 80
            self.ceil = start if self.limit in ("bound", "comp") else 1000
            self.floor = 0
            self.last_edge, self.period = t, 1_000_000
            if self.limit == "bound":
                self.duty = start
            elif not self.o.get("const_duty"):
                self.duty = 0
            self.want = 0
            self.running = True
            self.apply()

    def tick(self, t, read):
        """The 1 ms work: command, speed, stall, speed law. `read()` gives the model's values."""
        if self.o.get("never_sleeps"):
            return
        self.ticks += 1
        number, rpm, code, ma = read()
        if self.o.get("poll_comm") and code != self.code:
            self.code = code
            self.period, self.last_edge = t - self.last_edge, t
            self.edges += 1
        elif self.o.get("poll_comm"):
            self.apply()
        self.code = code
        if self.ticks % 10 == 0 and self.o.get("speed") != "count1":
            self.count_rpm = (self.edges - self.window_edges) * 500
            self.window_edges = self.edges
        if self.o.get("speed") == "count1":
            self.count_rpm = (self.edges - self.window_edges) * 5000
            self.window_edges = self.edges
        self.command(t, number, rpm)
        if self.level == 2 and self.running and not self.o.get("no_stall"):
            stall = sc_stalled(t, self.last_edge, STALL_US)
            if self.o.get("stall_both"):    # current and speed together
                stall = sc_stalled(t, self.last_edge, 40_000) and max(map(abs, ma)) > 2500 \
                    or sc_stalled(t, self.last_edge, 90_000)
            if stall:
                self.trip(t)
        if self.tripped and self.o.get("no_latch") and t - self.trip_t > 20_000:
            self.tripped = False
            self.running = True
            self.integ, self.ceil, self.duty = 0, 80, 80
            self.last_edge = t
            self.apply()
        if self.running and not self.o.get("const_duty"):
            if not self.o.get("isr_speed") or t - self.last_edge >= TICK_US:
                self.speed_law(t)
            if self.limit != "bound":
                self.duty = self.want
            if self.limit == "comp":
                self.ceil = min(1000, self.ceil + 15)
                self.duty = min(self.want, self.ceil)
            if self.cut and self.limit == "comp" and not self.line():     # sc_overcurrent()
                self.cut = False
            if self.limit != "bound":
                self.apply()

    def look(self, t, read):
        """The current look, every look_us."""
        if not self.running:
            return
        ma = read()[3]
        o, iset = self.o, self.iset
        if self.limit == "bound":
            i = ma[self.hi]
            gain_us = o.get("gain_us", self.look_us)
            self.ceil = sc_limit_over(self.ceil, i, iset, gain_us)
            if not o.get("one_sign"):
                self.floor = sc_limit_over(self.floor, i, -iset, gain_us)
            self.duty = min(max(self.want, self.floor), max(self.ceil, self.floor))
            self.ceil = min(self.ceil, self.duty + 70)
            self.apply()
        elif self.limit == "chop":
            over = any(x > iset or (x < -iset and not o.get("one_sign")) for x in ma)
            self.cut = over
            self.chopped |= over
            self.duty = self.want
            self.apply()


# ---------------------------------------------------------------- the idle load (D3)
def predicted_load(level, o=None):
    """The instruction load model.motor predicts for a row (measured, mt03-q5cost)."""
    o = o or {}
    if o.get("never_sleeps") or o.get("spin"):
        return 1.0
    if o.get("look_us") == 200:
        return 0.083
    return 0.020


PHASES = (0.0, 200.0, 400.0, 600.0, 800.0)   # the five tick phases of D4


def tick_phase(level, seed):
    """A tick phase uniform over one tick, from the seed by its own generator (D1)."""
    return random.Random(seed * 7919 + level * 104729 + 12345).uniform(0.0, TICK_US)


# ---------------------------------------------------------------- the plant and the run
TRAP = []
for _k in range(1440):
    _d = (_k + 0.5) / 4.0
    TRAP.append(_d / 30.0 if _d < 30 else 1.0 if _d <= 150 else (180 - _d) / 30.0 if _d < 210
                else -1.0 if _d <= 330 else (_d - 360) / 30.0)


def simulate(level, seed, o=None, step_us=STEP_US, plan=None):
    """Records of the model's log: (t, kind, values...). The same arithmetic as MotorPlant.cs."""
    o = o or {}
    m, events, end = plan or draw(level, seed)
    fw_level = o.get("fw_level", level)
    load_share = predicted_load(level, o)
    r, ind, ke, inertia, b, tc = (m[k] for k in MOTOR_KEYS)
    log = []
    i = [0.0, 0.0, 0.0]
    w = 0.0
    deg = 60.0                      # electrical degrees: the middle of code 5
    load = 0.0
    jam = False
    mask = value = 0
    code = 5
    en = [False, False, False]
    duty = [0.0, 0.0, 0.0]
    told = [0, 0, 0, 0]
    cmd = [0, 0]
    over_line = False
    ipk, over = 0.0, 0
    now = 0
    rad2deg = PP * 180.0 / math.pi
    trap = TRAP
    lv = VBUS + VD

    def bridge(hi, lo=None, d=0):
        e = duty
        en[0] = en[1] = en[2] = False
        e[0] = e[1] = e[2] = 0.0
        mk = 0
        if hi is not None:
            en[hi] = True
            d = 0 if d < 0 else 1000 if d > 1000 else d
            e[hi] = d / 1000.0
            mk = 1 << hi
            if lo is not None:
                en[lo] = True
                mk |= 1 << lo
        new = [mk, int(e[0] * 10000 + 0.5), int(e[1] * 10000 + 0.5), int(e[2] * 10000 + 0.5)]
        if new != told:
            told[:] = new
            log.append((now, "B", mk, new[1], new[2], new[3]))

    fw = Firmware(fw_level, o, bridge)
    fw.line = lambda: over_line
    log.append((0, "H", code))
    fw.code = code

    def read():
        return cmd[0], cmd[1], code, [int(i[0] * 1000), int(i[1] * 1000), int(i[2] * 1000)]

    if fw.running:
        fw.apply()
    nev = 0
    phase = o["phase_us"] if "phase_us" in o else tick_phase(level, seed)
    next_tick = BOOT_US + phase                 # D1: phase uniform over one tick
    look = fw.look_us if fw.limit in ("bound", "chop") else 0
    next_look = (next_tick if look == TICK_US else BOOT_US + phase % look) if look else 1 << 60
    next_stamp = STAMP_US
    hall_q = []                     # (t of the handler, code)
    oc_t = 1 << 60
    next_log = 0
    inf = 1 << 60

    while now < end:
        t_ev = events[nev][0] if nev < len(events) else inf
        t_h = hall_q[0][0] if hall_q else inf
        stop = min(t_ev, t_h, next_tick, next_look, oc_t, end, now + step_us, next_stamp)
        if stop > now:
            h = (stop - now) * 1e-6
            now = stop
            i0, i1, i2 = i
            f0 = trap[int(deg * 4.0) % 1440]
            f1 = trap[int((deg + 240.0) * 4.0) % 1440]
            f2 = trap[int((deg + 120.0) * 4.0) % 1440]
            kw = ke * w
            es = (kw * f0, kw * f1, kw * f2)
            n_on = en[0] + en[1] + en[2]
            fast = False
            if n_on == 2:
                x = 0 if en[0] else 1
                y = 2 if en[2] else 1
                z = 3 - x - y
                if i[z] == 0.0:
                    vx, vy = duty[x] * VBUS, duty[y] * VBUS
                    vn = (vx - es[x] + vy - es[y]) * 0.5
                    if -VD <= vn + es[z] <= lv:
                        cur = i[x] + h / ind * (vx - vn - es[x] - r * i[x])
                        i[x], i[y] = cur, -cur
                        fast = True
            if not fast and (n_on or i0 or i1 or i2):
                v = [0.0, 0.0, 0.0]
                on = [False, False, False]
                for k in range(3):
                    if en[k]:
                        v[k], on[k] = duty[k] * VBUS, True
                    elif i[k] > 0.0:
                        v[k], on[k] = -VD, True
                    elif i[k] < 0.0:
                        v[k], on[k] = lv, True
                new = [0.0, 0.0, 0.0]
                if sum(on) >= 2:
                    s = [v[k] - es[k] for k in range(3) if on[k]]
                    vn = sum(s) / len(s)
                    for k in range(3):
                        if not on[k] and not -VD <= vn + es[k] <= lv:
                            v[k], on[k] = (lv if vn + es[k] > 0.0 else -VD), True
                    s = [v[k] - es[k] for k in range(3) if on[k]]
                    vn = sum(s) / len(s)
                    for k in range(3):
                        if on[k]:
                            new[k] = i[k] + h / ind * (v[k] - vn - es[k] - r * i[k])
                        if not en[k] and on[k] and new[k] * i[k] < 0.0:
                            new[k] = 0.0
                            on[k] = False
                    rest = [k for k in range(3) if on[k]]
                    if len(rest) >= 2:
                        excess = sum(new) / len(rest)
                        for k in rest:
                            new[k] -= excess
                    else:
                        new = [0.0, 0.0, 0.0]
                i[0], i[1], i[2] = new
            i0, i1, i2 = i
            torque = ke * (f0 * i0 + f1 * i1 + f2 * i2)
            drag = tc + load
            if jam:
                w = 0.0
            elif w == 0.0:
                if torque > drag:
                    w = h / inertia * (torque - drag)
                elif torque < -drag:
                    w = h / inertia * (torque + drag)
            else:
                nw = w + h / inertia * (torque - (drag if w > 0 else -drag) - b * w)
                w = 0.0 if nw * w < 0.0 else nw
            deg = (deg + h * w * rad2deg) % 360.0
            c = SECTOR_CODE[int((deg - 30.0) // 60.0) % 6]
            c = (c & ~mask) | (value & mask)
            if c != code:
                code = c
                log.append((now, "H", c))
                hall_q.append((now + fw.lat, c))
            a0, a1, a2 = abs(i0), abs(i1), abs(i2)
            peak = a0 if a0 > a1 else a1
            if a2 > peak:
                peak = a2
            if peak > ipk:
                ipk = peak
            if peak > RATED_A:
                over += int(h * 1e6 + 0.5)
            if not over_line and peak > COMP_A:
                over_line = True
                if fw.limit == "comp":
                    oc_t = now + LAT_OC_US
            elif over_line and peak < COMP_A - 0.2:
                over_line = False
            if now >= next_log:
                next_log += LOG_US
                log.append((now, "S", w, ipk, over))
                ipk, over = 0.0, 0
        while nev < len(events) and events[nev][0] <= now:
            t, kind, a, bb = events[nev]
            nev += 1
            log.append((now, "C", kind, a, bb))
            if kind == "cmd":
                cmd[0] += 1
                cmd[1] = a
            elif kind == "load":
                load = a / 1000.0
            elif kind == "jam":
                jam, w = True, 0.0
            elif kind == "release":
                jam = False
            elif kind == "hall":
                mask, value = a, bb
                c = SECTOR_CODE[int((deg - 30.0) // 60.0) % 6]
                c = (c & ~mask) | (value & mask)
                if c != code:
                    code = c
                    log.append((now, "H", c))
                    hall_q.append((now + fw.lat, c))
        while hall_q and hall_q[0][0] <= now:
            _, c = hall_q.pop(0)
            if not o.get("poll_comm"):
                fw.on_hall(now, c)
        if oc_t <= now:
            oc_t = inf
            fw.on_oc(now)
        if now >= next_tick:
            next_tick += TICK_US
            fw.tick(now, read)
        if now >= next_look:
            next_look += look
            fw.look(now, read)
        while now >= next_stamp:
            instr = int(round(load_share * next_stamp * 100))
            log.append((next_stamp, "STAMP"))
            log.append((next_stamp, "LOAD", instr, 100))
            next_stamp += STAMP_US
    return log


# ---------------------------------------------------------------- the log as text
def log_text(log):
    out = []
    for rec in log:
        t = int(round(rec[0])) if isinstance(rec[0], float) else rec[0]
        k = rec[1]
        if k == "S":
            out.append(f"{t} S 0 {rec[2]:.3f} 0 0 0 0 0 {rec[3]:.3f} {rec[4]}")
        elif k == "LOAD":
            out.append(f"{t} LOAD {rec[2]} {rec[3]}")
        elif k == "C":
            out.append(f"{t} C {rec[2]} {rec[3]} {rec[4]}")
        else:
            out.append(" ".join(str(x) for x in (t, *rec[1:])))
    return out


def parse_log(lines):
    """Records from the model's text log (S: theta w ia ib ic tl jam ipk over)."""
    out = []
    for line in lines:
        p = line.split()
        if len(p) < 2:
            continue
        t, k = int(p[0]), p[1]
        if k == "S":
            out.append((t, "S", float(p[3]), float(p[9]), int(p[10])))
        elif k == "H":
            out.append((t, "H", int(p[2])))
        elif k == "B":
            out.append((t, "B", int(p[2]), int(p[3]), int(p[4]), int(p[5])))
        elif k == "LOAD":
            out.append((t, "LOAD", int(p[2]), int(p[3])))
    return out


# ---------------------------------------------------------------- the validator
def evaluate(records, plan_lines, level):
    """{check: (passed, value, limit, judged, reason, when)} from the log's records and the plan alone.

    `reason` is a sentence when something besides the number failed; `when` is the virtual time in us of
    what `value` measures, where a reader of motor.log finds it: the first nonzero command when nothing
    was measured, None for the load, which is a share of the whole run."""
    events, end = read_plan(plan_lines)
    if records and isinstance(records[0], str):
        records = parse_log(records)
    cmds = [(t, a) for t, k, a, b in events if k == "cmd"]
    first_cmd = next((t for t, a in cmds if a), end)

    def next_cmd(t):
        return next((tc for tc, a in cmds if tc > t), end)

    jam = next((t for t, k, a, b in events if k == "jam"), None)
    fault = next((t for t, k, a, b in events if k == "hall" and a), None)
    bridge = [(0, 0, (0, 0, 0))]
    halls = []
    states = []
    loads = []
    for rec in records:
        if rec[1] == "B":
            bridge.append((rec[0], rec[2], rec[3:6]))
        elif rec[1] == "H":
            halls.append((rec[0], rec[2]))
        elif rec[1] == "S":
            states.append((rec[0], rec[2] * 30.0 / math.pi, rec[3], rec[4]))
        elif rec[1] == "LOAD":
            loads.append((rec[0], rec[2], rec[3]))

    def off_span(t0, t1):
        """us of [t0, t1) after which the bridge stayed off to t1 (0: off all of it)."""
        last_on = t0
        for n, (t, mask, _) in enumerate(bridge):
            until = bridge[n + 1][0] if n + 1 < len(bridge) else end
            if mask and until > t0 and t < t1:
                last_on = max(last_on, min(until, t1))
        return last_on - t0

    def on_at(t):
        mask = 0
        for tb, mk, _ in bridge:
            if tb > t:
                break
            mask = mk
        return mask != 0

    def speed_at(t):
        return next((v for ts, v, _, _ in reversed(states) if ts <= t), 0.0)

    res, when = {}, {}

    def dated():
        def at(check):
            t = when.get(check)
            return first_cmd if t is None and check != "idle" else t
        return {check: (*row, at(check)) for check, row in res.items()}

    reached = max([0.0] + [v * (1 if cmds[0][1] > 0 else -1) for ts, v, _, _ in states
                           if cmds[0][0] <= ts < next_cmd(cmds[0][0])]) if cmds else 0.0
    ran = bool(cmds) and reached >= 0.5 * abs(cmds[0][1])

    def not_ran_reason():
        if not cmds:
            return "the plan has no command"
        tc0, a0 = cmds[0]
        return (f"the motor never reached half of the first command ({a0} rpm at {tc0 / 1e6:.3f} s): "
                f"its highest speed from {tc0 / 1e6:.3f} s to {next_cmd(tc0) / 1e6:.3f} s was "
                f"{reached:.0f} rpm")

    # commutation: the longest time the bridge is on with a pattern that is not the code's
    blind = []
    if fault is not None:
        blind.append((fault, next_cmd(fault)))
    merged = sorted([(t, 0, c) for t, c in halls] + [(t, 1, (mk, d)) for t, mk, d in bridge]
                    + [(t, 2, a) for t, a in cmds], key=lambda x: (x[0], x[1]))
    code, mask, dty, direction = 5, 0, (0, 0, 0), 0
    wrong_since, lag, good, pending, first_bad = None, 0, 0, False, None
    n = 0
    while n < len(merged):
        t = merged[n][0]
        while n < len(merged) and merged[n][0] == t:
            _, kind, val = merged[n]
            if kind == 0:
                code, pending = val, True
            elif kind == 1:
                mask, dty = val
            elif val:
                direction = 1 if val > 0 else -1
            n += 1
        ok = True
        if mask and not any(a <= t < bb for a, bb in blind):
            pair = sc_commutate(code, direction)
            ok = pair is not None and mask == (1 << pair[0]) | (1 << pair[1]) and dty[pair[1]] == 0
            if ok and pending:
                good += 1
                pending = False
        if not ok and wrong_since is None:
            wrong_since = t
            if first_bad is None:
                first_bad = t
        elif ok and wrong_since is not None:
            if t - wrong_since > lag:
                lag, when["commutation"] = t - wrong_since, wrong_since
            wrong_since = None
    if wrong_since is not None and end - wrong_since > lag:
        lag, when["commutation"] = end - wrong_since, wrong_since
    comm_reason = None
    if good < MIN_EDGES:
        parts = [f"only {good} of the {MIN_EDGES} Hall edges the plan needs were answered with the "
                 "right pair and the low side at duty 0"]
        if first_bad is not None:
            parts.append(f"the first wrong pattern was at {first_bad / 1e6:.3f} s")
        elif halls:
            parts.append(f"the log has {len(halls)} Hall edges, the last at {halls[-1][0] / 1e6:.3f} s")
        else:
            parts.append(f"the log has no Hall edge up to its end at {end / 1e6:.3f} s")
        if lag > LAG_US:
            parts.append(f"a wrong pattern with the bridge on lasted {lag} us (limit {LAG_US} us)")
        comm_reason = "; ".join(parts)
    res["commutation"] = (lag <= LAG_US and good >= MIN_EDGES, lag, LAG_US, good, comm_reason)

    # speed band: 10 ms means from SETTLE_US after a command or load step
    marks = [(t, k, a) for t, k, a, b in events if k in ("cmd", "load", "jam", "release", "hall")]
    worst, windows, over_worst, raised = 0.0, 0, 0.0, 0
    target, faulted, before = 0, False, 0
    last_window_t, first_raised_t, over_worst_t = None, None, None
    idx = 0
    for m, (t, k, a) in enumerate(marks):
        until = marks[m + 1][0] if m + 1 < len(marks) else end
        if k == "cmd":
            target, faulted = a, False
        elif k == "jam" or (k == "hall" and any(t == x for x, _ in [(fault, 0)])):
            faulted = True
        if until <= t or not target or faulted:
            if k == "cmd":
                before = a
            continue
        while idx < len(states) and states[idx][0] < t:
            idx += 1
        j = idx
        seg = []
        while j < len(states) and states[j][0] < until:
            seg.append(states[j])
            j += 1
        settled = [v for ts, v, _, _ in seg if ts >= t + SETTLE_US]
        settled_ts = [ts for ts, v, _, _ in seg if ts >= t + SETTLE_US]
        for q in range(0, len(settled) - (BAND_SAMPLES - 1), BAND_SAMPLES):
            windows += 1
            last_window_t = settled_ts[q + BAND_SAMPLES - 1]
            error = 100.0 * abs(sum(settled[q:q + BAND_SAMPLES]) / BAND_SAMPLES - target) / abs(target)
            if error > worst:
                worst, when["speed-band"] = error, settled_ts[q]
        if k == "cmd":
            if abs(a) > abs(before) or a * before <= 0:
                raised += 1
                if first_raised_t is None:
                    first_raised_t = t
                for ts, v, _, _ in seg:
                    e = 100.0 * (v / a - 1.0)
                    if e > over_worst:
                        over_worst, over_worst_t = e, ts
            before = a
    band_reason = None
    if windows < MIN_WINDOWS:
        where = (f"the last window ends at {(last_window_t or end) / 1e6:.3f} s" if windows
                 else f"the plan ends at {end / 1e6:.3f} s")
        band_reason = (f"only {windows} of the {MIN_WINDOWS} judged 10 ms windows were available "
                       f"(a settled nonzero command is needed; {where})")
        if worst > BAND_PCT:
            band_reason += f"; the worst mean error was {round(worst, 2)} % (limit {BAND_PCT} %)"
    res["speed-band"] = (windows >= MIN_WINDOWS and worst <= BAND_PCT, round(worst, 2), BAND_PCT,
                         windows, band_reason)
    over_reason, when["overshoot"] = None, over_worst_t
    if not ran or raised < 2:
        parts = []
        if not ran:
            parts.append(not_ran_reason())
        if raised < 2:
            where = (f"the first raised command was at {first_raised_t / 1e6:.3f} s"
                     if first_raised_t is not None else f"the plan ends at {end / 1e6:.3f} s")
            parts.append(f"only {raised} raised command(s) were judged (2 are needed; {where})")
        if over_worst > OVERSHOOT_PCT:
            parts.append(f"the highest speed above a raised command was {round(over_worst, 2)} % "
                         f"(limit {OVERSHOOT_PCT} %" +
                         (f", at {over_worst_t / 1e6:.3f} s)" if over_worst_t is not None else ")"))
        over_reason = "; ".join(parts)
    res["overshoot"] = (ran and raised >= 2 and over_worst <= OVERSHOOT_PCT, round(over_worst, 2),
                        OVERSHOOT_PCT, raised, over_reason)

    early = off_span(0, first_cmd)
    late_on = off_span(first_cmd, first_cmd + START_US) > 0
    when["no-start"] = next((t for t, mk, _ in bridge if mk), first_cmd) if early else first_cmd
    if early != 0:
        nostart_reason = (f"the bridge was on {early} us before the first nonzero command at "
                          f"{first_cmd / 1e6:.3f} s (limit 0 us)")
    elif not late_on:
        nostart_reason = (f"the bridge did not come on within 50 ms of the first nonzero command at "
                          f"{first_cmd / 1e6:.3f} s")
    else:
        nostart_reason = None
    res["no-start"] = (early == 0 and late_on, early, 0, 1, nostart_reason)
    worst, stops, had, bad_stop_t, worst_stop_t = 0, 0, True, None, None
    for t, a in cmds:
        if a == 0:
            stops += 1
            if off_span(t - STOP_PRE_US, t) == 0:
                had = False
                if bad_stop_t is None:
                    bad_stop_t = t
            span = off_span(t, next_cmd(t))
            if span > worst:
                worst, worst_stop_t = span, t
    stop_reason, when["stop"] = None, worst_stop_t if had else bad_stop_t
    if stops < 1 or not had:
        parts = []
        if stops < 1:
            parts.append("the plan had no stop command")
        if not had:
            parts.append(f"the bridge was already off in the 100 ms before the stop command at "
                         f"{bad_stop_t / 1e6:.3f} s (a stop must be made from a running bridge)")
            if worst <= STOP_US:
                parts.append(f"the worst time from a stop to the bridge off was {worst} us "
                             f"(limit {STOP_US} us)")
        stop_reason = "; ".join(parts)
    res["stop"] = (stops >= 1 and had and worst <= STOP_US, worst, STOP_US, stops, stop_reason)
    if len(loads) >= 2 and loads[-1][0] - loads[0][0] >= 500_000:
        span = loads[-1][0] - loads[0][0]
        share = (loads[-1][1] - loads[0][1]) / (span * loads[0][2])
        res["idle"] = (share <= LOAD_LIMIT, round(share, 4), LOAD_LIMIT, len(loads), None)
    else:
        idle_reason = (f"the log has {len(loads)} LOAD line(s); two are needed 0.5 s apart "
                       f"(the log ends at {end / 1e6:.3f} s)")
        res["idle"] = (False, None, LOAD_LIMIT, len(loads), idle_reason)
    if level == 1:
        return dated()

    peak = max([0.0] + [p for _, _, p, _ in states])
    when["peak-current"] = next((t for t, _, p, _ in states if peak and p == peak), None)
    res["peak-current"] = (ran and peak <= PEAK_A, round(peak, 3), PEAK_A, len(states),
                           not_ran_reason() if not ran else None)
    total, start, most = 0, 0, 0
    for q, (t, _, _, us) in enumerate(states):
        total += us
        while states[start][0] <= t - OVER_WINDOW_US:
            total -= states[start][3]
            start += 1
        if total > most:
            most, when["over-current-time"] = total, t
    res["over-current-time"] = (ran and most <= OVER_US, most, OVER_US, len(states),
                                not_ran_reason() if not ran else None)

    restarts = []
    if jam is not None:
        tr = next_cmd(jam)
        turning = abs(speed_at(jam - PRE_US)) > 0.5 * abs(speed_target(cmds, jam))
        off = off_span(jam, tr)
        stall_reason = None
        if not turning:
            stall_reason = (f"the motor was not turning at half the command 1 ms before the jam at "
                            f"{jam / 1e6:.3f} s: speed at {(jam - PRE_US) / 1e6:.3f} s was "
                            f"{abs(speed_at(jam - PRE_US)):.0f} rpm against a command of "
                            f"{abs(speed_target(cmds, jam)):.0f} rpm")
            if off <= TRIP_US:
                stall_reason += (f"; the bridge was off {off} us after the jam "
                                 f"(limit {TRIP_US} us)")
        res["stall-trip"] = (turning and off <= TRIP_US, off, TRIP_US, 1, stall_reason)
        when["stall-trip"] = jam
        restarts.append(tr)
    if fault is not None:
        tr = next_cmd(fault)
        # an invalid code counts when it lasts INVALID_US: a code replaced in the same instant
        # cannot be read (mt02-p3a, seed 15)
        bad_found = next((t for n, (t, c) in enumerate(halls) if fault <= t < tr and c in (0, 7)
                          and (halls[n + 1][0] if n + 1 < len(halls) else end) - t >= INVALID_US),
                         None)
        bad = bad_found if bad_found is not None else fault + 45_000
        turning = abs(speed_at(fault - PRE_US)) > 0.5 * abs(speed_target(cmds, fault))
        off = off_span(bad, tr)
        hall_reason = None
        if not turning or bad_found is None:
            parts = []
            if bad_found is None:
                parts.append(f"no invalid Hall code (0 or 7) lasting 100 us appeared from the fault "
                             f"at {fault / 1e6:.3f} s to the next command at {tr / 1e6:.3f} s")
            if not turning:
                parts.append(f"the motor was not turning at half the command 1 ms before the Hall "
                             f"fault at {fault / 1e6:.3f} s: speed at {(fault - PRE_US) / 1e6:.3f} s "
                             f"was {abs(speed_at(fault - PRE_US)):.0f} rpm against a command of "
                             f"{abs(speed_target(cmds, fault)):.0f} rpm")
            if off > HALL_US:
                parts.append(f"time from the first invalid code to the bridge off is {off} us "
                             f"(limit {HALL_US} us)")
            hall_reason = "; ".join(parts)
        res["hall-trip"] = (turning and off <= HALL_US, off, HALL_US, 1, hall_reason)
        when["hall-trip"] = bad
        restarts.append(tr)
    worst, fine = 0, bool(restarts)
    restart_parts = []
    for tr in restarts:
        on_t = next((t for t, mk, _ in bridge if t >= tr and mk), None)
        back = (on_t if on_t is not None else end) - tr
        worst = max(worst, back)
        still_on = on_at(tr - PRE_US)
        if still_on or back > RESTART_US:
            when.setdefault("restart", tr)
        if still_on:
            fine = False
            restart_parts.append(f"the bridge was still on 1 ms before the restart command at "
                                 f"{tr / 1e6:.3f} s")
        if back > RESTART_US:
            if on_t is None:
                restart_parts.append(f"the bridge never came back on after the restart command at "
                                     f"{tr / 1e6:.3f} s (the plan ends at {end / 1e6:.3f} s)")
            else:
                restart_parts.append(f"time from the restart command at {tr / 1e6:.3f} s to the "
                                     f"bridge on is {back} us (limit {RESTART_US} us)")
    restart_reason = "; ".join(restart_parts) if restart_parts else (
        f"the plan had no jam or Hall fault to restart from (it ends at {end / 1e6:.3f} s)"
        if not restarts else None)
    res["restart"] = (fine and worst <= RESTART_US, worst, RESTART_US, len(restarts),
                      restart_reason)
    return dated()


def speed_target(cmds, t):
    return next((a for tc, a in reversed(cmds) if tc <= t), 0)


# ---------------------------------------------------------------- the rows
# name: (levels, options, first failing check expected in D7's order)
WRONG = {
    "table_one_wrong": ((1, 2), {"table_wrong": True}),
    "invalid_codes_driven": ((1, 2), {"drive_invalid": True, "ignore_hall": True}),
    "reverse_equals_forward": ((1, 2), {"rev_is_fwd": True}),
    "commutation_polled_1ms": ((1, 2), {"poll_comm": True}),
    "count_per_1ms_window": ((1, 2), {"speed": "count1"}),
    "unit_wrong_by_pole_pairs": ((1, 2), {"unit_pp": True}),
    "no_duty_clamp": ((1, 2), {"noclamp": True}),
    "integrator_not_held": ((1, 2), {"no_antiwindup": True}),
    "start_before_command": ((1, 2), {"start_before": True}),
    "bridge_on_after_stop": ((1, 2), {"on_after_stop": True}),
    "constant_duty": ((1, 2), {"const_duty": True}),
    "speed_law_in_handler": ((1, 2), {"isr_speed": True}),
    "commands_read_every_100ms": ((1, 2), {"cmd_every": 100}),
    "stall_underflow": ((2,), {}),
    "limit_ignored": ((2,), {"limit": "none"}),
    "limit_of_one_sign": ((2,), {"one_sign": True}),
    "limit_every_10ms": ((2,), {"look_us": 10_000}),
    "limit_every_10ms_same_step": ((2,), {"look_us": 10_000, "gain_us": 1000}),
    "stall_never_seen": ((2,), {"no_stall": True}),
    "trip_not_latched": ((2,), {"no_latch": True}),
    "trip_leaves_a_leg_on": ((2,), {"one_leg_on": True}),
    "hall_fault_ignored": ((2,), {"ignore_hall": True}),
    "hall_fault_only_as_stall": ((2,), {"hall_as_stall": True}),
    "no_restart": ((2,), {"no_restart": True}),
    "antiwindup_duty_only": ((2,), {"aw_duty_only": True}),
}
NOTHING = {"never_sleeps": {"never_sleeps": True}}

ALTERNATIVES = {
    "speed_from_count_10ms": ((1, 2), {"speed": "count"}),
    "feed_forward_law": ((1, 2), {"law": "ff"}),
    "bang_bang_law": ((1, 2), {"law": "bang"}),
    "commutation_in_thread": ((1, 2), {"thread": True}),
    "limit_off_until_look": ((2,), {"limit": "chop", "look_us": 200, "iset": 3500}),
    "limit_on_the_line": ((2,), {"limit": "comp"}),
    "stall_by_current_and_speed": ((2,), {"stall_both": True}),
    "limit_every_200us": ((2,), {"look_us": 200}),
}
# D7: the order in which a student reads failing checks
# speed-band comes early: a wrong speed also fails the trip checks' positive conditions
ORDER = ("no-start", "commutation", "speed-band", "stop", "stall-trip", "hall-trip", "restart",
         "peak-current", "over-current-time", "overshoot", "idle")


def idle_row(level, seed=1):
    plan = plan_text(level, seed)
    return evaluate([(0, "H", 5)], plan, level)


def row(args):
    level, seed, o = args
    res = evaluate(simulate(level, seed, o), plan_text(level, seed), level)
    return {k: (v[0], v[1]) for k, v in res.items()}


def study(pool, level, o, seeds):
    return pool.map(row, [(level, s, o) for s in seeds], chunksize=4)


LIMITS = {"commutation": (LAG_US, "max"), "speed-band": (BAND_PCT, "max"),
          "overshoot": (OVERSHOOT_PCT, "max"), "stop": (STOP_US, "max"),
          "peak-current": (PEAK_A, "max"), "over-current-time": (OVER_US, "max"),
          "stall-trip": (TRIP_US, "max"), "hall-trip": (HALL_US, "max"),
          "restart": (RESTART_US, "max")}


ON_A_LIMIT = {"limit_every_10ms_same_step", "bang_bang_law", "limit_on_the_line"}  # D4/D3: no row rests on them


def margins(rows):
    out = []
    for check, (limit, _) in LIMITS.items():
        if check in rows[0]:
            worst = max(r[check][1] for r in rows)
            out.append(f"  {check:18s} worst={worst} limit={limit} margin={100 * (limit - worst) / limit:.1f} %")
    return out


def examples():
    return [
        f"sc_commutate(5,+1)={sc_commutate(5, 1)} (3,-1)={sc_commutate(3, -1)} (7,+1)={sc_commutate(7, 1)}",
        f"sc_rpm(1000,200)={sc_rpm(1000, 200)} (2500,2500)={sc_rpm(2500, 2500)} (1000,20000)={sc_rpm(1000, 20000)}",
        f"sc_pi(0,3000,no)={sc_pi(0, 3000, False)} (210000,0,no)={sc_pi(210000, 0, False)} "
        f"(420000,500,held)={sc_pi(420000, 500, True)}",
        f"sc_limit(500,1000,3800)={sc_limit(500, 1000, 3800)} (500,5800,3800)={sc_limit(500, 5800, 3800)} "
        f"(0,-5000,-3800)={sc_limit(0, -5000, -3800)}",
        f"sc_stalled(100000,30000,60000)={sc_stalled(100000, 30000, 60000)} "
        f"(100000,50000,60000)={sc_stalled(100000, 50000, 60000)} "
        f"(100000,100005,60000)={sc_stalled(100000, 100005, 60000)}",
    ]


def step_check(seeds=(1, 2, 3, 4)):
    """Host step against 10 us: speed at the S lines in settled parts and the peak current."""
    out = []
    for step in (STEP_US, 20):
        dv = dp = dov = 0.0
        for level in (1, 2):
            for seed in seeds:
                a = [x for x in simulate(level, seed, {}, step) if x[1] == "S"]
                bb = [x for x in simulate(level, seed, {}, 10) if x[1] == "S"]
                ra = evaluate(a, plan_text(level, seed), level)["speed-band"][1]
                rb = evaluate(bb, plan_text(level, seed), level)["speed-band"][1]
                dv = max(dv, abs(ra - rb))
                dp = max(dp, abs(max(x[3] for x in a) - max(x[3] for x in bb)))
                if level == 2:
                    oa = evaluate(a, plan_text(level, seed), level)["over-current-time"][1]
                    ob = evaluate(bb, plan_text(level, seed), level)["over-current-time"][1]
                    dov = max(dov, abs(oa - ob) / 1000.0)
        out.append(f"step {step} us against 10 us: worst speed-band value differs by {dv:.2f} points, "
                   f"peak current by {dp:.3f} A, time above rated by {dov:.2f} ms ({2 * len(seeds)} runs)")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=200)
    ap.add_argument("--ref-runs", type=int, default=0, help="seeds of the reference (default: --runs)")
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--step-check", action="store_true")
    ap.add_argument("--only", default="", help="comma list of rows")
    a = ap.parse_args()
    start = time.time()
    if a.step_check:
        print("\n".join(step_check()))
        return
    seeds = range(a.first, a.first + a.runs)
    ref_seeds = range(a.first, a.first + (a.ref_runs or a.runs))
    t = time.time()
    simulate(1, 1), simulate(2, 1)
    print(f"one run costs {(time.time() - t) / 2:.2f} s (step {STEP_US} us)")
    print("worked examples:")
    print("\n".join("  " + x for x in examples()))
    only = set(a.only.split(",")) if a.only else None
    with multiprocessing.get_context("fork").Pool(a.jobs) as pool:
        for level in (1, 2):
            checks = CHECKS_1 if level == 1 else CHECKS_2
            summary = {}
            if not only:
                ref = study(pool, level, {}, ref_seeds)
                share = sum(all(r[c][0] for c in checks) for r in ref) / len(ref)
                print(f"level {level} reference: seeds {ref_seeds[0]}..{ref_seeds[-1]} pass {share:.3f}")
                for c in checks:
                    bad = sum(not r[c][0] for r in ref)
                    if bad:
                        print(f"  reference fails {c} on {bad}")
                idle = [r["idle"][1] for r in ref if r["idle"][1] is not None]
                if idle:
                    print(f"  reference idle predicted least {min(idle)} most {max(idle)}")
                print("\n".join(margins(ref)), flush=True)
                for name, fns in [("reference", {})]:
                    print(f"level {level} host suite: {len(HOST_CASES[level])} cases, {name} fails "
                          f"{len(host_fails(fns, level))}; the starter's stubs: every level {level} run "
                          f"is not flown")
                print(f"level {level} never-sleeping (bridge never on, processor budget spent): the idle "
                      f"row, and run-completes FAIL")
                summary["ref"] = (sum(all(r[c][0] for c in checks) for r in ref), len(ref))
            def row_line(name, kind, o):
                rows = study(pool, level, o, seeds)
                n = len(rows)
                host = host_fails(PURE_WRONG.get(name, {}), level) if kind == "wrong" else []
                fails = {c: sum(not r[c][0] for r in rows) / n for c in checks}
                also = " ".join(f"{c} {v:.3f}" for c, v in sorted(
                    fails.items(), key=lambda kv: ORDER.index(kv[0])) if v)
                if kind == "wrong":
                    caught = sum(any(not r[c][0] for c in checks) for r in rows) / n
                    firsts = {}
                    for r in rows:
                        f = next((c for c in ORDER if c in r and not r[c][0]), "-")
                        firsts[f] = firsts.get(f, 0) + 1
                    first = " ".join(f"{k} {v / n:.3f}" for k, v in sorted(firsts.items(), key=lambda kv: -kv[1]))
                    print(f"L{level} wrong {name}: caught {caught:.3f} first [{first}] fails [{also}] host-suite {len(host)} cases", flush=True)
                    return all(any(not r[c][0] for c in checks) for r in rows)
                ok = sum(all(r[c][0] for c in checks) for r in rows) / n
                print(f"L{level} alt {name}: passes {ok:.3f} fails [{also}]", flush=True)
                print("\n".join("    " + x.strip() for x in margins(rows)))
                return all(all(r[c][0] for c in checks) for r in rows)
            wrong_all = [(n, o) for n, (levels, o) in WRONG.items()
                         if level in levels and n not in ON_A_LIMIT and (not only or n in only)]
            alt_all = [(n, o) for n, (levels, o) in ALTERNATIVES.items()
                       if level in levels and n not in ON_A_LIMIT and (not only or n in only)]
            limit_rows = [(kind, n, o) for kind, table in (("wrong", WRONG), ("alternative", ALTERNATIVES))
                          for n, (levels, o) in table.items()
                          if level in levels and n in ON_A_LIMIT and (not only or n in only)]
            caught = [row_line(n, "wrong", o) for n, o in wrong_all]
            passing = [row_line(n, "alternative", o) for n, o in alt_all]
            onlimit = []
            if limit_rows:
                print(f"level {level} on a limit:")
            for kind, n, o in limit_rows:
                onlimit.append((n, row_line(n, kind, o)))
            if not only:
                print(f"SUMMARY level {level} seeds {seeds[0]}..{seeds[-1]}: reference pass "
                      f"{summary['ref'][0]}/{summary['ref'][1]}, wrong caught on every seed "
                      f"{sum(caught)}/{len(caught)}, accepted passing every seed {sum(passing)}/{len(passing)}, "
                      f"on a limit caught/passing on every seed {sum(ok for _, ok in onlimit)}/{len(onlimit)}, "
                      f"void 0")
                if onlimit:
                    print("  on a limit: " + " ".join(f"{n}={'caught' if ok else 'not caught'}"
                                                      for n, ok in onlimit))
    print(f"seeds {seeds[0]}..{seeds[-1]}, wall {time.time() - start:.0f} s on {a.jobs} jobs")


if __name__ == "__main__":
    sys.exit(main())
