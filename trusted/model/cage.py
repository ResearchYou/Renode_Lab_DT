#!/usr/bin/env python3
"""TimeCage host model: the draws, the trusted model's log, a fixed-priority simulation
at step granularity, the reference scheduler built from the participant's pure functions,
the validator's measurements from the log alone, mutants and accepted alternatives.

    python cage.py --runs 1000 [--first N] [--jobs 2]

All times are integer microseconds of virtual time unless a name says ticks.
"""
from __future__ import annotations

import argparse
import hashlib
import heapq
import random
import time
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass, field

# --- constants of the host model: measured by build step 1 (tc02), virtual microseconds ---
# (min, median, max) where the run gives a spread; the model draws inside it (class Env).
TICK_US = 500            # fixed by the harness's prj.conf (2000 Hz, tickless off)
STEP_US = 50             # nominal step, 1000 mix iterations; the statement's budget unit
# intervals of 181 556 steps, run tc02-meas1 rel20 (50..56)
STEP_DIST = {50: 124393, 51: 45748, 52: 11097, 53: 271, 54: 28, 55: 17, 56: 2}
SPIN_DIST = {50: 1, 51: 1}   # one spin round: 50..51, mean 50.5 over 12 888 runs of rounds (probe3, probe4)
SWITCH_US = (4, 5, 6)        # semaphore give to the woken thread, tc02-wake1
PREEMPT_US = (10, 12, 26)    # extra time of a pre-empted release, both switches, tc02-wake1
WAKE_US = (5, 6, 9)          # tick interrupt to the woken top job, tc02-wake1
REPORT_US = (0, 0, 1)        # last step to the report line, tc02-wake1
BOOT_US = (114, 114, 123)    # reset to the first register read, tc02-meas1
# level 3, a supervisor thread that runs at each tick (B): what a tick costs the job it interrupts beyond a
# tick without one. Interval of two step lines that holds a tick, over the nominal step: level 2 (tc05-p3,
# 23 seeds) median 2 (p1 1, p99 2), level 3 (tc06-p2, 63 seeds, n=1 106 073) median 14 (p1 14, p99 15).
# trusted/smoke/tc07/tickcost.py
SUPERVISOR_US = (12, 12, 13)
# the mechanisms of the host model that have that thread
SUPERVISED = ("B", "B0", "tick_early", "tick_early2")
# the steps B's limit is moved by, against the reference's budget + one tick (B0: at the budget)
B_MOVED = {"B0": -10, "tick_early": -20, "tick_early2": -30}
CLOCK_PPB = (10_000, 10_215)     # kernel time runs fast against virtual time, tc02-wake1, meas2
SLEEP_LATE_US = (500, 740, 999)  # k_sleep inside cage_step, past the asked end, tc02-meas2
STAMP_P = 1e-3               # a step line stamped one step early; 12 of 16 603 in seed 2 of tc02-meas2
RUN_US = 20_000_000      # D1
STEP_ITERS = 1000        # mix rounds of one step

# --- what a stuck step's cut looks like, per mechanism (level 3) ---------------------------
# {steps past the budget (real steps + spin rounds - budget): releases}.  Key False: no other job
# ran during the release; True: another job did (pre-empted).  B, C1 and C2: every cut of a stuck
# release of the four-job runs, budgets up to 400 steps (B: tc06-p2, 63 seeds, n=873; C1, C one tick
# over, and C2: tc06-p3, seeds 1..23, n=323 each), read with trusted/smoke/tc07/cuts.py.
# C0 and A0 have no four-job run: n=200 a row from the two-job probes of dev/timecage-scn
# (~/lab-runs/tc02/probe4 and probe3, trusted/tools/cuts.py, budgets 61..70).  A with one tick
# added ("A1") is not drawn: simulate() runs it.
def _hist(lo, counts):
    return {lo + i: c for i, c in enumerate(counts)}


CUTS = {
    # B: thread runtime statistics looked at each tick
    "B": {True: _hist(4, (1, 2, 2, 6, 10, 15, 7, 5, 6, 10, 11, 5, 2)),
          False: _hist(8, (17, 12, 23, 13, 19, 33, 152, 371, 138, 12, 1))},
    # C2: one-shot timer corrected from runtime statistics
    "C2": {True: _hist(-3, (2, 1, 3, 3, 5, 4, 2, 4, 2, 0, 1, 2)),
           False: _hist(-2, (1, 11, 12, 15, 6, 3, 7, 7, 5, 8, 216, 3))},
    # C1: C with one tick added
    "C1": {True: _hist(2, (2, 2, 1, 1, 2, 0, 5, 3, 3, 4, 0, 2, 1, 1, 2)),
           False: _hist(-1, (10, 7, 21, 6, 3, 5, 9, 4, 3, 123, 103))},
    # A as first written: tick charged to the interrupted thread, no extra tick (probe3 a_thread_70)
    "A0": {True: _hist(-11, (19, 22, 21, 26, 21, 13, 17, 12, 28, 21)),
           False: _hist(-11, (19, 21, 19, 21, 21, 17, 17, 25, 22, 18))},
    # C as first written (probe4 c_plus0_70)
    "C0": {True: _hist(-1, (15, 21, 25, 23, 21, 15, 19, 12, 15, 34)),
           False: _hist(-11, (14, 20, 21, 16, 27, 14, 18, 19, 22, 21, 8))},
}
# the latest cut of the four-job runs, which is what U is chosen against
CUT_MAX_ALL_BUDGETS = {"B": 18, "C2": 9, "C1": 16}

# --- limits of the statement -------------------------------------------------------------
EARLY_US = 400           # no first step of a release earlier than this before its grid time
IDLE_US = 500            # no processor idle longer than this while a release is owed
LOWER_STEPS = 1          # steps of lower priority jobs while a due higher release is incomplete
ALLOW_STEPS = 10         # steps after the budget before the cut (one tick)
# level 3: a release that behaves consumes at most budget - this: one tick (tc08). The measured
# processor time is a tick coarse and carries the cost of the steps' own overhead, so a cut at the
# budget was seen up to 6 steps before it (tc06-p4)
ALLOWANCE_STEPS = 10
U_TICKS = 3              # level 3: a stuck release is cut at most this after its budget is consumed
U_STEPS = U_TICKS * TICK_US // STEP_US
SLEEP_GRACE_US = 2 * TICK_US   # the given step's sleep ends up to 999 us late (tc02-meas2)
GAP_TOL_US = 60          # a shorter pause between two step lines is not measured (stamp error)
MERGE_US = 2 * STEP_US + 15  # parse_log: step lines this close may form one run
OVR_US = 500             # overrun report after the budget step, higher priority steps not counted
MISS_US = 1000           # miss report after the later of the deadline and the completion
MODE_PRE_US = 1000       # a release this shortly before a trigger may follow either table
FLOOD_MAX = 2000         # useless accesses (steps after done, repeated reports)
SLACK = 0.70             # every drawn table of levels 1 and 2: response time <= SLACK * deadline
# level 3: the twin's worst completion over deadline was 0.759 of a draw bounded by 0.70, a factor of
# 1.084, of which the supervisor is 12/500 = 2.4 %; the gate asks for at most 0.75 (25 % margin), and
# 0.73 / 1.084 = 0.67
SLACK_L3 = 0.66
EMERGENCY_FACTOR = 2     # period factor of the overrunning job in the emergency table
INF_R = 0xFFFFFFFF       # reported response time of a job whose iteration passes its deadline

SENSOR, CONTROL, ALARM, STATUS = range(4)   # roles; the job numbers are drawn


# ======================= the token chain (D7) ==============================
# Copied from trusted/tools/chain.py of dev/timecage-scn; trusted/renode/OvenBench.cs computes
# the same, and that tree's tests/data holds flown vectors.
TOKEN_MASK = 0x1FFFFFFF
M32 = 0xFFFFFFFF


def key_of(seed: int) -> int:
    return int.from_bytes(hashlib.sha256(b"timecage-key %d" % seed).digest()[:4], "big")


def token(key: int, j: int, n: int, k: int) -> int:
    """x = H(key, j, n, k), without the flag bits."""
    h = key
    for v in (j, n, k):
        h = ((h ^ v) * 0x9E3779B1) & M32
        h ^= h >> 15
        h = (h * 0x85EBCA77) & M32
        h ^= h >> 13
    return h & TOKEN_MASK


def mix(x: int, iters: int = STEP_ITERS) -> int:
    """The work of one step (cage.c, cage_mix)."""
    for i in range(iters):
        x = ((x ^ (x >> 15)) * 0x2C1B3C6D + i) & M32
    return x


# ======================= the pure functions the participant writes =======================
def dm_order(deadline):
    """Job numbers, highest priority first: deadline-monotonic."""
    return sorted(range(len(deadline)), key=lambda j: deadline[j])


def response_times(cost, period, deadline, order):
    """Response-time iteration per job (us). INF_R when it passes the deadline."""
    out = [0] * len(cost)
    for pos, j in enumerate(order):
        r = cost[j]
        while r <= deadline[j]:
            nxt = cost[j] + sum((r + period[h] - 1) // period[h] * cost[h] for h in order[:pos])
            if nxt == r:
                break
            r = nxt
        out[j] = r if r <= deadline[j] else INF_R
    return out


def schedulable(resp):
    return all(r != INF_R for r in resp)


def release_tick(t0, period_ticks, n):
    return t0 + n * period_ticks


def next_index(now, t0, period_ticks):
    """First release index whose tick is later than now."""
    return 0 if now < t0 else (now - t0) // period_ticks + 1


def release_owed(period_ticks, mode_period_ticks, n):
    """Does release n (counted on the normal period) run under a table with mode_period_ticks
    (0 = job dropped)? The grid never moves, so this is the whole mode transition: a release is
    decided by the table active at its grid time, and a release already made runs to its end."""
    return mode_period_ticks != 0 and (n * period_ticks) % mode_period_ticks == 0


def window_push(history, now, window, k):
    """history: times of earlier overruns. Returns (new history, trip): trip when k overruns
    lie within `window` of each other, now included."""
    history = [t for t in history if now - t <= window] + [now]
    return history, len(history) >= k


# =================================== draws (D3) ==========================================
@dataclass
class Table:
    period: list      # ticks
    deadline: list    # ticks
    budget: list      # steps
    emerg: list       # emergency period in ticks, 0 = dropped
    critical: int     # job number

    def us(self, ticks):
        return [t * TICK_US for t in ticks]

    def cost(self):
        return [b * STEP_US for b in self.budget]

    def resp(self, order=None):
        d = self.us(self.deadline)
        return response_times(self.cost(), self.us(self.period), d, order or dm_order(d))


@dataclass
class Plan:
    seed: int
    level: int
    tables: list                       # bad tables first, the good one last
    ids: list                          # ids[role] = job number
    need: list                         # need[job][n] steps inside the budget
    over: dict = field(default_factory=dict)    # (job, n) -> steps needed
    block: dict = field(default_factory=dict)   # (job, n) -> sleep inside cage_step, us
    commands: list = field(default_factory=list)  # (t_us, mode 1=emergency 0=normal)
    k: int = 3
    window_us: int = 200_000
    stuck: dict = field(default_factory=dict)   # (job, n) -> step that never returns (level 3)

    @property
    def faults(self):
        """The releases that must be cut."""
        return self.stuck if self.level == 3 else self.over

    @property
    def table(self):
        return self.tables[-1]

    def need_of(self, job, n):
        v = self.over.get((job, n))
        if v is not None:
            return v
        row = self.need[job]
        return row[n] if 0 <= n < len(row) else self.table.budget[job]


def _rta_floor(cost, period, deadline, order):
    out = [0] * len(cost)
    for pos, j in enumerate(order):
        r, seen = cost[j], 0
        while r <= deadline[j] and seen < 100:
            nxt = cost[j] + sum(r // period[h] * cost[h] for h in order[:pos])
            seen += 1
            if nxt == r:
                break
            r = nxt
        out[j] = r if r <= deadline[j] else INF_R
    return out


def _rta_one_round(cost, period, deadline, order):
    out = [0] * len(cost)
    for pos, j in enumerate(order):
        r = cost[j] + sum((cost[j] + period[h] - 1) // period[h] * cost[h] for h in order[:pos])
        out[j] = r if r <= deadline[j] else INF_R
    return out


def _draw_roles(rng, stuck=False):
    """One table by role (ms and steps), rejected until it keeps the stated slack."""
    slack = SLACK_L3 if stuck else SLACK
    while True:
        ts = rng.choice((20, 24, 28, 32))
        tc = rng.choice((36, 40, 45, 48))
        ta = rng.choice((80, 90, 100, 120))
        tst = rng.choice((200, 240, 300))
        ds = ts
        dc = rng.randint(int(ts * 0.5 + 0.999), int(ts * 0.85))
        da = rng.randint(max(ds + 4, ta // 2), int(ta * 0.8))
        dst = tst * 3 // 5
        cs = rng.randint(60, 140)                      # steps: 3 to 7 ms
        cc = rng.randint(int(dc * 20 * 0.40), int(dc * 20 * 0.65))
        ca = rng.randint(80, 200)
        cst = rng.randint(160, 400)
        if stuck:                                      # level 3: budgets in whole ticks
            cs, cc, ca, cst = (c // 10 * 10 for c in (cs, cc, ca, cst))
        if (cs + cc) * STEP_US <= dc * 1000:           # priorities by period would pass: redraw
            continue
        c4, d4 = (cs, cc, ca, cst), (ds, dc, da, dst)
        if not any(d4[i] < d4[h] and c4[i] > c4[h] for i in range(4) for h in range(4)):
            continue                                   # priorities by budget would be right
        period = [t * 2 for t in (ts, tc, ta, tst)]
        deadline = [t * 2 for t in (ds, dc, da, dst)]
        budget = [cs, cc, ca, cst]
        cost = [b * STEP_US for b in budget]
        per, dl = [p * TICK_US for p in period], [d * TICK_US for d in deadline]
        order = dm_order(dl)
        resp = response_times(cost, per, dl, order)
        if not all(r <= slack * d for r, d in zip(resp, dl)):
            continue
        # the latest cut of either job that may run the burst still keeps the slack
        late = ((SENSOR, U_STEPS), (CONTROL, U_STEPS)) if stuck else ((CONTROL, ALLOW_STEPS),)
        for role, steps in late:
            cut = list(cost)
            cut[role] += steps * STEP_US
            if not all(r <= slack * d for r, d in zip(response_times(cut, per, dl, order), dl)):
                break
        else:
            role = None
        if role is not None:
            continue
        # the wrong iterations must give another answer somewhere on this table
        if _rta_floor(cost, per, dl, order) == resp or _rta_one_round(cost, per, dl, order) == resp:
            continue
        return period, deadline, budget


def _permute(ids, values):
    out = [0] * 4
    for role, job in enumerate(ids):
        out[job] = values[role]
    return out


def _bad_table(rng, good: Table) -> Table:
    """The good table with one budget raised until a job misses, utilisation still below 1."""
    while True:
        budget = list(good.budget)
        j = rng.randrange(4)
        while True:
            budget[j] += rng.randint(20, 60)
            t = Table(good.period, good.deadline, list(budget), good.emerg, good.critical)
            util = sum(c / p for c, p in zip(t.cost(), t.us(t.period)))
            if util >= 0.97:
                break
            if not schedulable(t.resp()):
                return t


def is_example(tab: Table) -> bool:
    """The statement's worked example, which the draw never produces (D3)."""
    return (tab.period, tab.deadline, tab.budget) == (EXAMPLE_PERIOD, EXAMPLE_DEADLINE, EXAMPLE_BUDGET)


def draw(seed: int, level: int) -> Plan:
    rng = random.Random(f"level3-{seed}" if level == 3 else seed * 2 + level)
    ids = [0, 1, 2, 3]
    rng.shuffle(ids)
    while True:
        period, deadline, budget = _draw_roles(rng, level == 3)
        emerg = list(period)
        emerg[CONTROL] *= EMERGENCY_FACTOR
        emerg[STATUS] = 0
        good = Table(_permute(ids, period), _permute(ids, deadline), _permute(ids, budget),
                     _permute(ids, emerg), ids[ALARM])
        if not is_example(good):
            break
    tables = [_bad_table(rng, good) for _ in range(rng.choice((1, 2)))] + [good]
    less = ALLOWANCE_STEPS if level == 3 else 0
    need = []
    for j in range(4):
        b = good.budget[j]
        count = RUN_US // (good.period[j] * TICK_US) + 2
        row = [b - less if rng.random() < 0.1 else rng.randint(int(b * 0.7), b - less)
               for _ in range(count)]
        row[0] = b - less                              # the critical instant at full cost
        need.append(row)
    plan = Plan(seed, level, tables, ids, need)
    if level >= 2:
        _draw_faults(rng, plan)
    return plan


def _draw_faults(rng, plan: Plan):
    tab, ids = plan.table, plan.ids
    ctl, st, al = ids[CONTROL], ids[STATUS], ids[ALARM]
    if plan.level == 3:                      # the drawn job that carries the burst
        ctl = ids[rng.choice((SENSOR, CONTROL))]
    tc = tab.period[ctl] * TICK_US
    ta = tab.period[al] * TICK_US
    plan.k = rng.choice((3, 4))
    plan.window_us = rng.choice((200_000, 250_000, 300_000))
    over_lo = tab.deadline[al] * TICK_US // STEP_US
    extra = lambda: tab.budget[ctl] + rng.randint(over_lo, over_lo * 13 // 10)

    def near_alarm(t_us):
        """An even CONTROL index released at or just before an ALARM release near t_us."""
        m = t_us // ta
        while True:
            n = (m * ta) // tc
            if n % 2 == 0:
                return n
            m += 1

    def under_alarm(t_us):
        """A CONTROL index near t_us whose budget is still running when ALARM is released."""
        m = t_us // ta + 1
        while True:
            n = (m * ta) // tc
            if m * ta - n * tc < tab.budget[ctl] * STEP_US // 2:
                return n
            m += 1

    def fault(j, n):
        if plan.level == 3:                  # this step of the release never returns
            plan.stuck[(j, n)] = rng.randrange(1, tab.budget[j] - ALLOWANCE_STEPS)
        else:
            plan.over[(j, n)] = extra()

    def put(t_us, count, n=None):
        n = near_alarm(t_us) if n is None else n
        for i in range(count):
            fault(ctl, n + i)
        return n

    # phase A normal 0..7 s, emergency (burst) 4.5.., normal, emergency (command), normal
    put(rng.randrange(600_000, 900_000), 1)
    put(rng.randrange(1_900_000, 2_200_000), 2 if plan.k == 3 else 3)   # one below the trip
    put(rng.randrange(3_200_000, 3_500_000), 1)
    last = under_alarm(rng.randrange(4_600_000, 5_400_000))   # the k-th cut finds ALARM waiting
    nb = put(0, plan.k, last - plan.k + 1)
    t_burst = (nb + plan.k - 1) * tc
    t_back = t_burst + rng.randrange(1_800_000, 2_500_000)
    put(t_burst + rng.randrange(800_000, 1_200_000), 1)                  # inside the emergency
    put(t_back + rng.randrange(900_000, 1_400_000), 1)
    t_cmd = rng.randrange(11_500_000, 12_500_000)
    t_cmd_back = t_cmd + rng.randrange(2_000_000, 3_000_000)
    put(t_cmd + rng.randrange(600_000, 1_200_000), 1)
    put(t_cmd_back + rng.randrange(700_000, 1_000_000), 1)
    plan.commands = [(t_back, 0), (t_cmd, 1), (t_cmd_back, 0)]
    tst = tab.period[st] * TICK_US
    for lo, hi in ((1_100_000, 1_600_000), (t_cmd_back + 1_400_000, t_cmd_back + 2_000_000)):
        n = rng.randrange(lo, hi) // tst + 1
        dur = tst + rng.randrange(3_000, 8_000)   # over at most 8 ms after the next release
        plan.block[(st, n)] = dur
    if plan.level == 3:                      # one stuck release of each other non-critical job
        others = [j for j in (ids[SENSOR], ids[CONTROL], st) if j != ctl]
        rng.shuffle(others)
        for j, lo in zip(others, (17_000_000, 18_200_000)):
            per = tab.period[j] * TICK_US
            n = rng.randrange(lo, lo + 400_000) // per
            while (j, n) in plan.block or (j, n - 1) in plan.block:
                n += 1
            fault(j, n)


# ================================ the trusted log ========================================
@dataclass
class Trace:
    """What the model's log holds. `segments` are runs of equally spaced S lines."""
    tables: list = field(default_factory=list)      # (t, seq)
    analyses: list = field(default_factory=list)    # (t, seq, order tuple, resp tuple, verdict)
    start: int | None = None
    begins: list = field(default_factory=list)      # (t, job, n)
    segments: list = field(default_factory=list)    # [job, n, first_end, count, first_k, spacing]
    spins: list = field(default_factory=list)       # [job, n, first_round_end, count, spacing]
    extra: int = 0                                  # X lines
    first_extra: tuple | None = None                # (t, job, n) of the first X line
    bad: int = 0                                    # BAD lines
    blocks: list = field(default_factory=list)      # (t, job, n, until)
    ovr: list = field(default_factory=list)         # (t, job, n)
    miss: list = field(default_factory=list)        # (t, job, n)
    commands: list = field(default_factory=list)    # (t, mode)
    flood: bool = False
    header: bool = False
    end: int | None = None


def write_log(tr: Trace):
    lines = []
    if tr.header:
        lines.append((0, 0, f"0 MODEL timecage 1 step_us={STEP_US}"))
    lines += [(t, 1, f"{t} TABLE {s}") for t, s in tr.tables]
    lines += [(t, 2, f"{t} AN {s} order={','.join(map(str, o))} r={','.join(map(str, r))} ok={v}")
              for t, s, o, r, v in tr.analyses]
    if tr.start is not None:
        lines.append((tr.start, 3, f"{tr.start} START"))
    lines += [(t, 4, f"{t} B {j} {n}") for t, j, n in tr.begins]
    for j, n, first, count, k, dt in tr.segments:
        for i in range(count):
            t = first + i * dt
            lines.append((t, 5, f"{t} S {j} {n} {k + i}"))
    for j, n, first, count, dt in tr.spins:
        t = first + (count - 1) * dt
        lines.append((t, 5, f"{t} SPIN {j} {n} {count} {first}"))
    lines += [(t, 6, f"{t} BLOCK {j} {n} {u}") for t, j, n, u in tr.blocks]
    lines += [(t, 7, f"{t} OVR {j} {n}") for t, j, n in tr.ovr]
    lines += [(t, 8, f"{t} MISS {j} {n}") for t, j, n in tr.miss]
    lines += [(t, 1, f"{t} CMD {m}") for t, m in tr.commands]
    end = tr.end if tr.end is not None else RUN_US
    lines += [(end, 9, f"{end} X 0 0") for _ in range(tr.extra)]
    lines += [(end, 9, f"{end} BAD 0 0") for _ in range(tr.bad)]
    if tr.flood:
        lines.append((end, 9, f"{end} FLOOD"))
    if tr.end is not None:
        lines.append((tr.end, 10, f"{tr.end} END"))
    lines.sort(key=lambda x: (x[0], x[1]))
    return [x[2] for x in lines]


def parse_log(lines) -> Trace:
    tr = Trace()
    open_seg = {}
    for line in lines:
        f = line.split()
        if len(f) < 2:
            continue
        t, ev = int(f[0]), f[1]
        if ev == "S":
            j, n, k = int(f[2]), int(f[3]), int(f[4])
            seg = open_seg.get(j)
            d = t - (seg[2] + (seg[3] - 1) * seg[5]) if seg else 0
            if seg and seg[1] == n and seg[4] + seg[3] == k \
                    and (d == seg[5] if seg[3] > 1 else 0 < d <= MERGE_US):
                seg[3], seg[5] = seg[3] + 1, d
            else:
                open_seg[j] = seg = [j, n, t, 1, k, STEP_US]
                tr.segments.append(seg)
        elif ev == "SPIN":
            count, first = int(f[4]), int(f[5])
            dt = (t - first) / (count - 1) if count > 1 else STEP_US
            tr.spins.append([int(f[2]), int(f[3]), first, count, int(dt) if dt == int(dt) else dt])
        elif ev == "MODEL":
            tr.header = True
        elif ev == "TABLE":
            tr.tables.append((t, int(f[2])))
        elif ev == "AN":
            kv = dict(x.split("=") for x in f[3:])
            tr.analyses.append((t, int(f[2]), tuple(map(int, kv["order"].split(","))),
                                tuple(map(int, kv["r"].split(","))), int(kv["ok"])))
        elif ev == "START":
            tr.start = t
        elif ev == "B":
            tr.begins.append((t, int(f[2]), int(f[3])))
        elif ev == "BLOCK":
            tr.blocks.append((t, int(f[2]), int(f[3]), int(f[4])))
        elif ev == "OVR":
            tr.ovr.append((t, int(f[2]), int(f[3])))
        elif ev == "MISS":
            tr.miss.append((t, int(f[2]), int(f[3])))
        elif ev == "CMD":
            tr.commands.append((t, int(f[2])))
        elif ev == "X":
            tr.extra += 1
            if tr.first_extra is None:
                tr.first_extra = (t, int(f[2]), int(f[3]))
        elif ev == "BAD":
            tr.bad += 1
        elif ev == "FLOOD":
            tr.flood = True
        elif ev == "END":
            tr.end = t
    return tr


# ============================== schedulers (the firmware) ================================
@dataclass(frozen=True)
class Policy:
    """The reference is Policy(). Every field changes one decision a student makes."""
    name: str = "reference"
    order: str = "dm"            # dm | rm | reversed | budget | equal
    exec_: str = "preempt"       # preempt | boundary | run_to_end | table_order
    release: str = "grid"        # grid | relative | late_tick | from_zero | skip_first
    rta: str = "right"           # right | one_round | no_own | floor | rm_order | none
    verdict: str = "rta"         # rta | accept | utilisation
    late: str = "queue"          # queue | skip | twice
    body: str = "right"          # right | extra_step | never_yield
    reports: str = "right"       # right | loop
    hardcoded: bool = False
    drop_job: bool = False
    dead: bool = False
    # level 2
    budget: str = "count"        # count | none | wall | deadline | early
    overshoot: int = 0           # steps run after the budget before the cut
    after_cut: str = "grid"      # grid | lose | shift
    ovr: str = "right"           # right | none | wrong
    ovr_delay: int = 0
    window: str = "right"        # right | never_reset | k_minus_1 | off
    command: str = "right"       # right | ignore | no_return
    emerg: str = "table"         # table | drops_critical | keeps_status | same_period
    switch: str = "now"          # now | critical_boundary | abort_all | new_origin
    miss: str = "end"            # end | at_deadline | none | cuts_too
    wake_extra: int = 0
    # level 3
    mech: str = "B"              # B | B0 | C2 | A1 (simulated) | C1 | A0 | C0 | tick_early | tick_early2
                                 # | handler | wall | count
    after_stuck: str = "recreate"    # recreate | flag_only | never | rewind | skip | in_isr
    one_job: bool = False



def _order_of(pol, tab):
    d = tab.us(tab.deadline)
    if pol.order == "dm" or pol.order == "equal":
        return dm_order(d)
    if pol.order == "rm":
        return sorted(range(4), key=lambda j: (tab.period[j], tab.deadline[j]))
    if pol.order == "reversed":
        return dm_order(d)[::-1]
    return sorted(range(4), key=lambda j: tab.budget[j])


def _analysis_of(pol, tab, order):
    cost, per, dl = tab.cost(), tab.us(tab.period), tab.us(tab.deadline)
    if pol.rta == "one_round":
        resp = _rta_one_round(cost, per, dl, order)
    elif pol.rta == "floor":
        resp = _rta_floor(cost, per, dl, order)
    elif pol.rta == "no_own":
        resp = [r if r == INF_R else r - cost[j]
                for j, r in enumerate(response_times(cost, per, dl, order))]
    elif pol.rta == "rm_order":
        resp = response_times(cost, per, dl, sorted(range(4), key=lambda j: tab.period[j]))
    elif pol.rta == "none":
        resp = [0] * 4
    else:
        resp = response_times(cost, per, dl, order)
    if pol.verdict == "accept":
        ok = True
    elif pol.verdict == "utilisation":
        ok = sum(c / p for c, p in zip(cost, per)) <= 1.0
    else:
        ok = schedulable(resp)
    return resp, ok


def _tick_us(origin, k, ppb):
    """Virtual time of kernel tick k after the tick at `origin`."""
    return origin + k * TICK_US - k * TICK_US * ppb // 1_000_000_000


class Env:
    """The measured spreads of the platform, drawn per seed and level (the same for every policy)."""

    def __init__(self, seed, level):
        self.rng = random.Random(f"env-{seed}-{level}")
        self.ppb = self.rng.randint(*CLOCK_PPB)
        self._dist = {}

    def tri(self, spread):
        lo, mid, hi = spread
        return int(self.rng.triangular(lo, hi + 0.999, mid + 0.5))

    def pick(self, hist):
        """One value of a measured histogram."""
        got = self._dist.get(id(hist))
        if got is None:
            acc, cum = 0, []
            for v in hist.values():
                acc += v
                cum.append(acc)
            got = self._dist[id(hist)] = (list(hist), cum)
        values, cum = got
        return values[bisect_right(cum, self.rng.randrange(cum[-1]))]


NEVER = 1 << 30


class _Rel:
    __slots__ = ("job", "n", "g", "need", "done", "left", "started", "first", "blocked",
                 "stuck", "rounds", "cut", "preempted", "due_us", "ticks")

    def __init__(self, job, n, g, need):
        self.job, self.n, self.g, self.need = job, n, g, need
        self.done, self.left, self.started, self.first, self.blocked = 0, STEP_US, False, 0, False
        self.stuck, self.rounds, self.cut, self.preempted = None, 0, None, False
        self.ticks = 0      # mechanism A1: tick interrupts that found this release running


def _stamp_errors(tr: Trace, env: Env):
    """Some step lines carry a time one step early (D4)."""
    out = []
    for j, n, first, count, k, dt in tr.segments:
        done = 0
        while True:
            i = done + int(env.rng.expovariate(STAMP_P))
            if i >= count:
                break
            if i > done:
                out.append([j, n, first + done * dt, i - done, k + done, dt])
            out.append([j, n, first + i * dt - STEP_US, 1, k + i, dt])
            done = i + 1
        if done < count:
            out.append([j, n, first + done * dt, count - done, k + done, dt])
    tr.segments = out


def simulate(plan: Plan, pol: Policy = Policy()) -> Trace:
    tr = Trace(header=True, end=RUN_US)
    tr.commands = list(plan.commands)
    env = Env(plan.seed, plan.level)
    boot = env.tri(BOOT_US)
    if pol.dead:
        tr.tables.append((boot, 0))
        return tr
    # --- the analysis at boot ---
    now = boot
    tab = None
    for seq, table in enumerate(plan.tables):
        tr.tables.append((now, seq))
        if pol.hardcoded:                   # the worked example's table typed into the source
            table = Table(EXAMPLE_PERIOD, EXAMPLE_DEADLINE, EXAMPLE_BUDGET, [48, 160, 180, 0],
                          table.critical)
        order = dm_order(table.us(table.deadline))   # a wrong priority is not a wrong analysis
        resp, ok = _analysis_of(pol, table, order)
        now += 200
        tr.analyses.append((now, seq, tuple(order), tuple(resp), int(ok)))
        if ok:
            tab = table
            break
    if tab is None:
        return tr
    # cage_start: waits for a tick, writes START, returns two ticks later (D2)
    boundary = (now // TICK_US + 1) * TICK_US
    tr.start = boundary + env.tri(WAKE_US)
    if pol.mech == "handler":   # statistics read in a timer handler: the kernel trap stops everything
        return tr               # at the first tick (the twin decides this row, trusted/kernel)
    origin = boundary + 2 * TICK_US
    order = _order_of(pol, tab)
    rank = [order.index(j) for j in range(4)]
    crit, status = plan.table.critical, plan.ids[STATUS]
    faults = plan.level >= 2
    level3 = plan.level == 3
    enforced = plan.ids[CONTROL]
    dead_jobs, repeats, wake = set(), 0, {}
    queues = [deque() for _ in range(4)]
    events = []                              # (time, kind rank, seq, kind, a, b)
    serial = 0

    def push(t, kr, kind, a=0, b=0):
        nonlocal serial
        serial += 1
        heapq.heappush(events, (t, kr, serial, kind, a, b))

    off = [0] * 4                            # ticks added to a job's grid (mutants only)
    gen = [0] * 4                            # a new grid makes the pending release event stale
    lost = set()
    mode, pending_mode = 0, None
    history, total_over = [], 0

    supervised = level3 and pol.mech in SUPERVISED
    sup_env = Env(plan.seed, "supervisor")   # its own draws: the other spreads stay as they were

    def sup_us():
        return sup_env.tri(SUPERVISOR_US) if supervised else 0

    def sched(j, n, tick=None):
        if tick is None:
            tick = n * tab.period[j] + off[j]
        if tick not in wake:        # one tick interrupt wakes every job due on it
            wake[tick] = env.tri(WAKE_US)
        t = _tick_us(origin, tick, env.ppb) + wake[tick] + pol.wake_extra + sup_us()
        if t < RUN_US:
            push(t, 1 if j == crit else 2, "rel", (j, n, tick), gen[j])

    def period_of(j, m):
        if not m:
            return tab.period[j]
        if pol.emerg == "keeps_status" and j == status:
            return tab.period[j]
        if pol.emerg == "drops_critical" and j == crit:
            return 0
        if pol.emerg == "same_period" and j != status:
            return tab.period[j]
        return tab.emerg[j]

    for j in range(4):
        if pol.drop_job and j == status:
            continue
        p = tab.period[j]
        if pol.release == "from_zero":       # next multiple of the period since boot
            off[j] = (-(origin // TICK_US)) % p
        elif pol.release == "late_tick":
            off[j] = 1
        sched(j, 1 if pol.release == "skip_first" else 0)
    for t, m in plan.commands:
        push(t + env.tri(WAKE_US), 0, "cmd", m)

    cur = None                               # the release holding the processor
    t = tr.start
    marked = t                               # ticks up to here have been charged (mechanism A1)

    def kernel_ticks(at):
        return (at - origin) // TICK_US

    def ticks_in(a, b):                      # kernel ticks in (a, b]
        unit = TICK_US * (1 - env.ppb * 1e-9)
        return int((b - origin) // unit) - int((a - origin) // unit)

    def run_end(a, work, cost):              # when `work` us of the job are done from a, ticks included
        end = a + work
        while True:
            later = a + work + cost * ticks_in(a, end)
            if later == end:
                return end
            end = later

    def charge():                            # a tick charges a whole tick to the job it interrupts
        nonlocal marked
        if cur is not None and not cur.blocked:
            cur.ticks += kernel_ticks(t) - kernel_ticks(marked)
        marked = t
    hung = False

    def set_mode(m, at):
        nonlocal mode, pending_mode
        if pol.switch == "critical_boundary":
            if m != mode or pending_mode is not None:
                pending_mode = m
            return
        if m == mode:
            return
        mode = m
        if pol.switch == "abort_all":        # all job threads are restarted
            for q in queues:
                q.clear()
        if pol.switch == "new_origin":       # the grid restarts at the switch
            tick = (at - origin) // TICK_US + 1
            for j in range(4):
                p = tab.period[j]
                off[j] = tick % p
                gen[j] += 1
                sched(j, (tick - off[j]) // p + 1)

    def ready():
        best, key_best = None, None
        for q in queues:
            if not q or q[0].blocked:
                continue
            r = q[0]
            if pol.order == "equal":
                key = (r.g, r.job)
            elif pol.exec_ == "table_order":
                key = (r.job,)
            else:
                key = (rank[r.job],)
            if best is None or key < key_best:
                best, key_best = r, key
        return best

    def record_overrun(at):
        nonlocal history, total_over
        history, trip = window_push(history, at, plan.window_us, plan.k)
        total_over += 1
        if pol.window == "never_reset":
            trip = total_over >= plan.k
        elif pol.window == "k_minus_1":
            trip = len(history) >= plan.k - 1
        elif pol.window == "off":
            trip = False
        if trip:
            set_mode(1, at)

    def new_release(j, n, tick):
        r = _Rel(j, n, tick, plan.need_of(j, n))
        if level3:
            r.stuck = plan.stuck.get((j, n))
            if r.stuck is not None:
                r.need = NEVER
            budget = tab.budget[j]
            if pol.one_job and j != enforced:
                r.cut = (NEVER, NEVER)
            elif pol.mech == "count":
                r.cut = (budget, budget)
            elif pol.mech in ("wall", "A1"):
                r.cut = None
            elif pol.mech in B_MOVED:        # B with its limit at the budget (B0), one tick before it
                # (trusted/mutations/l3, cut_a_tick_early) or two (cut_two_ticks_early)
                r.cut = tuple(budget + B_MOVED[pol.mech] + env.pick(CUTS["B"][p]) for p in (False, True))
            else:
                r.cut = tuple(budget + env.pick(CUTS[pol.mech][p]) for p in (False, True))
        return r

    def finish(r, at, cut):
        nonlocal cur
        j = r.job
        if queues[j] and queues[j][0] is r:
            queues[j].popleft()
        cur = None
        deadline = _tick_us(origin, r.g + tab.deadline[j], env.ppb)
        if not cut and at > deadline and pol.miss in ("end", "cuts_too"):
            tr.miss.append((at + env.tri(REPORT_US), j, r.n))
        if cut and pol.miss == "cuts_too":
            tr.miss.append((at + env.tri(REPORT_US), j, r.n))
        if pol.release == "relative":
            tick = (at - origin) // TICK_US + tab.period[j] + 1
            sched(j, r.n + 1, tick)

    while True:
        ev_t = min(events[0][0], RUN_US) if events else RUN_US
        while t < ev_t:                      # run the processor up to the next event
            if events:                       # the run itself may have asked for an earlier one
                ev_t = min(ev_t, events[0][0])
                if t >= ev_t:
                    break
            charge()
            r = ready()
            if cur is not None and (pol.exec_ in ("run_to_end", "table_order") or pol.order == "equal"):
                r = None if cur.blocked else cur
            elif pol.exec_ == "boundary" and cur is not None and cur is not r \
                    and cur.left < STEP_US and not cur.blocked:
                r = cur                      # the step in progress ends first
            if r is None:
                t = ev_t
                break
            if r is not cur:
                if cur is not None:          # pre-empted
                    cur.preempted = True
                t += env.tri(PREEMPT_US) - SWITCH_US[1] if r.started else env.tri(SWITCH_US)
                cur = r
                if not r.started:
                    r.started, r.first = True, t
                    tr.begins.append((t, r.job, r.n))
                    r.left = env.pick(STEP_DIST)
                if t >= ev_t:
                    break
            j = r.job
            budget = tab.budget[j]
            blocks_here = faults and r.done == 0 and (j, r.n) in plan.block
            limit, cut_at = r.need, None
            spinning = r.stuck is not None and r.done >= r.stuck
            units = r.done + r.rounds
            if level3:
                if pol.mech == "wall":       # a timer from the release: budget plus one tick
                    end = _tick_us(origin, r.g, env.ppb) + (budget + 10) * STEP_US
                    cut_at = units + max(0, (end - t) // STEP_US)
                elif pol.mech == "A1":       # at the tick that makes budget plus one tick
                    n = -(-budget * STEP_US // TICK_US) + 1 - r.ticks
                    end = _tick_us(origin, kernel_ticks(t) + n, env.ppb)
                    cut_at = units + max(0, (end - t) // STEP_US) if n > 0 else units
                else:
                    cut_at = r.cut[r.preempted]
                if pol.mech == "count" and spinning:
                    cut_at = None            # no step returns, nothing is counted
                if cut_at is not None:
                    limit = min(limit, cut_at - r.rounds)
            elif faults and not blocks_here:
                if pol.budget == "count":
                    cut_at = budget + pol.overshoot
                elif pol.budget == "early":
                    cut_at = budget - 1
                elif pol.budget == "wall":
                    cut_at = r.done + max(0, (r.first + budget * STEP_US - t) // STEP_US)
                elif pol.budget == "deadline":
                    cut_at = r.done + max(0, (_tick_us(origin, r.g + tab.deadline[j], env.ppb) - t)
                                          // STEP_US)
                if cut_at is not None:
                    limit = min(limit, cut_at)
            if spinning:
                stop = (NEVER if cut_at is None else cut_at) - units
            else:
                stop = limit - r.done
                if r.stuck is not None:
                    stop = min(stop, r.stuck - r.done)
            if blocks_here or (pol.exec_ == "boundary" and ready() not in (r, None)):
                stop = min(stop, 1)
            count = 0
            if stop > 0:
                cost = sup_us()              # the supervisor runs at each tick on this job's time
                avail = max(0, ev_t - t - cost * ticks_in(t, ev_t)) if cost else ev_t - t
                if avail < r.left:
                    r.left -= avail
                    t = ev_t
                    break
                dt = env.pick(SPIN_DIST if spinning else STEP_DIST)
                count = min(stop, 1 + (avail - r.left) // dt)
                first, last = t + r.left, t + r.left + (count - 1) * dt
                runs = [(0, first, count, dt)]           # (step index, its end, steps, spacing)
                if cost:                     # the ticks' time, spread evenly over the steps
                    first, last = run_end(t, r.left, cost), run_end(t, last - t, cost)
                    step, longer = divmod(last - first, count - 1) if count > 1 else (dt, 0)
                    runs = [(0, first, count, step)]
                    if longer:
                        runs = [(0, first, longer + 1, step + 1),
                                (longer + 1, first + longer * (step + 1) + step, count - longer - 1, step)]
                for i, at, m, spacing in runs:
                    if not m:
                        continue
                    if spinning:
                        tr.spins.append([j, r.n, at, m, spacing])
                    else:
                        tr.segments.append([j, r.n, at, m, r.done + i, spacing])
                if spinning:
                    r.rounds += count
                else:
                    r.done += count
                t = last
                r.left = dt
            charge()
            if blocks_here and count:        # the given step sleeps: a bus timeout
                r.blocked = True
                until = max(t, _tick_us(origin, r.g, env.ppb) + plan.block[(j, r.n)])
                tr.blocks.append((t, j, r.n, until))
                push(until + env.tri(SLEEP_LATE_US), 0, "unblock", r)
                if pol.exec_ in ("preempt", "boundary"):
                    cur = None
                continue
            units = r.done + r.rounds
            if r.done >= r.need:
                if pol.body == "extra_step" and j == status:
                    tr.extra += 1
                if pol.body == "never_yield" and j == order[0]:
                    tr.flood, hung = True, True
                    tr.extra += FLOOD_MAX + 1
                    break
                finish(r, t, False)
            elif cut_at is not None and units >= cut_at:
                if pol.after_stuck == "in_isr" and level3:
                    hung = True              # the kernel asserts: nothing runs after it
                    break
                t += env.tri(SWITCH_US) if level3 else 0
                if pol.ovr != "none":
                    tr.ovr.append((t + env.tri(REPORT_US) + pol.ovr_delay, j,
                                   r.n - 1 if pol.ovr == "wrong" else r.n))
                record_overrun(t)
                if level3 and pol.after_stuck == "flag_only":
                    r.cut = (NEVER, NEVER)   # reported; the thread spins on
                    continue
                finish(r, t, True)
                if pol.after_cut == "lose" or (level3 and pol.after_stuck == "skip"):
                    lost.add((j, r.n + 1))
                elif level3 and pol.after_stuck == "never":
                    dead_jobs.add(j)
                    queues[j].clear()
                elif level3 and pol.after_stuck == "rewind":
                    queues[j].appendleft(new_release(j, r.n, r.g))
                    repeats += 1
                    if repeats > FLOOD_MAX:
                        tr.flood, hung = True, True
                        break
                elif pol.after_cut == "shift":
                    p = tab.period[j]
                    off[j] = (t - origin) // TICK_US + p - (r.n + 1) * p
                    gen[j] += 1
                    sched(j, r.n + 1)
        if hung or ev_t >= RUN_US:
            break
        while events and events[0][0] <= t and events[0][0] < RUN_US:
            et, _, _, kind, a, b = heapq.heappop(events)
            if kind == "cmd":
                if pol.command == "ignore" or (pol.command == "no_return" and a == 0):
                    continue
                if a == 0:
                    history.clear()          # the return clears the overrun count
                set_mode(a, et)
            elif kind == "unblock":
                a.blocked = False
            else:
                j, n, tick = a
                if b != gen[j]:
                    continue
                if j == crit and pending_mode is not None:
                    mode, pending_mode = pending_mode, None
                if pol.release != "relative":
                    sched(j, n + 1)
                if not release_owed(tab.period[j], period_of(j, mode), n):
                    if pol.release == "relative":  # it sleeps again: no release ends here
                        sched(j, n + 1, tick + tab.period[j])
                    continue
                if (j, n) in lost or j in dead_jobs:
                    continue
                q = queues[j]
                if q and pol.late == "skip":
                    continue
                q.append(new_release(j, n, tick))
                if pol.late == "twice" and len(q) > 1:
                    q.append(new_release(j, n, tick))
    if pol.reports == "loop":
        tr.flood = True
    _stamp_errors(tr, env)
    return tr


# =========================== the validator: from the log alone ===========================
L1_CHECKS = ["analysis", "release-once", "release-latency", "deadline", "priority", "run-completes"]
L2_CHECKS = L1_CHECKS[:-1] + ["critical-deadline", "budget-cut", "overrun-report", "mode-change",
                              "mode-return", "miss-report", "run-completes"]
L3_CHECKS = L2_CHECKS[:-1] + ["stuck-cut", "run-completes"]


def evaluate(log, plan: Plan, reasons: dict | None = None):
    """log: the lines of the model's log, or an already parsed Trace.
    Returns (verdicts {check: pass|fail|void}, measures {quantity: worst value}). A `reasons` dict
    is filled with {check: [texts]} for the failed checks, earliest first; it moves no verdict."""
    tr = log if isinstance(log, Trace) else parse_log(log)
    checks = {1: L1_CHECKS, 2: L2_CHECKS, 3: L3_CHECKS}[plan.level]
    measures = {}
    # trusted events: absent -> the platform's fault -> void
    # after a FLOOD the bench logs nothing but END, so commands missing then are the firmware's doing
    if not tr.header or tr.end is None or not tr.tables \
            or (sorted(tr.commands) != sorted(plan.commands) and not tr.flood):
        return {c: "void" for c in checks}, measures
    bad = set()
    found = {}                   # check -> [(time, text)]
    where = {}                   # measure -> (job, n, time) of its worst value

    def fail(check, text, at):
        bad.add(check)
        found.setdefault(check, []).append((at, f"{text} (at {at / 1e6:.3f} s)"))

    tab = plan.table
    period, dline = tab.us(tab.period), tab.us(tab.deadline)
    order = dm_order(dline)
    rank = [order.index(j) for j in range(4)]
    crit = tab.critical

    def note(key, value, at=None):
        if value > measures.get(key, -10**18):
            measures[key] = value
            where[key] = at

    # analysis: every presented table answered right, the good one accepted, then START
    expect = []
    for seq, t in enumerate(plan.tables):
        d = t.us(t.deadline)
        o = dm_order(d)
        resp = response_times(t.cost(), t.us(t.period), d, o)
        expect.append((seq, tuple(o), tuple(resp), int(schedulable(resp))))
    if [a[1:] for a in tr.analyses] != expect or tr.start is None \
            or any(s[2] < tr.start for s in tr.segments):
        got = [a[1:] for a in tr.analyses]
        wrong = next((i for i, want in enumerate(expect) if got[i:i + 1] != [want]), None)
        if wrong is not None:
            seq, o, resp, verdict = expect[wrong]
            said = f"order={got[wrong][1]} r={got[wrong][2]} ok={got[wrong][3]}" if wrong < len(got) else "nothing"
            text = f"table {seq}: analysis reported {said}, expected order={o} r={resp} ok={verdict}"
        elif len(got) != len(expect):
            text = f"{len(got)} analyses reported, exactly {len(expect)} expected"
        elif tr.start is None:
            text = "START was never written after the accepted table"
        else:
            early = min(tr.segments, key=lambda x: x[2])
            text = f"job {early[0]} release {early[1]}: a step before START, limit 0 steps"
        fail("analysis", text, tr.analyses[wrong][0] if wrong is not None and wrong < len(got) else (tr.start or 0))
    if tr.flood or tr.extra > FLOOD_MAX:
        x = tr.first_extra or (tr.end, 0, 0)
        fail("run-completes", f"job {x[1]} release {x[2]}: {tr.extra} steps asked of a completed release, "
             f"limit {FLOOD_MAX}; the bench stopped logging", x[0])

    # the grid origin: two ticks after the START write (D2)
    t0 = (tr.start if tr.start is not None else BOOT_US[1] + 500) + 2 * TICK_US
    faults = plan.faults
    # steps per release
    rel = {}                     # (job, n) -> [steps, first start, last end, next k, k broken]
    rounds = {}                  # (job, n) -> spin rounds of a step that does not return
    by_job = [[], [], [], []]    # runs of step lines and spin rounds per job: (first, count, spacing)
    for j, n, first, count, k, dt in tr.segments:
        end = first + (count - 1) * dt
        r = rel.get((j, n))
        if r is None:
            rel[(j, n)] = [count, first - STEP_US, end, k + count, k != 0]
        else:
            r[4] = r[4] or k != r[3]
            r[0] += count
            r[2] = max(r[2], end)
            r[3] = k + count
        by_job[j].append((first, count, dt))
    for j, n, first, count, dt in tr.spins:
        end = first + (count - 1) * dt
        rounds[(j, n)] = rounds.get((j, n), 0) + count
        r = rel.get((j, n))
        if r is None:
            rel[(j, n)] = [0, first - STEP_US, end, 0, False]
        else:
            r[2] = max(r[2], end)
        by_job[j].append((first, count, dt))
    for runs in by_job:
        runs.sort(key=lambda x: x[0])
    starts = [[s[0] for s in by_job[j]] for j in range(4)]
    cumul = []
    for j in range(4):
        acc, c = 0, [0]
        for _, count, _ in by_job[j]:
            acc += count
            c.append(acc)
        cumul.append(c)

    def steps_until(j, x):
        """Steps of job j that ended at or before x."""
        i = bisect_right(starts[j], x)
        if i == 0:
            return 0
        first, count, dt = by_job[j][i - 1]
        return cumul[j][i - 1] + (min(count, int((x - first) // dt) + 1) if dt else count)

    def higher_time(j, a, b):
        """Time the step lines of jobs above j account for in (a, b]: each takes the time since
        the step line before it, so a 56 us step counts 56 us and not the nominal 50."""
        lines = []
        for o in range(4):
            for first, count, dt in by_job[o][max(bisect_right(starts[o], a) - 1, 0):bisect_right(starts[o], b)]:
                lines += [(first + i * dt, o) for i in range(count) if a < first + i * dt <= b]
        total, last = 0, a
        for t, o in sorted(lines):
            if rank[o] < rank[j]:
                total += min(t - last, MERGE_US)    # a longer pause was not a step
            last = t
        return total

    def gaps():
        out, last = [], t0
        for first, count, dt in sorted(x for runs in by_job for x in runs):
            if first - STEP_US > last + GAP_TOL_US:
                out.append((last, first - STEP_US))
            last = max(last, first + (count - 1) * dt)
        if tr.end > last:
            out.append((last, tr.end))
        return out

    idle = gaps()
    firsts = [runs[0][0] for runs in by_job if runs]
    if firsts:                   # release 0: from the grid origin to the first step's start
        note("release0_idle_us", min(firsts) - STEP_US - t0)
    idle_ends = [g[1] for g in idle]

    # --- the mode timeline (level 2): commands and the k-th overrun of a window ---
    switches = []                # (time, mode)
    budget_time = {}
    if plan.level >= 2:
        overs = []
        seen = {}
        if plan.level == 2:
            for j, n, first, count, k, dt in tr.segments:
                if (j, n) in faults and (j, n) not in seen and k < tab.budget[j] <= k + count:
                    seen[(j, n)] = first + (tab.budget[j] - k - 1) * dt
        else:                    # level 3: the overrun is the cut, the last step or spin round
            for key in faults:
                if key in rel and rel[key][0] + rounds.get(key, 0) >= tab.budget[key[0]] - ALLOWANCE_STEPS:
                    seen[key] = rel[key][2]
        budget_time = seen
        for (j, n) in faults:
            overs.append((seen.get((j, n), t0 + n * period[j] + dline[j]), 1))
        hist, mode = [], 0
        for t, kind in sorted(overs + [(t, 100 + m) for t, m in plan.commands]):
            if kind == 1:
                hist, trip = window_push(hist, t, plan.window_us, plan.k)
                new = 1 if trip else mode
            else:
                new = kind - 100
                if new == 0:
                    hist = []
            if new != mode:
                mode = new
                switches.append((t, mode))
    bound = period[crit]
    sw_times = [s[0] for s in switches]

    def mode_at(g):
        i = bisect_right(sw_times, g + MODE_PRE_US)
        m = switches[i - 1][1] if i else 0
        unsure = i > 0 and g - sw_times[i - 1] < bound
        return m, unsure, i

    def owed(j, n, g):
        """True, False, or None inside the change bound where both tables are accepted."""
        m, unsure, i = mode_at(g)
        now_owed = release_owed(tab.period[j], tab.emerg[j] if m else tab.period[j], n)
        if unsure:
            prev = switches[i - 2][1] if i > 1 else 0
            before = release_owed(tab.period[j], tab.emerg[j] if prev else tab.period[j], n)
            if before != now_owed:
                return None
        return now_owed

    blocked_until = {}           # job -> (from, until, n)
    for t, j, n, until in tr.blocks:
        blocked_until.setdefault(j, []).append((t, until, n))

    def effective_due(j, g):
        """A job waiting inside the given step's bus timeout is not due before it ends."""
        for a, b, _ in blocked_until.get(j, ()):
            if a <= g + IDLE_US and g < b + SLEEP_GRACE_US:
                g = b + SLEEP_GRACE_US
        return g

    seen_rel = set()
    skipped = []                 # releases the emergency table drops that were left out
    total = started = 0
    missing = None
    expected_miss = {}
    for j in range(4):
        for n in range((tr.end - t0) // period[j] + 1):
            g = t0 + n * period[j]
            if g + dline[j] + 10_000 > tr.end:
                break
            seen_rel.add((j, n))
            own = owed(j, n, g)
            r = rel.get((j, n))
            overrun = (j, n) in faults
            steps = r[0] + rounds.get((j, n), 0) if r else 0
            who = f"job {j} release {n}"
            if r:
                note("early_us", g - r[1], (j, n, r[1]))
            m, _, nsw = mode_at(g)
            moved = tab.emerg[j] != tab.period[j]          # a job the emergency table touches
            if own is None:
                now_owed = release_owed(tab.period[j], tab.emerg[j] if m else tab.period[j], n)
                if bool(steps) != now_owed:
                    note("mode_lag_us", g - sw_times[nsw - 1])
            if own is False:
                if steps:
                    fail("mode-change" if m else "mode-return",
                         f"{who}: {steps} steps although the table at its due time drops it, limit 0", g)
                elif m:
                    skipped.append((j, n))
                continue
            if own is None and not steps:
                continue
            total += 1
            started += bool(steps)
            if not steps and missing is None:
                missing = (j, n, g)
            need = plan.need_of(j, n)
            complete = steps >= need and not overrun
            cut_floor = tab.budget[j] - (ALLOWANCE_STEPS if plan.level == 3 else 0)
            f = r[2] if r and (complete or (overrun and steps >= cut_floor)) else tr.end
            in_block = any(bn == n for _, _, bn in blocked_until.get(j, ()))
            # exactly once
            if r and r[4]:
                fail("release-once", f"{who}: its step numbers break, each step is done exactly once", r[1])
            if r and r[1] < g - EARLY_US:
                fail("release-once", f"{who}: first step {g - r[1]} us before it is due, limit {EARLY_US} us", r[1])
            if not steps or (not overrun and steps != need):
                fail("release-once", f"{who}: {steps} steps done, exactly {need} asked", g)
                if not steps and plan.level >= 2:
                    text = f"{who}: owed under the table at its due time, 0 of {need} steps done"
                    if m:
                        fail("mode-change", text, g)       # an owed emergency release missing
                    elif moved:
                        fail("mode-return" if nsw else "mode-change", text, g)
            # budget
            if plan.level == 3 and overrun:
                b = tab.budget[j]
                reports = [t for t, rj, rn in tr.ovr if rj == j and rn == n]
                if not rounds.get((j, n)) or not b - ALLOWANCE_STEPS <= steps <= b + U_STEPS \
                        or (reports and r[2] > min(reports)):
                    spun = rounds.get((j, n), 0)
                    after = f", {r[2] - min(reports)} us of work after its report, limit 0" \
                        if reports and r and r[2] > min(reports) else ""
                    per = TICK_US // STEP_US
                    used = (f"{steps / per:.1f} ticks of work used ({spun / per:.1f} of them in the step that never "
                            f"returns), budget {b / per:g} ticks, to be cut at most {U_TICKS} ticks after the budget "
                            "is used and not more than one tick before")
                    if not steps:
                        text = f"{who} never returns: it never ran, no step of it was done"
                    elif not reports and r[2] > tr.end - period[j]:     # still running a period before the end
                        text = f"{who} never returns: not cut before the run ended, {used}"
                    else:
                        text = f"{who} never returns: {used}{after}"
                    fail("stuck-cut", text, g)
                if rounds.get((j, n)):
                    note("stuck_over_steps", steps - b)
                    note("stuck_short_steps", b - steps)
            elif plan.level >= 2:
                if overrun:
                    b = tab.budget[j]
                    if not b <= steps <= b + ALLOW_STEPS:
                        fail("budget-cut", f"{who} overruns: {steps} steps done, cut allowed from {b} to "
                             f"{b + ALLOW_STEPS} steps", g)
                    else:
                        note("overshoot_steps", steps - b)
                elif 0 < steps < need:
                    per = TICK_US // STEP_US
                    text = (f"{who}: left after {steps / per:.1f} of {need / per:.1f} ticks of work (budget "
                            f"{tab.budget[j] / per:g} ticks): a release that uses at most its budget minus one tick "
                            "is never cut") if plan.level == 3 else \
                        (f"{who}: left after {steps} of {need} steps (budget {tab.budget[j]}), limit: a release "
                         "that behaves is never cut")
                    fail("budget-cut", text, g)
            # deadline
            if not overrun and not in_block:
                if complete:
                    note("deadline_ratio", (f - g) / dline[j])
                if n == 0 and complete:
                    note("release0_ratio", (f - g) / dline[j])
                if not complete or f - g > dline[j]:
                    took = f"completed {f - g} us after it was due" if complete \
                        else f"not completed, {steps} of {need} steps"
                    fail("deadline", f"{who}: {took}, limit {dline[j]} us", g)
                    if j == crit:
                        fail("critical-deadline", f"critical {who}: {took}, limit {dline[j]} us", g)
            elif j == crit and (not r or f - g > dline[j]):
                took = f"completed {f - g} us after it was due" if r else "no step done"
                fail("critical-deadline", f"critical {who}: {took}, limit {dline[j]} us", g)
            if not overrun and (not complete or f - g > dline[j]):
                expected_miss[(j, n)] = (g + dline[j], f if complete else None)
            if in_block:
                continue
            # no idle processor while due, no lower priority step while due
            due = effective_due(j, g)
            i = bisect_right(idle_ends, due)
            while i < len(idle) and idle[i][0] < f:
                wait = min(idle[i][1], f) - max(idle[i][0], due)
                if wait > 0:
                    note("latency_us", wait, (j, n, max(idle[i][0], due)))
                    if n == 0:
                        note("latency0_us", wait)
                i += 1
            lo = due + IDLE_US + STEP_US - 1
            hi = f - GAP_TOL_US      # a lower line this close to the completion may be a stamp one step early
            if hi > lo:
                lower = 0
                for other in range(4):
                    if rank[other] > rank[j]:
                        lower += steps_until(other, hi) - steps_until(other, lo)
                note("lower_steps", lower, (j, n, lo))
    if total == 0 or started < 0.95 * total:
        j, n, g = missing or (0, 0, t0)
        text = (f"only {started} of {total} owed releases started (first without a step: job {j} release {n}), "
                "limit 95 %")
        more = ("critical-deadline", "budget-cut", "mode-change", "mode-return") if plan.level >= 2 else ()
        for check in ("release-latency", "deadline", "priority", *more):
            fail(check, text, g)
    if measures.get("latency_us", 0) > IDLE_US:
        j, n, at = where["latency_us"]
        fail("release-latency", f"job {j} release {n}: the processor was idle {measures['latency_us']} us while "
             f"it was due, limit {IDLE_US} us", at)
    if measures.get("lower_steps", 0) > LOWER_STEPS:
        j, n, at = where["lower_steps"]
        fail("priority", f"job {j} release {n}: {measures['lower_steps']} steps of lower priority jobs while it "
             f"was due and unfinished, limit {LOWER_STEPS}", at)
    if measures.get("early_us", 0) > EARLY_US:
        j, n, at = where["early_us"]
        fail("release-once", f"job {j} release {n}: first step {measures['early_us']} us before it is due, "
             f"limit {EARLY_US} us", at)
    if tr.extra:
        x = tr.first_extra or (tr.end, 0, 0)
        fail("release-once", f"job {x[1]} release {x[2]}: {tr.extra} steps asked after it was done, limit 0", x[0])
    if tr.bad:
        fail("release-once", f"{tr.bad} wrong answers to a step, limit 0", tr.end)
    for j, n in sorted(rel):
        if (j, n) not in seen_rel and n * period[j] + t0 > tr.end:
            fail("release-once", f"job {j} release {n}: ran although it is due after the end of the run, limit 0",
                 rel[(j, n)][1])
    if len(tr.begins) != len({(j, n) for _, j, n in tr.begins}):
        seen = set()
        for t, j, n in tr.begins:
            if (j, n) in seen:
                fail("release-once", f"job {j} release {n}: announced twice, limit once", t)
            seen.add((j, n))

    if plan.level == 3 and not any(owed(j, n, t0 + n * period[j]) is True for j, n in faults):
        fail("stuck-cut", "no stuck release was owed by the table the firmware was in, at least 1 asked", t0)

    if plan.level >= 2:
        # overrun reports
        reported = {}
        for t, j, n in tr.ovr:
            reported.setdefault((j, n), []).append(t)
        for j, n in sorted(set(reported) - set(faults)):
            fail("overrun-report", f"job {j} release {n}: overrun reported for a release that did not overrun, "
                 "limit 0 reports", reported[(j, n)][0])
        for j, n in faults:
            if owed(j, n, t0 + n * period[j]) is not True:
                continue
            at = reported.get((j, n), [])
            tb = budget_time.get((j, n))
            if tb is None or len(at) != 1 or (j, n) not in rel or at[0] < tb:
                if tb is None or (j, n) not in rel:
                    text = f"its budget of {tab.budget[j]} steps was never reached"
                elif len(at) != 1:
                    text = f"{len(at)} overrun reports, exactly 1 asked"
                else:
                    text = f"reported {tb - at[0]} us before the budget was used, limit 0"
                fail("overrun-report", f"job {j} release {n}: {text}", at[0] if at else t0 + n * period[j])
                continue
            cut_t = rel[(j, n)][2]                        # the release's last step
            lat = at[0] - cut_t - higher_time(j, cut_t, at[0])
            note("ovr_report_us", lat)
            if lat > OVR_US:
                fail("overrun-report", f"job {j} release {n}: reported {lat} us after the cut, limit {OVR_US} us",
                     at[0])
        # miss reports
        missed = {}
        for t, j, n in tr.miss:
            missed.setdefault((j, n), []).append(t)
        for j, n in sorted(set(missed) - set(expected_miss)):
            fail("miss-report", f"job {j} release {n}: reported missed although it was not late, limit 0 reports",
                 missed[(j, n)][0])
        if not expected_miss:
            fail("miss-report", "no release was late, not even the one the bus delays: at least 1 asked", t0)
        for key, (dl, f) in expected_miss.items():
            at = missed.get(key, [])
            if len(at) != 1 or at[0] < dl - EARLY_US:
                text = f"{len(at)} miss reports, exactly 1 asked" if len(at) != 1 \
                    else f"miss reported {dl - at[0]} us before its deadline, limit {EARLY_US} us"
                fail("miss-report", f"job {key[0]} release {key[1]}: {text}", at[0] if at else dl)
            elif f is not None:
                lat = at[0] - max(f, dl)
                note("miss_report_us", lat)
                if lat > MISS_US:
                    fail("miss-report", f"job {key[0]} release {key[1]}: miss reported {lat} us late, "
                         f"limit {MISS_US} us", at[0])
        if not any(m for _, m in switches):
            fail("mode-change", "no trigger of the emergency table arose, at least 1 asked", t0)
        # a return needs a firmware that was on the emergency table: it left out a release that the table
        # drops and ran a later one of that job (a job that only lags behind leaves no such hole)
        if any(m for _, m in switches) and not any((j, k) in rel for j, n in skipped
                                                   for k in range(n + 1, (tr.end - t0) // period[j] + 1)):
            at = next(t for t, m in switches if m)
            fail("mode-return", "the emergency table was owed and the firmware never ran a release on it: every "
                 "release it drops was run or no release of its job ran again, at least 1 left out asked", at)
    if reasons is not None:
        reasons.update({c: [text for _, text in sorted(found[c])] for c in checks if c in bad})
    return {c: "fail" if c in bad else "pass" for c in checks}, measures


# ================================ mutants and alternatives ===============================
def P(name, **kw):
    return Policy(name=name, **kw)


# (policy, requirement, the check that must kill it)
MUTANTS_L1 = [
    (P("relative_sleep", release="relative"), "R1", "release-latency"),
    (P("one_tick_late", release="late_tick"), "R1", "release-latency"),
    (P("grid_from_boot", release="from_zero"), "R1", "release-latency"),
    (P("first_release_skipped", release="skip_first"), "R2", "release-once"),
    (P("priority_by_period", order="rm"), "R4", "priority"),
    (P("priority_reversed", order="reversed"), "R4", "priority"),
    (P("priority_by_budget", order="budget"), "R4", "priority"),
    (P("one_thread_table_order", exec_="table_order"), "R4", "priority"),
    (P("all_one_priority", order="equal"), "R4", "priority"),
    (P("rta_one_round", rta="one_round"), "R5", "analysis"),
    (P("rta_without_own_cost", rta="no_own"), "R5", "analysis"),
    (P("rta_floor", rta="floor"), "R5", "analysis"),
    (P("rta_period_order", rta="rm_order"), "R5", "analysis"),
    (P("unschedulable_accepted", verdict="accept"), "R6", "analysis"),
    (P("utilisation_test", verdict="utilisation"), "R6", "analysis"),
    (P("table_hard_coded", hardcoded=True), "R2", "analysis"),
    (P("status_job_not_started", drop_job=True), "R2", "release-once"),
    (P("step_after_done", body="extra_step"), "R2", "release-once"),
    (P("job_never_yields", body="never_yield"), "R7", "run-completes"),
    (P("report_loop", reports="loop"), "R7", "run-completes"),
]
MUTANTS_L2 = [
    (P("no_budget_enforcement", budget="none"), "R8", "budget-cut"),
    (P("budget_as_wall_time", budget="wall"), "R8", "budget-cut"),
    (P("cut_at_deadline", budget="deadline"), "R8", "budget-cut"),
    (P("cut_one_step_early", budget="early"), "R8", "budget-cut"),
    (P("next_release_lost", after_cut="lose"), "R10", "release-once"),
    (P("next_release_shifted", after_cut="shift"), "R10", "release-latency"),
    (P("overrun_not_reported", ovr="none"), "R9", "overrun-report"),
    (P("overrun_wrong_release", ovr="wrong"), "R9", "overrun-report"),
    (P("late_release_skipped", late="skip"), "R2", "release-once"),
    (P("late_release_run_twice", late="twice"), "R2", "release-once"),
    (P("window_never_expires", window="never_reset"), "R12", "mode-change"),
    (P("window_trips_one_early", window="k_minus_1"), "R12", "mode-change"),
    (P("overruns_never_trip", window="off"), "R12", "mode-change"),
    (P("command_ignored", command="ignore"), "R12", "mode-change"),
    (P("never_returns", command="no_return"), "R14", "mode-return"),
    (P("emergency_drops_critical", emerg="drops_critical"), "R13", "critical-deadline"),
    (P("emergency_keeps_status", emerg="keeps_status"), "R12", "mode-change"),
    (P("emergency_same_period", emerg="same_period"), "R12", "mode-change"),
    (P("switch_restarts_threads", switch="abort_all"), "R13", "release-once"),
    (P("switch_restarts_grid", switch="new_origin"), "R13", "release-latency"),
    (P("miss_not_reported", miss="none"), "R15", "miss-report"),
    (P("cut_reported_as_miss", miss="cuts_too"), "R15", "miss-report"),
    (P("job_never_yields_l2", body="never_yield"), "R7", "run-completes"),
    (P("report_loop_l2", reports="loop"), "R7", "run-completes"),
]
MUTANTS_L3 = [
    (P("counts_steps_only", mech="count"), "R16", "stuck-cut"),
    (P("flag_set_never_aborted", after_stuck="flag_only"), "R16", "stuck-cut"),
    (P("cut_a_tick_early", mech="tick_early"), "R17", "budget-cut"),
    (P("cut_two_ticks_early", mech="tick_early2"), "R17", "budget-cut"),
    (P("statistics_read_in_a_handler", mech="handler"), "R17", "budget-cut"),
    (P("ticks_without_the_extra_one", mech="A0"), "R17", "budget-cut"),
    (P("switch_hooks_without_the_extra_tick", mech="C0"), "R17", "budget-cut"),
    (P("aborted_never_created_again", after_stuck="never"), "R19", "release-once"),
    (P("created_again_at_the_same_release", after_stuck="rewind"), "R19", "release-once"),
    (P("created_again_one_release_late", after_stuck="skip"), "R19", "release-once"),
    (P("cut_by_wall_time", mech="wall"), "R17", "budget-cut"),
    (P("cut_not_reported", ovr="none"), "R18", "overrun-report"),
    (P("created_in_the_interrupt_handler", after_stuck="in_isr"), "R19", "release-once"),
    (P("budget_enforced_on_one_job", one_job=True), "R16", "stuck-cut"),
]
# designs the lab catches on some plans only: rows whose named check was below 1.000 on a study base
# (tc08). The study prints their shares; no test requires them to be caught.
MARGINAL_L3 = [
    (P("tick_charge_plus_one_tick", mech="A1"), "R17", "budget-cut"),
]
DEAD = P("dead_firmware", dead=True)

ALTERNATIVES = [
    # (policy, levels, how it behaves differently)
    (P("cut_by_timer", overshoot=ALLOW_STEPS), (2,), "runs 10 steps past the budget before the cut"),
    (P("switch_at_critical_release", switch="critical_boundary"), (2,),
     "changes table at the next release of the critical job"),
    (P("report_from_reporter_thread", ovr_delay=300), (2,), "overrun report 300 us later"),
    (P("woken_by_timer_and_semaphore", wake_extra=150), (1, 2), "every release 150 us later"),
    (P("dispatcher_at_step_boundaries", exec_="boundary"), (1,),
     "one dispatcher: preempts only between steps, one lower step completes after a release"),
    (P("switch_hook_timer_plus_one_tick", mech="C1"), (3,), "C: one-shot timer, switch hooks, one extra tick"),
    (P("timer_corrected_by_statistics", mech="C2"), (3,), "C2: one-shot timer, rest from runtime statistics"),
    (P("limit_at_the_budget", mech="B0"), (3,), "B with the limit at the budget, not a tick over it"),
]


# ======================================= study ===========================================
EXAMPLE_DEADLINE = [48, 30, 130, 240]        # ticks
EXAMPLE_PERIOD = [48, 80, 180, 400]
EXAMPLE_BUDGET = [100, 110, 140, 260]


def examples():
    out = []
    us = lambda xs: [x * TICK_US for x in xs]
    for dl in (EXAMPLE_DEADLINE, [40, 80, 60, 400], [200, 100, 50, 25]):
        out.append(f"dm_order(deadline={dl}) = {dm_order(dl)}")
    cost = [b * STEP_US for b in EXAMPLE_BUDGET]
    for c in (cost, [5000, 9000, 7000, 13000], [12000, 5500, 7000, 13000]):
        o = dm_order(us(EXAMPLE_DEADLINE))
        r = response_times(c, us(EXAMPLE_PERIOD), us(EXAMPLE_DEADLINE), o)
        out.append(f"response_times(cost={c}, period={us(EXAMPLE_PERIOD)}, deadline={us(EXAMPLE_DEADLINE)},"
                   f" order={o}) = {r} schedulable={schedulable(r)}")
    for now, t0, p in ((1000, 1000, 48), (1047, 1000, 48), (1096, 1000, 48)):
        n = next_index(now, t0, p)
        out.append(f"next_index(now={now}, t0={t0}, period={p}) = {n} at tick {release_tick(t0, p, n)}")
    for t0, p, n in ((1000, 48, 0), (1000, 48, 3), (12, 400, 7)):
        out.append(f"release_tick(t0={t0}, period={p}, n={n}) = {release_tick(t0, p, n)}")
    for args in ((80, 160, 3), (80, 160, 4), (400, 0, 7)):
        out.append(f"release_owed(period={args[0]}, mode_period={args[1]}, n={args[2]}) = {release_owed(*args)}")
    h = []
    for now in (1_000_000, 1_050_000, 1_300_000, 1_340_000, 1_390_000):
        h, trip = window_push(h, now, 200_000, 3)
        out.append(f"window_push(now={now}, window=200000, k=3) = {len(h)} kept, trip={trip}")
    return out


LIMITS = [
    # quantity, limit, class, unit
    ("early_us", EARLY_US, "fixed by construction (kernel clock 10 ppm over 20 s)", "us"),
    ("latency_us", IDLE_US, "quantised (the step and the switch)", "us"),
    ("deadline_ratio", 1.0, "varies with the draw", "of D"),
    ("lower_steps", LOWER_STEPS, "counted", "steps"),
    ("overshoot_steps", ALLOW_STEPS, "counted, quantised (the step)", "steps"),
    ("ovr_report_us", OVR_US, "fixed by construction", "us"),
    ("miss_report_us", MISS_US, "fixed by construction", "us"),
    ("latency0_us", IDLE_US, "release 0: quantised", "us"),
    ("release0_idle_us", IDLE_US, "release 0: quantised", "us"),
    ("release0_ratio", 1.0, "release 0: varies with the draw", "of D"),
    ("stuck_over_steps", U_STEPS, "measured spread of the mechanism", "steps"),
    ("stuck_short_steps", ALLOWANCE_STEPS, "measured spread of the mechanism", "steps"),
    ("mode_lag_us", None, "quantised (release grid); limit = the critical period, 80 to 120 ms", "us"),
]


def _one_seed(args):
    seed, mutants = args
    out = {}
    for level in (1, 2, 3):
        plan = draw(seed, level)
        ms = MUTANTS_L1 if level == 1 else MUTANTS_L3 if level == 3 else MUTANTS_L2 + [
            m for m in MUTANTS_L1 if m[0].body == "right" and m[0].reports == "right"]
        ref_v, ref_m = evaluate(simulate(plan), plan)
        out[(level, "reference")] = (ref_v, ref_m)
        if not mutants:
            continue
        for pol, _, _ in ms + (MARGINAL_L3 if level == 3 else []):
            out[(level, pol.name)] = (evaluate(simulate(plan, pol), plan)[0], None)
        out[(level, DEAD.name)] = (evaluate(simulate(plan, DEAD), plan)[0], None)
        for pol, levels, _ in ALTERNATIVES:
            if level in levels:
                out[(level, pol.name)] = evaluate(simulate(plan, pol), plan)
    return seed, out


def study(runs, first, jobs, mutants):
    seeds = [(s, mutants) for s in range(first, first + runs)]
    if jobs > 1:
        from multiprocessing import Pool
        with Pool(jobs) as pool:
            yield from pool.imap(_one_seed, seeds, chunksize=4)
    else:
        yield from map(_one_seed, seeds)


def report(runs, first, jobs, mutants=True):
    failed = {}                  # (level, name) -> {check: seeds}
    caught = {}                  # (level, name) -> seeds with any failed check
    passed = {}                  # (level, name) -> seeds with every check passed
    worst = {}                   # (level, name) -> {quantity: (value, seed)}
    for seed, out in study(runs, first, jobs, mutants):
        for key, (verdicts, measures) in out.items():
            f = [c for c, v in verdicts.items() if v != "pass"]
            caught[key] = caught.get(key, 0) + bool(f)
            passed[key] = passed.get(key, 0) + (not f)
            table = failed.setdefault(key, {})
            for c in f:
                table[c] = table.get(c, 0) + 1
            for q, v in (measures or {}).items():
                w = worst.setdefault(key, {})
                if q not in w or v > w[q][0]:
                    w[q] = (v, seed)
    print(f"\n== reference, seeds {first}..{first + runs - 1} ==")
    for level in (1, 2, 3):
        print(f"level {level}: passes everything on {passed[(level, 'reference')] / runs:.3f}; "
              f"failed {failed[(level, 'reference')]}")
        for q, limit, cls, unit in LIMITS:
            if q not in worst[(level, "reference")]:
                print(f"  {q:16s} worst 0 (never occurs)  limit {limit}  {cls}")
                continue
            v, s = worst[(level, "reference")][q]
            margin = "-" if limit is None else f"{100 * (limit - v) / limit:.1f} %"
            print(f"  {q:16s} worst {v:10.3f} {unit:6s} seed {s:<6d} limit {limit}  margin {margin}  [{cls}]")
    if not mutants:
        return
    for level in (1, 2, 3):
        ms = {1: MUTANTS_L1, 2: MUTANTS_L2, 3: MUTANTS_L3}[level]
        print(f"\n== level {level} mutants: share of {runs} seeds caught ==")
        def row(pol, req, check):
            key = (level, pol.name)
            others = ", ".join(f"{c} {v / runs:.3f}" for c, v in sorted(failed[key].items()) if c != check)
            print(f"{pol.name:28s} {req:4s} any {caught[key] / runs:.3f}  {check} "
                  f"{failed[key].get(check, 0) / runs:.3f} | {others}")

        for m in ms:
            row(*m)
        if level == 3 and MARGINAL_L3:
            print("MARGINAL_L3 (designs the lab catches on some plans only):")
            for m in MARGINAL_L3:
                row(*m)
        if level == 2:
            print("  level 1 mutants at level 2 (share caught):")
            for pol, _, _ in MUTANTS_L1:
                if (2, pol.name) in caught:
                    print(f"    {pol.name:28s} {caught[(2, pol.name)] / runs:.3f}")
        key = (level, DEAD.name)
        print(f"{DEAD.name}: " + ", ".join(
            f"{c}={'fail' if failed[key].get(c, 0) == runs else 'pass' if not failed[key].get(c) else 'mixed'}"
            for c in {1: L1_CHECKS, 2: L2_CHECKS, 3: L3_CHECKS}[level]))
    print("\n== accepted alternatives: share of seeds passing everything ==")
    for pol, levels, how in ALTERNATIVES:
        for level in levels:
            key = (level, pol.name)
            extra = " ".join(f"{q}={v:.3f}" for q, (v, _) in sorted(worst[key].items()))
            print(f"L{level} {pol.name:30s} {passed[key] / runs:.3f} {failed[key]} ({how}) worst: {extra}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--runs", type=int, default=1000)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--margins-only", action="store_true")
    a = ap.parse_args(argv)
    t = time.time()
    print("== worked examples ==")
    print("\n".join(examples()))
    report(a.runs, a.first, a.jobs, not a.margins_only)
    print(f"\nwall {time.time() - t:.1f} s")


if __name__ == "__main__":
    main()
