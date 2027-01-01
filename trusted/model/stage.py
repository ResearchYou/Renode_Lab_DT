"""Host model of SlideStage: a two-axis stepper sample stage (spec: SPEC.md).

Standard library only.  The pure functions (`um_to_steps`, `steps_to_um`, `ramp_steps`,
`move_shape`, `step_interval_us`, `move_deadline_us`) are the ones the participant writes in C;
`Stage` is the trusted plant (rotor, switches, reference mark, slip), `Fw` the firmware as a
policy, `fly` the bench, `evaluate` the judge from the model's log and the plan alone.
`python stage.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import dataclasses
import functools
import heapq
import math
import multiprocessing
import random
import sys
import time

# --- units and the stage's given constants (the statement gives them) ------------------------
STEP_NUM = 83               # one step = 83/8 micrometres = 10.375 um; does not divide um evenly
STEP_DEN = 8
V_START = 100               # steps/s: start-stop speed
V_MAX = 1900                # steps/s: highest speed (two axes at once 3800 <= 5000)
ACCEL = 20_000              # steps/s^2: highest acceleration
SOFT_UM = 25_000            # soft limit on each axis, micrometres from home
PAUSE_US = 20_000           # pause after a change of direction
DIR_GAP_US = 1_000          # the bench's own gap between an answer and the next request

# --- timing of the bench and the model --------------------------------------------------------
STAMP_US = 100_000
REQ_US = 20                 # firmware's work around a request
ANSWER_US = 20              # answer after the last step (assumed, step 1 measures)
GAP_US = 1_000              # bench offers the next request this long after an answer
TIMEOUT_US = 12_000_000     # an unanswered request is dropped; three in a row: GIVEUP
GIVE_UP = 3

# --- the rotor's true limits (the statement gives the firmware limits above; the plant has a
# --- tolerance for timer quantisation, proved by the enumeration of test_stage.py) -----------
F_START_PHYS = V_START * 115 // 100     # 115 steps/s
F_MAX_PHYS = V_MAX * 110 // 100         # 2090 steps/s
A_PHYS = ACCEL * 115 // 100             # 23 000 steps/s^2
A_TOO_STEEP = ACCEL * 13 // 10          # 26 000 steps/s^2: a ramp 30 % too steep
W_TIME_US = 20_000                      # acceleration is judged over 20 ms windows
QUANT_MAX_US = 10                       # timer resolution promised: 1 us to 10 us
IDLE_LIMIT = 0.50                       # idle: at most this share of a never-idle processor
NEVER_SLEEPING_SHARE = 1.0              # model LOAD share of a firmware that never sleeps
SLEEPING_SHARE = 0.02                   # model LOAD share of an interrupt or sleeping design
MODEL_MIPS = 168                        # the model processor's PerformanceInMips (stm32f4 168 MHz)

# --- level 2: homing, reference mark, slip, stop ----------------------------------------------
HOME_FAST = 400             # steps/s, reference's fast homing approach (>= FAST_MIN)
FAST_MIN = 250              # steps/s, check's least speed of the fast approach
HOME_SLOW = V_START         # steps/s, slow homing approach (<= SLOW_MAX)
SLOW_MAX = 140              # steps/s, check's greatest speed of the slow approach
BACKOFF_STEPS = 20          # steps past the open switch before the slow approach
BACKOFF_MIN = 15            # steps of check's least back-off
DEBOUNCE_US = 5_000         # switch must stay closed this long before the home answer
HOLD_US = 6_000             # the reference waits this long, 1 ms more than it has to
DEBOUNCE_MIN = 4_500        # check allows one 500 us tick
BOUNCE_MAX_US = 2_000       # the switch bounces at most this long (drawn up to it)
BOUNCE_CLUSTER_US = 2_500   # edges closer than this belong to one bounce cluster
HOME_TOL = 2                # steps, home answer's true position from the switch
REPEAT_TOL = 2              # steps, between two home results
MARK_X_UM = 6_000           # reference mark on x, micrometres from home
SLIP_DELAY_US = 80_000      # drawn slip occurs this long after the crossing move starts
PATH_TOL_STEPS = 2.0        # straight-line move: true path within this many steps of the line
DEADLINE_MARGIN = 150       # percent of the ideal move time a move may take
STOP_MARGIN = 150           # percent of the ideal stopping distance
STOP_EXTRA = 3              # steps of allowance for measurement and answer

SOFT_STEPS = (SOFT_UM * STEP_DEN + STEP_NUM // 2) // STEP_NUM   # 2410
MARK_STEPS = (MARK_X_UM * STEP_DEN + STEP_NUM // 2) // STEP_NUM  # 578


class Void(Exception):
    """A trusted line is missing: the run cannot be judged."""


class GiveUp(Exception):
    """The bench stops asking after three unanswered requests."""


# --- pure functions (the participant writes these in C) --------------------------------------
def um_to_steps(um):
    """Nearest step index to `um`, ties away from zero: round(um * 8 / 83)."""
    num = um * STEP_DEN
    sign = -1 if num < 0 else 1
    q = (abs(num) * 2 + STEP_NUM) // (2 * STEP_NUM)
    return sign * q


def steps_to_um(steps):
    """Nearest micrometre to `steps` * 83/8, ties away from zero."""
    num = steps * STEP_NUM
    sign = -1 if num < 0 else 1
    q = (abs(num) * 2 + STEP_DEN) // (2 * STEP_DEN)
    return sign * q


def ramp_steps(v0, v1, a):
    """Steps to change speed from v0 to v1 at acceleration a: (v1^2 - v0^2) / (2 a)."""
    if v1 <= v0:
        return 0
    return (v1 * v1 - v0 * v0) // (2 * a)


@dataclasses.dataclass(frozen=True)
class Shape:
    n_up: int
    n_cruise: int
    n_down: int
    v_peak: int            # steps/s, integer isqrt of the squared peak speed


def move_shape(total, v0=V_START, vmax=V_MAX, a=ACCEL):
    """The shape of a move of `total` steps: (up, at peak, down, peak speed).

    With total >= 2*ramp_steps(v0, vmax, a) the move reaches vmax: up = down = ramp steps and
    the rest is cruise at vmax.  Below that it is triangular: speeds rise from v0 to v_peak and
    fall back; an odd step is one cruise step at v_peak.  total == 0 is empty.
    """
    if total <= 0:
        return Shape(0, 0, 0, v0)
    r = ramp_steps(v0, vmax, a)
    if r > 0 and total >= 2 * r:
        return Shape(r, total - 2 * r, r, vmax)
    if total % 2 == 0:
        up = total // 2
        vp = math.isqrt(v0 * v0 + 2 * a * up)
        return Shape(up, 0, up, vp)
    up = (total - 1) // 2
    vp = math.isqrt(v0 * v0 + 2 * a * up)
    return Shape(up, 1, up, vp)


_SCALE = 1 << 20


@functools.lru_cache(maxsize=None)
def _v_scaled(x, scale=_SCALE):
    """sqrt(x) * scale, integer arithmetic."""
    return math.isqrt(x * scale * scale)


@functools.lru_cache(maxsize=None)
def _ramp_interval_us(k, v0=V_START, a=ACCEL):
    """Microseconds of the k-th acceleration step (0-based): (sqrt(v0^2+2a(k+1))-sqrt(v0^2+2ak))/a."""
    v1 = _v_scaled(v0 * v0 + 2 * a * k)
    v2 = _v_scaled(v0 * v0 + 2 * a * (k + 1))
    num = 1_000_000 * (v2 - v1)
    den = a * _SCALE
    return max(1, (num + den // 2) // den)


@functools.lru_cache(maxsize=None)
def _speed_interval_us(v):
    return max(1, (1_000_000 + v // 2) // v)


def step_interval_us(n, shape, v0=V_START, a=ACCEL):
    """Microseconds before the n-th step (0-based) of a move with `shape`."""
    if n < 0 or n >= shape.n_up + shape.n_cruise + shape.n_down:
        raise ValueError("step index outside the move")
    if n < shape.n_up:
        return _ramp_interval_us(n, v0, a)
    if n < shape.n_up + shape.n_cruise:
        return _speed_interval_us(shape.v_peak)
    j = n - shape.n_up - shape.n_cruise          # 0..n_down-1, first is the fastest
    k = shape.n_down - 1 - j
    return _ramp_interval_us(k, v0, a)


def ideal_time_us(total, v0=V_START, vmax=V_MAX, a=ACCEL):
    """Continuous ideal duration of a move of `total` steps at the stated limits."""
    if total <= 0:
        return 0
    sh = move_shape(total, v0, vmax, a)
    if sh.n_up <= 0:
        return round(1_000_000 * total / v0)
    # ramp ups and downs: each (v_peak_real - v0)/a, v_peak_real = sqrt(v0^2 + 2a n_up)
    vp = math.isqrt(v0 * v0 + 2 * a * sh.n_up)
    # use scaled root for sub-step accuracy
    vp_s = _v_scaled(v0 * v0 + 2 * a * sh.n_up)
    ramp_us = 2 * 1_000_000 * (vp_s - v0 * _SCALE) / (a * _SCALE)
    cruise_us = 1_000_000 * sh.n_cruise / sh.v_peak if sh.n_cruise else 0
    return int(math.ceil(ramp_us + cruise_us))


def move_deadline_us(total, reversed_dir=False):
    """Deadline of a move of `total` steps: 1.5 x ideal, plus the required pause on reversal."""
    if total <= 0:
        return 1_000
    d = (ideal_time_us(total) * DEADLINE_MARGIN + 99) // 100
    if reversed_dir:
        d += PAUSE_US
    return d


def move_intervals(total, v0=V_START, vmax=V_MAX, a=ACCEL):
    """List of the step intervals of a move, pure integer arithmetic."""
    sh = move_shape(total, v0, vmax, a)
    return [step_interval_us(n, sh, v0, a) for n in range(sh.n_up + sh.n_cruise + sh.n_down)]


# --- the plan --------------------------------------------------------------------------------
@dataclasses.dataclass
class Op:
    kind: str                    # "move" | "home"
    x: int = 0
    y: int = 0
    stop: str = ""               # "", "accel", "cruise", "decel"
    slip_us: int = 0             # >0: a slip is drawn this long after the request
    slip_steps: int = 0          # signed change of true position on x
    line: bool = False           # a straight-line move with both axes moving


@dataclasses.dataclass
class Plan:
    seed: int
    level: int
    ops: list                    # Op list
    home_x: int                  # true step position of the x home switch
    home_y: int
    init_x: int                  # initial true x step position
    init_y: int
    mark_steps: int
    slip_index: int = -1         # op index of the slip move, -1 none


SMALL_INCS = (9, 10, 11, 12, 13, 14)


def draw(level, seed):
    rng = random.Random(seed * 100 + level)
    if level == 1:
        ops = []
        cum = 0
        for _ in range(15):                      # many small moves: absolute rounding
            cum += rng.choice(SMALL_INCS)
            ops.append(Op("move", x=cum))
        a_um = rng.randrange(8000, 12001)
        b_um = rng.randrange(7000, 11001)
        short1 = rng.randrange(25, 110) * STEP_NUM // STEP_DEN
        short2 = rng.randrange(25, 110) * STEP_NUM // STEP_DEN
        ops.append(Op("move", x=a_um))
        ops.append(Op("move", x=a_um - short1))   # short move, reversal
        ops.append(Op("move", x=a_um - short1 - 2075))  # 200-step move: 60 % accel misses
        ops.append(Op("move", x=-b_um))           # long, reversal
        ops.append(Op("move", x=-b_um + short2))  # short, reversal
        ops.append(Op("move", x=SOFT_UM + rng.randrange(300, 1500)))   # refused, high
        ops.append(Op("move", x=-(SOFT_UM + rng.randrange(300, 1500))))  # refused, low
        return Plan(seed, 1, ops, 0, 0, 0, 0, MARK_STEPS)

    home_x = rng.randrange(-150, 151)
    home_y = rng.randrange(-150, 151)
    init_x = home_x + rng.randrange(170, 290)
    init_y = home_y + rng.randrange(170, 290)
    slip_k = rng.randrange(4, 9)
    ops = [
        Op("home"),
        Op("move", x=rng.randrange(10000, 12001), y=3500, slip_us=SLIP_DELAY_US,
           slip_steps=-slip_k),
        Op("home"),
        Op("move", x=rng.randrange(4800, 5501), y=rng.randrange(2100, 2801), line=True),
        Op("move", x=-rng.randrange(3800, 4601), y=-rng.randrange(2100, 2801), line=True),
    ]
    # a short move on x (reversal) and the many small moves on y
    short = rng.randrange(25, 90) * STEP_NUM // STEP_DEN
    x_prev = ops[-1].x
    y_prev = ops[-1].y
    x_short = x_prev + short
    ops.append(Op("move", x=x_short, y=y_prev))
    x_med = x_short - 2075                      # 200-step move
    ops.append(Op("move", x=x_med, y=y_prev))
    for _ in range(15):
        y_prev += rng.choice(SMALL_INCS)
        ops.append(Op("move", x=x_med, y=y_prev))
    ops.append(Op("move", x=SOFT_UM + rng.randrange(300, 1500), y=y_prev))    # refused high
    ops.append(Op("move", x=-(SOFT_UM + rng.randrange(300, 1500)), y=y_prev))  # refused low
    # three long moves on x with a stop in each part of the ramp (y stays where it is)
    ops.append(Op("move", x=11000, y=y_prev, stop="accel"))
    ops.append(Op("move", x=-11000, y=y_prev, stop="cruise"))
    ops.append(Op("move", x=11000, y=y_prev, stop="decel"))
    return Plan(seed, 2, ops, home_x, home_y, init_x, init_y, MARK_STEPS, slip_index=1)

# --- the plant --------------------------------------------------------------------------------
class Stage:
    """The true stage: rotor with true position, switches with bounce, reference mark, slip."""

    def __init__(self, plan, schedule):
        self.p = plan
        self.schedule = schedule
        self.rng = random.Random(plan.seed * 7919 + plan.level)
        self.t = 0
        self.log = []
        self.true = {"x": plan.init_x, "y": plan.init_y}
        self.en = {"x": False, "y": False}
        self.dir = {"x": 1, "y": 1}
        self.last_dir = {"x": 1, "y": 1}
        self.home_pos = {"x": plan.home_x, "y": plan.home_y}
        self.mark_pos = plan.home_x + plan.mark_steps if plan.level == 2 else 0
        self.state = {("x", "home"): 0, ("y", "home"): 0, ("x", "mark"): 0}
        if plan.level == 2:
            self.state[("x", "home")] = int(self.true["x"] <= self.home_pos["x"])
            self.state[("y", "home")] = int(self.true["y"] <= self.home_pos["y"])
            self.state[("x", "mark")] = int(self.true["x"] >= self.mark_pos)
        self.bounce_token = {("x", "home"): 0, ("y", "home"): 0}
        self.ts = {"x": [], "y": []}      # accepted step times in the current motion, t0 first
        self.td = {"x": 1, "y": 1}
        self.moving = {"x": False, "y": False}
        self.lost_count = 0

    def say(self, text):
        self.log.append(f"{self.t} {text}")

    def switch_closed(self, axis, name):
        return self.state[(axis, name)] == 1

    def _switch_edge(self, axis, name, val, bounce):
        self.state[(axis, name)] = val
        self.say(f"SWITCH axis={axis} name={name} val={val}")
        if bounce and name == "home" and self.p.level == 2:
            tok = self.bounce_token[(axis, name)] + 1
            self.bounce_token[(axis, name)] = tok
            n_extra = 2 * self.rng.randrange(1, 3)
            offsets = sorted(self.rng.randrange(120, 460) for _ in range(n_extra))
            total = offsets[-1]
            if total > BOUNCE_MAX_US:
                offsets = [int(o * BOUNCE_MAX_US / total) for o in offsets]
            state = val
            for k, off in enumerate(offsets):
                state = 1 - state
                v = state if k < n_extra - 1 else val
                self.schedule(self.t + max(1, off) + (0 if k == 0 else 0), "bounce",
                              (axis, name, v, tok))
            # last item must end in val (an even number of extra edges does)

    def update_switches(self, axis, t, bounce=True):
        if self.p.level != 2:
            return
        target = int(self.true[axis] <= self.home_pos[axis])
        if target != self.state[(axis, "home")]:
            self._switch_edge(axis, "home", target, bounce)
        if axis == "x":
            target = int(self.true["x"] >= self.mark_pos)
            if target != self.state[("x", "mark")]:
                self._switch_edge("x", "mark", target, False)

    def on_bounce(self, t, data):
        axis, name, val, tok = data
        if tok != self.bounce_token.get((axis, name)):
            return
        if self.state[(axis, name)] != val:
            self.state[(axis, name)] = val
            self.say(f"SWITCH axis={axis} name={name} val={val}")

    def set_enable(self, axis, val):
        if self.en[axis] == val:
            return
        self.en[axis] = val
        self.say(f"EN axis={axis} val={int(val)}")
        if val:
            self.ts[axis] = [self.t]
            self.moving[axis] = True
            self.lost_count = self.lost_count
        else:
            ts = self.ts[axis]
            if len(ts) >= 2:
                dt = ts[-1] - ts[-2]
                v_mid = 1_000_000.0 / dt
                v_end = v_mid - 0.5 * A_PHYS * dt / 1_000_000.0
                if v_end > F_START_PHYS:
                    d = self.last_dir[axis]
                    self.true[axis] -= d
                    self.say(f"LOST axis={axis} reason=stop dir={d} back=1")
                    self.lost_count += 1
            self.moving[axis] = False

    def set_dir(self, axis, val):
        if self.dir[axis] != val:
            self.dir[axis] = val
            self.say(f"DIR axis={axis} val={val}")

    def _check_step(self, axis, t):
        """Append the pulse time if the rotor can follow; return a violation reason or None."""
        ts = self.ts[axis]
        dt = t - ts[-1]
        if dt <= 0:
            return "speed"
        v_mid = 1_000_000.0 / dt
        if v_mid > F_MAX_PHYS:
            return "speed"
        if len(ts) == 1:
            if v_mid > V_START + 0.5 * A_PHYS * dt / 1_000_000.0:
                return "start"
            ts.append(t)
            return None
        elapsed = t - ts[0]
        W = min(W_TIME_US, elapsed / 2.0)
        if W < 50.0:
            ts.append(t)
            return None
        ts.append(t)
        n = len(ts) - 1
        def pos_at(x):
            if x <= ts[0]:
                return 0.0
            if x >= ts[-1]:
                return float(n)
            lo, hi = 0, len(ts) - 1
            while hi - lo > 1:
                mid = (lo + hi) // 2
                if ts[mid] <= x:
                    lo = mid
                else:
                    hi = mid
            return lo + (x - ts[lo]) / (ts[hi] - ts[lo])
        p2 = float(n)
        p1 = pos_at(t - W)
        p0 = pos_at(t - 2.0 * W)
        v2 = (p2 - p1) / W * 1_000_000.0
        v1 = (p1 - p0) / W * 1_000_000.0
        if abs(v2 - v1) / (W / 1_000_000.0) > A_PHYS:
            ts.pop()
            return "accel"
        return None

    def step_pulse(self, axis, en, d):
        self.set_dir(axis, d)
        if not en:
            self.say(f"STEP axis={axis} dir={d} en=0")
            return False
        if not self.en[axis]:
            self.say(f"STEP axis={axis} dir={d} en=0")
            return False
        reason = self._check_step(axis, self.t)
        if reason is not None:
            self.say(f"LOST axis={axis} reason={reason} dir={d}")
            self.lost_count += 1
            return False
        self.last_dir[axis] = d
        self.true[axis] += d
        self.say(f"STEP axis={axis} dir={d} en=1")
        self.update_switches(axis, self.t)
        return True

    def slip(self, axis, steps):
        self.true[axis] += steps
        self.say(f"SLIP axis={axis} steps={steps}")
        self.update_switches(axis, self.t)


# --- the firmware as a policy -----------------------------------------------------------------
@dataclasses.dataclass
class Policy:
    """The reference is the default."""
    profile: str = "trap"           # trap | table | s_curve
    accel_scale: int = 100          # percent for move profiles (50 = accepted alternative)
    res_us: int = 1                 # timer resolution, microseconds (1..10)
    quant: str = "nearest"          # nearest | ceil | floor
    dispatch: str = "irq"           # irq | thread
    latency_us: int = 20
    stop_accel_scale: int = 100
    line: str = "even"              # even | counted_half | counted_whole (Bresenham: the minor
                                    # axis steps with the major step at which its count is due)
    homing: str = "ref"             # ref | fast_only | first_bounce | no_backoff
    awake: bool = False             # never sleeps (model LOAD share NEVER_SLEEPING_SHARE)
    bug: str = ""


def quantize_interval(iv, res, mode):
    if res <= 1:
        return max(1, iv)
    if mode == "ceil":
        q = (iv + res - 1) // res
    elif mode == "floor":
        q = iv // res
    else:
        q = (iv + res // 2) // res
    return max(res, q * res)


def decel_intervals(v_start, a):
    """Step intervals (us) decelerating from v_start at a until speed <= V_START."""
    out = []
    v = int(v_start)
    guard = 0
    while v > V_START and guard < 10000:
        vn2 = v * v - 2 * a
        vn = math.isqrt(vn2) if vn2 > 0 else 0
        dt = max(1, int(round(1_000_000.0 * (v - vn) / a)))
        out.append(dt)
        v = vn
        guard += 1
    return out


@functools.lru_cache(maxsize=None)
def _s_curve_profile(total):
    """Jerk-limited ramp: acceleration eases in and out over 5 % of each ramp."""
    if total <= 2:
        sh = move_shape(total, V_START, V_MAX, ACCEL)
        ints = [step_interval_us(n, sh, V_START, ACCEL)
                for n in range(sh.n_up + sh.n_cruise + sh.n_down)]
        va = []
        for n in range(len(ints)):
            if n < sh.n_up:
                va.append(math.isqrt(V_START * V_START + 2 * ACCEL * (n + 1)))
            elif n < sh.n_up + sh.n_cruise:
                va.append(sh.v_peak)
            else:
                k = sh.n_down - 1 - (n - sh.n_up - sh.n_cruise)
                va.append(math.isqrt(V_START * V_START + 2 * ACCEL * k))
        return ints, va
    r = (V_MAX * V_MAX - V_START * V_START) // (2 * ACCEL)
    frac = 20
    m_s = max(1, r // frac)
    n_s = r + m_s
    if total >= 2 * n_s:
        up = n_s
        cruise = total - 2 * n_s
    else:
        up = (total - 1) // 2 if total % 2 else total // 2
        cruise = 1 if total % 2 else 0
    if up <= 0:
        return _s_curve_profile(1)
    m = max(1, up // frac)
    w = []
    for k in range(up):
        if k < m:
            w.append((k + 1) / m)
        elif k >= up - m:
            w.append((up - k) / m)
        else:
            w.append(1.0)
    sw = sum(w)
    if total >= 2 * n_s:
        a = ACCEL * min(1.0, r / sw) if sw > 0 else ACCEL
    else:
        a = ACCEL
    v2 = [V_START * V_START]
    cur = V_START * V_START
    for wk in w:
        cur += 2 * a * wk
        v2.append(cur)
    if v2[-1] > V_MAX * V_MAX:
        a2 = ((V_MAX * V_MAX - V_START * V_START) / 2.0) / sw
        v2 = [V_START * V_START]
        cur = V_START * V_START
        for wk in w:
            cur += 2 * a2 * wk
            v2.append(cur)
    SC = 1 << 20
    vs = [math.isqrt(int(round(x) * SC * SC)) for x in v2]
    up_ints = []
    for k in range(up):
        den = vs[k] + vs[k + 1]
        up_ints.append(max(1, (2 * 1_000_000 * SC + den // 2) // den))
    if cruise:
        vp = vs[-1] // SC
        civ = max(1, (1_000_000 + vp // 2) // vp)
    else:
        civ = 0
    ints = up_ints + [civ] * cruise + up_ints[::-1]
    va_up = [vs[k + 1] // SC for k in range(up)]
    va_down = [vs[k] // SC for k in range(up - 1, -1, -1)]
    va = va_up + [vs[-1] // SC] * cruise + va_down
    return ints, va


@functools.lru_cache(maxsize=1)
def _home_fast_profile():
    total = 1200
    sh = move_shape(total, V_START, HOME_FAST, ACCEL)
    ints, va = [], []
    for n in range(sh.n_up + sh.n_cruise + sh.n_down):
        ints.append(step_interval_us(n, sh, V_START, ACCEL))
        if n < sh.n_up:
            va.append(math.isqrt(V_START * V_START + 2 * ACCEL * (n + 1)))
        elif n < sh.n_up + sh.n_cruise:
            va.append(sh.v_peak)
        else:
            k = sh.n_down - 1 - (n - sh.n_up - sh.n_cruise)
            va.append(math.isqrt(V_START * V_START + 2 * ACCEL * k))
    return ints, va


class Fw:
    def __init__(self, sim, stage, plan, pol):
        self.sim, self.st, self.p, self.pol, self.level = sim, stage, plan, pol, plan.level
        self.pos = {"x": 0, "y": 0}
        self.en = {"x": False, "y": False}
        self.dir = {"x": 1, "y": 1}
        self.last_dir = {"x": 0, "y": 0}
        self.last_step_t = {"x": -10_000_000, "y": -10_000_000}
        self.gen = {"x": None, "y": None}
        self.token = {"x": 0, "y": 0}
        self.req_n = None
        self.op = None
        self.op_index = -1
        self.answered = True
        self.status_override = None
        self.pending_fault = False
        self.hs = None
        self.begin_tok = 0
        self.early_done = False

    def say(self, text):
        self.st.say(text)

    def _cancel(self, ax):
        self.token[ax] += 1
        self.gen[ax] = None

    def _set_en(self, ax, val):
        if self.en[ax] != val:
            self.en[ax] = val
            self.st.set_enable(ax, val)

    def _lat(self):
        return self.pol.latency_us if self.pol.dispatch == "thread" else 0

    def _q(self, iv):
        return quantize_interval(iv, self.pol.res_us, self.pol.quant)

    def deliver_answer(self, t, st, target_report=False, req_x=0, req_y=0):
        if self.answered:
            return
        self.answered = True
        if self.pol.bug == "reports_target" and target_report:
            rx, ry = req_x, (req_y if self.level == 2 else 0)
        else:
            rx = steps_to_um(self.pos["x"])
            ry = steps_to_um(self.pos["y"]) if self.level == 2 else 0
        if self.pol.bug == "always_fault" and self.op is not None and self.op.kind == "move":
            st = "fault"
        self.sim.on_answer(t, self.req_n, st, rx, ry)

    def answer_now(self, t, st, target_report=False):
        if self.answered:
            return
        self.answered = True
        if self.pol.bug == "reports_target" and target_report:
            rx = self.op.x
            ry = self.op.y if self.level == 2 else 0
        else:
            rx = steps_to_um(self.pos["x"])
            ry = steps_to_um(self.pos["y"]) if self.level == 2 else 0
        if self.pol.bug == "always_fault" and self.op is not None and self.op.kind == "move":
            st = "fault"
        self.sim.on_answer(t, self.req_n, st, rx, ry)

    # -- profiles
    def _profile_params(self, total):
        pol = self.pol
        a = ACCEL * pol.accel_scale // 100
        if pol.bug == "accel_too_steep":
            a = ACCEL * 13 // 10
        if pol.bug == "creeps":
            ints = [_speed_interval_us(V_START)] * total
            va = [V_START] * total
            return ints, va
        if pol.bug == "accel_25_always":
            a = ACCEL * 25 // 100
        if pol.profile == "s_curve" and pol.bug not in ("no_ramp", "no_decel", "creeps",
                                                       "constant_table", "accel_25_always"):
            return _s_curve_profile(total)
        if pol.bug == "constant_table":
            sh = move_shape(500, V_START, V_MAX, ACCEL)
            tab, tabva = [], []
            for n in range(sh.n_up + sh.n_cruise + sh.n_down):
                tab.append(step_interval_us(n, sh, V_START, ACCEL))
                if n < sh.n_up:
                    tabva.append(math.isqrt(V_START * V_START + 2 * ACCEL * (n + 1)))
                elif n < sh.n_up + sh.n_cruise:
                    tabva.append(sh.v_peak)
                else:
                    k = sh.n_down - 1 - (n - sh.n_up - sh.n_cruise)
                    tabva.append(math.isqrt(V_START * V_START + 2 * ACCEL * k))
            if total <= 500:
                return tab[:total], tabva[:total]
            return tab + [tab[-1]] * (total - 500), tabva + [tabva[-1]] * (total - 500)
        if pol.bug == "no_ramp":
            return [_speed_interval_us(V_MAX)] * total, [V_MAX] * total
        if pol.bug == "no_decel":
            sh = move_shape(total, V_START, V_MAX, ACCEL)
            ups = min(sh.n_up, total)
            ints, va = [], []
            for k in range(ups):
                ints.append(_ramp_interval_us(k))
                va.append(math.isqrt(V_START * V_START + 2 * ACCEL * (k + 1)))
            for _ in range(total - ups):
                ints.append(_speed_interval_us(V_MAX))
                va.append(V_MAX)
            return ints, va
        vmax = V_MAX
        if pol.bug == "speed_too_high":
            vmax = V_MAX * 125 // 100
        if total <= 0:
            return [], []
        sh = move_shape(total, V_START, vmax, a)
        up_ints = [_ramp_interval_us(k, V_START, a) for k in range(sh.n_up)]
        if pol.profile == "table":
            up_ints = [quantize_interval(iv, 10, "ceil") for iv in up_ints]
        up_va = [math.isqrt(V_START * V_START + 2 * a * (k + 1)) for k in range(sh.n_up)]
        down_va = [math.isqrt(V_START * V_START + 2 * a * k)
                   for k in range(sh.n_down - 1, -1, -1)]
        civ = _speed_interval_us(sh.v_peak)
        if pol.profile == "table":
            civ = quantize_interval(civ, 10, "ceil")
        ints = up_ints + [civ] * sh.n_cruise + up_ints[::-1]
        va = up_va + [sh.v_peak] * sh.n_cruise + down_va
        return ints, va

    # -- requests
    def start_request(self, t, n, index, op):
        self.req_n, self.op_index, self.op = n, index, op
        self.answered = False
        self.pending_fault = False
        self.status_override = None
        self.early_done = False
        self.slip_corrected = False
        self.gen = {"x": None, "y": None}
        if self.pol.bug == "silent":
            return
        if op.kind == "home":
            if self.pol.bug == "always_refused":
                self.sim.schedule(t + REQ_US, "fw_answer", (n, "refused", True, 0, 0))
                return
            self._home_start_axis(t, "x")
            return
        tx_um, ty_um = op.x, (op.y if self.level == 2 else 0)
        if self.pol.bug == "always_refused":
            self.sim.schedule(t + REQ_US, "fw_answer", (n, "refused", True, tx_um, ty_um))
            return
        outside = abs(tx_um) > SOFT_UM or (self.level == 2 and abs(ty_um) > SOFT_UM)
        if outside and self.pol.bug != "ignores_soft_limits":
            self.sim.schedule(t + REQ_US, "fw_answer",
                              (n, "refused", True, tx_um, ty_um))
            return
        tgt = {"x": um_to_steps(tx_um),
               "y": um_to_steps(ty_um) if self.level == 2 else self.pos["y"]}
        if self.pol.bug == "floor_each_delta":
            tgt = {"x": self.pos["x"], "y": self.pos["y"]}
            for ax, um in (("x", tx_um), ("y", ty_um)):
                cur_um = steps_to_um(self.pos[ax])
                tgt[ax] += int((um - cur_um) * STEP_DEN / STEP_NUM)
        if self.pol.bug == "off_by_one":
            for ax, um in (("x", tx_um), ("y", ty_um)):
                if um != 0:
                    tgt[ax] += 1 if um > 0 else -1
        if self.pol.bug == "wrong_dir":
            # direction inverted: every target is mirrored through zero
            tgt["x"] = -um_to_steps(tx_um)
            if self.level == 2:
                tgt["y"] = -um_to_steps(ty_um)
        dx = tgt["x"] - self.pos["x"]
        dy = (tgt["y"] - self.pos["y"]) if self.level == 2 else 0
        if dx == 0 and dy == 0:
            self.sim.schedule(t + REQ_US, "fw_answer", (n, "done", False, tx_um, ty_um))
            return
        rev = False
        for ax, d in (("x", dx), ("y", dy)):
            if d != 0:
                s = 1 if d > 0 else -1
                if self.last_dir[ax] != 0 and s != self.last_dir[ax]:
                    rev = True
        start_t = t
        if rev and self.pol.bug != "no_pause":
            for ax, d in (("x", dx), ("y", dy)):
                if d != 0:
                    s = 1 if d > 0 else -1
                    if self.last_dir[ax] != 0 and s != self.last_dir[ax]:
                        start_t = max(start_t, self.last_step_t[ax] + PAUSE_US)
        self.begin_tok += 1
        tok = self.begin_tok
        self.sim.schedule(start_t, "fw_begin", (tok, n, tx_um, ty_um, dx, dy, op))

    def on_begin(self, t, data):
        tok, n, rx, ry, dx, dy, op = data
        if tok != self.begin_tok or n != self.req_n or self.answered:
            return
        if self.pol.bug == "axes_one_after_another" and self.level == 2 and dx != 0 and dy != 0:
            self._start_axis_job("x", "move", 1 if dx > 0 else -1, abs(dx), t,
                                 seq_next=("y", dy, op))
            return
        if self.level == 2 and op.line and dx != 0 and dy != 0:
            self._begin_line(t, dx, dy, op)
            return
        for ax, d in (("x", dx), ("y", dy)):
            if d != 0:
                ints, va = self._profile_params(abs(d))
                self._start_axis_job(ax, "move", 1 if d > 0 else -1, abs(d), t,
                                     ints=ints, va=va)
        if dx == 0 and dy == 0:
            self.sim.schedule(t + ANSWER_US, "fw_answer", (n, "done", False, rx, ry))

    def _start_axis_job(self, ax, kind, s, total, t_start, ints=None, va=None, seq_next=None):
        if ints is None:
            ints, va = self._profile_params(total)
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, True)
        self.dir[ax] = s
        self.last_dir[ax] = s
        self.token[ax] += 1
        tok = self.token[ax]
        g = {"kind": kind, "axis": ax, "dir": s, "ints": ints, "va": va, "idx": 0,
             "active": True, "token": tok, "due": t_start + ints[0], "seq_next": seq_next}
        self.gen[ax] = g
        self.sim.schedule(g["due"] + self._lat(), "fw_step", (ax, tok))

    def _begin_line(self, t, dx, dy, op):
        ax_m, d_m = ("x", dx) if abs(dx) >= abs(dy) else ("y", dy)
        ax_n, d_n = ("y", dy) if ax_m == "x" else ("x", dx)
        dm, dn = abs(d_m), abs(d_n)
        sm, sn = (1 if d_m > 0 else -1), (1 if d_n > 0 else -1)
        ints, va = self._profile_params(dm)
        T = [0]
        for iv in ints:
            T.append(T[-1] + iv)
        events = []
        for k in range(1, dm + 1):
            events.append((T[k], ax_m, sm, k, va[k - 1]))
        for j in range(1, dn + 1):
            s = j * dm / dn
            k = int(s)
            if self.pol.line != "even":
                due = 2 * j * dm - (dm if self.pol.line == "counted_half" else 0)
                k = min(dm, max(1, -(-due // (2 * dn))))
                tj, vv = T[k], va[k - 1]
            elif k >= dm:
                tj, vv = T[dm], va[-1]
            else:
                tj = T[k] + (s - k) * (T[k + 1] - T[k])
                vv = va[min(k, len(va) - 1)]
            events.append((tj, ax_n, sn, j, vv))
        if self.pol.bug == "wrong_ratio":
            events = []
            for k in range(1, dm + 1):
                events.append((T[k], ax_m, sm, k, va[k - 1]))
            for k in range(1, dn + 1):
                events.append((T[k], ax_n, sn, k, va[min(k, len(va) - 1)]))
        events.sort(key=lambda e: e[0])
        if self.pol.profile == "table":
            res_line, mode_line = 10, "ceil"
        else:
            res_line, mode_line = self.pol.res_us, self.pol.quant
        per = {"x": [], "y": []}
        last = {"x": 0.0, "y": 0.0}
        for off, ax, s, k, vv in events:
            if res_line > 1:
                if mode_line == "ceil":
                    qoff = math.ceil(off / res_line) * res_line
                elif mode_line == "floor":
                    qoff = math.floor(off / res_line) * res_line
                else:
                    qoff = round(off / res_line) * res_line
            else:
                qoff = off
            iv = int(round(qoff - last[ax]))
            per[ax].append((max(1, iv), s, vv))
            last[ax] = qoff
        for ax in ("x", "y"):
            seq = per[ax]
            if not seq:
                continue
            if self.pol.bug != "pulses_without_enable":
                self._set_en(ax, True)
            s0 = seq[0][1]
            self.dir[ax] = s0
            self.last_dir[ax] = s0
            self.token[ax] += 1
            tok = self.token[ax]
            ints_ax = [x[0] for x in seq]
            va_ax = [x[2] for x in seq]
            g = {"kind": "move", "axis": ax, "dir": s0, "ints": ints_ax, "va": va_ax,
                 "idx": 0, "active": True, "token": tok, "due": t + ints_ax[0]}
            self.gen[ax] = g
            self.sim.schedule(g["due"] + self._lat(), "fw_step", (ax, tok))

    def _start_stop_decels(self, t, fault=False):
        axes = []
        for ax in ("x", "y"):
            g = self.gen.get(ax)
            if g is not None and g.get("active"):
                self.token[ax] += 1
                g["active"] = False
                vv = 0
                if g.get("idx", 0) > 0:
                    vv = g["va"][g["idx"] - 1]
                axes.append((ax, g["dir"], vv))
        if not axes:
            if not self.answered:
                self.sim.schedule(t + ANSWER_US, "fw_answer",
                                  (self.req_n, "fault" if fault else "done", True,
                                   self.op.x, self.op.y))
            return
        stall = ACCEL * self.pol.stop_accel_scale // 100
        if self.pol.bug == "gentle_stop":
            stall = ACCEL * 30 // 100
        for ax, s, vv in axes:
            ints = decel_intervals(vv, stall) if vv > V_START else []
            tok = self.token[ax] + 1
            self.token[ax] = tok
            if not ints:
                self.gen[ax] = None
                if self.pol.bug != "pulses_without_enable":
                    self._set_en(ax, False)
                continue
            g = {"kind": "stop", "axis": ax, "dir": s, "ints": ints, "va": [0] * len(ints),
                 "idx": 0, "active": True, "token": tok, "due": t + ints[0]}
            self.gen[ax] = g
            self.sim.schedule(g["due"] + self._lat(), "fw_stop_step", (ax, tok))
        self._maybe_answer(t)

    def _maybe_answer(self, t):
        if self.answered:
            return
        for ax in ("x", "y"):
            g = self.gen.get(ax)
            if g is not None and g.get("active"):
                return
        st = self.status_override or "done"
        self.sim.schedule(t + ANSWER_US, "fw_answer",
                          (self.req_n, st, True, self.op.x, self.op.y))

    def on_stop(self, t, n, phase):
        if self.req_n != n or self.op is None or self.op.kind != "move" or self.answered:
            return
        if self.pol.bug == "ignores_stop":
            return
        if self.pol.bug == "stops_instantly":
            for ax in ("x", "y"):
                g = self.gen.get(ax)
                if g is not None and g.get("active"):
                    self.token[ax] += 1
                    g["active"] = False
                    self._set_en(ax, False)
            self._maybe_answer(t)
            return
        self.pending_fault = False
        self.status_override = "done"
        self._start_stop_decels(t, fault=False)

    def _slip_fault(self, t):
        if self.pending_fault:
            return
        self.pending_fault = True
        self.status_override = "fault"
        self._start_stop_decels(t, fault=True)

    def on_step(self, t, data):
        ax, tok = data
        g = self.gen.get(ax)
        if g is None or not g.get("active") or g.get("token") != tok:
            return
        en = self.en[ax] and self.pol.bug != "pulses_without_enable"
        s = g["dir"]
        if self.pol.bug == "answers_early" and g["idx"] == len(g["ints"]) - 1 and not self.answered:
            self.answer_now(t, "done", True)
            self.early_done = True
        self.st.step_pulse(ax, en, s)
        if en:
            self.pos[ax] += s
        self.last_step_t[ax] = t
        if self.level == 2 and ax == "x" and self.pol.bug != "ignores_slip" \
                and self.op is not None and self.op.kind == "move" and not self.answered:
            expect = int(self.pos["x"] >= self.p.mark_steps)
            actual = int(self.st.switch_closed("x", "mark"))
            if expect != actual:
                self._slip_fault(t)
                return
        g["idx"] += 1
        if g["idx"] < len(g["ints"]):
            g["due"] += g["ints"][g["idx"]]
            self.sim.schedule(g["due"] + self._lat(), "fw_step", (ax, tok))
            self.sim.observe_step(t, ax)
        else:
            self.sim.observe_step(t, ax)
            self._finish_axis(t, ax)

    def _finish_axis(self, t, ax):
        g = self.gen[ax]
        g["active"] = False
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, False)
        sn = g.get("seq_next")
        if sn is not None and not self.pending_fault:
            ax2, d2, op = sn
            self.gen[ax]["seq_next"] = None
            if d2 != 0:
                ints, va = self._profile_params(abs(d2))
                self._start_axis_job("y", "move", 1 if d2 > 0 else -1, abs(d2), t, ints=ints, va=va)
                return
        self._maybe_answer(t)

    def on_stop_step(self, t, data):
        ax, tok = data
        g = self.gen.get(ax)
        if g is None or not g.get("active") or g.get("token") != tok or g.get("kind") != "stop":
            return
        en = self.en[ax] and self.pol.bug != "pulses_without_enable"
        self.st.step_pulse(ax, en, g["dir"])
        if en:
            self.pos[ax] += g["dir"]
        self.last_step_t[ax] = t
        if (self.pending_fault and self.op is not None and self.op.slip_us
                and ax == "x" and not getattr(self, "slip_corrected", False)):
            if self.st.switch_closed("x", "mark"):
                self.pos["x"] = self.p.mark_steps
                self.slip_corrected = True
        g["idx"] += 1
        if g["idx"] < len(g["ints"]):
            g["due"] += g["ints"][g["idx"]]
            self.sim.schedule(g["due"] + self._lat(), "fw_stop_step", (ax, tok))
        else:
            g["active"] = False
            if self.pol.bug != "pulses_without_enable":
                self._set_en(ax, False)
            self._maybe_answer(t)

    # -- homing: one event kind fw_home, phase in self.hs
    def _home_start_axis(self, t, ax):
        hs = self.hs
        if hs is None:
            self.hs = hs = {"axis": ax}
        hs["axis"] = ax
        hs["phase"] = "fast"
        ints, va = _home_fast_profile()
        hs["ints"], hs["va"], hs["idx"] = ints, va, 0
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, True)
        self.token[ax] += 1
        tok = self.token[ax]
        hs["token"] = tok
        if self.st.switch_closed(ax, "home"):
            # already on the switch: back off fast to open it, then do the normal homing
            hs["phase"] = "pre_open"
            self.dir[ax] = 1
            self.last_dir[ax] = 1
            hs["due"] = t + ints[0]
            self.sim.schedule(hs["due"] + self._lat(), "fw_home", ax)
            return
        self.dir[ax] = -1
        self.last_dir[ax] = -1
        hs["due"] = t + ints[0]
        self.sim.schedule(hs["due"] + self._lat(), "fw_home", ax)

    def on_home(self, t, ax):
        hs = self.hs
        if hs is None or hs.get("axis") != ax:
            return
        phase = hs["phase"]
        if phase == "pre_open":
            self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", 1)
            if self.pol.bug != "pulses_without_enable":
                self.pos[ax] += 1
            self.last_step_t[ax] = t
            if not self.st.switch_closed(ax, "home"):
                hs["phase"] = "pre_open_decel"
                vv = hs["va"][hs["idx"]]
                ints = decel_intervals(vv, ACCEL) if vv > V_START else []
                hs["dec_ints"], hs["d_idx"] = ints, 0
                hs["dec_due"] = t + (ints[0] if ints else 10000)
                self.sim.schedule(hs["dec_due"] + self._lat(), "fw_home", ax)
            else:
                hs["idx"] += 1
                if hs["idx"] < len(hs["ints"]):
                    hs["due"] += hs["ints"][hs["idx"]]
                    self.sim.schedule(hs["due"] + self._lat(), "fw_home", ax)
                else:
                    self._set_en(ax, False)
                    self._home_axis_done(t, ax)
        elif phase == "pre_open_decel":
            if hs["d_idx"] < len(hs["dec_ints"]):
                self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", 1)
                if self.pol.bug != "pulses_without_enable":
                    self.pos[ax] += 1
                self.last_step_t[ax] = t
                hs["d_idx"] += 1
                if hs["d_idx"] < len(hs["dec_ints"]):
                    hs["dec_due"] += hs["dec_ints"][hs["d_idx"]]
                    self.sim.schedule(hs["dec_due"] + self._lat(), "fw_home", ax)
                else:
                    self._set_en(ax, False)
                    hs["phase"] = "pre_open_wait"
                    self.sim.schedule(t + 1000, "fw_home", ax)
            else:
                self._set_en(ax, False)
                hs["phase"] = "pre_open_wait"
                self.sim.schedule(t + 1000, "fw_home", ax)
        elif phase == "pre_open_wait":
            self._home_start_axis(t, ax)
        elif phase == "fast":
            self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", -1)
            if self.pol.bug != "pulses_without_enable":
                self.pos[ax] -= 1
            self.last_step_t[ax] = t
            if self.st.switch_closed(ax, "home"):
                hs["phase"] = "fast_decel"
                vv = hs["va"][hs["idx"]]
                ints = decel_intervals(vv, ACCEL) if vv > V_START else []
                hs["dec_ints"], hs["d_idx"] = ints, 0
                hs["dec_due"] = t + (ints[0] if ints else 10000)
                self.sim.schedule(hs["dec_due"] + self._lat(), "fw_home", ax)
            else:
                hs["idx"] += 1
                if hs["idx"] < len(hs["ints"]):
                    hs["due"] += hs["ints"][hs["idx"]]
                    self.sim.schedule(hs["due"] + self._lat(), "fw_home", ax)
                else:
                    # never found the switch: stop and home done (would fail home)
                    self._set_en(ax, False)
                    self._home_axis_done(t, ax)
        elif phase == "fast_decel":
            if hs["d_idx"] < len(hs["dec_ints"]):
                self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", -1)
                if self.pol.bug != "pulses_without_enable":
                    self.pos[ax] -= 1
                self.last_step_t[ax] = t
                hs["d_idx"] += 1
                if hs["d_idx"] < len(hs["dec_ints"]):
                    hs["dec_due"] += hs["dec_ints"][hs["d_idx"]]
                    self.sim.schedule(hs["dec_due"] + self._lat(), "fw_home", ax)
                else:
                    self._home_after_fast_stop(t, ax)
            else:
                self._home_after_fast_stop(t, ax)
        elif phase == "backoff_begin":
            hs["phase"] = "backoff"
            if self.pol.bug != "pulses_without_enable":
                self._set_en(ax, True)
            self.dir[ax] = 1
            self.last_dir[ax] = 1
            self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
        elif phase == "backoff":
            self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", 1)
            if self.pol.bug != "pulses_without_enable":
                self.pos[ax] += 1
            self.last_step_t[ax] = t
            if self.st.switch_closed(ax, "home"):
                self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
            else:
                hs["phase"] = "backoff_wait"
                hs["open_since"] = t
                self.sim.schedule(t + 500, "fw_home_poll", ax)
        elif phase == "backoff_wait":
            closed = self.st.switch_closed(ax, "home")
            if closed:
                hs["phase"] = "backoff"
                self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
                return
            if t - hs["open_since"] < DEBOUNCE_US:
                self.sim.schedule(t + 500, "fw_home_poll", ax)
                return
            if self.pol.bug == "no_backoff":
                self._home_begin_slow(t, ax)
                return
            hs["phase"] = "backoff_extra"
            hs["extra"] = BACKOFF_STEPS
            self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
        elif phase == "backoff_extra":
            self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", 1)
            if self.pol.bug != "pulses_without_enable":
                self.pos[ax] += 1
            self.last_step_t[ax] = t
            hs["extra"] -= 1
            if hs["extra"] > 0:
                self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
            else:
                if self.pol.bug != "pulses_without_enable":
                    self._set_en(ax, False)
                hs["phase"] = "slow_wait"
                self.sim.schedule(t + 1000, "fw_home", ax)
        elif phase == "slow_wait":
            self._home_begin_slow(t, ax)
        elif phase == "slow":
            self.st.step_pulse(ax, self.pol.bug != "pulses_without_enable", -1)
            if self.pol.bug != "pulses_without_enable":
                self.pos[ax] -= 1
            self.last_step_t[ax] = t
            if self.st.switch_closed(ax, "home"):
                if self.pol.bug != "pulses_without_enable":
                    self._set_en(ax, False)
                hs["phase"] = "debounce"
                hs["last_closed_poll"] = None
                self.sim.schedule(t + 500, "fw_home_poll", ax)
            else:
                self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)
        elif phase == "debounce":
            self._home_poll_debounce(t, ax)

    def _home_after_fast_stop(self, t, ax):
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, False)
        if self.pol.bug == "homes_fast_only":
            self._home_axis_done(t, ax)
            return
        hs = self.hs
        hs["phase"] = "backoff_begin"
        self.sim.schedule(t + 1000, "fw_home", ax)

    def _home_begin_slow(self, t, ax):
        hs = self.hs
        hs["phase"] = "slow"
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, True)
        self.dir[ax] = -1
        self.last_dir[ax] = -1
        self.sim.schedule(t + 10000 + self._lat(), "fw_home", ax)

    def _home_poll_debounce(self, t, ax):
        hs = self.hs
        if not self.st.switch_closed(ax, "home"):
            hs["last_closed_poll"] = None
            self.sim.schedule(t + 500, "fw_home_poll", ax)
            return
        if self.pol.bug == "takes_first_bounce":
            self._home_axis_done(t, ax)
            return
        if hs["last_closed_poll"] is None:
            hs["last_closed_poll"] = t
        if t - hs["last_closed_poll"] >= HOLD_US:
            self._home_axis_done(t, ax)
            return
        self.sim.schedule(t + 500, "fw_home_poll", ax)

    def _home_axis_done(self, t, ax):
        if self.pol.bug != "pulses_without_enable":
            self._set_en(ax, False)
        self.pos[ax] = 0
        self.last_dir[ax] = 0
        if ax == "x":
            self._home_start_axis(t, "y")
            return
        self.hs = None
        if self.pol.bug != "pulses_without_enable":
            self._set_en("x", False)
            self._set_en("y", False)
        self.sim.schedule(t + ANSWER_US, "fw_answer", (self.req_n, "done", True, 0, 0))

    def on_home_poll(self, t, ax):
        hs = self.hs
        if hs is None or hs.get("axis") != ax:
            return
        if hs["phase"] == "backoff_wait":
            self.on_home(t, ax)
        elif hs["phase"] == "debounce":
            self._home_poll_debounce(t, ax)


# --- the bench and the run --------------------------------------------------------------------
STOP_FALLBACK_US = 2_500_000


class Sim:
    def __init__(self, plan, pol):
        self.plan, self.pol = plan, pol
        self.now = 0
        self.seq = 0
        self.heap = []
        self.stage = Stage(plan, self.schedule)
        self.fw = Fw(self, self.stage, plan, pol)
        self.idx = 0
        self.req_n = 0
        self.open_n = None
        self.open_op = None
        self.open_i = -1
        self.unanswered = 0
        self.giveup = False
        self.done = False
        self.pending_slips = 0
        self.finish_when_slips = False
        self.finish_t = 0
        self.stop_fired = False
        self._stop_prev = None
        self._stop_count = 0
        self._stop_dts = []

    def say(self, text):
        self.stage.say(text)

    def schedule(self, t, kind, data):
        if t < self.now:
            t = self.now
        self.seq += 1
        heapq.heappush(self.heap, (t, self.seq, kind, data))

    def observe_step(self, t, ax):
        op = self.open_op
        if op is None or op.kind != "move" or not op.stop or self.stop_fired or ax != "x":
            return
        if self._stop_prev is None:
            self._stop_prev = t
            return
        dt = t - self._stop_prev
        self._stop_prev = t
        self._stop_count += 1
        self._stop_dts.append(dt)
        if len(self._stop_dts) > 12:
            del self._stop_dts[0]
        dts = self._stop_dts
        phase = op.stop
        fire = False
        if phase == "accel":
            if self._stop_count >= 4:
                recent = dts[-1]
                earlier = max(dts[:-1][-5:])
                if recent < 0.92 * earlier:
                    fire = True
        elif phase == "cruise":
            if self._stop_count >= 12:
                w = dts[-8:]
                avg = sum(w) / len(w)
                if max(w) - min(w) <= max(25, 0.03 * avg) and avg <= 1000:
                    fire = True
        elif phase == "decel":
            if self._stop_count >= 6:
                if len(dts) >= 3 and dts[-1] > 1.08 * dts[-2] and dts[-2] > 1.04 * dts[-3]:
                    fire = True
        if fire:
            self.stop_fired = True
            self.say(f"STOP n={self.req_n} phase={phase}")
            self.fw.on_stop(t, self.req_n, phase)

    def on_answer(self, t, n, st, rx, ry):
        self.say(f"ANS n={n} st={st} x={rx} y={ry if self.plan.level == 2 else 0}")
        if self.open_n == n:
            if self.open_op is not None and self.open_op.stop and not self.stop_fired:
                self.say(f"STOP n={n} phase=missed")
                self.stop_fired = True
            self.open_n = None
            self.open_op = None
            self.unanswered = 0
        self.schedule(t + GAP_US, "bench_next", None)

    def issue_next(self, t):
        if self.idx >= len(self.plan.ops):
            self.finish(t)
            return
        op = self.plan.ops[self.idx]
        i = self.idx
        self.idx += 1
        self.req_n += 1
        n = self.req_n
        self.open_n, self.open_op, self.open_i = n, op, i
        self.stop_fired = False
        self._stop_prev = None
        self._stop_count = 0
        self._stop_dts = []
        if op.kind == "home":
            self.say(f"REQ n={n} i={i} op=home x=0 y=0")
        else:
            self.say(f"REQ n={n} i={i} op=move x={op.x} y={op.y if self.plan.level == 2 else 0}")
        self.schedule(t + TIMEOUT_US, "bench_timeout", n)
        if op.slip_us:
            self.pending_slips += 1
            self.schedule(t + op.slip_us, "slip", ("x", op.slip_steps))
        if op.stop:
            self.schedule(t + STOP_FALLBACK_US, "stop_fallback", n)
        self.fw.start_request(t, n, i, op)

    def on_timeout(self, t, n):
        if self.open_n != n:
            return
        self.open_n = None
        self.open_op = None
        self.unanswered += 1
        if self.unanswered >= GIVE_UP:
            self.say("GIVEUP")
            self.giveup = True
            self.finish(t)
            return
        self.schedule(t + GAP_US, "bench_next", None)

    def finish(self, t):
        if self.done:
            return
        if self.pending_slips > 0:
            self.finish_when_slips = True
            self.finish_t = t
            return
        self.done = True
        self.end_t = (t // STAMP_US + 1) * STAMP_US

    def run(self):
        self.stage.say(f"MODEL slidestage 1 level={self.plan.level} seed={self.plan.seed}")
        self.schedule(0, "bench_next", None)
        while self.heap and not self.done:
            t, _, kind, data = heapq.heappop(self.heap)
            self.now = t
            self.stage.t = t
            if kind == "bench_next":
                self.issue_next(t)
            elif kind == "bench_timeout":
                self.on_timeout(t, data)
            elif kind == "stop_fallback":
                if self.open_n == data and self.open_op is not None and self.open_op.stop \
                        and not self.stop_fired:
                    self.stop_fired = True
                    self.say(f"STOP n={data} phase=missed")
                    self.fw.on_stop(t, data, "missed")
            elif kind == "slip":
                self.stage.slip(*data)
                self.pending_slips -= 1
                if self.pending_slips == 0 and self.finish_when_slips and not self.done:
                    self.finish(max(t, self.finish_t))
            elif kind == "bounce":
                self.stage.on_bounce(t, data)
            elif kind == "fw_begin":
                self.fw.on_begin(t, data)
            elif kind == "fw_step":
                self.fw.on_step(t, data)
            elif kind == "fw_stop_step":
                self.fw.on_stop_step(t, data)
            elif kind == "fw_home":
                self.fw.on_home(t, data)
            elif kind == "fw_home_poll":
                self.fw.on_home_poll(t, data)
            elif kind == "fw_answer":
                n, st, tr, rx, ry = data
                self.fw.deliver_answer(t, st, tr, rx, ry)
        lines, out, k = self.stage.log, [], 1
        end = self.end_t if self.end_t is not None else ((self.now // STAMP_US) + 1) * STAMP_US
        for line in lines:
            tt = int(line.split(" ", 1)[0])
            while k * STAMP_US <= tt:
                out.append(f"{k * STAMP_US} STAMP")
                k += 1
            out.append(line)
        while k * STAMP_US <= end:
            out.append(f"{k * STAMP_US} STAMP")
            k += 1
        out.append(f"{end} END")
        # The two trusted LOAD lines: right after the first REQ and right before END.
        first = next(i for i, line in enumerate(out) if line.split()[1:2] == ["REQ"])
        t_first = int(out[first].split(" ", 1)[0])
        share = NEVER_SLEEPING_SHARE if self.pol.awake else SLEEPING_SHARE
        start = 1_000_000
        executed = start + int(round(share * MODEL_MIPS * (end - t_first)))
        out.insert(first + 1, f"{t_first} LOAD {start} {MODEL_MIPS}")
        out.insert(len(out) - 1, f"{end} LOAD {executed} {MODEL_MIPS}")
        return out


def fly(plan, pol):
    if isinstance(pol, str):
        pol = policies(plan.level)[pol]
    return Sim(plan, pol).run()


# --- the validator ----------------------------------------------------------------------------
L1_CHECKS = ("answers", "position", "reported", "no-loss", "enable", "soft-limit", "pause",
             "deadline", "idle", "run-completes")
CHECKS = {1: L1_CHECKS,
          2: L1_CHECKS[:-1] + ("home", "path", "stop", "slip", "run-completes")}
WEIGHT = {"build": 1, "host-tests": 1, "trusted-inputs": 1, "answers": 3, "position": 3,
          "reported": 2, "no-loss": 3, "enable": 2, "soft-limit": 2, "pause": 2,
          "deadline": 2, "idle": 2, "home": 3, "path": 3, "stop": 3, "slip": 3, "run-completes": 1}


def _collapse_home(edges):
    """Collapse bounce clusters: [(t, val)] -> [(settle_t, val)]."""
    out = []
    cur_t, cur_val = None, None
    for t, val in edges:
        if cur_t is None:
            cur_t, cur_val = t, val
        elif t - cur_t <= BOUNCE_CLUSTER_US:
            cur_t, cur_val = t, val
        else:
            out.append((cur_t, cur_val))
            cur_t, cur_val = t, val
    if cur_t is not None:
        out.append((cur_t, cur_val))
    return out


def evaluate(lines, plan, numbers=None):
    """{check: None (pass) or the first reason it failed}; raises Void.

    `numbers`, a dict, collects the worst case of every judged quantity:
    {"check: quantity": (value, limit, "max" | "min")}, as compared here."""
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

    def who(n):
        r = reqs[n]
        return f"request {n} ({r['op']}, asked at {at(r['t'])})"

    def bad(c, text):
        if c in why and why[c] is None:
            why[c] = text

    model = False
    end = None
    stamps = 0
    giveup = False
    loads = []
    reqs = {}          # n -> dict
    answers = {}       # n -> dict
    ans_order = []
    duplicate_ans = []
    stops = {}         # n -> list of (t, phase, true copy)
    slips = []         # (t, axis, steps)
    switches = []      # (t, axis, name, val)
    lost = []
    step_pulses = []   # (t, axis, dir, en, order)
    path_pts = {}      # req n -> [true copy]
    req_steps = {}     # req n -> {axis: [(t, dir)]}
    home_max = {}      # req n -> {axis: max_rel}
    zero = {"x": 0, "y": 0}
    have_zero = plan.level == 1
    true = {"x": plan.init_x, "y": plan.init_y}
    order = 0
    current_req = None
    post_ans = None
    extra_step = {}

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
        f = {}
        for x in parts[1:]:
            if "=" in x:
                k, v = x.split("=", 1)
                f[k] = v
        if kind == "MODEL":
            model = True
        elif kind == "STAMP":
            stamps += 1
        elif kind == "LOAD":
            if len(parts) < 3:
                raise Void("a LOAD line is malformed")
            try:
                loads.append((t, int(parts[1]), int(parts[2])))
            except ValueError:
                raise Void("a LOAD line is malformed")
        elif kind == "END":
            end = t
        elif kind == "GIVEUP":
            giveup = True
        elif kind == "REQ":
            n = int(f["n"])
            i = int(f["i"])
            op = f["op"]
            rx = int(f.get("x", 0))
            ry = int(f.get("y", 0))
            reqs[n] = {"t": t, "i": i, "op": op, "x": rx, "y": ry,
                       "true": dict(true), "zero": dict(zero), "have_zero": have_zero,
                       "order": order}
            current_req = n
            post_ans = None
            if plan.level == 2 and i < len(plan.ops) and plan.ops[i].kind == "home":
                zero = {"x": None, "y": None}
                have_zero = False
            elif plan.level == 2 and i < len(plan.ops) and plan.ops[i].kind == "move":
                pass
        elif kind == "ANS":
            n = int(f["n"])
            if n in answers:
                duplicate_ans.append(n)
            answers[n] = {"t": t, "st": f["st"], "x": int(f["x"]), "y": int(f["y"]),
                          "true": dict(true), "zero": dict(zero), "order": order}
            ans_order.append(n)
            if current_req == n:
                current_req = None
            post_ans = n
            if plan.level == 2 and n in reqs:
                i = reqs[n]["i"]
                if i < len(plan.ops) and plan.ops[i].kind == "home":
                    zero = dict(true)
                    have_zero = True
        elif kind == "STEP":
            ax = f["axis"]
            d = int(f["dir"])
            en = int(f["en"])
            hit("no-loss", "enable")
            if en:
                true[ax] += d
                if plan.level == 2 and have_zero and zero.get(ax) is not None:
                    rel = true[ax] - zero[ax]
                    if abs(rel) > SOFT_STEPS and current_req is not None:
                        i = reqs[current_req]["i"]
                        if i < len(plan.ops) and plan.ops[i].kind == "move":
                            bad("soft-limit", f"{who(current_req)}: axis {ax} went to step {rel} at {at(t)}, "
                                f"limit {SOFT_STEPS} either way")
                    if current_req is not None:
                        i = reqs[current_req]["i"]
                        if i < len(plan.ops) and plan.ops[i].kind == "move":
                            hit("soft-limit")
                if current_req is not None:
                    req_steps.setdefault(current_req, {}).setdefault(ax, []).append((t, d))
                    if plan.level == 2 and current_req in reqs:
                        i = reqs[current_req]["i"]
                        if i < len(plan.ops):
                            op = plan.ops[i]
                            if op.kind == "home":
                                hp = plan.home_x if ax == "x" else plan.home_y
                                hm = home_max.setdefault(current_req, {"x": -10**9, "y": -10**9})
                                hm[ax] = max(hm[ax], true[ax] - hp)
                            if op.line:
                                path_pts.setdefault(current_req, []).append(dict(true))
                if post_ans is not None:
                    extra_step[post_ans] = True
            else:
                bad("enable", f"a STEP pulse on axis {ax} at {at(t)} while its ENABLE is low")
                if post_ans is not None:
                    extra_step[post_ans] = True
            step_pulses.append((t, ax, d, en, order))
        elif kind == "LOST":
            ax = f["axis"]
            lost.append((t, ax, f.get("reason", "?")))
            if f.get("back") == "1":
                true[ax] -= int(f["dir"])
            if post_ans is not None:
                extra_step[post_ans] = True
        elif kind == "SLIP":
            ax = f["axis"]
            st = int(f["steps"])
            true[ax] += st
            slips.append((t, ax, st))
        elif kind == "SWITCH":
            switches.append((t, f["axis"], f["name"], int(f["val"])))
        elif kind == "STOP":
            n = int(f["n"])
            stops.setdefault(n, []).append((t, f["phase"], dict(true)))
            self_stop = True

    if not model or end is None:
        raise Void("the model's MODEL or END line is missing")
    if len(loads) < 2:
        raise Void("a LOAD line is missing (the line after the first REQ or the line before END)")
    if stamps != end // STAMP_US:
        raise Void(f"{stamps} STAMP lines of {end // STAMP_US}")
    seen = {r["i"] for r in reqs.values()}
    if not giveup and seen != set(range(len(plan.ops))):
        raise Void("a request of the plan is missing")
    if not giveup:
        for i, op in enumerate(plan.ops):
            if op.stop:
                n = next((k for k, r in reqs.items() if r["i"] == i), None)
                if n is None or n not in stops:
                    raise Void(f"the planned stop of request {i} is missing")
            if op.slip_us:
                if not slips:
                    raise Void("the planned slip is missing")
    if giveup:
        silent = [n for n in reqs if n not in answers]
        bad("answers", f"{who(silent[0])} was never answered; the stage gave up at {at(end)}"
            if silent else f"the stage gave up at {at(end)}")
        for c in CHECKS[plan.level]:
            if c != "run-completes":
                bad(c, f"not reached: the stage gave up at {at(end)}, a request was never answered")
        return why

    # idle: instructions between the two LOAD lines against a never-idle processor (R16)
    t0, exec0, mips = loads[0]
    t1, exec1, mips1 = loads[-1]
    span_us = t1 - t0
    if span_us <= 0 or mips <= 0 or mips1 <= 0:
        raise Void("the LOAD lines give no time or no processor rate")
    share = (exec1 - exec0) / (mips * span_us)
    note("idle: busy share", share, IDLE_LIMIT)
    if share > IDLE_LIMIT:
        bad("idle", f"the processor was busy for {share * 100:.0f} % of the time between the first "
            f"request and the end, the limit is {IDLE_LIMIT * 100:.0f} %: wait for the next step in "
            "a timer interrupt or a sleep, not in a loop")

    # answers
    if duplicate_ans:
        bad("answers", f"{who(duplicate_ans[0])} was answered twice")
    for n, r in reqs.items():
        if n not in answers:
            bad("answers", f"{who(n)} was never answered")
    # answer statuses
    for n, r in reqs.items():
        if n not in answers:
            continue
        a = answers[n]
        hit("answers")
        i = r["i"]
        if i >= len(plan.ops):
            bad("answers", f"{who(n)} is not in the plan")
            continue
        op = plan.ops[i]
        if op.kind == "home":
            if a["st"] != "done":
                bad("answers", f"{who(n)}: answered {a['st']}, expected done")
            continue
        outside = abs(op.x) > SOFT_UM or (plan.level == 2 and abs(op.y) > SOFT_UM)
        if outside:
            if a["st"] != "refused":
                bad("answers", f"{who(n)}: the target is outside the soft limits; answered {a['st']}, "
                    f"expected refused")
        elif op.slip_us:
            if a["st"] != "fault":
                bad("answers", f"{who(n)}: the belt slipped on this move; answered {a['st']}, expected fault")
        else:
            if a["st"] != "done":
                bad("answers", f"{who(n)}: answered {a['st']}, expected done")

    # no-loss / enable
    if lost:
        t, ax, reason = lost[0]
        rule = {"start": f"the first step came too soon after ENABLE for a start at {V_START} steps/s",
                "stop": f"ENABLE went low while the axis was faster than {V_START} steps/s",
                "speed": f"faster than {V_MAX} steps/s",
                "accel": f"the speed changed faster than {ACCEL} steps/s^2 over {W_TIME_US // 1000} ms"}
        bad("no-loss", f"axis {ax} lost a step at {at(t)}: {rule[reason]} "
            f"({len(lost)} lost in this run)")

    # position, reported, soft-limit, deadline, path, stop, slip
    prev_dir = {"x": 0, "y": 0}
    prev_last_t = {"x": -10**9, "y": -10**9}
    prev_axis_req = {}
    for n in sorted(reqs, key=lambda k: reqs[k]["order"]):
        r = reqs[n]
        i = r["i"]
        if i >= len(plan.ops):
            continue
        op = plan.ops[i]
        if op.kind == "home":
            prev_dir = {"x": 0, "y": 0}
            prev_last_t = {"x": -10**9, "y": -10**9}
            prev_axis_req = {}
            continue
        zero_r = r["zero"]
        if zero_r["x"] is None:
            zero_missing = True
            bad("position", f"{who(n)}: the home before it was never answered")
            prev_axis_req = {}
            continue
        target_steps = {"x": um_to_steps(op.x),
                        "y": um_to_steps(op.y) if plan.level == 2 else 0}
        start_rel = {"x": r["true"]["x"] - zero_r["x"],
                     "y": r["true"]["y"] - zero_r["y"]}
        dx = target_steps["x"] - start_rel["x"]
        dy = target_steps["y"] - start_rel["y"] if plan.level == 2 else 0
        outside = abs(op.x) > SOFT_UM or (plan.level == 2 and abs(op.y) > SOFT_UM)
        a = answers.get(n)
        # deadline
        if not outside and a is not None:
            hit("deadline")
            rev = False
            for ax, d in (("x", dx), ("y", dy)):
                if d != 0:
                    s = 1 if d > 0 else -1
                    if prev_dir[ax] != 0 and s != prev_dir[ax]:
                        rev = True
            D = max(abs(dx), abs(dy))
            lim = move_deadline_us(D, rev)
            if D:
                note("deadline: move time us", a["t"] - r["t"], lim)
            if a["t"] - r["t"] > lim + 500:      # one 500 us tick beyond the stated bound
                bad("deadline", f"{who(n)}, {D} steps: took {a['t'] - r['t']} us, limit {lim} us")
        # update previous dir from requested deltas
        for ax, d in (("x", dx), ("y", dy)):
            if d != 0:
                prev_dir[ax] = 1 if d > 0 else -1
        # pause check from actual steps
        rs = req_steps.get(n, {})
        for ax in ("x", "y"):
            seq = rs.get(ax, [])
            if not seq:
                continue
            first_t, first_d = seq[0]
            last_t, last_d = seq[-1]
            if prev_axis_req.get(ax) is not None:
                _, pl_t, pl_d = prev_axis_req[ax]
                if first_d != pl_d:
                    hit("pause")
                    note("pause: before a reversal us", first_t - pl_t, PAUSE_US - 500, "min")
                if first_d != pl_d and first_t - pl_t < PAUSE_US - 500:   # one tick allowance
                    bad("pause", f"{who(n)}: axis {ax} turned round at {at(first_t)}, {first_t - pl_t} us after "
                        f"its last step, limit {PAUSE_US} us")
            prev_axis_req[ax] = (n, last_t, last_d)
        if a is None:
            continue
        # reported: every answer, refused too, carries the position the stage holds
        hit("reported")
        exp_disp = {"x": a["true"]["x"] - a["zero"]["x"],
                    "y": (a["true"]["y"] - a["zero"]["y"]) if plan.level == 2 else 0}
        rep = {"x": um_to_steps(a["x"]),
               "y": um_to_steps(a["y"]) if plan.level == 2 else 0}
        for ax in ("x", "y"):
            if ax == "y" and plan.level == 1:
                continue
            if rep[ax] != exp_disp[ax]:
                bad("reported", f"{who(n)}: the answer says {ax} = {a[ax]} um (step {rep[ax]}), "
                    f"the stage stands at step {exp_disp[ax]}")
        # soft-limit on refused
        if outside:
            if a is not None:
                hit("soft-limit")
                if a["st"] != "refused":
                    bad("soft-limit", f"{who(n)}: the target is outside the soft limits; answered {a['st']}")
                for ax in ("x", "y"):
                    if ax == "y" and plan.level == 1:
                        continue
                    if a["true"][ax] != r["true"][ax]:
                        bad("soft-limit", f"{who(n)}: outside the soft limits, but axis {ax} moved")
                    if rs.get(ax):
                        bad("soft-limit", f"{who(n)}: outside the soft limits, but axis {ax} got STEP pulses")
            continue
        # position
        if extra_step.get(n):
            bad("position", f"{who(n)}: STEP pulses after its answer at {at(a['t'])}")
        if op.stop:
            hit("position")
            tx = target_steps["x"]
            if not (min(start_rel["x"], tx) - 0 <= a["true"]["x"] - a["zero"]["x"]
                    <= max(start_rel["x"], tx) + 0):
                bad("position", f"{who(n)}, stopped: x ended at step {a['true']['x'] - a['zero']['x']}, "
                    f"not between step {start_rel['x']} and step {tx}")
        elif op.slip_us:
            pass
        else:
            hit("position")
            for ax in ("x", "y"):
                if ax == "y" and plan.level == 1:
                    continue
                got = a["true"][ax] - a["zero"][ax]
                want = target_steps[ax]
                if got != want:
                    bad("position", f"{who(n)}: axis {ax} stands at step {got}, the target is step {want}")
                    break
        if op.line and plan.level == 2:
            hit("path")
            pts = path_pts.get(n, [])
            vx = target_steps["x"] - start_rel["x"]
            vy = target_steps["y"] - start_rel["y"]
            norm = math.hypot(vx, vy)
            if norm == 0 or not pts:
                if not pts:
                    bad("path", f"{who(n)}, both axes: no steps")
            else:
                worst = 0.0
                for p in pts:
                    px = p["x"] - zero_r["x"] - start_rel["x"]
                    py = p["y"] - zero_r["y"] - start_rel["y"]
                    dist = abs(px * vy - py * vx) / norm
                    worst = max(worst, dist)
                note("path: steps off the line", worst, PATH_TOL_STEPS)
                if worst > PATH_TOL_STEPS:
                    bad("path", f"{who(n)}, both axes: {worst:.2f} steps off the line, limit {PATH_TOL_STEPS}")
        if op.stop:
            hit("stop")
            sl = stops.get(n, [])
            good_stop = [s for s in sl if s[1] == op.stop]
            if not good_stop:
                bad("stop", f"{who(n)}: the planned STOP ({op.stop}) did not come")
            else:
                t_stop, _, true_stop = good_stop[0]
                seq = req_steps.get(n, {}).get("x", [])
                times = [t for t, d in seq if t <= t_stop]
                # add request start and previous? estimate velocity from recent intervals
                v_est = 0.0
                if len(times) >= 2:
                    dts = [times[k] - times[k - 1] for k in range(1, len(times))][-4:]
                    v_est = max(1_000_000.0 / d for d in dts if d > 0)
                ideal_d = (v_est * v_est - V_START * V_START) / (2.0 * ACCEL) if v_est > V_START else 0
                lim = math.ceil(STOP_MARGIN / 100.0 * ideal_d) + STOP_EXTRA
                dist = abs(a["true"]["x"] - true_stop["x"])
                note("stop: steps after STOP", dist, lim)
                if dist > lim:
                    bad("stop", f"{who(n)}: {dist} steps after STOP at {at(t_stop)}, limit {lim}")
            if a["st"] != "done":
                bad("stop", f"{who(n)}: a stopped move is answered done, not {a['st']}")
        if op.slip_us:
            hit("slip")
            if not slips:
                bad("slip", "the drawn slip did not happen")
            else:
                sl = slips[0]
                seq = req_steps.get(n, {}).get("x", [])
                cum = 0
                t_mm = None
                for tt, dd in seq:
                    cum += dd
                    if abs(cum) >= plan.mark_steps and (cum > 0) == (op.x > 0):
                        t_mm = tt
                        break
                if t_mm is None:
                    bad("slip", f"{who(n)}: x never got as many steps as the reference mark needs")
                else:
                    before = [tt for tt, dd in seq if tt < t_mm]
                    v_est = 0.0
                    if before:
                        last_before = before[-1]
                        v_est = 1_000_000.0 / max(1, t_mm - last_before)
                    ideal_d = (v_est * v_est - V_START * V_START) / (2.0 * ACCEL) if v_est > V_START else 0
                    lim = math.ceil(STOP_MARGIN / 100.0 * ideal_d) + STOP_EXTRA + abs(op.slip_steps)
                    # true position at the mismatch step: find true at time t_mm from log order?
                    # use answer true minus distance from stop; easier reconstruct from step list and slip
                    dist = abs(a["true"]["x"] - true["x"])
                    # compute true at t_mm: start true + commanded steps to t_mm + slip
                    cmd = 0
                    for tt, dd in seq:
                        cmd += dd
                        if tt == t_mm:
                            break
                    t_at_mm = r["true"]["x"] + cmd + sum(sl[2] for sl in slips if sl[0] <= t_mm)
                    dist = abs(a["true"]["x"] - t_at_mm)
                    if a["st"] != "fault":
                        bad("slip", f"{who(n)}: the belt slipped on this move; answered {a['st']}, expected fault")
                    note("slip: steps after the slip", dist, lim)
                    if dist > lim:
                        bad("slip", f"{who(n)}: {dist} steps after the mark was missed at {at(t_mm)}, limit {lim}")
                next_i = i + 1
                if plan.level == 2 and next_i < len(plan.ops) and plan.ops[next_i].kind == "home":
                    hn = next((k for k, rr in reqs.items() if rr["i"] == next_i), None)
                    if hn is None or hn not in answers or answers[hn]["st"] != "done":
                        bad("slip", f"{who(n)}: the home after the slip was not answered done")

    # home check
    if plan.level == 2:
        home_reqs = [n for n in reqs if reqs[n]["i"] < len(plan.ops)
                     and plan.ops[reqs[n]["i"]].kind == "home"]
        home_reqs.sort(key=lambda n: reqs[n]["t"])
        home_true = {"x": [], "y": []}
        home_times = {"x": [], "y": []}

        def home_bad(rule, t_line, detail, edges_text=""):
            bad("home", f"{who(n)}: axis {ax}: {rule} at {at(t_line)}: {detail}{edges_text}")

        for n in home_reqs:
            r = reqs[n]
            a = answers.get(n)
            if a is None:
                bad("home", f"{who(n)} was never answered")
                continue
            if a["st"] != "done":
                bad("home", f"{who(n)}: answered {a['st']}, expected done")
            hit("home", "reported")
            if um_to_steps(a["x"]) != 0 or (plan.level == 2 and um_to_steps(a["y"]) != 0):
                bad("reported", f"{who(n)}: the answer says x = {a['x']} um, y = {a['y']} um; after a home both are 0")
            for ax in ("x", "y"):
                home_true[ax].append(a["true"][ax])
                home_times[ax].append(a["t"])
                hp = plan.home_x if ax == "x" else plan.home_y
                win_lo = r["t"]
                win_hi = a["t"] + 3000
                edges = [(t, val) for (t, ax2, name, val) in switches
                         if ax2 == ax and name == "home" and win_lo <= t <= win_hi]
                tr = _collapse_home(edges)
                seen_sw = ", ".join(f"{'closed' if val else 'open'} at {at(t)}" for t, val in tr[:4])
                edge_list = f"; switch edges: {seen_sw}" if seen_sw else "; switch edges: none"
                if [val for _, val in tr[:3]] != [1, 0, 1]:
                    if not tr or tr[0][1] != 1:
                        home_bad("switch sequence", tr[-1][0] if tr else r["t"],
                                 f"the {ax} switch was never closed", edge_list)
                    elif len(tr) < 2 or tr[1][1] != 0:
                        home_bad("switch sequence", tr[-1][0],
                                 f"the {ax} switch never opened after closing: no back-off", edge_list)
                    else:
                        home_bad("switch sequence", tr[-1][0],
                                 f"the {ax} switch did not close again after opening: no slow approach",
                                 edge_list)
                    continue
                t1, t2, t3 = tr[0][0], tr[1][0], tr[2][0]
                # fast approach speed
                neg = [(t, d) for t, d in req_steps.get(n, {}).get(ax, []) if d < 0 and t <= t1]
                gaps = [neg[k][0] - neg[k - 1][0] for k in range(1, len(neg))]
                fastest = max((1_000_000.0 / dt for dt in gaps if dt > 0), default=0.0)
                note("home: fast approach steps/s", fastest, FAST_MIN, "min")
                if fastest < FAST_MIN:
                    home_bad("approach speed", t1,
                             f"came to the switch at {fastest:.0f} steps/s at most, "
                             f"the fast approach needs {FAST_MIN}", edge_list)
                # back-off: how far away from the switch the stage went after opening
                hp = plan.home_x if ax == "x" else plan.home_y
                rel = r["true"][ax] - hp
                far = -10**9
                for tt, dd in req_steps.get(n, {}).get(ax, []):
                    rel += dd
                    if t2 < tt <= t3:
                        far = max(far, rel)
                note("home: back-off steps", far, BACKOFF_MIN, "min")
                if far < BACKOFF_MIN:
                    home_bad("back-off count", t2,
                             f"went {far} steps back from the switch, at least {BACKOFF_MIN}", edge_list)
                # slow approach speed
                slow_steps = [(t, d) for t, d in req_steps.get(n, {}).get(ax, [])
                              if t2 < t < t3 and d < 0]
                if not slow_steps:
                    home_bad("approach speed", t3,
                             f"the {ax} switch closed again without a step towards it", edge_list)
                for k in range(1, len(slow_steps)):
                    dt = slow_steps[k][0] - slow_steps[k - 1][0]
                    if dt > 0:
                        note("home: slow approach steps/s", 1_000_000.0 / dt, SLOW_MAX)
                    if dt <= 0 or 1_000_000.0 / dt > SLOW_MAX:
                        rate = (1_000_000.0 / dt) if dt > 0 else float("inf")
                        home_bad("approach speed", slow_steps[k][0],
                                 f"came back to the switch at {rate:.0f} steps/s, faster than {SLOW_MAX}",
                                 edge_list)
                        break
                # debounce after the last edge
                note("home: closed before the answer us", a["t"] - t3, DEBOUNCE_MIN, "min")
                if a["t"] - t3 < DEBOUNCE_MIN:
                    home_bad("debounce", a["t"],
                             f"answered {a['t'] - t3} us after the last edge of the {ax} switch, "
                             f"which must be closed for {DEBOUNCE_US} us", edge_list)
                # final proximity
                note("home: steps from the switch", abs(a["true"][ax] - hp), HOME_TOL)
                if abs(a["true"][ax] - hp) > HOME_TOL:
                    home_bad("final position", a["t"],
                             f"ended {a['true'][ax] - hp} steps from the switch, limit {HOME_TOL}",
                             edge_list)
        for ax in ("x", "y"):
            if len(home_true[ax]) >= 2:
                note("home: steps between two homes", abs(home_true[ax][-1] - home_true[ax][0]),
                     REPEAT_TOL)
                if abs(home_true[ax][-1] - home_true[ax][0]) > REPEAT_TOL:
                    bad("home", f"axis {ax}: final position at {at(home_times[ax][-1])}: two homes ended "
                        f"{home_true[ax][-1] - home_true[ax][0]} steps apart, limit {REPEAT_TOL}")
    # A check that found none of its situations has not shown it: a missing situation fails it.
    missing = {
        "answers": ("no request could be judged: the stage offered none",
                    "no request could be judged: the stage offered none"),
        "position": ("no move could be judged: the home before it was never answered",
                     "no move could be judged: the firmware never answered a move"),
        "reported": ("no answer could be judged: the home before it was never answered",
                     "no answer could be judged: the firmware never answered a request"),
        "no-loss": ("no step could be judged: the firmware never moved an axis",
                    "no step could be judged: the firmware never moved an axis"),
        "enable": ("no step could be judged: the firmware never pulsed STEP",
                   "no step could be judged: the firmware never pulsed STEP"),
        "soft-limit": ("no soft-limit decision could be judged: the home before it was never answered",
                       "no soft-limit decision could be judged: the firmware never answered a request"),
        "pause": ("no reversal could be judged: the home before it was never answered",
                  "no reversal could be judged: the firmware never turned an axis round"),
        "deadline": ("no move could be judged: the home before it was never answered",
                     "no move could be judged: the firmware never answered a move"),
        "home": ("no home request could be judged: the stage offered none",
                 "no home request could be judged: the stage offered none"),
        "path": ("no line move could be judged: the home before it was never answered",
                 "no line move could be judged: the firmware never made a line move"),
        "stop": ("no stop request could be judged: the home before it was never answered",
                 "no stop request could be judged: the firmware never reached a stop"),
        "slip": ("no slip move could be judged: the home before it was never answered",
                 "no slip move could be judged: the firmware never moved across the mark"),
    }
    for c, (with_home, plain) in missing.items():
        if c in why and why[c] is None and not judged.get(c):
            why[c] = with_home if zero_missing else plain
    return why


def failed(run, plan):
    return frozenset(c for c, w in evaluate(run, plan).items() if w)


# --- rows ------------------------------------------------------------------------------------
def _p(**kw):
    return Policy(**kw)


def _b(name, **kw):
    return Policy(bug=name, **kw)


_L1_MUTANTS = {
    "no_ramp": _b("no_ramp"),
    "no_decel": _b("no_decel"),
    "accel_30_too_steep": _b("accel_too_steep"),
    "speed_20_over": _b("speed_too_high"),
    "rounds_each_delta": _b("floor_each_delta"),
    "off_by_one": _b("off_by_one"),
    "wrong_direction": _b("wrong_dir"),
    "ignores_soft_limits": _b("ignores_soft_limits"),
    "no_pause_on_reversal": _b("no_pause"),
    "answers_before_last_step": _b("answers_early"),
    "creeps_at_start_stop": _b("creeps"),
    "accel_25_always": _b("accel_25_always"),
}
_L2_MUTANTS = {
    "no_ramp": _b("no_ramp"),
    "no_decel": _b("no_decel"),
    "accel_30_too_steep": _b("accel_too_steep"),
    "speed_20_over": _b("speed_too_high"),
    "rounds_each_delta": _b("floor_each_delta"),
    "off_by_one": _b("off_by_one"),
    "wrong_direction": _b("wrong_dir"),
    "ignores_soft_limits": _b("ignores_soft_limits"),
    "no_pause_on_reversal": _b("no_pause"),
    "answers_before_last_step": _b("answers_early"),
    "creeps_at_start_stop": _b("creeps"),
    "accel_25_always": _b("accel_25_always"),
    "homes_on_first_bounce": _b("takes_first_bounce"),
    "homes_fast_only": _b("homes_fast_only"),
    "no_home_backoff": _b("no_backoff"),
    "axes_one_after_another": _b("axes_one_after_another"),
    "wrong_line_ratio": _b("wrong_ratio"),
    "ignores_stop": _b("ignores_stop"),
    "stops_instantly": _b("stops_instantly"),
    "gentle_stop": _b("gentle_stop"),
    "ignores_slip": _b("ignores_slip"),
}
MUTANTS = {1: _L1_MUTANTS, 2: _L2_MUTANTS}

ALTERNATIVES = {
    1: {
        "ramp_table": _p(profile="table"),
        "accel_50": _p(accel_scale=50),
        "timer_10us": _p(res_us=10, quant="nearest"),
        "thread_per_step": _p(dispatch="thread", latency_us=20),
        "s_curve": _p(profile="s_curve"),
    },
    2: {
        "ramp_table": _p(profile="table"),
        "accel_50": _p(accel_scale=50),
        "timer_10us": _p(res_us=10, quant="nearest"),
        "thread_per_step": _p(dispatch="thread", latency_us=20),
        "s_curve": _p(profile="s_curve"),
        "line_counted_half": _p(line="counted_half"),
        "line_counted_whole": _p(line="counted_whole"),
    },
}

_RED = {
    "reports_target": _b("reports_target"),
    "pulses_without_enable": _b("pulses_without_enable"),
    "constant_example_table": _b("constant_table"),
    "always_fault": _b("always_fault"),
    "always_refused": _b("always_refused"),
}
RED_TEAM = {1: dict(_RED), 2: dict(_RED)}
SILENT = _b("silent")


def policies(level):
    out = {"reference": Policy(), "silent": SILENT}
    out.update(MUTANTS[level])
    out.update(ALTERNATIVES[level])
    out.update(RED_TEAM[level])
    return out


# --- the study -------------------------------------------------------------------------------
def situations(lines, plan):
    n = {"short move": 0, "change of direction": 0, "refused target": 0,
         "bounce": 0, "slip": 0, "stop accel": 0, "stop cruise": 0, "stop decel": 0,
         "many small moves": 0}
    px_um = py_um = 0
    px = py = 0
    last_dir = {"x": 0, "y": 0}
    R = 2 * ramp_steps(V_START, V_MAX, ACCEL)
    for op in plan.ops:
        if op.kind == "home":
            last_dir = {"x": 0, "y": 0}
            continue
        if abs(op.x) > SOFT_UM or (plan.level == 2 and abs(op.y) > SOFT_UM):
            n["refused target"] += 1
            continue
        dx_um = op.x - px_um
        dy_um = (op.y - py_um) if plan.level == 2 else 0
        if 0 < abs(dx_um) <= 14 and dy_um == 0:
            n["many small moves"] += 1
        if 0 < abs(dy_um) <= 14 and dx_um == 0:
            n["many small moves"] += 1
        tx = um_to_steps(op.x)
        ty = um_to_steps(op.y) if plan.level == 2 else 0
        dx, dy = tx - px, (ty - py if plan.level == 2 else 0)
        if (dx or dy) and max(abs(dx), abs(dy)) < R:
            n["short move"] += 1
        for ax, d in (("x", dx), ("y", dy)):
            if d != 0:
                s = 1 if d > 0 else -1
                if last_dir[ax] != 0 and s != last_dir[ax]:
                    n["change of direction"] += 1
                last_dir[ax] = s
        px, py = tx, ty
        px_um, py_um = op.x, (op.y if plan.level == 2 else 0)
    for s in lines:
        p = s.split()
        if len(p) < 2:
            continue
        kind = p[1]
        f = {}
        for x in p[2:]:
            if "=" in x:
                k, v = x.split("=", 1)
                f[k] = v
        if kind == "SWITCH" and f.get("name") == "home":
            n["bounce"] += 1
        elif kind == "SLIP":
            n["slip"] += 1
        elif kind == "STOP":
            ph = f.get("phase", "")
            if ph in ("accel", "cruise", "decel"):
                n["stop " + ph] += 1
    return n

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
        elif p[1] == "STEP":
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
                     timings(run) if name != "silent" else (0, 0), numbers)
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
        print("mutant, share caught, checks (share), longest answer us, most steps")
        for name in MUTANTS[level]:
            sets = [g[name][0] for g in got]
            share = sum(bool(s) for s in sets) / runs
            caught_all += share == 1
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print(f"  {name:34s} {share:.3f}  " + " ".join(
                c if v == 1 else f"{c}({v:.3f})" for c, v in counts.items() if v)
                  + f"  [{max(g[name][2][0] for g in got)}, {max(g[name][2][1] for g in got)}]")
        alt_all = 0
        print("alternative, pass share, longest answer us, steps least..most")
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
            print(f"  {name:34s} " + ", ".join(
                f"{k} {min(g[name][1][k] for g in got)}" for k in got[0][name][1]))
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
