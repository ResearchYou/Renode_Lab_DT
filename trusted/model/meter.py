#!/usr/bin/env python3
# Copy of QuietTick's trusted/model/meter.py at commit 8fe434aa (the tree of record,
# ~/lab-wt/quiettick-scn; the hub's copy at 0d3514a5 lacks the one-instant pulses).
# Copied into the tree in qt06 from the hub Renode_Lab_DT-factory at commit a6c3be5a
# (factory/plans/tickless/l2/meter.py), which was qt05's extension of 8fe434aa. From here the
# tree's copy is the model. Repaired in qt06 from the twin: POLL_WAKE_INSTR 1331 -> 1453
# (qt06-variants, F3) and deferred wake 14 us -> 0 us (qt06-ref20, F1); the poll wrong
# row computes each due from its own parse time, not from the time the previous poll
# answered.
# Changed for qt05 (level 2 second subject S3, deferred answers): parse_request accepts
# CMD_DEFER=3; DEFER_WINDOW_US, DEFER_PAD_TICKS; level 2 draw adds two overlapping deferred
# requests in cycle 1 at phase 250 us with delays 260..360 ms; Design.defer* fields and Sim
# defer_due/tick_of plus deferred scheduling in answer_times; evaluate adds the
# deferred-deadline check and its measurements (answer-deadline no longer covers cmd 3);
# CHECKS_L2/WEIGHTS add deferred-deadline (weight 3, level 2 total 28); nine defer_*
# mutants, one defer_one_tick_pad alternative, starter(2), study/report rows. Level 1 draw,
# evaluation and summary lines are unchanged (l2/level1-study.txt).
"""Tickless host model: the draws, the trusted peer's log, an event simulation of a firmware
design with measured and assumed costs, the reference built from the participant's pure
functions, the validator's measurements from the log alone, mutants and accepted alternatives.

    python meter.py --runs 1000 [--first N] [--jobs 2]

Times are microseconds of virtual time unless a name says ticks. Costs are CPU instructions
(Renode's STM32F4 executes 100 instructions a microsecond).
"""
from __future__ import annotations

import argparse
import random
import time
from bisect import bisect_left, bisect_right
from dataclasses import dataclass, field, replace

# ---------------------------------------------------------------------------------------------
# Cost and time constants (D10). "measured" names the spike run; "assumed" is step 1's list.
# ---------------------------------------------------------------------------------------------
MIPS = 100                      # measured sk01b-q5b: 200 000 000 instructions in 2 virtual s of spinning
TICK_US = 500                   # fixed by the harness's prj.conf (2000 ticks a second)
TICK_INSTR = 153                # measured qt01-main1: 306 000/s asleep with the grid timer (276 000 without; spike 154 a tick)
TICKLESS_IDLE_INSTR_S = 2326    # measured qt01-main1: asleep, no timer (spike 4400 with boot inside)
BOOT_INSTR = 10647              # measured qt01-cost2, qt01-fix1: boot to START, 10 417..10 876
POLL_WAKE_INSTR = 1453          # qt01-probe1 measured 1331; qt06-variants F3 measured 19 939/s against
                                # 18 602/s here, so the poll round is 1453 (was 1331)
POLL_MS1_PERIOD_US = 1500       # measured sk01b-q5b, qt01-probe1: k_msleep(1) rounds 1.5 ms apart
TIMER_EXPIRY_INSTR = 454        # measured qt01-main1: tickless expiry, nothing woken, median of 4 periods (373..502)
# measured qt01-spin1, qt01-probe1: instructions a second with `main` in `for(;;);` (not counted)
PARKED_TICKLESS_INSTR_S = 30_800
PARKED_TICKING_INSTR_S = 293_000
# measured qt01-main1: instructions a second asleep tickless with one k_timer of this period (ms)
TIMER_RATE_INSTR_S = {1000: 2949, 100: 7350, 50: 9780, 20: 24450, 10: 48900}
THREAD_WAKE_TICKLESS_INSTR = 1665   # measured qt01-cost2: expiry, woken thread, temperature read (58, all equal)
THREAD_WAKE_TICKING_INSTR = 1283    # measured qt01-fix1: the same net of tick work (58, 1283..1436)
RX_BYTE_INSTR = 135             # measured qt01-cost2: one received byte in the interrupt (58, all equal)
ANSWER_TICKLESS_INSTR = 2915    # measured qt01-cost2: whole answer less the 7 byte interrupts (58, all equal)
ANSWER_TICKING_INSTR = 2666     # measured qt01-fix1: the same, ticking (2652..2819)
ANSWER_LAT_US = 21.0            # measured qt01-cost2: last request byte to first answer byte (ticking 20)
EDGE_LAT_US = 4.45              # measured sk01-rest: line raised to status register read
EDGE_ISR_INSTR = 79             # measured qt01-cost2: pulse interrupt that reads and adds (58, all equal)
EDGE_WORK_INSTR = 622           # measured qt01-cost2: a deferred pulse is 1244 whole, two work items
SECOND_READ_US = 3.0            # assumed, step 3 (mutant 10 as C): time to the second (empty) read
PRINT_INSTR = 2937              # measured qt01-probe1: 60 byte printk (20 bytes 1057, 40 bytes 1997)
HISTORY_INSTR = 40              # assumed, step 3 (the mutant as C): per stored pulse and new pulse
YIELD_LOOP_US = 9.51            # measured sk01b-q5b: answer latency of the k_yield poller
SPIN_SLEEP_PPB = (10_000, 10_215)   # kernel clock fast against virtual time, ticking (measured tc02; qt01 agrees)
TICKLESS_PPB = -2_400           # measured qt01-probe1: tickless reads drift +69 us in 29 s (spike -5000)

# ---------------------------------------------------------------------------------------------
# The bench
# ---------------------------------------------------------------------------------------------
RUN_US = 30_000_000             # D1
SAMPLE_US = 100_000             # the peer samples the instruction counter this often
CAP_INSTR = 2_000_000           # D3: more than this in one sampling interval ends the firmware
BYTE_US = 87                    # the peer's gap between request bytes (115200 baud)
PENDING_MAX = 15                # the pulse register saturates here
START_US = 106                  # measured qt01-cost2: boot to the START write, 104..108 us
START_WRITE_US = 3              # assumed, step 2 (meter_io.c): tick edge to the START write
CALL_US = (106, 2106)           # drawn: when the firmware calls meter_start(); only its phase matters
ORIGIN_AFTER_US = 1000          # t0 = two ticks after START
PERIODS_MS = [p for p in range(800, 2001, 100) if p != 1000]   # 1000: what a source hard-codes
REQ_LEN = 7
ANS_LEN = 11

# ---------------------------------------------------------------------------------------------
# Limits of the statement
# ---------------------------------------------------------------------------------------------
ANSWER_DEADLINE_US = 2000       # four ticks
GRID_EARLY_US = 600
GRID_LATE_US = 2000
IDLE_L1_INSTR_S = 600_000
IDLE_L2_INSTR_S = 18_000
EDGE_LIMIT_INSTR = 5000
COUNT_GUARD_US = 20             # an edge this close before the request's end may be left out
POSITIVE = 0.90                 # share of requests answered (idle-cost) and of a burst's pulses taken
POSITIVE_READS = 0.50           # share of the expected temperature reads that idle-cost demands

CHECKS_L1 = ["answers", "answer-deadline", "pulse-count", "temp-value", "temp-grid", "idle-cost"]
CHECKS_L2 = CHECKS_L1 + ["pulse-cost", "period-change", "deferred-deadline"]
CHECK_ALL = CHECKS_L2 + ["run-completes"]
WEIGHTS = {"build": 1, "host-tests": 1, "answers": 3, "answer-deadline": 2, "pulse-count": 3,
           "temp-value": 2, "temp-grid": 3, "idle-cost": 4, "pulse-cost": 2, "period-change": 3,
           "deferred-deadline": 3, "run-completes": 1}


# =============================================================================================
# The pure functions the participant writes (D7)
# =============================================================================================
def crc8(data) -> int:
    """CRC-8, polynomial 0x07, initial value 0, no reflection."""
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


REQ_SOF, ANS_SOF = 0x7E, 0x7F
CMD_READ, CMD_PERIOD, CMD_DEFER = 0x01, 0x02, 0x03
DEFER_WINDOW_US = 1600       # late bound of a deferred answer after t; early side is exact
DEFER_PAD_TICKS = 2          # the reference wakes two ticks after the tick the command is parsed in
DEFER_WAKE_US = 0.0          # qt06-ref20 F1: answer first byte 20/21/23 us after the due tick (answer_lat 21)


def request_build(cmd: int, arg: int, nonce: int) -> bytes:
    """The peer's side: SOF, cmd, arg (LE), nonce (LE), CRC over the first six bytes."""
    body = bytes([REQ_SOF, cmd, arg & 0xFF, arg >> 8, nonce & 0xFF, nonce >> 8])
    return body + bytes([crc8(body)])


def parse_request(f: bytes):
    """(cmd, arg, nonce) or None when the frame is not a request."""
    if len(f) != REQ_LEN or f[0] != REQ_SOF or f[1] not in (CMD_READ, CMD_PERIOD, CMD_DEFER) or crc8(f[:6]) != f[6]:
        return None
    return f[1], f[2] | f[3] << 8, f[4] | f[5] << 8


def build_answer(cmd: int, nonce: int, pulses: int, temp: int) -> bytes:
    """SOF, cmd, nonce (LE), pulses (u32 LE), temperature (i16 LE, 0.01 C), CRC over ten bytes."""
    body = bytes([ANS_SOF, cmd, nonce & 0xFF, nonce >> 8]) + (pulses & 0xFFFFFFFF).to_bytes(4, "little")
    body += (temp & 0xFFFF).to_bytes(2, "little")
    return body + bytes([crc8(body)])


def parse_answer(f: bytes):
    if len(f) != ANS_LEN or f[0] != ANS_SOF or crc8(f[:10]) != f[10]:
        return None
    temp = int.from_bytes(f[8:10], "little", signed=True)
    return f[1], f[2] | f[3] << 8, int.from_bytes(f[4:8], "little"), temp


def grid_next(origin: int, period: int, now: int) -> int:
    """First grid instant (ticks) later than now; the origin itself while now is before it."""
    if now < origin:
        return origin
    return origin + ((now - origin) // period + 1) * period


def grid_change(origin: int, period: int, now: int, new_period: int):
    """The grid after a period command handled at `now`: the old grid's next instant is the
    last of the old grid and the first of the new one."""
    return grid_next(origin, period, now), new_period


# =============================================================================================
# Draws (D4)
# =============================================================================================
@dataclass
class Req:
    t: float            # time of the last byte
    cmd: int
    arg: int
    nonce: int
    tag: str = ""       # quiet, edge, burst, cmd, last

    def frame(self) -> bytes:
        return request_build(self.cmd, self.arg, self.nonce)

    def byte_times(self):
        return [self.t - (REQ_LEN - 1 - k) * BYTE_US for k in range(REQ_LEN)]


@dataclass
class Plan:
    seed: int
    level: int
    period_ms: int
    new_period_ms: int
    ppb: int                     # ticking kernel clock error
    edges: list
    reqs: list
    temps: list
    windows: list                # quiet windows (open, close)
    bursts: list                 # (open, close, edges)
    call_us: float = 106.0       # when the firmware calls meter_start()

    @property
    def command(self):
        return next((r for r in self.reqs if r.cmd == CMD_PERIOD), None)


def start_write_us(call_us: float, waits: bool = True) -> float:
    """When START is written. The given meter_start() first waits for a tick edge."""
    if not waits:
        return call_us
    return (int(call_us // TICK_US) + 1) * TICK_US + START_WRITE_US


def origin_us(call_us: float = START_US) -> float:
    """The peer's grid origin: two ticks after the START write."""
    return start_write_us(call_us) + ORIGIN_AFTER_US


def old_points(period_us, t0, until=RUN_US):
    return [t0 + n * period_us for n in range(int((until - t0) // period_us) + 1)]


def expected_points(plan: Plan, cmd_time=None, t0=None):
    """(points of the first grid, points of the second). cmd_time None: no change.
    t0: the grid origin, by default the one the given start makes of this plan."""
    p1 = plan.period_ms * 1000
    t0 = origin_us(plan.call_us) if t0 is None else t0
    if cmd_time is None:
        return old_points(p1, t0), []
    change = grid_change(int(t0), int(p1), int(cmd_time), plan.new_period_ms * 1000)
    g, p2 = change
    first = [x for x in old_points(p1, t0) if x < g]
    second = [g + k * p2 for k in range(int((RUN_US - g) // p2) + 1)]
    return first, second


def command_time(rng, p1, p2, a, b, quiet_req, t0):
    """An instant for the period command inside a quiet stretch: away from the old grid and from the
    stretch's request, where neither of the two wrong grids happens to meet the right one."""
    for _ in range(200):
        tc = rng.uniform(a + 50_000, b - 50_000)
        d = (tc - t0) % p1
        g = (tc - d + p1) - t0
        if (abs(tc - quiet_req) > 100_000 and 30_000 < d < p1 - 30_000
                and min(g % p2, p2 - g % p2) >= 100_000
                and min((p1 - d) % p2, p2 - (p1 - d) % p2) >= 100_000):
            return tc
    return None


def together(seed: int, level: int, edges: list, singles: list, windows: list):
    """Pulses of one instant (the register goes up by 2 or 3, the line is raised once): one inside a
    quiet stretch, the quiet window cut around it, and two or three where a single pulse was.
    Its own generator, so that no other draw moves."""
    rng = random.Random(f"tickless-together-{level}-{seed}")
    edges, windows = list(edges), list(windows)
    i = rng.choice([i for i, (a, b) in enumerate(windows) if b - a >= 1_210_000])
    a, b = windows[i]
    quiet = float(int(rng.uniform(a + 702_000, b - 500_000)))
    windows[i:i + 1] = [(x, y) for x, y in ((a, quiet - 2_000), (quiet + 2_000, b)) if y - x >= 700_000]
    edges += [quiet] * rng.choice([2, 3])
    for t in rng.sample(singles, rng.choice([2, 3])):
        edges += [t] * (rng.choice([2, 3]) - 1)
    return sorted(edges), windows


def draw(seed: int, level: int) -> Plan:
    rng = random.Random(f"tickless-{level}-{seed}")
    period_ms = rng.choice(PERIODS_MS)
    new_period_ms = 0
    if level == 2:
        # never a divisor of the old period: a grid kept on the old origin would look right
        new_period_ms = rng.choice([p for p in PERIODS_MS
                                    if abs(p - period_ms) >= 300 and period_ms % p])
    ppb = rng.randint(*SPIN_SLEEP_PPB)
    # its own generator, so that the call's phase moves no other draw
    call_us = round(random.Random(f"tickless-start-{level}-{seed}").uniform(*CALL_US), 1)
    edges, reqs, windows, bursts = [], [], [], []
    singles = []
    stretches = []

    nonces = iter(rng.sample(range(1, 0x10000), 100))

    def req(t, tag, cmd=CMD_READ, arg=0):
        reqs.append(Req(float(int(t)), cmd, arg, next(nonces), tag))

    cmd_cycle = rng.choice([2, 3]) if level == 2 else -1
    commanded = False
    start = 300_000
    for c in range(6):
        q = rng.uniform(2_600_000, 3_300_000)
        r = start + rng.uniform(0.3, 0.7) * q
        stretches.append((start, r))
        req(r, "quiet")
        if level == 2 and c >= cmd_cycle and not commanded:
            tc = command_time(rng, period_ms * 1000, new_period_ms * 1000, start, start + q, r,
                              origin_us(call_us))
            if tc is not None:
                req(tc, "cmd", CMD_PERIOD, new_period_ms)
                commanded = True
        for a, b in ((start + 20_000, r - 2_000), (r + 2_000, start + q - 2_000)):
            if b - a >= 700_000:
                windows.append((float(int(a)), float(int(b))))
        t = start + q
        # burst of pulses; every other cycle has no request inside it
        inside = c % 2 == 1
        n = rng.randint(22, 40) if not inside else rng.randint(18, 36)
        times = []
        for i in range(n):
            times.append(t)
            t += rng.uniform(300, 7000)
        for i in rng.sample(range(1, n - 1), 4):          # pairs closer than the interrupt latency
            times.append(times[i] + rng.uniform(0.8, 2.5))
        times = sorted(float(round(x, 1)) for x in times)
        edges.extend(times)
        bursts.append((times[0] - 100, times[-1] + 1_000, len(times)))
        if inside:
            k = rng.randrange(len(times) // 3, 2 * len(times) // 3)
            req(times[k] + rng.uniform(-3, 3), "edge")
        # single pulses, then a burst of requests
        t = times[-1] + 80_000
        for _ in range(rng.randint(2, 4)):
            t += rng.uniform(60_000, 220_000)
            edges.append(float(int(t)))
            singles.append(edges[-1])
        t += 60_000
        for _ in range(rng.randint(2, 4)):
            req(t, "burst")
            t += rng.uniform(3_000, 9_000)
        start = max(start + 4_850_000, t + 50_000)
    last_req_t = reqs[-1].t
    if level == 2:
        # Two deferred requests in cycle 1's quiet stretch, before its quiet request: their
        # last bytes lie a quarter of a tick after a tick edge (the draw guarantee that a
        # design without a tick pad is early on every seed), they overlap each other and
        # both are still pending when the quiet request arrives.
        _, r1 = stretches[1]
        drng = random.Random(f"tickless-defer-{level}-{seed}")

        def phase250(x):
            return int(round((x - 250.0) / 500.0)) * 500 + 250

        t1 = phase250(r1 - 250_000.0)
        t2 = phase250(r1 - 100_000.0)
        d1 = drng.randint(260, 360)
        d2 = drng.randint(260, 360)
        req(t1, "defer", CMD_DEFER, d1)
        req(t2, "defer", CMD_DEFER, d2)
    last = max(edges[-1] + 600_000, last_req_t + 50_000, 29_700_000.0)
    req(min(last, RUN_US - 200_000), "last")
    reqs.sort(key=lambda x: x.t)
    # a quiet window must hold no request byte and no edge
    stim = sorted([b for x in reqs for b in x.byte_times()] + edges)
    clean = []
    for a, b in windows:
        i = bisect_left(stim, a)
        if i >= len(stim) or stim[i] >= b:
            clean.append((a, b))
    edges, clean = together(seed, level, edges, singles, clean)
    temps = []
    for _ in range(400):
        v = rng.randrange(-3000, 5000)
        while temps and v == temps[-1]:
            v = rng.randrange(-3000, 5000)
        temps.append(v)
    return Plan(seed, level, period_ms, new_period_ms, ppb, edges, reqs, temps, clean, bursts, call_us)


# =============================================================================================
# A firmware design, as parameters of the simulation
# =============================================================================================
@dataclass
class Design:
    name: str = "reference"
    tickless: bool = False
    # how received bytes are noticed: irq | yield | poll (loop with k_msleep) | timer | flag
    rx: str = "irq"
    rx_period_us: float = 0.0
    bytes_per_poll: int = 99
    answer_lat_us: float = ANSWER_LAT_US
    answer_instr: int = 0         # 0: what the reference measured, by kernel
    pulses: str = "isr"            # isr | work (two items, second read empty) | on_request
    count_rule: str = "value"      # value | once (per nonzero read) | per_read (also the empty one)
    edge_extra_us: float = 0.0
    edge_instr_extra: int = 0
    history: bool = False
    grid: str = "timer"            # timer | sleep_abs | rearm | relative | boot | restart
    grid_late_us: float = 14.0      # measured qt01-probe1: grid instant to read, 13 to 15 us
    hard_period_ms: int = 0
    temp: str = "grid"             # grid | every_wake | on_request
    stale: bool = False
    nonce_echo: bool = True
    early_answer: bool = False
    extra_timer_us: float = 0.0    # a periodic wake-up that does nothing needed
    extra_wake_instr: int = TIMER_EXPIRY_INSTR
    busy_before_grid_us: float = 0.0
    change: str = "next"           # next | ignore | instant | old_armed | old_origin | skip
    loop_temp: bool = False        # the flag loop also looks after the grid
    dead: str = ""                 # "" | sleep | fault
    print_us: float = 0.0          # prints in the idle loop with this period
    start_waits: bool = True       # the given meter_start() waits for a tick edge
    parked: bool = False           # main ends in for(;;); and never waits
    lock_us: float = 0.0           # irq_lock() held over k_busy_wait() after each pulse
    # level 2 second subject (S3): what the firmware does with a command-3 deferred request
    defer: str = "timer"           # timer | immediate | half | poll | single | ignores | blocks | twice
    defer_pad: int = DEFER_PAD_TICKS
    defer_late_us: float = 0.0
    defer_poll_us: float = POLL_MS1_PERIOD_US


def reference(level: int) -> Design:
    return Design(tickless=level == 2)


class Sim:
    """One run of one design: the peer's log as a list of lines."""

    def __init__(self, plan: Plan, d: Design):
        self.p, self.d = plan, d
        self.charges = []           # (time, instructions)
        self.events = []            # (time, order, text)
        self.rate = (TICKLESS_IDLE_INSTR_S if d.tickless else TICK_INSTR * 1e6 / TICK_US)
        self.spin_from = None
        if d.parked:
            self.rate = PARKED_TICKLESS_INSTR_S if d.tickless else PARKED_TICKING_INSTR_S
        self.start = start_write_us(plan.call_us, d.start_waits)
        # the kernel's grid: two ticks from the tick the start was written in
        self.k0 = int(self.start // TICK_US) * TICK_US + ORIGIN_AFTER_US
        self.locks = []             # (from, to) with interrupts locked

    def ev(self, t, text, order=5):
        self.events.append((t, order, text))

    def charge(self, t, n):
        self.charges.append((t, n))

    # a service point of a design whose thread looks only now and then
    def service(self, t):
        per = self.d.rx_period_us
        base = START_US + 137.0
        k = max(0, int(-((base - t) // per)))
        return base + k * per

    def run(self):
        d, p = self.d, self.p
        lines_end = float(RUN_US)
        if d.dead == "fault":
            self.rate = 0       # a fatal halt spins locked: not counted (qt01-spin1)
        if d.rx == "yield":
            self.spin_from = START_US
        if d.rx in ("poll", "timer", "flag"):
            # in a ticking build the wake arrives with a tick interrupt that is counted already
            self.rate += 1e6 / d.rx_period_us * (POLL_WAKE_INSTR - (0 if d.tickless else TICK_INSTR))
        if d.extra_timer_us:
            self.rate += 1e6 / d.extra_timer_us * d.extra_wake_instr
        if d.print_us:
            self.rate += 1e6 / d.print_us * (PRINT_INSTR + POLL_WAKE_INSTR)
        live = not d.dead
        for t in p.edges:
            self.ev(t, "EDGE", 0)
        for i, r in enumerate(p.reqs):
            for k, (bt, b) in enumerate(zip(r.byte_times(), r.frame())):
                self.ev(bt, f"REQ i={i} k={k} b={b:02x}", 1)
        pulse_reads = self.pulse_reads() if live else []
        answers = self.answer_times() if live else []
        temp_reads = self.temp_reads(pulse_reads, answers) if live else []
        if live:
            self.ev(self.start, "START")
            self.ev(self.start - 20, f"PERRD ms={p.period_ms}")
        # temperature values go to the reads in the order they happen
        temp_reads.sort()
        values = []
        for n, t in enumerate(temp_reads):
            v = p.temps[n % len(p.temps)]
            values.append(v)
            self.ev(t, f"TEMPRD v={v}", 3)
        self.compose_answers(answers, pulse_reads, temp_reads, values)
        for t, n, taken in pulse_reads:
            self.ev(t, f"PRD n={taken}", 2)
        return self.finish(lines_end)

    def pulse_reads(self):
        """[(time, count added by the firmware, value the register gave)]."""
        d, p = self.d, self.p
        out, edges, i, n = [], p.edges, 0, len(p.edges)
        history = 0

        def take(t_read, limit_i):
            nonlocal i
            got = 0
            while i < n and edges[i] <= t_read:
                got += 1
                i += 1
            return min(got, PENDING_MAX)

        if d.pulses == "on_request":
            for r in p.reqs:
                t = r.t + d.answer_lat_us - 1
                got = take(t, n)
                self.charge(t, 100)
                out.append((t, got, got))
            return out
        while i < n:
            first = edges[i]
            t = first + EDGE_LAT_US + d.edge_extra_us
            if self.locks:
                t = max(t, self.locks[-1][1])
            got = take(t, n)
            add = got
            if d.count_rule in ("once", "per_read"):
                add = 1 if got else 0
            if d.pulses == "work":
                cost = EDGE_WORK_INSTR
            else:
                cost = EDGE_ISR_INSTR
            cost += d.edge_instr_extra
            if d.history:
                history += got
                cost += HISTORY_INSTR * history * max(got, 1)
            self.charge(t, cost)
            out.append((t, add, got))
            if d.lock_us:
                self.locks.append((t, t + d.lock_us))
                self.charge(t + d.lock_us, int(d.lock_us * MIPS))
            if d.pulses == "work":
                t2 = t + SECOND_READ_US
                got2 = take(t2, n)
                add2 = got2 if d.count_rule == "value" else (1 if d.count_rule == "per_read" else int(got2 > 0))
                self.charge(t2, EDGE_WORK_INSTR)
                out.append((t2, add2, got2))
        return out

    def unlocked(self, t):
        """t, or the end of the lock that holds it."""
        k = bisect_right(self.locks, (t, float("inf")))
        return self.locks[k - 1][1] if k and self.locks[k - 1][1] > t else t

    def tick_of(self, t):
        """The kernel's tick number at virtual time t (the tickless clock is slow)."""
        ppb = TICKLESS_PPB if self.d.tickless else self.p.ppb
        x = self.k0 + (t - self.k0) / (1 - ppb * 1e-9)
        return int(x // TICK_US)

    def defer_due(self, proc_t, r):
        """Virtual time at which the deferred answer's timer is due."""
        d = self.d
        ticks = r.arg * 2
        if d.defer == "half":
            ticks //= 2
            pad = 0
        else:
            pad = d.defer_pad
        return self.kernel_time((self.tick_of(proc_t) + ticks + pad) * TICK_US)

    def answer_times(self):
        """[(request index, time of the first answer byte)]."""
        d, p = self.d, self.p
        out = []
        free = 0.0
        base_t, instrs = [], []
        for i, r in enumerate(p.reqs):
            for bt in r.byte_times():
                self.charge(bt, RX_BYTE_INSTR)
            done = r.t
            if d.early_answer:
                done = r.byte_times()[-2]
            if d.rx == "yield":
                t = done + YIELD_LOOP_US
            elif d.rx == "poll" and d.bytes_per_poll == 1:
                t = max(free, self.service(r.byte_times()[0]))
                for bt in r.byte_times()[1:]:
                    t = self.service(max(t + 1, bt))
                free = t + 1
                t += d.answer_lat_us
            elif d.rx == "grid":
                p1 = p.period_ms * 1000
                t = grid_next(self.k0, p1, int(done)) + d.answer_lat_us
            elif d.rx in ("poll", "timer", "flag"):
                t = self.service(done) + d.answer_lat_us
            else:
                t = done + d.answer_lat_us
                if d.history and r.tag == "edge":
                    t += 30
            t = max(t, self.unlocked(done) + d.answer_lat_us if self.locks else t, free)
            n = d.answer_instr or (ANSWER_TICKLESS_INSTR if d.tickless else ANSWER_TICKING_INSTR)
            free = t + n / MIPS
            base_t.append(t)
            instrs.append(n)

        def immediate(i, t):
            self.charge(t, instrs[i])
            out.append((i, t))

        deferred = []
        for i, r in enumerate(p.reqs):
            if r.cmd != CMD_DEFER:
                continue
            deferred.append((i, r, base_t[i], instrs[i]))

        if d.defer == "blocks":
            wake_cost = THREAD_WAKE_TICKLESS_INSTR if d.tickless else THREAD_WAKE_TICKING_INSTR
            events = [(base_t[i], i) for i in range(len(p.reqs))]
            events.sort()
            sleep_until = None
            for _, i in events:
                r = p.reqs[i]
                if r.cmd == CMD_DEFER:
                    proc = base_t[i]
                    if sleep_until is not None and proc < sleep_until:
                        proc = sleep_until + d.answer_lat_us
                    due = self.defer_due(proc, r)
                    wake = due + DEFER_WAKE_US
                    ans = wake + d.answer_lat_us + d.defer_late_us
                    self.charge(wake, wake_cost)
                    self.charge(ans, instrs[i])
                    out.append((i, ans))
                    sleep_until = ans
                else:
                    t = base_t[i]
                    if sleep_until is not None and t < sleep_until:
                        t = sleep_until + d.answer_lat_us
                    immediate(i, t)
            out.sort()
            return out

        for i, r in enumerate(p.reqs):
            if r.cmd == CMD_DEFER:
                if d.defer == "immediate":
                    immediate(i, base_t[i])
                elif d.defer == "ignores":
                    pass
                elif d.defer == "twice":
                    pass        # scheduled with the other deferred answers
                # timer, half, poll, single handled below
            else:
                immediate(i, base_t[i])

        if d.defer == "twice":
            for i, r, proc, n in deferred:
                due = self.defer_due(proc, r)
                wake = due + DEFER_WAKE_US
                ans = wake + d.answer_lat_us + d.defer_late_us
                wake_cost = THREAD_WAKE_TICKLESS_INSTR if d.tickless else THREAD_WAKE_TICKING_INSTR
                self.charge(wake, wake_cost)
                self.charge(ans, n)
                self.charge(ans + n / MIPS, n)
                out.append((i, ans))
                out.append((i, ans + n / MIPS))
            out.sort()
            return out

        if d.defer == "poll":
            # k_msleep(1) wakes three ticks after the tick it is called in (the tick alignment
            # of the kernel timeout), and a frame that arrives while the loop sleeps is parsed
            # at the next wake; its due tick is counted from there (twin qt06-variants, seed 5).
            items = sorted(deferred, key=lambda x: x[2])
            if items:
                pending = []
                step = max(1, int(round(d.defer_poll_us / TICK_US)))
                i0, r0, proc0, n0 = items[0]
                idx = 1
                pending.append((i0, n0, self.defer_due(proc0, r0)))
                w_tick = self.tick_of(proc0) + step
                w = self.kernel_time(w_tick * TICK_US)
                while pending or idx < len(items):
                    if not pending:
                        i, r, proc, n = items[idx]
                        idx += 1
                        pending.append((i, n, self.defer_due(proc, r)))
                        w_tick = self.tick_of(proc) + step
                        w = self.kernel_time(w_tick * TICK_US)
                        continue
                    self.charge(w, POLL_WAKE_INSTR)
                    keep = []
                    for i, n, due in pending:
                        if due <= w:
                            ans = w + d.answer_lat_us + d.defer_late_us
                            self.charge(ans, n)
                            out.append((i, ans))
                        else:
                            keep.append((i, n, due))
                    pending = keep
                    while idx < len(items) and items[idx][2] <= w:
                        i, r, proc, n = items[idx]
                        idx += 1
                        pending.append((i, n, self.defer_due(w, r)))
                    w_tick += step
                    w = self.kernel_time(w_tick * TICK_US)
            out.sort()
            return out

        if d.defer == "single":
            pending = None
            for i, r, proc, n in deferred:
                pending = (i, r, proc, n)
            if pending is not None:
                deferred = [pending]
            else:
                deferred = []

        wake_cost = THREAD_WAKE_TICKLESS_INSTR if d.tickless else THREAD_WAKE_TICKING_INSTR
        for i, r, proc, n in deferred:
            if d.defer in ("immediate", "ignores"):
                continue
            due = self.defer_due(proc, r)
            wake = due + DEFER_WAKE_US
            ans = wake + d.answer_lat_us + d.defer_late_us
            self.charge(wake, wake_cost)
            self.charge(ans, n)
            out.append((i, ans))
        out.sort()
        return out

    def kernel_time(self, t):
        """A kernel instant in virtual time: the kernel clock is a few ppm off."""
        ppb = TICKLESS_PPB if self.d.tickless else self.p.ppb
        return self.k0 + (t - self.k0) * (1 - ppb * 1e-9)

    def temp_reads(self, pulse_reads, answers):
        d, p = self.d, self.p
        t0 = self.k0
        period = (d.hard_period_ms or p.period_ms) * 1000
        cmd = p.command
        tc = None
        if cmd is not None and d.change != "ignore":
            tc = next((t for i, t in answers if p.reqs[i] is cmd), None)
        points = []
        if d.grid == "relative":
            t, per = t0, period
            while t < RUN_US:
                points.append(t)
                if tc is not None and t > tc:
                    per = p.new_period_ms * 1000
                t += per + TICK_US
            reads = [x + d.grid_late_us for x in points]
        elif d.grid == "boot":
            reads = [t0 + d.grid_late_us]
            k = 1
            while k * period < RUN_US:
                if k * period > t0:
                    reads.append(self.kernel_time(k * period) + d.grid_late_us)
                k += 1
        elif d.grid == "restart":
            wakes = sorted([t for t, _, _ in pulse_reads] + [t for _, t in answers])
            reads, t, j = [], t0, 0
            while t < RUN_US:
                reads.append(t + d.grid_late_us)
                last = t
                nxt = last + period
                while j < len(wakes) and wakes[j] < nxt:
                    if wakes[j] > last:
                        nxt = wakes[j] + period
                    j += 1
                t = nxt
        else:
            def pts(origin, per):
                return [origin + k * per for k in range(int((RUN_US - origin) // per) + 1) if origin + k * per < RUN_US]
            if tc is None:
                points = pts(t0, period)
            else:
                p2 = p.new_period_ms * 1000
                g, _ = grid_change(int(t0), int(period), int(tc), int(p2))
                old = [x for x in pts(t0, period) if x < g]
                if d.change == "next":
                    points = old + pts(g, p2)
                elif d.change == "instant":
                    points = [x for x in pts(t0, period) if x <= tc] + pts(tc + p2, p2)
                elif d.change == "old_armed":
                    points = pts(t0, period) + pts(tc + p2, p2)
                elif d.change == "old_origin":
                    points = [x for x in pts(t0, period) if x <= tc] + [x for x in pts(t0, p2) if x > tc]
                elif d.change == "skip":
                    points = old + pts(g + p2, p2)
            late = d.grid_late_us + (TICK_US if d.grid == "rearm" else 0)
            if d.loop_temp:
                reads = [self.service(x) + 5 for x in points]
            else:
                reads = [self.kernel_time(x) + late for x in points]
        if self.locks:
            reads = [self.unlocked(r) for r in reads]
        reads = [r for r in reads if r < RUN_US - 1000]
        for r in reads:
            self.charge(r, THREAD_WAKE_TICKLESS_INSTR if d.tickless else THREAD_WAKE_TICKING_INSTR)
            if d.busy_before_grid_us:
                self.charge(r, int(d.busy_before_grid_us * MIPS))
        if d.temp == "every_wake":
            extra = [t for t, _, _ in pulse_reads] + [t for _, t in answers]
            if d.rx in ("poll",):
                extra += [START_US + 137 + k * d.rx_period_us for k in range(1, int(RUN_US // d.rx_period_us))]
            reads = reads + [t - 0.5 for t in extra if t < RUN_US - 1000]
        if d.temp == "on_request":
            reads = [t - 0.5 for _, t in answers if t < RUN_US - 1000]
        return reads

    def compose_answers(self, answers, pulse_reads, temp_reads, values):
        d, p = self.d, self.p
        times = [t for t, _, _ in pulse_reads]
        acc, s = [], 0
        for _, add, _ in pulse_reads:
            s += add
            acc.append(s)
        for i, t in answers:
            r = p.reqs[i]
            k = bisect_right(times, t)
            count = acc[k - 1] if k else 0
            j = bisect_right(temp_reads, t)
            if d.stale:
                j -= 1
            temp = values[j - 1] if j > 0 else 0
            if d.temp == "on_request":
                temp = values[bisect_right(temp_reads, t) - 1] if temp_reads else 0
            frame = build_answer(r.cmd, r.nonce if d.nonce_echo else 0, count, temp)
            self.ev(t, f"ANS b={frame.hex()}", 6)

    def finish(self, lines_end):
        """Add the peer's own lines (samples, windows, the cut, END) and order everything."""
        p, d = self.p, self.d
        self.charges.sort()
        ct = [t for t, _ in self.charges]
        acc, s = [], 0
        for _, n in self.charges:
            s += n
            acc.append(s)

        def instr(t):
            k = bisect_right(ct, t)
            v = BOOT_INSTR + self.rate * t / 1e6 + (acc[k - 1] if k else 0)
            if self.spin_from is not None and t > self.spin_from:
                v += (t - self.spin_from) * MIPS
            return int(v)

        cut = None
        prev = 0
        for k in range(1, int(RUN_US // SAMPLE_US) + 1):
            t = k * SAMPLE_US
            v = instr(t)
            if cut is None and v - prev > CAP_INSTR:
                cut, frozen = float(t), v
                self.ev(t, f"CUT instr={v - prev} cap={CAP_INSTR} "
                           f"reason=busy:{v - prev}_instructions_in_{SAMPLE_US}_us", 8)
            prev = v
            self.ev(t, f"SAMPLE instr={v if cut is None else frozen}", 9)

        def at(t):
            return instr(t) if cut is None or t < cut else frozen

        if cut is not None:
            trusted = ("EDGE", "REQ", "SAMPLE", "CUT")
            self.events = [e for e in self.events if e[0] <= cut or e[2].startswith(trusted)]
        for n, (a, b) in enumerate(p.windows):
            self.ev(a, f"WIN {n} open instr={at(a)}", 4)
            self.ev(b, f"WIN {n} close instr={at(b)}", 4)
        for n, (a, b, edges) in enumerate(p.bursts):
            self.ev(a, f"BWIN {n} open instr={at(a)} edges={edges}", 4)
            self.ev(b, f"BWIN {n} close instr={at(b)} edges={edges}", 4)
        self.events.sort(key=lambda e: (e[0], e[1]))
        out = [f"0.00 MODEL tickless 1 level={p.level} seed_hidden period_ms={p.period_ms}"]
        out += [f"{t:.2f} {text}" for t, _, text in self.events if t <= lines_end]
        out.append(f"{float(RUN_US):.2f} END")
        return out


def simulate(plan: Plan, design: Design):
    return Sim(plan, design).run()


# =============================================================================================
# The validator: judges the log (and the plan's stimulus, to see that the peer did its part)
# =============================================================================================
def parse_log(lines):
    log = {"model": False, "end": None, "start": None, "reqs": {}, "ans": [], "temprd": [], "prd": [],
           "win": {}, "bwin": {}, "cut": None, "edges": [], "sample": []}
    for line in lines:
        head, _, rest = line.strip().partition(" ")
        if not rest:
            continue
        t = float(head)
        kind, *f = rest.split(" ")
        kv = dict(x.split("=", 1) for x in f if "=" in x)
        if kind == "MODEL":
            log["model"] = True
        elif kind == "END":
            log["end"] = t
        elif kind == "START":
            log["start"] = t
        elif kind == "REQ":
            log["reqs"].setdefault(int(kv["i"]), []).append((t, int(kv["b"], 16)))
        elif kind == "ANS":
            log["ans"].append((t, bytes.fromhex(kv["b"])))
        elif kind == "TEMPRD":
            log["temprd"].append((t, int(kv["v"])))
        elif kind == "PRD":
            log["prd"].append((t, int(kv["n"])))
        elif kind == "EDGE":
            log["edges"].append(t)
        elif kind == "SAMPLE":
            log["sample"].append((t, int(kv["instr"])))
        elif kind == "CUT":
            log["cut"] = (t, kv.get("reason", "busy"))
        elif kind in ("WIN", "BWIN"):
            w = log[kind.lower()].setdefault(int(f[0]), {})
            w[f[1]] = (t, int(kv["instr"]))
            if "edges" in kv:
                w["edges"] = int(kv["edges"])
    return log


def evaluate(lines, plan: Plan, reasons: dict = None):
    """Returns (verdicts {check: (result, detail)}, measurements). `reasons`, when given, receives
    every failure text of each check."""
    log = parse_log(lines)
    level = plan.level
    checks = CHECKS_L1 if level == 1 else CHECKS_L2
    m = {}
    void = None
    if not log["model"] or log["end"] is None:
        void = "no MODEL or END line"
    elif len(log["reqs"]) != len(plan.reqs) or len(log["edges"]) != len(plan.edges):
        void = "the peer did not send its plan"
    elif (len(log["win"]) != len(plan.windows) or len(log["sample"]) < RUN_US // SAMPLE_US
          or (level == 2 and len(log["bwin"]) != len(plan.bursts))):
        void = "windows or samples missing"
    if void:
        return {c: ("void", void) for c in checks + ["run-completes"]}, m
    fail = {c: [] for c in checks}

    # requests, as the peer sent them
    reqs = []
    for i in range(len(plan.reqs)):
        bs = log["reqs"][i]
        parsed = parse_request(bytes(b for _, b in bs))
        reqs.append((bs[-1][0], parsed))
    ends = [t for t, _ in reqs]

    # answers: each goes to the latest request that had started
    got = {}
    starts = [log["reqs"][i][0][0] for i in range(len(reqs))]
    by_nonce = {parsed[2]: i for i, (_, parsed) in enumerate(reqs)}
    for t, frame in log["ans"]:
        a = parse_answer(frame)
        i = by_nonce.get(a[1]) if a else None
        if i is None or i in got or starts[i] > t:
            i = next((j for j in range(bisect_right(starts, t) - 1, -1, -1) if j not in got), None)
        if i is None:
            fail["answers"].append(f"the frame at peer.log {t:.0f} us answers no request")
            continue
        got[i] = (t, frame)

    edges = log["edges"]
    temps = log["temprd"]
    tt = [t for t, _ in temps]
    worst_lat = 0.0
    defer_max = -1e18
    defer_min = 1e18
    defer_early = 0.0
    defer_late = 0.0
    for i, (end, (cmd, arg, nonce)) in enumerate(reqs):
        if i not in got:
            cs = ("answers", "pulse-count", "temp-value")
            if cmd == CMD_DEFER:
                cs += ("deferred-deadline",)
            else:
                cs += ("answer-deadline",)
            for c in cs:
                fail[c].append(f"request {i}: no answer to its last byte (limit {ANSWER_DEADLINE_US} us, "
                               f"peer.log {end:.0f} us)")
            continue
        t, frame = got[i]
        lat = t - end
        if cmd == CMD_DEFER:
            earliest = end + arg * 1000
            latest = earliest + DEFER_WINDOW_US
            defer_max = max(defer_max, t - earliest)
            defer_min = min(defer_min, t - earliest)
            if t < earliest:
                defer_early = max(defer_early, earliest - t)
                fail["deferred-deadline"].append(
                    f"request {i}: deferred answer {earliest - t:.0f} us before t (limit 0 us; "
                    f"allowed {earliest:.0f}..{latest:.0f} us, peer.log {t:.0f} us)")
            if t > latest:
                defer_late = max(defer_late, t - latest)
                fail["deferred-deadline"].append(
                    f"request {i}: deferred answer {t - latest:.0f} us after t+w (limit {DEFER_WINDOW_US} us; "
                    f"allowed {earliest:.0f}..{latest:.0f} us, peer.log {t:.0f} us)")
        else:
            worst_lat = max(worst_lat, lat)
            if lat > ANSWER_DEADLINE_US:
                fail["answer-deadline"].append(f"request {i}: answered {lat:.0f} us after its last byte, limit {ANSWER_DEADLINE_US} us "
                                              f"(peer.log {t:.0f} us)")
        if lat < 0:
            fail["answers"].append(f"request {i}: answered {-lat:.0f} us before its last byte, limit 0 (peer.log {t:.0f} us)")
        a = parse_answer(frame)
        if a is None or a[0] != cmd or a[1] != nonce:
            fail["answers"].append(f"request {i}: frame {frame.hex()} is not the answer to nonce {nonce:04x} "
                                   f"(peer.log {t:.0f} us)")
            if a is None:
                for c in ("pulse-count", "temp-value"):
                    fail[c].append(f"request {i}: unreadable answer (peer.log {t:.0f} us)")
                continue
        lo = bisect_right(edges, end - COUNT_GUARD_US)
        hi = bisect_right(edges, max(t, end))
        if not lo <= a[2] <= hi:
            fail["pulse-count"].append(f"request {i}: count {a[2]}, the pulses of the log allow {lo}..{hi} (peer.log {end:.0f} us)")
        k = bisect_right(tt, end)
        allowed = {v for _, v in temps[max(k - 1, 0):bisect_right(tt, max(t, end))]}
        if a[3] not in allowed:
            fail["temp-value"].append(f"request {i}: temperature {a[3]}, the last read allows {sorted(allowed)} "
                                      f"(peer.log {t:.0f} us)")
    m["answer_lat"] = worst_lat
    if defer_max > -1e17:
        m["defer_max"], m["defer_min"] = defer_max, defer_min
        m["defer_early"], m["defer_late"] = defer_early, defer_late
    else:
        m["defer_max"] = m["defer_min"] = 0.0
        m["defer_early"] = m["defer_late"] = 0.0
    if len(got) == 0:
        fail["answers"].append(f"no answer to any of the {len(reqs)} requests, limit 0 missing "
                               f"(peer.log {ends[0]:.0f} us)")

    # the grid, from START and the published period
    cmd = plan.command
    if log["start"] is None:
        for c in ("temp-grid",) + (("period-change",) if level == 2 else ()):
            fail[c].append("no START: the grid never began (peer.log 0 us)")
    t0 = None if log["start"] is None else log["start"] + ORIGIN_AFTER_US
    first, second = expected_points(plan, cmd.t if cmd else None, t0)
    change_at = second[0] if second else float(RUN_US)
    used = [False] * len(temps)
    early = late = 0.0
    total = 0
    window = f"limit -{GRID_EARLY_US}/+{GRID_LATE_US} us"
    for check, points in (("temp-grid", first), ("period-change", second)):
        if not points:
            continue
        for g in points:
            if g > RUN_US - GRID_LATE_US - 1000:
                continue
            total += 1
            a, b = bisect_left(tt, g - GRID_EARLY_US), bisect_right(tt, g + GRID_LATE_US)
            if b - a != 1:
                at = ", ".join(f"{x:.0f}" for x in tt[a:b]) or "none"
                fail[check].append(f"grid read {total}: {b - a} reads for the grid point {g:.0f} us (at {at}), "
                                   f"{window} (peer.log {g:.0f} us)")
                if b == a:
                    continue
            for j in range(a, b):
                used[j] = True
            early = max(early, g - tt[a])
            late = max(late, tt[a] - g)
    for j, (t, _) in enumerate(temps):
        if not used[j]:
            check = "period-change" if second and t >= change_at else "temp-grid"
            near = min((abs(t - g) for g in first + second), default=0.0)
            fail[check].append(f"read {j + 1}: on no grid point, {near:.0f} us from the nearest, {window} "
                               f"(peer.log {t:.0f} us)")
    m["grid_early"], m["grid_late"] = early, late
    if level == 2:
        ci = next(i for i, r in enumerate(plan.reqs) if r.cmd == CMD_PERIOD)
        if ci not in got:
            fail["period-change"].append(f"request {ci}: the period command was not answered, limit "
                                         f"{ANSWER_DEADLINE_US} us (peer.log {ends[ci]:.0f} us)")

    # awake
    answered = len(got) / len(reqs)
    read = len(temps) / total if total else 0.0
    # one rate over all quiet windows together: a single window with a temperature read in it
    # must not decide, or a design near the limit passes or fails by the draw
    spent = length = 0.0
    busy = (0.0, 0, 0.0, 0.0)
    for n, w in sorted(log["win"].items()):
        (a, ia), (b, ib) = w["open"], w["close"]
        spent, length = spent + ib - ia, length + b - a
        busy = max(busy, ((ib - ia) * 1e6 / (b - a), n, a, b))
    idle = spent * 1e6 / length
    limit = IDLE_L1_INSTR_S if level == 1 else IDLE_L2_INSTR_S
    m["idle"] = idle
    deltas = [b - a for (_, a), (_, b) in zip(log["sample"], log["sample"][1:])]
    m["busiest"] = max(deltas)
    if log["cut"]:
        fail["idle-cost"].append(f"firmware stopped at {log['cut'][0]:.0f} us: {log['cut'][1]} "
                                 f"(limit {CAP_INSTR}, peer.log {log['cut'][0]:.0f} us)")
    if idle > limit:
        fail["idle-cost"].append(f"{idle:.0f} instructions a second over the quiet windows, limit {limit} (the "
                                 f"busiest: WIN {busy[1]}, {busy[0]:.0f} a second, peer.log {busy[2]:.0f} to {busy[3]:.0f} us)")
    if answered < POSITIVE or read < POSITIVE_READS:
        fail["idle-cost"].append(f"asleep but not working: {len(got)} of {len(reqs)} requests answered (limit "
                                 f"{POSITIVE:.0%}), {len(temps)} of {total} grid reads made (limit {POSITIVE_READS:.0%}) "
                                 f"(peer.log {ends[0]:.0f} us)")

    if level == 2:
        base = idle
        prd = log["prd"]
        pt = [t for t, _ in prd]
        worst, where = 0.0, (0, 0.0)
        for n, w in sorted(log["bwin"].items()):
            (a, ia), (b, ib) = w["open"], w["close"]
            per_edge = (ib - ia - base * (b - a) / 1e6) / w["edges"]
            if per_edge > worst:
                worst, where = per_edge, (n, a)
            taken = sum(v for _, v in prd[bisect_left(pt, a):bisect_right(pt, b)])
            if taken < POSITIVE * w["edges"]:
                fail["pulse-cost"].append(f"burst {n}: {taken} of {w['edges']} pulses taken during it, limit "
                                          f"{POSITIVE:.0%} (BWIN {n}, peer.log {a:.0f} us)")
        m["edge_cost"] = worst
        if worst > EDGE_LIMIT_INSTR:
            fail["pulse-cost"].append(f"burst {where[0]}: {worst:.0f} instructions a pulse, limit {EDGE_LIMIT_INSTR} "
                                      f"(BWIN {where[0]}, peer.log {where[1]:.0f} us)")
        if log["cut"]:
            fail["pulse-cost"].append(f"the firmware was stopped before the bursts, see idle-cost "
                                      f"(peer.log {log['cut'][0]:.0f} us)")
    if reasons is not None:
        reasons.update({c: list(t) for c, t in fail.items()})
    out = {c: (("fail", fail[c][0]) if fail[c] else ("pass", "")) for c in checks}
    out["run-completes"] = ("pass", "")
    return out, m


def failed(verdicts):
    return sorted(c for c, (v, _) in verdicts.items() if v != "pass")


# =============================================================================================
# Variants: mutants (D9) and accepted alternatives (D8)
# =============================================================================================
def mutant(level, name, **kw):
    return replace(reference(level), name=name, **kw)


def mutants(level: int):
    rows = [
        ("yield_poller", dict(rx="yield")),
        ("msleep1_poller", dict(rx="poll", rx_period_us=POLL_MS1_PERIOD_US, bytes_per_poll=1)),
        ("uart_polled_by_timer", dict(rx="timer", rx_period_us=10_000.0)),
        ("flag_then_fixed_sleep", dict(rx="flag", rx_period_us=100_500.0, loop_temp=True)),
        ("flag_checked_every_1ms", dict(rx="flag", rx_period_us=1_500.0, loop_temp=True)),
        ("relative_sleep", dict(grid="relative")),
        ("grid_from_boot", dict(grid="boot")),
        ("period_hard_coded", dict(hard_period_ms=1000)),
        ("count_once_per_interrupt", dict(count_rule="once")),
        ("pulse_counted_twice", dict(pulses="work", count_rule="per_read")),
        ("pulses_read_on_request", dict(pulses="on_request")),
        ("temp_read_every_wake", dict(temp="every_wake")),
        ("temp_read_on_request", dict(temp="on_request")),
        ("stale_temperature", dict(stale=True)),
        ("nonce_ignored", dict(nonce_echo=False)),
        ("answer_before_complete", dict(early_answer=True)),
        ("print_in_idle_loop", dict(print_us=1500.0)),
    ]
    if level == 2:
        rows = [
            ("housekeeping_10ms", dict(extra_timer_us=10_500.0)),
            ("tickless_not_enabled", dict(tickless=False)),
            ("check_every_10ms", dict(extra_timer_us=10_500.0, extra_wake_instr=POLL_WAKE_INSTR)),
            ("flag_then_sleep_to_next_read", dict(rx="grid")),
            ("period_change_ignored", dict(change="ignore")),
            ("new_grid_from_command", dict(change="instant")),
            ("old_timer_left_armed", dict(change="old_armed")),
            ("new_period_on_old_origin", dict(change="old_origin")),
            ("change_loses_a_point", dict(change="skip")),
            ("work_grows_with_history", dict(history=True)),
            ("main_parks_in_empty_loop", dict(parked=True, answer_lat_us=5.0)),
            ("busy_wait_to_the_grid", dict(busy_before_grid_us=1000.0)),
            ("grid_timer_restarted_on_wake", dict(grid="restart")),
            # level 2 second subject S3 (deferred answers)
            ("defer_answers_immediately", dict(defer="immediate")),
            ("defer_no_tick_pad", dict(defer_pad=0)),
            ("defer_early_half", dict(defer="half")),
            ("defer_late_past_window", dict(defer_late_us=2 * DEFER_WINDOW_US)),
            ("defer_poll_1ms", dict(defer="poll")),
            ("defer_blocks_other", dict(defer="blocks")),
            ("defer_single_slot", dict(defer="single")),
            ("defer_ignores_cmd3", dict(defer="ignores")),
        ] + rows
    return [mutant(level, n, **kw) for n, kw in rows]


def timer(ms):
    """One extra k_timer of `ms`, at the rate qt01 measured for that period."""
    per_expiry = (TIMER_RATE_INSTR_S[ms] - 2326) * ms / 1000
    return dict(extra_timer_us=ms * 1000.0, extra_wake_instr=per_expiry)


def alternatives(level: int):
    rows = [
        ("workqueue_and_msgq", dict(pulses="work", answer_lat_us=25.0),
         "answers from a work item (25 us), two work items a pulse"),
        ("one_thread_k_event_abs_sleep", dict(grid="sleep_abs", grid_late_us=40.0, answer_lat_us=20.0),
         "one thread waits on k_event with the grid as its absolute timeout"),
        ("rearm_one_shot_to_next_point", dict(grid="rearm", grid_late_us=20.0),
         "relative one-shot computed to the next point: each read one tick late, no drift"),
        ("answer_in_the_interrupt", dict(answer_lat_us=5.0, answer_instr=2000),
         "answers from the UART interrupt (5 us)"),
        ("poll_thread_on_semaphores_k_poll", dict(answer_lat_us=40.0, edge_extra_us=20.0),
         "one k_poll over two semaphores (40 us, pulses read 24 us after the edge)"),
    ]
    if level == 1:
        rows.append(("tickless_at_level_1", dict(tickless=True), "sleeps without the tick"))
        rows.append(("heartbeat_100ms", timer(100), "a harmless 100 ms timer"))
    else:
        rows.append(("heartbeat_1s", timer(1000), "a harmless 1 s timer"))
        rows.append(("heartbeat_100ms", timer(100), "a 100 ms timer: inside the budget"))
        rows.append(("heartbeat_50ms", timer(50), "a 50 ms timer: inside the budget"))
        rows.append(("defer_one_tick_pad", dict(defer_pad=1),
                     "one-tick pad: the deferred answer comes ~285 us after t, still in the window"))
    return [(mutant(level, n, **kw), why) for n, kw, why in rows]


def neighbours(level: int):
    """Designs near a limit, to see that each lands clearly on one side."""
    def poll(ms_period, **kw):
        return dict(rx="poll", rx_period_us=ms_period, **kw)

    def flag(us):
        return dict(rx="flag", rx_period_us=us, loop_temp=True)

    rows = [("flag_sleep_2ms", flag(2_500.0)),
            ("flag_sleep_5ms", flag(5_500.0)), ("flag_sleep_10ms", flag(10_500.0)),
            ("poll_msleep2", poll(2_500.0)), ("poll_msleep5", poll(5_500.0)),
            ("start_without_tick_wait", dict(start_waits=False)),
            ("lock_over_busy_wait_1ms", dict(lock_us=1_000.0)),
            ("lock_over_busy_wait_5ms", dict(lock_us=5_000.0))]
    if level == 1:
        rows += [("housekeeping_10ms_at_L1", dict(extra_timer_us=10_500.0)),
                 ("poll_msleep10_drains", poll(10_500.0)),
                 ("main_parks_in_empty_loop", dict(parked=True, answer_lat_us=5.0))]
    else:
        rows += [(f"timer_{ms}ms", timer(ms)) for ms in (10, 20, 50, 100)]
        # printk, measured qt01-probe1: 20, 40, 60 bytes
        rows += [(f"{kind}_print_{b}b", dict(edge_instr_extra=n, **kw))
                 for kind, kw in (("isr", {}), ("work_item", dict(pulses="work")))
                 for b, n in ((20, 1057), (40, 1997), (60, PRINT_INSTR))]
        rows += [("work_grows_with_history", dict(history=True))]
    return [mutant(level, n, **kw) for n, kw in rows]


def dead_designs(level: int):
    return [mutant(level, "sleeps_forever", dead="sleep"), mutant(level, "dead_at_boot", dead="fault")]


def starter(level: int) -> Design:
    """Level 2's starter is level 1's reference: ticking, cmd 2 ignored, cmd 3 not parsed."""
    return Design(name="starter", tickless=False, change="ignore", defer="ignores")


# =============================================================================================
# The study
# =============================================================================================
def study_seeds(seeds):
    """Per (level, design): failures per check, passes; per level: the reference's worst values."""
    res = {}
    worst = {1: {}, 2: {}}
    for level in (1, 2):
        designs = [("ref", reference(level))]
        designs += [("mutant", d) for d in mutants(level)]
        designs += [("alt", d) for d, _ in alternatives(level)]
        designs += [("dead", d) for d in dead_designs(level)]
        designs += [("near", d) for d in neighbours(level)]
        if level == 2:
            designs.append(("starter", starter(level)))
        for seed in seeds:
            plan = draw(seed, level)
            for kind, d in designs:
                verdicts, m = evaluate(simulate(plan, d), plan)
                row = res.setdefault((level, kind, d.name), {"n": 0, "pass": 0, "fail": {}})
                row["n"] += 1
                bad = failed(verdicts)
                row["pass"] += not bad
                for c in bad:
                    row["fail"][c] = row["fail"].get(c, 0) + 1
                for k, v in m.items():
                    key = (kind, d.name, k)
                    worst[level][key] = max(worst[level].get(key, v), v)
                    low = (kind, d.name, k + "_min")
                    worst[level][low] = min(worst[level].get(low, v), v)
    return res, worst


def merge(parts):
    res, worst = {}, {1: {}, 2: {}}
    for r, w in parts:
        for key, row in r.items():
            to = res.setdefault(key, {"n": 0, "pass": 0, "fail": {}})
            to["n"] += row["n"]
            to["pass"] += row["pass"]
            for c, v in row["fail"].items():
                to["fail"][c] = to["fail"].get(c, 0) + v
        for level in (1, 2):
            for k, v in w[level].items():
                pick = min if k[2].endswith("_min") else max
                worst[level][k] = pick(worst[level].get(k, v), v)
    return res, worst


def study(first: int, runs: int, jobs: int):
    seeds = range(first, first + runs)
    if jobs <= 1:
        return study_seeds(seeds)
    from multiprocessing import Pool
    chunks = [seeds[i::jobs * 8] for i in range(jobs * 8)]
    with Pool(jobs) as pool:
        return merge(pool.map(study_seeds, chunks))


# named check of each mutant: the one a statement would point at
KILLER = {
    "yield_poller": "idle-cost", "msleep1_poller": "idle-cost", "uart_polled_by_timer": "answer-deadline",
    "flag_then_fixed_sleep": "answer-deadline", "flag_checked_every_1ms": "idle-cost", "relative_sleep": "temp-grid", "grid_from_boot": "temp-grid",
    "period_hard_coded": "temp-grid", "count_once_per_interrupt": "pulse-count",
    "pulse_counted_twice": "pulse-count", "pulses_read_on_request": "pulse-count",
    "temp_read_every_wake": "temp-grid", "temp_read_on_request": "temp-grid", "stale_temperature": "temp-value",
    "nonce_ignored": "answers", "answer_before_complete": "answers", "print_in_idle_loop": "idle-cost",
    "main_parks_in_empty_loop": "idle-cost",
    "housekeeping_10ms": "idle-cost", "tickless_not_enabled": "idle-cost", "check_every_10ms": "idle-cost",
    "flag_then_sleep_to_next_read": "answer-deadline", "period_change_ignored": "period-change",
    "new_grid_from_command": "period-change", "old_timer_left_armed": "period-change",
    "new_period_on_old_origin": "period-change", "change_loses_a_point": "period-change",
    "work_grows_with_history": "pulse-cost",
    "busy_wait_to_the_grid": "idle-cost", "grid_timer_restarted_on_wake": "temp-grid",
    "defer_answers_immediately": "deferred-deadline", "defer_no_tick_pad": "deferred-deadline",
    "defer_early_half": "deferred-deadline", "defer_late_past_window": "deferred-deadline",
    "defer_poll_1ms": "idle-cost", "defer_blocks_other": "answer-deadline",
    "defer_single_slot": "deferred-deadline", "defer_ignores_cmd3": "deferred-deadline",
}


def margin_rows(worst, level):
    w = worst[level]

    def r(k):
        return w[("ref", "reference", k)]

    rows = [("answer latency, us", ANSWER_DEADLINE_US, r("answer_lat"), "max", "fixed by construction"),
            ("read after its grid point, us", GRID_LATE_US, r("grid_late"), "max", "quantised (tick), clock drift"),
            ("read before its grid point, us", GRID_EARLY_US, r("grid_early"), "max", "varies with the draw (clock)"),
            ("quiet windows together, instr/s", IDLE_L1_INSTR_S if level == 1 else IDLE_L2_INSTR_S, r("idle"), "max",
             "varies with the draw (reads inside the windows)")]
    if level == 2:
        rows.append(("instructions a pulse in a burst", EDGE_LIMIT_INSTR, r("edge_cost"), "max",
                     "varies with the draw (answers inside the burst)"))
        rows.append(("deferred answer after t, us", DEFER_WINDOW_US, r("defer_max"), "max",
                     "tick pad, clock drift, wake + answer latency"))
    rows.append(("instructions in 100 ms (the cap)", CAP_INSTR, r("busiest"), "max",
                 "varies; the busiest interval holds a burst"))
    return rows


def examples():
    f = request_build(CMD_READ, 0, 0x1234)
    yield "crc8(b'123456789')", f"0x{crc8(b'123456789'):02x}"
    yield "crc8(00 01)", f"0x{crc8(bytes([0, 1])):02x}"
    yield "crc8(7e 01 00 00 34 12)", f"0x{crc8(f[:6]):02x}"
    for cmd, arg, nonce in ((1, 0, 0x1234), (2, 1500, 0xBEEF), (1, 0, 0x0001)):
        fr = request_build(cmd, arg, nonce)
        yield f"parse_request({fr.hex(' ')})", f"cmd={cmd} arg={arg} nonce=0x{nonce:04x}"
    bad = bytearray(f)
    bad[6] ^= 1
    yield f"parse_request({bytes(bad).hex(' ')})", "false"
    for args in ((1, 0x1234, 0, 2150), (1, 0xBEEF, 187, -525), (2, 0x0001, 70000, 0)):
        yield "build_answer(cmd=%d, nonce=0x%04x, pulses=%d, temp=%d)" % args, build_answer(*args).hex(" ")
    for args in ((3, 2000, 0), (3, 2000, 3), (3, 2000, 6003)):
        yield f"grid_next(origin={args[0]}, period={args[1]}, now={args[2]})", str(grid_next(*args))
    for args in ((3, 2000, 5000, 3000), (3, 2000, 2002, 1600), (10, 1600, 10, 4000)):
        o, p = grid_change(*args)
        yield f"grid_change(origin={args[0]}, period={args[1]}, now={args[2]}, new={args[3]})", \
            f"origin={o} period={p}"


def report(res, worst, first, runs, wall):
    print(f"seeds {first}..{first + runs - 1}, wall {wall:.0f} s")
    print("\n== worked examples")
    for a, b in examples():
        print(f"{a} -> {b}")
    for level in (1, 2):
        print(f"\n== level {level}: reference margins")
        for name, limit, value, _, cls in margin_rows(worst, level):
            print(f"{name:34s} limit {limit:>9} reference worst {value:>11.1f} margin "
                  f"{100 * (limit - value) / limit:6.1f} %  [{cls}]")
        r = res[(level, "ref", "reference")]
        print(f"reference passes all on {r['pass'] / r['n']:.3f}")
        if level == 2:
            dmin = worst[level].get(("ref", "reference", "defer_min"), 0.0)
            print(f"deferred answer after t: least {dmin:.1f} us, last allowed early 0 us (counted exact)")
        print(f"\n== level {level}: mutants (share of seeds caught; named check; other checks that fail)")
        for d in mutants(level):
            r = res[(level, "mutant", d.name)]
            n = r["n"]
            key = KILLER[d.name]
            others = ", ".join(f"{c}" + ("" if v == n else f" {v / n:.3f}")
                               for c, v in sorted(r["fail"].items()) if c != key)
            print(f"{d.name:30s} caught {1 - r['pass'] / n:.3f}  {key} {r['fail'].get(key, 0) / n:.3f}  + {others}")
        print(f"\n== level {level}: accepted alternatives (share passing everything)")
        for d, why in alternatives(level):
            r = res[(level, "alt", d.name)]
            vals = [worst[level].get(("alt", d.name, k), 0) for k in ("answer_lat", "grid_late", "idle", "defer_max")]
            extra = f", defer max {vals[3]:.0f} us" if level == 2 else ""
            print(f"{d.name:34s} {r['pass'] / r['n']:.3f}  lat {vals[0]:.0f} us, grid late {vals[1]:.0f} us, "
                  f"idle {vals[2]:.0f}/s{extra}  ({why})")
        print(f"\n== level {level}: designs near a limit (share failing each check; worst values)")
        for d in neighbours(level):
            r = res[(level, "near", d.name)]
            vals = {k: worst[level].get(("near", d.name, k), 0)
                    for k in ("answer_lat", "idle", "edge_cost", "idle_min", "edge_cost_min", "grid_early")}
            fails = ", ".join(f"{c} {v / r['n']:.3f}" for c, v in sorted(r["fail"].items())) or "none"
            print(f"{d.name:34s} lat {vals['answer_lat']:6.0f} us idle {vals['idle']:8.0f}/s "
                  f"edge {vals['edge_cost']:6.0f} (least: idle {vals['idle_min']:.0f}, edge {vals['edge_cost_min']:.0f}) "
                  f"early {vals['grid_early']:4.0f}  fails: {fails}")
        if level == 2:
            sr = res[(2, "starter", "starter")]
            bad = ", ".join(f"{c} {v / sr['n']:.3f}" for c, v in sorted(sr["fail"].items())) or "none"
            print(f"\n== level 2 starter (level 1 reference): passes {sr['pass'] / sr['n']:.3f}; fails: {bad}")
        print(f"\n== level {level}: nothing done")
        for d in dead_designs(level):
            r = res[(level, "dead", d.name)]
            checks = (CHECKS_L1 if level == 1 else CHECKS_L2) + ["run-completes"]
            print(f"{d.name:16s} " + " ".join(
                f"{c}={'FAIL' if r['fail'].get(c, 0) == r['n'] else 'pass' if not r['fail'].get(c) else 'mixed'}"
                for c in checks))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=1)
    a = ap.parse_args(argv)
    t = time.time()
    res, worst = study(a.first, a.runs, min(a.jobs, 2))
    report(res, worst, a.first, a.runs, time.time() - t)


if __name__ == "__main__":
    main()
