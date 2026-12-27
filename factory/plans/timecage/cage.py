#!/usr/bin/env python3
"""TimeCage host model: the draws, the trusted model's log, a fixed-priority simulation
at step granularity, the reference scheduler built from the participant's pure functions,
the validator's measurements from the log alone, mutants and accepted alternatives.

    python cage.py --runs 1000 [--first N] [--jobs 2]

All times are integer microseconds of virtual time unless a name says ticks.
"""
from __future__ import annotations

import argparse
import heapq
import random
import time
from bisect import bisect_left, bisect_right
from collections import deque
from dataclasses import dataclass, field

# --- constants of the host model (D9): assumed until step 1 measures them ---------------
TICK_US = 500            # fixed by the harness's prj.conf (2000 Hz, tickless off)
STEP_US = 50             # assumed, step 1 measures: 800 mix iterations at ~60 ns (spike sk03 Q1) + access
SWITCH_US = 8            # assumed, step 1 measures: one thread switch
WAKE_US = 5              # assumed, step 1 measures: tick interrupt to the woken thread (TRUSTED.md: 3 us, work item)
REPORT_US = 2            # assumed, step 1 measures: one register write of a report
CLOCK_PPB = 10_000       # measured, tm02-main-6: kernel time runs ~10 ppm fast against virtual time
BOOT_US = 5_000          # assumed, step 1 measures: reset to the first table read (tm02-main-6: 5112 us)
RUN_US = 20_000_000      # D1

# --- limits of the statement -------------------------------------------------------------
EARLY_US = 400           # no first step of a release earlier than this before its grid time
IDLE_US = 500            # no processor idle longer than this while a release is owed
LOWER_STEPS = 1          # steps of lower priority jobs while a due higher release is incomplete
ALLOW_STEPS = 10         # steps after the budget before the cut (one tick)
OVR_US = 500             # overrun report after the budget step, higher priority steps not counted
MISS_US = 1000           # miss report after the later of the deadline and the completion
MODE_PRE_US = 1000       # a release this shortly before a trigger may follow either table
FLOOD_MAX = 2000         # useless accesses (steps after done, repeated reports)
SLACK = 0.70             # every drawn table: response time <= SLACK * deadline
EMERGENCY_FACTOR = 2     # period factor of the overrunning job in the emergency table
INF_R = 0xFFFFFFFF       # reported response time of a job whose iteration passes its deadline

SENSOR, CONTROL, ALARM, STATUS = range(4)   # roles; the job numbers are drawn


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


def _draw_roles(rng):
    """One table by role (ms and steps), rejected until it keeps the stated slack."""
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
        if not all(r <= SLACK * d for r, d in zip(resp, dl)):
            continue
        cut = list(cost)
        cut[CONTROL] += ALLOW_STEPS * STEP_US          # the latest cut still keeps the slack
        if not all(r <= SLACK * d for r, d in zip(response_times(cut, per, dl, order), dl)):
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


def draw(seed: int, level: int) -> Plan:
    rng = random.Random(seed * 2 + level)
    ids = [0, 1, 2, 3]
    rng.shuffle(ids)
    period, deadline, budget = _draw_roles(rng)
    emerg = list(period)
    emerg[CONTROL] *= EMERGENCY_FACTOR
    emerg[STATUS] = 0
    good = Table(_permute(ids, period), _permute(ids, deadline), _permute(ids, budget),
                 _permute(ids, emerg), ids[ALARM])
    tables = [_bad_table(rng, good) for _ in range(rng.choice((1, 2)))] + [good]
    need = []
    for j in range(4):
        b = good.budget[j]
        count = RUN_US // (good.period[j] * TICK_US) + 2
        row = [b if rng.random() < 0.1 else rng.randint(int(b * 0.7), b) for _ in range(count)]
        row[0] = b                                     # the critical instant at full cost
        need.append(row)
    plan = Plan(seed, level, tables, ids, need)
    if level == 2:
        _draw_faults(rng, plan)
    return plan


def _draw_faults(rng, plan: Plan):
    tab, ids = plan.table, plan.ids
    ctl, st, al = ids[CONTROL], ids[STATUS], ids[ALARM]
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

    def put(t_us, count, n=None):
        n = near_alarm(t_us) if n is None else n
        for i in range(count):
            plan.over[(ctl, n + i)] = extra()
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


# ================================ the trusted log ========================================
@dataclass
class Trace:
    """What the model's log holds. `segments` are runs of equally spaced S lines."""
    tables: list = field(default_factory=list)      # (t, seq)
    analyses: list = field(default_factory=list)    # (t, seq, order tuple, resp tuple, verdict)
    start: int | None = None
    begins: list = field(default_factory=list)      # (t, job, n)
    segments: list = field(default_factory=list)    # [job, n, first_end, count, first_k]
    extra: int = 0                                  # X lines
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
    for j, n, first, count, k in tr.segments:
        for i in range(count):
            t = first + i * STEP_US
            lines.append((t, 5, f"{t} S {j} {n} {k + i}"))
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
            if seg and seg[1] == n and abs(seg[2] + seg[3] * STEP_US - t) <= 2 and seg[4] + seg[3] == k:
                seg[3] += 1
            else:
                open_seg[j] = seg = [j, n, t, 1, k]
                tr.segments.append(seg)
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


def _tick_us(origin, k):
    """Virtual time of kernel tick k after the tick at `origin`."""
    return origin + k * TICK_US - k * TICK_US * CLOCK_PPB // 1_000_000_000


class _Rel:
    __slots__ = ("job", "n", "g", "need", "done", "left", "started", "first", "blocked")

    def __init__(self, job, n, g, need):
        self.job, self.n, self.g, self.need = job, n, g, need
        self.done, self.left, self.started, self.first, self.blocked = 0, STEP_US, False, 0, False


def simulate(plan: Plan, pol: Policy = Policy()) -> Trace:
    tr = Trace(header=True, end=RUN_US)
    tr.commands = list(plan.commands)
    if pol.dead:
        tr.tables.append((BOOT_US, 0))
        return tr
    # --- the analysis at boot ---
    now = BOOT_US
    tab = None
    for seq, table in enumerate(plan.tables):
        tr.tables.append((now, seq))
        order = _order_of(pol, table)
        resp, ok = _analysis_of(pol, table, order)
        now += 200
        tr.analyses.append((now, seq, tuple(order), tuple(resp), int(ok)))
        if ok:
            tab = table
            break
    if tab is None:
        return tr
    origin = (now // TICK_US + 1) * TICK_US
    tr.start = origin + WAKE_US
    if pol.hardcoded:                       # the worked example's table typed into the source
        tab = Table([48, 80, 180, 400], [48, 30, 130, 240], tab.budget, [48, 160, 180, 0],
                    tab.critical)
    order = _order_of(pol, tab)
    rank = [order.index(j) for j in range(4)]
    crit, status = plan.table.critical, plan.ids[STATUS]
    faults = plan.level == 2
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

    def sched(j, n, tick=None):
        if tick is None:
            tick = n * tab.period[j] + off[j]
        t = _tick_us(origin, tick) + WAKE_US + pol.wake_extra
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
        push(t + WAKE_US, 0, "cmd", m)

    cur = None                               # the release holding the processor
    t = tr.start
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

    def finish(r, at, cut):
        nonlocal cur
        j = r.job
        if queues[j] and queues[j][0] is r:
            queues[j].popleft()
        cur = None
        deadline = _tick_us(origin, r.g + tab.deadline[j])
        if not cut and at > deadline and pol.miss in ("end", "cuts_too"):
            tr.miss.append((at + REPORT_US, j, r.n))
        if cut and pol.miss == "cuts_too":
            tr.miss.append((at + REPORT_US, j, r.n))
        if pol.release == "relative":
            tick = (at - origin) // TICK_US + tab.period[j] + 1
            sched(j, r.n + 1, tick)

    while True:
        ev_t = min(events[0][0], RUN_US) if events else RUN_US
        while t < ev_t:                      # run the processor up to the next event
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
                t += SWITCH_US
                cur = r
                if not r.started:
                    r.started, r.first = True, t
                    tr.begins.append((t, r.job, r.n))
                if t >= ev_t:
                    break
            j = r.job
            budget = tab.budget[j]
            blocks_here = faults and r.done == 0 and (j, r.n) in plan.block
            limit, cut_at = r.need, None
            if faults and not blocks_here:
                if pol.budget == "count":
                    cut_at = budget + pol.overshoot
                elif pol.budget == "early":
                    cut_at = budget - 1
                elif pol.budget == "wall":
                    cut_at = r.done + max(0, (r.first + budget * STEP_US - t) // STEP_US)
                elif pol.budget == "deadline":
                    cut_at = r.done + max(0, (_tick_us(origin, r.g + tab.deadline[j]) - t) // STEP_US)
                if cut_at is not None:
                    limit = min(limit, cut_at)
            stop = limit - r.done
            if blocks_here or (pol.exec_ == "boundary" and ready() not in (r, None)):
                stop = min(stop, 1)
            count = 0
            if stop > 0:
                avail = ev_t - t
                if avail < r.left:
                    r.left -= avail
                    t = ev_t
                    break
                count = min(stop, 1 + (avail - r.left) // STEP_US)
                first = t + r.left
                tr.segments.append([j, r.n, first, count, r.done])
                t = first + (count - 1) * STEP_US
                r.done += count
                r.left = STEP_US
            if blocks_here and count:        # the given step sleeps: a bus timeout
                r.blocked = True
                until = max(t, _tick_us(origin, r.g) + plan.block[(j, r.n)])
                tr.blocks.append((t, j, r.n, until))
                push(until, 0, "unblock", r)
                if pol.exec_ in ("preempt", "boundary"):
                    cur = None
                continue
            if r.done >= r.need:
                if pol.body == "extra_step" and j == status:
                    tr.extra += 1
                if pol.body == "never_yield" and j == order[0]:
                    tr.flood, hung = True, True
                    tr.extra += FLOOD_MAX + 1
                    break
                finish(r, t, False)
            elif cut_at is not None and r.done >= cut_at:
                if pol.ovr != "none":
                    tr.ovr.append((t + REPORT_US + pol.ovr_delay, j,
                                   r.n - 1 if pol.ovr == "wrong" else r.n))
                record_overrun(t)
                finish(r, t, True)
                if pol.after_cut == "lose":
                    lost.add((j, r.n + 1))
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
                if not release_owed(tab.period[j], period_of(j, mode), n) or (j, n) in lost:
                    continue
                q = queues[j]
                if q and pol.late == "skip":
                    continue
                q.append(_Rel(j, n, tick, plan.need_of(j, n)))
                if pol.late == "twice" and len(q) > 1:
                    q.append(_Rel(j, n, tick, plan.need_of(j, n)))
    if pol.reports == "loop":
        tr.flood = True
    return tr


# =========================== the validator: from the log alone ===========================
L1_CHECKS = ["analysis", "release-once", "release-latency", "deadline", "priority", "run-completes"]
L2_CHECKS = L1_CHECKS[:-1] + ["critical-deadline", "budget-cut", "overrun-report", "mode-change",
                              "mode-return", "miss-report", "run-completes"]


def evaluate(log, plan: Plan):
    """log: the lines of the model's log, or an already parsed Trace.
    Returns (verdicts {check: pass|fail|void}, measures {quantity: worst value})."""
    tr = log if isinstance(log, Trace) else parse_log(log)
    checks = L2_CHECKS if plan.level == 2 else L1_CHECKS
    measures = {}
    # trusted events: absent -> the platform's fault -> void
    if not tr.header or tr.end is None or not tr.tables or sorted(tr.commands) != sorted(plan.commands):
        return {c: "void" for c in checks}, measures
    bad = set()
    tab = plan.table
    period, dline = tab.us(tab.period), tab.us(tab.deadline)
    order = dm_order(dline)
    rank = [order.index(j) for j in range(4)]
    crit = tab.critical

    def note(key, value):
        if value > measures.get(key, -10**18):
            measures[key] = value

    # analysis: every presented table answered right, the good one accepted, then START
    expect = []
    for seq, t in enumerate(plan.tables):
        d = t.us(t.deadline)
        o = dm_order(d)
        resp = response_times(t.cost(), t.us(t.period), d, o)
        expect.append((seq, tuple(o), tuple(resp), int(schedulable(resp))))
    if [a[1:] for a in tr.analyses] != expect or tr.start is None \
            or any(s[2] < tr.start for s in tr.segments):
        bad.add("analysis")
    if tr.flood or tr.extra > FLOOD_MAX:
        bad.add("run-completes")

    t0 = tr.start if tr.start is not None else BOOT_US + 1000
    # steps per release
    rel = {}                     # (job, n) -> [steps, first start, last end, next k, k broken]
    by_job = [[], [], [], []]    # segments per job, in time order
    for j, n, first, count, k in tr.segments:
        end = first + (count - 1) * STEP_US
        r = rel.get((j, n))
        if r is None:
            rel[(j, n)] = [count, first - STEP_US, end, k + count, k != 0]
        else:
            r[4] = r[4] or k != r[3]
            r[0] += count
            r[2] = end
            r[3] = k + count
        by_job[j].append((first, count))
    starts = [[s[0] for s in by_job[j]] for j in range(4)]
    cumul = []
    for j in range(4):
        acc, c = 0, [0]
        for _, count in by_job[j]:
            acc += count
            c.append(acc)
        cumul.append(c)

    def steps_until(j, x):
        """Steps of job j that ended at or before x."""
        i = bisect_right(starts[j], x)
        if i == 0:
            return 0
        first, count = by_job[j][i - 1]
        return cumul[j][i - 1] + min(count, (x - first) // STEP_US + 1)

    def time_of_step(j, n, k):
        for sj, sn, first, count, sk in tr.segments:
            if sj == j and sn == n and sk < k <= sk + count:
                return first + (k - sk - 1) * STEP_US
        return None

    def gaps():
        out, last = [], t0
        for j, n, first, count, k in tr.segments:
            if first - STEP_US > last + 1:
                out.append((last, first - STEP_US))
            last = max(last, first + (count - 1) * STEP_US)
        if tr.end > last:
            out.append((last, tr.end))
        return out

    idle = gaps()
    idle_ends = [g[1] for g in idle]

    # --- the mode timeline (level 2): commands and the k-th overrun of a window ---
    switches = []                # (time, mode)
    budget_time = {}
    if plan.level == 2:
        overs = []
        want = {key for key in plan.over}
        seen = {}
        for j, n, first, count, k in tr.segments:
            if (j, n) in want and (j, n) not in seen and k < tab.budget[j] <= k + count:
                seen[(j, n)] = first + (tab.budget[j] - k - 1) * STEP_US
        budget_time = seen
        for (j, n) in plan.over:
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
            if a <= g + IDLE_US and g < b:
                g = b
        return g

    seen_rel = set()
    total = started = 0
    expected_miss = {}
    for j in range(4):
        for n in range((tr.end - t0) // period[j] + 1):
            g = t0 + n * period[j]
            if g + dline[j] + 10_000 > tr.end:
                break
            seen_rel.add((j, n))
            own = owed(j, n, g)
            r = rel.get((j, n))
            overrun = (j, n) in plan.over
            steps = r[0] if r else 0
            if r:
                note("early_us", g - r[1])
            m, _, nsw = mode_at(g)
            moved = tab.emerg[j] != tab.period[j]          # a job the emergency table touches
            if own is None:
                now_owed = release_owed(tab.period[j], tab.emerg[j] if m else tab.period[j], n)
                if bool(steps) != now_owed:
                    note("mode_lag_us", g - sw_times[nsw - 1])
            if own is False:
                if steps:
                    bad.add("mode-change" if m else "mode-return")
                continue
            if own is None and not steps:
                continue
            total += 1
            started += bool(steps)
            need = plan.need_of(j, n)
            complete = steps >= need and not overrun
            f = r[2] if r and (complete or (overrun and steps >= tab.budget[j])) else tr.end
            in_block = any(bn == n for _, _, bn in blocked_until.get(j, ()))
            # exactly once
            if r and (r[4] or r[1] < g - EARLY_US):
                bad.add("release-once")
            if not steps or (not overrun and steps != need):
                bad.add("release-once")
                if not steps and plan.level == 2:
                    if m:
                        bad.add("mode-change")             # an owed emergency release missing
                    elif moved:
                        bad.add("mode-return" if nsw else "mode-change")
            # budget
            if plan.level == 2:
                if overrun:
                    b = tab.budget[j]
                    if not b <= steps <= b + ALLOW_STEPS:
                        bad.add("budget-cut")
                    else:
                        note("overshoot_steps", steps - b)
                elif 0 < steps < need:
                    bad.add("budget-cut")
            # deadline
            if not overrun and not in_block:
                if complete:
                    note("deadline_ratio", (f - g) / dline[j])
                if not complete or f - g > dline[j]:
                    bad.add("deadline")
                    if j == crit:
                        bad.add("critical-deadline")
            elif j == crit and (not r or f - g > dline[j]):
                bad.add("critical-deadline")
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
                    note("latency_us", wait)
                i += 1
            lo = due + IDLE_US + STEP_US - 1
            if f > lo:
                lower = 0
                for other in range(4):
                    if rank[other] > rank[j]:
                        lower += steps_until(other, f) - steps_until(other, lo)
                note("lower_steps", lower)
    if total == 0 or started < 0.95 * total:
        bad.update(("release-latency", "deadline", "priority"))
        if plan.level == 2:
            bad.update(("critical-deadline", "mode-change", "mode-return"))
    if measures.get("latency_us", 0) > IDLE_US:
        bad.add("release-latency")
    if measures.get("lower_steps", 0) > LOWER_STEPS:
        bad.add("priority")
    if measures.get("early_us", 0) > EARLY_US or tr.extra or tr.bad \
            or any(key not in seen_rel and key[1] * period[key[0]] + t0 > tr.end for key in rel):
        bad.add("release-once")
    if len(tr.begins) != len({(j, n) for _, j, n in tr.begins}):
        bad.add("release-once")

    if plan.level == 2:
        # overrun reports
        reported = {}
        for t, j, n in tr.ovr:
            reported.setdefault((j, n), []).append(t)
        if set(reported) - set(plan.over):
            bad.add("overrun-report")
        for j, n in plan.over:
            if owed(j, n, t0 + n * period[j]) is not True:
                continue
            at = reported.get((j, n), [])
            tb = budget_time.get((j, n))
            if tb is None or len(at) != 1 or (j, n) not in rel or at[0] < tb:
                bad.add("overrun-report")
                continue
            cut_t = rel[(j, n)][2]                        # the release's last step
            higher = sum(steps_until(o, at[0]) - steps_until(o, cut_t) for o in range(4) if rank[o] < rank[j])
            lat = at[0] - cut_t - higher * STEP_US
            note("ovr_report_us", lat)
            if lat > OVR_US:
                bad.add("overrun-report")
        # miss reports
        missed = {}
        for t, j, n in tr.miss:
            missed.setdefault((j, n), []).append(t)
        if set(missed) - set(expected_miss) or not expected_miss:
            bad.add("miss-report")
        for key, (dl, f) in expected_miss.items():
            at = missed.get(key, [])
            if len(at) != 1 or at[0] < dl - EARLY_US:
                bad.add("miss-report")
            elif f is not None:
                lat = at[0] - max(f, dl)
                note("miss_report_us", lat)
                if lat > MISS_US:
                    bad.add("miss-report")
        if not any(m for _, m in switches):
            bad.add("mode-change")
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
    (P("table_hard_coded", hardcoded=True), "R2", "release-once"),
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
    ("mode_lag_us", None, "quantised (release grid); limit = the critical period, 80 to 120 ms", "us"),
]


def _one_seed(args):
    seed, mutants = args
    out = {}
    for level in (1, 2):
        plan = draw(seed, level)
        ms = MUTANTS_L1 if level == 1 else MUTANTS_L2 + [m for m in MUTANTS_L1
                                                       if m[0].body == "right" and m[0].reports == "right"]
        ref_v, ref_m = evaluate(simulate(plan), plan)
        out[(level, "reference")] = (ref_v, ref_m)
        if not mutants:
            continue
        for pol, _, _ in ms:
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
    for level in (1, 2):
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
    for level in (1, 2):
        ms = MUTANTS_L1 if level == 1 else MUTANTS_L2
        print(f"\n== level {level} mutants: share of {runs} seeds caught ==")
        for pol, req, check in ms:
            key = (level, pol.name)
            others = ", ".join(f"{c} {v / runs:.3f}" for c, v in sorted(failed[key].items()) if c != check)
            print(f"{pol.name:28s} {req:4s} any {caught[key] / runs:.3f}  {check} "
                  f"{failed[key].get(check, 0) / runs:.3f} | {others}")
        if level == 2:
            print("  level 1 mutants at level 2 (share caught):")
            for pol, _, _ in MUTANTS_L1:
                if (2, pol.name) in caught:
                    print(f"    {pol.name:28s} {caught[(2, pol.name)] / runs:.3f}")
        key = (level, DEAD.name)
        print(f"{DEAD.name}: " + ", ".join(
            f"{c}={'fail' if failed[key].get(c, 0) == runs else 'pass' if not failed[key].get(c) else 'mixed'}"
            for c in (L1_CHECKS if level == 1 else L2_CHECKS)))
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
