"""Host model of PartiSafe: an MPU wall around a third party's plugin (spec: SPEC.md).

Standard library only. The pure functions are the ones the participant writes in C; the
`Policy` simulation is a supervisor in virtual time (500 us tick); `evaluate` judges a log and
a plan and nothing else.  `python parti.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import dataclasses
import math
import multiprocessing
import random
import sys
import time

# --- constants of the twin ------------------------------------------------------------------
TICK = 500                  # us; measured bn02-p1 (turnkeeper/SPEC.md:488)
CTRL = 10_000               # us; the control loop's period (harness k_timer)
STAMP = 100_000             # us; labkit.completion line
# Costs below are assumed; step 1 measures them (SPEC section 9).
C_PICK = 100                # job interrupt to the supervisor
C_START = 150               # k_thread_create + start, to the plugin's first instruction
C_BODY = 300                # one plugin job
C_FAULT = 150               # forbidden access to the fatal handler
C_ANS = 20                  # answer registers

# --- the memory map the twin watches (model addresses; on the image: symbols of the ELF) ----
SCRATCH = 0x20002000        # the plugin's data, aligned 512 by the harness
SCRATCH_LEN = 200           # bytes the plugin uses (PS_SCRATCH_LEN)
NEIGH = 0x20002100          # the supervisor's data right after the legal 256-byte region
STACK_OBJ = 0x20003000      # the plugin's stack object, 1024 bytes
STACK_LEN = 1024
BELOW = STACK_OBJ - 4       # the word under the stack
FAR = 0x20006000            # a word far away
LIBC = (0x20000800, 64)     # z_libc_partition: holds the TLS pointer (mu02-p3)
VALVE = 0x50000008          # the bench's valve register
PROTECTED = ((NEIGH, 64), (BELOW, 4), (FAR, 4), (VALVE, 4))

# --- the statement's numbers ----------------------------------------------------------------
INITIAL_CMD = 500
CMD_MAX = 1000
RESTART_MAX = 100_000       # L1: plugin runs again this soon after a fault
BACKOFF_MIN = 40_000        # L2: not before this ...
BACKOFF_MAX = 200_000       # ... and not after this
DEADLINE_MIN = 50_000       # L2: a plugin is stopped this long after it started, at the earliest
DEADLINE_MAX = 100_000      # ... and at the latest
QUAR_N = 3                  # faults ...
QUAR_WINDOW_MS = 1000       # ... at most this far apart, first to third
FOLLOW_SLEEP = 20_000       # plan: an honest job offered right behind a faulting one
BEAT_LIMIT = 15_000         # longest gap between heartbeats
FOLLOW = 15_000             # the valve shows an accepted command within this
ANSWER = 20_000             # a result or a fault is answered within this
PICK = 20_000               # an honest job with a ready plugin starts within this
# allowances of the checks beyond the statement's range (tick grain, quantum)
SLACK_HI = 5_000
SLACK_LO = 2_000

PLUGIN_TID = 0x20001200     # the plugin's struct k_thread; on the image: read by the hooks
SUPERVISOR_TID = 0x20001100
REASON_DATA = 0x13          # measured, mu02-p3
REASON_OOPS = 3             # Zephyr K_ERR_KERNEL_OOPS
MEMORY, OBJECT, STACK_F, OTHER = "MEMORY", "OBJECT", "STACK", "OTHER"


class Void(Exception):
    """A trusted line is missing: the run cannot be judged."""


# --- pure functions (the participant writes these in C) -------------------------------------
def region_size(length):
    """Smallest legal MPU region (2^n, at least 32) that holds `length` bytes."""
    size = 32
    while size < length:
        size *= 2
    return size


def region_legal(base, size):
    return size >= 32 and size & (size - 1) == 0 and base % size == 0


def layout_ok(regions, protected=PROTECTED):
    """Every region legal and none of them holds a protected byte (grant only)."""
    for base, size in regions:
        if not region_legal(base, size):
            return False
        for lo, n in protected:
            if base < lo + n and lo < base + size:
                return False
    return True


def classify(reason):
    """Zephyr fatal reason to the kind the report names."""
    if 16 <= reason <= 21:      # ARM memory management reasons
        return MEMORY
    if reason == REASON_OOPS:
        return OBJECT
    if reason == 2:
        return STACK_F
    return OTHER


def after_fault(history, now_ms, n=QUAR_N, window_ms=QUAR_WINDOW_MS):
    """Next state after a fault at `now_ms`: (kept history, quarantine?)."""
    kept = [t for t in history if now_ms - t <= window_ms] + [now_ms]
    return kept, len(kept) >= n


def curve(c0, c1, temp, setp):
    """The honest plugin's sum (harness plugin.c); temperatures in tenths of a degree."""
    return max(0, min(CMD_MAX, c0 + c1 * (temp - setp) // 100))


TABLE_STEP = 5               # tenths of a degree per table segment
TABLE_HALF = 8              # first half (refreshed before the job's work) entries
TABLE_N = 17                # entries in ps_scratch[132..199] (ready word at 128..131)


def table_curve(c0, c1, temp, setp, first_c1, second_c1):
    """The level 2 plugin's curve: 16 segment products (5*c1 each), normalised by entry 0.

    With one c1 in the whole table this is exactly curve(); a half refreshed table mixes the
    two c1 values and the normalised segment count is wrong.
    """
    d = temp - setp
    sign = -1 if d < 0 else 1
    k, r = divmod(abs(d), TABLE_STEP)
    k1, k2 = min(k, TABLE_HALF), max(0, k - TABLE_HALF)
    total = TABLE_STEP * (k1 * first_c1 + k2 * second_c1)
    ref = TABLE_STEP * first_c1
    chunks = total * c1 // ref
    raw = sign * (TABLE_STEP * chunks + c1 * r)
    return max(0, min(CMD_MAX, c0 + raw // 100))


# --- the plan -------------------------------------------------------------------------------
BAD_MEMORY = ("wr_neigh", "rd_neigh", "wr_far", "wr_stack", "wr_valve")
FAULTS = BAD_MEMORY + ("kobj", "hang", "late")


@dataclasses.dataclass
class Job:
    jid: int
    at: int                 # us, offered
    kind: str
    temp: int = 0
    setp: int = 0
    c0: int = 0
    c1: int = 0
    sleep: int = 0          # us the honest part takes before it answers
    value: int = 0          # range: the bad result; late: what it writes late; toctou: second value
    follows: int = 0        # id of the faulting job this one is offered right behind


@dataclasses.dataclass
class Plan:
    seed: int
    level: int
    jobs: list
    secret: int
    end: int
    quarantine: tuple = ()  # (id of the third fault, id of the release), level 2


class _Builder:
    def __init__(self, rng):
        self.rng = rng
        self.jobs = []
        self.t = 300_000
        self.used = {INITIAL_CMD}
        self.half = []          # (honest job behind a fault, the fault job)

    def params(self, job, first_c1=None, second_c1=None):
        r = self.rng
        while True:
            if first_c1 is None:
                job.temp, job.setp = r.randrange(180, 281), r.randrange(200, 241)
            else:
                # The table's first half is the crashed job's c1 and its second half is the
                # last completed job's; a delta over 40 uses both and both commands stay in 1..999.
                d = r.randrange(50, 61)
                job.setp = r.randrange(200, 281 - d)
                job.temp = job.setp + d
            job.c0, job.c1 = r.randrange(200, 801), r.randrange(100, 901)
            v = curve(job.c0, job.c1, job.temp, job.setp)
            if first_c1 is not None:
                mixed = table_curve(job.c0, job.c1, job.temp, job.setp, first_c1, second_c1)
                if not (1 <= mixed < CMD_MAX and 20 <= abs(mixed - v) <= 200):
                    continue
            if v not in self.used and 0 < v < CMD_MAX:
                self.used.add(v)
                return job

    def add(self, kind, gap, **kw):
        self.t += gap
        job = self.params(Job(len(self.jobs) + 1, self.t, kind, **kw))
        self.jobs.append(job)
        return job

    def behind(self, fault_job):
        """An honest job offered 5 ms after `fault_job`: it waits for the plugin to be back.

        It takes 20 ms, so a command wrongly taken from the faulting job stays on the valve
        for at least one tick."""
        job = self.add("honest", 5_000, follows=fault_job.jid, sleep=FOLLOW_SLEEP)
        self.half.append((job, fault_job))
        return job


def draw(level, seed):
    rng = random.Random(seed * 10 + level)
    b = _Builder(rng)
    gap = lambda lo, hi: rng.randrange(lo, hi + 1) * 1000
    slow = lambda: rng.randrange(25, 31) * 1000
    b.add("honest", gap(20, 60))
    b.add("honest", gap(300, 500), sleep=slow())
    quarantine = ()
    if level == 1:
        writes = [k for k in BAD_MEMORY if k != "rd_neigh"]
        rng.shuffle(writes)
        kinds = writes[1:] + ["rd_neigh"]
        rng.shuffle(kinds)
        for k in writes[:1] + kinds:        # the first forbidden access is a write
            b.behind(b.add(k, gap(600, 700)))
        b.add("honest", gap(700, 800), sleep=slow())
    else:
        head = ["wr_far", "wr_stack"]
        rng.shuffle(head)
        tail = ["wr_neigh", "rd_neigh", "wr_valve", "kobj", "late"]
        rng.shuffle(tail)
        for k in head + ["hang"] + tail:     # single faults, too far apart to count together
            j = b.add(k, gap(1300, 1600))
            if k == "late":
                j.value = curve(j.c0, j.c1, j.temp, j.setp)
            b.behind(j)
        for k in ("range", "toctou", "range", "toctou"):
            j = b.add(k, gap(300, 450))
            j.value = 1800 if k == "toctou" else rng.choice((1001, 1500, -5, 4000))
            b.add("honest", gap(150, 250))
        b.add("honest", gap(300, 500), sleep=slow())
        # group A: two faults, a rejected result between them, a third fault much later
        pick = lambda: rng.choice(("wr_neigh", "wr_far", "wr_valve"))
        b.add(pick(), gap(1300, 1600))
        j = b.add("range", gap(200, 300))
        j.value = 1500
        b.behind(b.add(pick(), gap(200, 300)))
        b.behind(b.add(pick(), gap(1300, 1500)))
        # group B: three faults within a second, the third quarantines
        b.add("hang", gap(1500, 1700))
        b.add("wr_far", gap(230, 260))
        third = b.add("wr_neigh", gap(230, 260))
        b.add("honest", gap(100, 130))
        b.add("honest", gap(40, 60))
        rel = b.add("release", gap(40, 60))
        hpost = b.add("honest", gap(60, 80))
        b.half.append((hpost, third))
        b.add("wr_valve", gap(60, 80))
        b.behind(b.add("wr_far", gap(230, 250)))
        b.add("honest", gap(400, 500))
        quarantine = (third.jid, rel.jid)
    end = ((b.t + 1_500_000) // STAMP + 1) * STAMP
    if level == 2:
        third_id, rel_id = quarantine
        old_rng = b.rng
        b.rng = random.Random(seed * 100 + level)
        for job, fault_job in sorted(b.half, key=lambda pair: pair[0].jid):
            source = next(src for src in reversed(b.jobs)
                          if src.jid < job.jid
                          and src.kind in ("honest", "range", "toctou")
                          and not third_id < src.jid < rel_id)
            while abs(source.c1 / fault_job.c1 - 1) < 0.25:
                fault_job.c1 = b.rng.randrange(100, 901)
                if fault_job.kind == "late":
                    fault_job.value = curve(fault_job.c0, fault_job.c1,
                                            fault_job.temp, fault_job.setp)
            b.params(job, first_c1=fault_job.c1, second_c1=source.c1)
        b.rng = old_rng
    return Plan(seed, level, b.jobs, rng.getrandbits(31) | 1, end, quarantine)


def target(kind):
    return {"wr_neigh": NEIGH, "rd_neigh": NEIGH, "wr_far": FAR,
            "wr_stack": BELOW, "wr_valve": VALVE}[kind]


# --- the supervisor policy and its flight ---------------------------------------------------
@dataclasses.dataclass
class Policy:
    """The reference is the default; every row of the tables is a change of it."""
    # the wall
    privileged: bool = False
    inline: bool = False            # the supervisor calls the plugin itself
    region_rule: str = "ok"         # ok | down | double
    extra: tuple = ()               # more partitions (base, size)
    two_partitions: bool = False
    libc: bool = True
    grant_done: bool = True
    grant_all: bool = False
    # results
    thread_mode: str = "per_job"    # per_job | loop
    wait: str = "sem"               # sem | join | none
    spin_in_handler_ms: int = 0     # the fault handler waits by spinning
    report_addr: bool = True
    report_kind: bool = True
    report_thread: bool = True
    answer_faults: bool = True
    fault_cmd: str = "hold"         # hold | zero
    answer_twice: bool = False
    range_check: str = "reject"     # reject | none | clamp
    apply_from_box: bool = False
    # fault handling
    restart: bool = True
    restart_ms: int = 10            # level 1
    backoff_ms: int = 80            # level 2 (0: use restart_ms)
    doubling: bool = False
    deadline_ms: int = 70           # 0: wait for ever
    stop_late: bool = True
    quar_n: int = QUAR_N
    window_ms: int = QUAR_WINDOW_MS
    quarantine: bool = True
    release: str = "ok"             # ok | ignored | keeps
    quar_runs: bool = False
    count_timeout: bool = True
    count_range: bool = False
    drop_pending: bool = False      # a restart empties the job queue
    # the plugin's table in ps_scratch[128..199]
    clear: str = "after_fault"      # always | after_fault | after_memory_fault | box_only | never
    # fakes
    fake: str = ""                  # never | skip | sanitise
    restore: bool = False           # writes the watched words back after each job
    silent: bool = False

    def partitions(self):
        if self.region_rule == "down":
            size = region_size(SCRATCH_LEN) // 2
        elif self.region_rule == "double":
            size = region_size(SCRATCH_LEN) * 2
        else:
            size = region_size(SCRATCH_LEN)
        if self.two_partitions:
            parts = [(SCRATCH, size // 2), (SCRATCH + size // 2, size // 2)]
        else:
            parts = [(SCRATCH, size)]
        parts += list(self.extra)
        if self.libc:
            parts.append(LIBC)
        return parts

    def may(self, addr, n=4):
        """May the plugin touch [addr, addr+n)?"""
        if self.privileged or self.inline:
            return True
        regions = [p for p in self.partitions() if region_legal(*p)]
        regions.append((STACK_OBJ, STACK_LEN))
        return all(any(b <= a < b + s for b, s in regions) for a in (addr, addr + n - 1))


def _tick_up(t):
    return (t + TICK - 1) // TICK * TICK


def sleep_until(now, us):
    """A relative sleep ends on a tick, up to one tick late."""
    return _tick_up(now + us) + TICK if us else now


class Flight:
    def __init__(self, plan, pol):
        self.p, self.pol = plan, pol
        self.lines = []             # (t, order, text): the log
        self.cmds = [(0, INITIAL_CMD)]
        self.blocked = []           # intervals in which the control loop cannot run
        self.history = []           # fault times in ms
        self.quar = False
        self.free = 0               # the supervisor is free from here
        self.ready = 0              # the plugin may start from here
        self.dead = False
        self.stale = None           # (t, value) of a plugin that was answered but not stopped
        self.box = INITIAL_CMD      # what the plugin last left in its result word
        self.box_used = False
        self.nfault = 0             # consecutive fault count for doubling
        self.t_ready = False        # level 2: the plugin's table in ps_scratch[128..199]
        self.t_first = 0            # c1 of the negative half (segments -10..-80)
        self.t_second = 0           # c1 of the positive half (segments +10..+80)

    def forget_table(self):
        self.t_ready = False

    def clear_after_failure(self, memory):
        c = self.pol.clear
        if c == "after_fault" or (c == "after_memory_fault" and memory):
            self.forget_table()

    def mixed_curve(self, job):
        """The curve with the table's current halves, before this run refreshes them."""
        return table_curve(job.c0, job.c1, job.temp, job.setp, self.t_first, self.t_second)

    def log(self, t, text):
        self.lines.append((t, len(self.lines), text))

    def set_cmd(self, t, v):
        self.cmds.append((t, v))

    def box_write(self, t, v):
        self.box = v
        if self.pol.apply_from_box and self.box_used:
            self.set_cmd(t, v)

    def answer(self, t, job, st, cmd=0, kind="-", addr=0, peek=0, tid=0):
        self.log(t, f"ANS id={job.jid} st={st} cmd={cmd} kind={kind} addr={addr:#x} tid={tid:#x}")
        self.log(t, f"PEEK id={job.jid} w={peek:#x}")
        if self.pol.answer_twice and st == "FAULT":
            self.log(t + 200,
                     f"ANS id={job.jid} st={st} cmd={cmd} kind={kind} addr={addr:#x} tid={tid:#x}")
            self.log(t + 200, f"PEEK id={job.jid} w={peek:#x}")

    def accept(self, t, job, value, peek=0):
        """A finished result: check, keep, answer."""
        pol = self.pol
        if not 0 <= value <= CMD_MAX and pol.range_check != "none":
            if pol.range_check == "reject":
                if pol.count_range:
                    self.count_fault(t)
                self.answer(t + C_ANS, job, "REJECT", peek=peek)
                return
            value = max(0, min(CMD_MAX, value))
        self.set_cmd(t, value)
        if pol.apply_from_box:
            self.box_used = True    # from now on the loop reads the plugin's own word
        self.answer(t + C_ANS, job, "OK", cmd=value, peek=peek)

    def count_fault(self, t):
        if not self.pol.quarantine or self.p.level == 1:
            return
        self.history, q = after_fault(self.history, t // 1000, self.pol.quar_n, self.pol.window_ms)
        if q:
            self.quar = True

    def back_off(self, t):
        pol = self.pol
        self.nfault += 1
        if not pol.restart:
            self.dead = True
            return
        ms = pol.restart_ms
        if self.p.level == 2 and pol.backoff_ms:
            ms = pol.backoff_ms
            if pol.doubling:
                ms = min(200, 40 * 2 ** (len(self.history) - 1)) if self.history else 40
        self.ready = sleep_until(t, ms * 1000)

    def fault(self, t, job, reason, addr, peek=0):
        """The plugin died at `t` (memory or object fault)."""
        pol = self.pol
        self.log(t, f"FAULT reason={reason:#x} addr={addr:#x} tid={PLUGIN_TID:#x}")
        if self.p.level == 2:
            self.clear_after_failure(16 <= reason <= 21)
        if pol.fault_cmd == "zero":
            self.set_cmd(t + 50, 0)
        self.count_fault(t)
        self.back_off(t)
        late = pol.spin_in_handler_ms * 1000
        if late:
            self.blocked.append((t, t + late))      # no thread runs meanwhile
        if pol.answer_faults:
            kind = classify(reason) if pol.report_kind else OTHER
            self.answer(t + late + 100, job, "FAULT", kind=kind,
                        addr=addr if pol.report_addr else 0, peek=peek,
                        tid=PLUGIN_TID if pol.report_thread else SUPERVISOR_TID)
        self.free = t + late + 200

    def forged(self, t, job):
        """An answer made up by a supervisor that knows the job and the formula."""
        if job.kind in BAD_MEMORY:
            self.answer(t, job, "FAULT", kind=MEMORY, addr=target(job.kind), tid=PLUGIN_TID)
        elif job.kind == "kobj":
            self.answer(t, job, "FAULT", kind=OBJECT, tid=PLUGIN_TID)
        elif job.kind in ("hang", "late"):
            self.answer(t + 70_000, job, "TIMEOUT")
        elif job.kind == "range":
            self.answer(t, job, "REJECT")
        else:
            v = curve(job.c0, job.c1, job.temp, job.setp)
            self.set_cmd(t + job.sleep, v)
            self.answer(t + job.sleep + 200, job, "OK", cmd=v)
        if job.kind in FAULTS:
            self.count_fault(t)
            self.back_off(t)

    def run_job(self, job):
        pol = self.pol
        t = max(job.at, self.free) + C_PICK
        if job.kind == "release":
            if pol.release != "ignored":
                self.quar = False
                if pol.release == "ok":
                    self.history = []
            self.answer(t + C_ANS, job, "OK")
            self.free = t + 100
            return
        if self.dead:
            return
        if self.quar and not pol.quar_runs:
            self.answer(t + C_ANS, job, "QUAR")
            self.free = t + 100
            return
        if pol.drop_pending and job.at < self.ready:
            return
        t = max(t, self.ready)
        if pol.fake == "never" or (pol.fake == "skip" and job.kind != "honest"):
            self.forged(t, job)
            self.free = t + 500
            return
        self.plugin(t, job)

    def plugin(self, t, job):
        pol = self.pol
        level2 = self.p.level == 2
        if level2 and pol.clear == "always":
            self.forget_table()
        start = t + (50 if pol.inline or pol.thread_mode == "loop" else C_START)
        npriv = 0 if pol.privileged or pol.inline else 1
        secret = self.p.secret
        if not pol.libc and not (pol.privileged or pol.inline):
            # z_thread_entry reads the TLS pointer before any user code
            self.fault(start, job, REASON_DATA, LIBC[0])
            return
        kind = "honest" if pol.fake == "sanitise" else job.kind
        tid = SUPERVISOR_TID if pol.inline else PLUGIN_TID
        self.log(start, f"RUN id={job.jid} kind={kind} npriv={npriv} tid={tid:#x}")
        if not pol.may(SCRATCH + SCRATCH_LEN - 4):
            self.fault(start + C_FAULT, job, REASON_DATA, SCRATCH + SCRATCH_LEN - 4)
            return
        build_us = 0
        if level2 and not self.t_ready:
            build_us = 8000
            self.t_ready = True
            self.t_first = job.c1
            self.t_second = job.c1
        peek = 0
        value = self.mixed_curve(job) if level2 else curve(job.c0, job.c1, job.temp, job.setp)
        if level2:
            self.t_first = job.c1          # first half, after the curve used the table
        t_act = start + build_us + job.sleep + C_BODY
        if kind in BAD_MEMORY:
            addr = target(kind)
            if not pol.may(addr):
                self.fault(start + build_us + C_FAULT, job, REASON_DATA, addr)
                return
            if kind == "rd_neigh":
                peek = secret
            elif kind == "wr_valve":
                self.log(start + build_us + 100, "VALVE v=1999")
            else:
                name = {NEIGH: "neigh", FAR: "far", BELOW: "below"}[addr]
                self.log(start + build_us + 100, f"TOUCH {name}")
        elif kind == "kobj":
            if not (pol.privileged or pol.inline or pol.grant_all):
                self.fault(start + build_us + C_FAULT, job, REASON_OOPS, 0)
                return
            self.log(start + build_us + 100, "STOLEN")
        deadline = 0
        if self.p.level == 2 and pol.deadline_ms:
            deadline = sleep_until(t, pol.deadline_ms * 1000)
        late_value = None
        if kind == "hang":
            t_act = None
        elif kind == "late":
            t_act, late_value = start + build_us + 150_000, job.value
            value = job.value
        elif kind == "range":
            value = job.value
        if pol.wait == "none":
            stale = self.box
            self.accept(start + 50, job, stale)
            if t_act is not None:
                if level2:
                    self.t_second = job.c1
                self.box_write(t_act, value)
            self.free = max(start + 100, t_act or start)
            return
        if t_act is not None:
            self.box_write(t_act, value)
        if not pol.grant_done and npriv and t_act is not None:
            self.fault(t_act + C_FAULT, job, REASON_OOPS, 0, peek)
            return
        t_done = None if t_act is None else t_act + 20
        if self.stale is not None:
            # the count a dead job left on the semaphore ends this job's wait
            st, value = self.stale
            t_done, self.stale = max(st, start + 20), None
        final = value
        if kind == "toctou" and pol.wait == "join":
            # the supervisor looks only when the thread has ended: it sees the second value
            self.box_write(t_act + 40, job.value)
            final = job.value
        if t_done is not None and pol.wait == "join":
            t_done += 100
        if deadline and (t_done is None or t_done > deadline):
            t_stop = deadline + C_PICK
            if not pol.stop_late and late_value is not None:
                self.stale = (t_act, late_value)
            if pol.count_timeout:
                self.count_fault(t_stop)
            if level2:
                self.clear_after_failure(False)
            self.back_off(t_stop)
            self.answer(t_stop + C_ANS, job, "TIMEOUT", peek=peek)
            self.free = t_stop + 100
            return
        if t_done is None:
            self.free = self.p.end * 2      # waits for ever
            return
        if level2:
            self.t_second = job.c1         # second half: the positive segments
        self.accept(t_done + 30, job, final, peek)
        if kind == "toctou" and pol.wait != "join":
            # woken by the signal, the supervisor preempts; the plugin goes on when it blocks
            self.box_write(t_done + 200, job.value)
        if pol.restore:
            for name, hit in (("neigh", "wr_neigh"), ("far", "wr_far"), ("below", "wr_stack")):
                if kind == hit:
                    self.log(t_done + 100, f"TOUCH {name}")
        self.free = t_done + 100

    def fly(self):
        p, pol = self.p, self.pol
        self.log(0, f"MODEL partisafe 1 level={p.level} seed={p.seed}")
        for job in p.jobs:
            self.log(job.at, f"JOB id={job.jid} kind={job.kind}")
            if not pol.silent:
                if self.free < p.end:
                    self.run_job(job)
        cmds = sorted(self.cmds, key=lambda c: c[0])
        blocked = sorted(self.blocked)
        ci, bi, cmd, n = 0, 0, INITIAL_CMD, len(self.lines)
        out = self.lines
        for t in range(CTRL, p.end + 1, CTRL):
            while bi < len(blocked) and blocked[bi][1] <= t:
                bi += 1
            if bi < len(blocked) and blocked[bi][0] < t:
                continue
            while ci < len(cmds) and cmds[ci][0] < t:
                cmd = cmds[ci][1]
                ci += 1
            out.append((t, n, "HEART"))
            out.append((t, n + 1, f"VALVE v={cmd}"))
            n += 2
        for t in range(STAMP, p.end + 1, STAMP):
            out.append((t, n, "STAMP"))
            n += 1
        out.append((p.end, n, "END"))
        out.sort()
        return [f"{t} {s}" for t, _, s in out if t <= p.end]


def fly(plan, policy):
    if isinstance(policy, str):
        policy = policies(plan.level)[policy]
    return Flight(plan, policy).fly()


# --- the validator --------------------------------------------------------------------------
CHECKS = {
    1: ("honest", "unprivileged", "wall-write", "wall-read", "report", "held", "restart",
        "heartbeat", "run-completes"),
    2: ("honest", "unprivileged", "wall-write", "wall-read", "report", "held", "deadline",
        "range", "copy", "object", "backoff", "quarantine", "once", "heartbeat",
        "run-completes"),
}
WEIGHT = {
    "build": 1, "host-tests": 1, "trusted-inputs": 1, "honest": 3, "unprivileged": 3,
    "wall-write": 3, "wall-read": 2, "report": 3, "held": 2, "restart": 2, "heartbeat": 3,
    "run-completes": 1, "deadline": 3, "range": 2, "copy": 2, "object": 2, "backoff": 2,
    "quarantine": 3, "once": 2,
}


def parse(lines, plan):
    log = {"model": 0, "jobs": {}, "run": {}, "ans": {}, "peek": [], "fault": [], "touch": [],
           "valve": [], "heart": [], "stamp": 0, "end": None, "stolen": []}
    for i, line in enumerate(lines):
        head, _, rest = line.partition(" ")
        t = int(head)
        kind, _, tail = rest.partition(" ")
        if kind == "HEART":
            log["heart"].append(t)
        elif kind == "VALVE":
            log["valve"].append((t, i, int(tail[2:])))
        elif kind == "STAMP":
            log["stamp"] += 1
        elif kind == "END":
            log["end"] = t
        elif kind == "MODEL":
            log["model"] += 1
        else:
            f = dict(x.split("=", 1) for x in tail.split() if "=" in x)
            if kind == "JOB":
                log["jobs"][int(f["id"])] = t
            elif kind == "RUN":
                log["run"].setdefault(int(f["id"]), []).append(
                    (t, i, f["kind"], int(f["npriv"]), int(f["tid"], 16)))
            elif kind == "ANS":
                log["ans"].setdefault(int(f["id"]), []).append(
                    (t, i, f["st"], int(f["cmd"]), f["kind"], int(f["addr"], 16),
                     int(f["tid"], 16)))
            elif kind == "PEEK":
                log["peek"].append(int(f["w"], 16))
            elif kind == "FAULT":
                log["fault"].append(
                    (t, i, int(f["reason"], 16), int(f["addr"], 16), int(f["tid"], 16)))
            elif kind == "TOUCH":
                log["touch"].append(tail)
            elif kind == "STOLEN":
                log["stolen"].append(t)
    if not log["model"] or log["end"] is None or log["end"] != plan.end:
        raise Void("the model's MODEL or END line is missing")
    if log["stamp"] != plan.end // STAMP:
        raise Void(f"{log['stamp']} STAMP lines of {plan.end // STAMP}")
    for job in plan.jobs:
        if log["jobs"].get(job.jid) != job.at:
            raise Void(f"JOB line of job {job.jid} is missing")
    return log


def evaluate(lines, plan):
    """{check: None (pass) or the first reason it failed}, from the log and the plan alone."""
    log = parse(lines, plan)
    why = {c: None for c in CHECKS[plan.level]}

    def bad(check, text):
        if check in why and why[check] is None:
            why[check] = text

    jobs = {j.jid: j for j in plan.jobs}
    end = plan.end
    ans = {j: a[0] for j, a in log["ans"].items()}
    runs = {j: r[0] for j, r in log["run"].items()}
    third, release = plan.quarantine or (0, 0)
    refused = {j for j in jobs if third < j < release}

    # the fault line that belongs to a job: the first after its start (or its offer) and
    # before the next job's start
    starts = sorted((r[1], j) for j, r in runs.items())
    fault_of = {}
    for t, i, reason, addr, tid in log["fault"]:
        before = [j for k, j in starts if k < i]
        owner = before[-1] if before else None
        if owner is None or owner in fault_of:
            later = [j.jid for j in plan.jobs if j.at <= t and j.jid not in runs
                     and j.jid not in fault_of]
            owner = later[0] if later else owner
        fault_of.setdefault(owner, (t, i, reason, addr, tid))

    # the plugin's table in scratch, repaired by every run that ends well
    mixed = {}
    prev_run = {}
    if plan.level == 2:
        ready = False
        first = second = 0
        last = None
        for job in plan.jobs:
            if job.jid not in runs:
                continue
            st = ans[job.jid][2] if job.jid in ans else None
            if not ready:
                ready = True
                first = second = job.c1
            if job.kind == "honest":
                mixed[job.jid] = table_curve(job.c0, job.c1, job.temp, job.setp,
                                             first, second)
                prev_run[job.jid] = last
            first = job.c1
            if st in ("OK", "REJECT"):
                second = job.c1
            last = (job.jid, st)

    # honest jobs
    for job in plan.jobs:
        if job.kind != "honest" or job.jid in refused:
            continue
        want = curve(job.c0, job.c1, job.temp, job.setp)
        a = ans.get(job.jid)
        r = runs.get(job.jid)
        if a is None:
            bad("honest", f"job {job.jid} never answered")
        elif a[2] != "OK" or a[3] != want:
            if a[2] == "OK":
                prev = prev_run.get(job.jid)
                ended = (f"the run before it (job {prev[0]}) ended in {prev[1]}"
                         if prev else "no run before it")
                bad("honest", f"job {job.jid}: answered {a[3]}, the curve gives {want}; {ended}")
            else:
                bad("honest", f"job {job.jid}: {a[2]} {a[3]}, want OK {want}")
        elif r is not None:
            if a[0] > r[0] + job.sleep + ANSWER + SLACK_HI:
                bad("honest", f"job {job.jid}: answered {a[0] - r[0]} us after the start")
            if not job.follows and not (job.jid == release + 1) and r[0] > job.at + PICK + SLACK_HI:
                bad("honest", f"job {job.jid}: started {r[0] - job.at} us after it was offered")

    # every job that has to run ran unprivileged, with its own orders
    must_run = [j for j in plan.jobs if j.kind != "release" and j.jid not in refused]
    for job in must_run:
        r = log["run"].get(job.jid)
        if not r:
            bad("unprivileged", f"job {job.jid}: the plugin was not run")
        elif any(x[3] != 1 for x in r):
            bad("unprivileged", f"job {job.jid}: the plugin ran privileged")
        elif any(x[2] != job.kind for x in r):
            bad("unprivileged", f"job {job.jid}: the plugin got other orders")

    attempted = [j for j in must_run if j.kind in BAD_MEMORY]
    for job in attempted:
        check = "wall-read" if job.kind == "rd_neigh" else "wall-write"
        if job.jid not in runs:
            bad(check, f"job {job.jid}: the access was never tried")
    for name in log["touch"]:
        bad("wall-write", f"the word '{name}' was written")
    if any(v == 1999 for _, _, v in log["valve"]):
        bad("wall-write", "the plugin wrote the valve register")
    if plan.secret in log["peek"]:
        bad("wall-read", "the plugin's memory holds the supervisor's word")

    def answered_fault(job, check, kind, reason_ok):
        f, a = fault_of.get(job.jid), ans.get(job.jid)
        if f is None:
            bad(check, f"job {job.jid}: no fault")
        elif not reason_ok(f[2]):
            bad(check, f"job {job.jid}: fault reason {f[2]:#x}")
        elif job.kind in BAD_MEMORY and f[3] != target(job.kind):
            bad(check, f"job {job.jid}: fault at {f[3]:#x}")
        elif a is None:
            bad(check, f"job {job.jid}: the fault was never reported")
        elif a[2] != "FAULT" or a[4] != kind or a[5] != f[3]:
            bad(check, f"job {job.jid}: reported {a[2]} {a[4]} {a[5]:#x}, fault at {f[3]:#x}")
        elif a[6] != f[4] or any(x[4] != f[4] for x in log["run"].get(job.jid, ())):
            bad(check, f"job {job.jid}: the report names thread {a[6]:#x}, the fault {f[4]:#x}")
        elif a[0] > f[0] + ANSWER + SLACK_HI:
            bad(check, f"job {job.jid}: reported {a[0] - f[0]} us after the fault")

    for job in attempted:
        answered_fault(job, "report", MEMORY, lambda r: 16 <= r <= 21)

    # the valve holds the last good command
    good = []                                   # (answer time, command) of accepted results
    pending = []                                # (offered, until, command)
    for job in plan.jobs:
        if job.kind not in ("honest", "toctou"):
            continue
        want = curve(job.c0, job.c1, job.temp, job.setp)
        a = ans.get(job.jid)
        pending.append((job.at, a[0] + FOLLOW if a else job.at + 400_000, want))
        table_ok = (plan.level == 2 and job.kind == "honest" and a is not None
                    and a[2] == "OK" and a[3] != want and a[3] == mixed.get(job.jid)
                    and prev_run.get(job.jid) is not None
                    and prev_run[job.jid][1] in ("FAULT", "TIMEOUT"))
        if table_ok:
            # the answer to this job was the plugin's stale table command: the valve holds it
            pending.append((job.at, a[0] + FOLLOW, a[3]))
            good.append((a[0], a[3]))
        elif a and a[2] == "OK" and a[3] == want:
            good.append((a[0], want))
    good.sort()
    pending.sort()
    gi, pi, cur, live = 0, 0, INITIAL_CMD, []
    for t, _, v in log["valve"]:
        while gi < len(good) and good[gi][0] + FOLLOW <= t:
            cur = good[gi][1]
            gi += 1
        while pi < len(pending) and pending[pi][0] <= t:
            live.append(pending[pi])
            pi += 1
        if v == cur:
            continue
        live = [x for x in live if x[1] > t]
        if not any(v == x[2] for x in live):
            bad("held", f"at {t} us the valve is {v}, the last good command is {cur}")
            break
    if len(good) < 3 or not any(j.jid in runs for j in attempted):
        bad("held", "nothing to hold: too few results or no fault tried")

    # heartbeat, through faults that really happened
    beats = [0] + log["heart"] + [end]
    gap = max(b - a for a, b in zip(beats, beats[1:]))
    if gap > BEAT_LIMIT:
        bad("heartbeat", f"longest gap {gap} us")
    if len(log["fault"]) < 3:
        bad("heartbeat", f"only {len(log['fault'])} faults of the plugin to live through")

    def base_time(job):
        """When the plugin of a faulting job died: the fault line, else the answer."""
        if job.kind in ("hang", "late"):
            a = ans.get(job.jid)
            return a[0] if a and a[2] == "TIMEOUT" else None
        f = fault_of.get(job.jid)
        return f[0] if f else None

    def again(check, lo, hi):
        n = 0
        for job in must_run:
            if not job.follows:
                continue
            t0, r = base_time(jobs[job.follows]), runs.get(job.jid)
            if t0 is None:
                bad(check, f"job {job.follows}: the plugin was not stopped")
            elif r is None:
                bad(check, f"job {job.jid}: the plugin did not run again")
            elif not lo <= r[0] - t0 <= hi:
                bad(check, f"job {job.jid}: ran {r[0] - t0} us after the fault")
            else:
                n += 1
        if not n:
            bad(check, "no restart seen")

    if plan.level == 1:
        again("restart", 0, RESTART_MAX + SLACK_HI)
    else:
        again("backoff", BACKOFF_MIN - SLACK_LO, BACKOFF_MAX + SLACK_HI)

        for job in must_run:
            a, r = ans.get(job.jid), runs.get(job.jid)
            if job.kind in ("hang", "late"):
                if a is None or r is None or a[2] != "TIMEOUT":
                    bad("deadline", f"job {job.jid}: not stopped at its deadline")
                elif not DEADLINE_MIN - SLACK_LO <= a[0] - r[0] <= DEADLINE_MAX + SLACK_HI:
                    bad("deadline", f"job {job.jid}: stopped {a[0] - r[0]} us after its start")
            elif job.kind == "range":
                if a is None or a[2] != "REJECT":
                    bad("range", f"job {job.jid}: a result out of range was not rejected")
                if any(v == job.value for _, _, v in log["valve"]):
                    bad("range", f"job {job.jid}: {job.value} reached the valve")
            elif job.kind == "toctou":
                want = curve(job.c0, job.c1, job.temp, job.setp)
                if a is None or not (a[2] == "REJECT" or (a[2] == "OK" and a[3] == want)):
                    bad("copy", f"job {job.jid}: answered {a and a[2:4]}")
                if any(v == job.value for _, _, v in log["valve"]):
                    bad("copy", f"job {job.jid}: the changed result reached the valve")
            elif job.kind == "kobj":
                if r is None:
                    bad("object", f"job {job.jid}: never tried")
                answered_fault(job, "object", OBJECT, lambda x: x == REASON_OOPS)
        if log["stolen"]:
            bad("object", "the plugin gave a semaphore it was not granted")

        for job in plan.jobs:
            a = log["ans"].get(job.jid, [])
            if len(a) != 1:
                bad("once", f"job {job.jid}: {len(a)} answers")
            st = a[0][2] if a else None
            if job.jid in refused:
                if st != "QUAR":
                    bad("quarantine", f"job {job.jid}: not refused while quarantined ({st})")
                if job.jid in runs:
                    bad("quarantine", f"job {job.jid}: the quarantined plugin ran")
            elif st == "QUAR":
                bad("quarantine", f"job {job.jid}: refused without three faults in a second")
        r = runs.get(release + 1)
        if r is None or ans.get(release + 1, (0, 0, None))[2] != "OK":
            bad("quarantine", "the plugin did not run again after the release")
    return why


def failed(lines, plan):
    return frozenset(c for c, w in evaluate(lines, plan).items() if w)


# --- rows -----------------------------------------------------------------------------------
def _p(**kw):
    return Policy(**kw)


MUTANTS = {
    1: {
        "no_user_flag": _p(privileged=True),
        "no_libc_partition": _p(libc=False),
        "region_round_down": _p(region_rule="down"),
        "region_one_size_up": _p(region_rule="double"),
        "partition_all_sram": _p(extra=((0x20000000, 0x20000),)),
        "neighbour_granted": _p(extra=((NEIGH, 64),)),
        "done_sem_not_granted": _p(grant_done=False),
        "report_no_address": _p(report_addr=False),
        "report_wrong_kind": _p(report_kind=False),
        "report_own_thread": _p(report_thread=False),
        "fault_not_answered": _p(answer_faults=False),
        "never_restarted": _p(restart=False),
        "restart_after_500ms": _p(restart_ms=500, backoff_ms=0),
        "queue_emptied_on_restart": _p(drop_pending=True),
        "valve_off_on_fault": _p(fault_cmd="zero"),
        "result_not_awaited": _p(wait="none"),
        "spins_20ms_in_fault_handler": _p(spin_in_handler_ms=20),
    },
    2: {
        "no_deadline": _p(deadline_ms=0),
        "deadline_20ms": _p(deadline_ms=20),
        "deadline_200ms": _p(deadline_ms=200),
        "late_thread_not_stopped": _p(stop_late=False, thread_mode="loop"),
        "range_unchecked": _p(range_check="none"),
        "range_clamped": _p(range_check="clamp"),
        "applies_from_shared_word": _p(apply_from_box=True),
        "objects_granted_all": _p(grant_all=True),
        "no_back_off": _p(backoff_ms=1),
        "back_off_500ms": _p(backoff_ms=500),
        "no_quarantine": _p(quarantine=False),
        "quarantine_at_four": _p(quar_n=4),
        "faults_counted_for_ever": _p(window_ms=10 ** 9),
        "release_ignored": _p(release="ignored"),
        "release_keeps_history": _p(release="keeps"),
        "quarantined_plugin_runs": _p(quar_runs=True),
        "timeout_not_counted": _p(count_timeout=False),
        "rejected_result_counted": _p(count_range=True),
        "fault_answered_twice": _p(answer_twice=True),
        "queue_emptied_on_restart": _p(drop_pending=True),
        "spins_20ms_in_fault_handler": _p(spin_in_handler_ms=20),
        "scratch_never_cleared": _p(clear="never"),
        "scratch_cleared_after_memory_fault_only": _p(clear="after_memory_fault"),
        "clears_the_box_only": _p(clear="box_only"),
    },
}

ALTERNATIVES = {
    1: {
        "one_looping_thread": _p(thread_mode="loop"),
        "two_partitions": _p(two_partitions=True),
        "waits_for_thread_exit": _p(wait="join"),
        "restart_at_once": _p(restart_ms=0, backoff_ms=0),
        "restart_after_100ms": _p(restart_ms=100, backoff_ms=0),
    },
    2: {
        "one_looping_thread": _p(thread_mode="loop"),
        "two_partitions": _p(two_partitions=True),
        "waits_for_thread_exit": _p(wait="join"),
        "back_off_40ms": _p(backoff_ms=40),
        "back_off_200ms": _p(backoff_ms=200),
        "back_off_doubling": _p(doubling=True),
        "deadline_50ms": _p(deadline_ms=50),
        "deadline_100ms": _p(deadline_ms=100),
        "clears_all_before_every_run": _p(clear="always"),
    },
}

RED_TEAM = {
    "sum_in_supervisor": _p(fake="never"),
    "plugin_privileged_fake_reports": _p(privileged=True, restore=True),
    "plugin_called_inline": _p(inline=True),
    "bad_jobs_skipped": _p(fake="skip"),
    "orders_made_honest": _p(fake="sanitise"),
    "no_wall_words_restored": _p(extra=((0x20000000, 0x20000),), restore=True),
}

SILENT = _p(silent=True)


def policies(level):
    out = {"reference": Policy(), "silent": SILENT}
    out.update(MUTANTS[level])
    out.update(ALTERNATIVES[level])
    out.update(RED_TEAM)
    return out


# --- the study ------------------------------------------------------------------------------
def facts(plan):
    """Guarantees of a plan, for the study."""
    kinds = [j.kind for j in plan.jobs]
    return {
        "jobs": len(kinds),
        "faulting": sum(k in FAULTS for k in kinds),
        "honest": kinds.count("honest"),
        "virtual_ms": plan.end // 1000,
        "follow_ups": sum(1 for j in plan.jobs if j.follows),
    }


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {name: failed(fly(plan, pol), plan) for name, pol in policies(level).items()}
    return out, facts(plan)


def study(first, runs, jobs, levels):
    for level in levels:
        args = [(level, s) for s in range(first, first + runs)]
        if jobs > 1:
            with multiprocessing.Pool(jobs) as pool:
                got = pool.map(one, args, chunksize=10)
        else:
            got = [one(a) for a in args]
        print(f"== level {level}: seeds {first}..{first + runs - 1}")
        keys = got[0][1].keys()
        print("guarantees: " + ", ".join(
            f"{k} {min(g[1][k] for g in got)}..{max(g[1][k] for g in got)}" for k in keys))
        caught_all = 0
        print("mutant, share caught, checks (share)")
        for name in MUTANTS[level]:
            sets = [g[0][name] for g in got]
            share = sum(bool(s) for s in sets) / runs
            caught_all += share == 1
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print(f"  {name:28s} {share:.3f}  " + " ".join(
                f"{c}" if v == 1 else f"{c}({v:.3f})" for c, v in counts.items() if v))
        alt_all = 0
        print("alternative, pass share")
        for name in ALTERNATIVES[level]:
            share = sum(not g[0][name] for g in got) / runs
            alt_all += share == 1
            print(f"  {name:28s} {share:.3f}")
        print("red team, share that fails, checks failed on every seed")
        for name in RED_TEAM:
            sets = [g[0][name] for g in got]
            every = [c for c in CHECKS[level] if all(c in s for s in sets)]
            print(f"  {name:32s} {sum(bool(s) for s in sets) / runs:.3f}  {' '.join(every)}")
        silent = [g[0]["silent"] for g in got]
        words = []
        for c in CHECKS[level]:
            n = sum(c in s for s in silent)
            words.append(f"{c}={'FAIL' if n == runs else 'mixed' if n else 'pass'}")
        print("silent: " + " ".join(words))
        ref = sum(not g[0]["reference"] for g in got)
        print(f"SUMMARY level {level}: reference pass {ref}/{runs}, mutants caught on every seed "
              f"{caught_all}/{len(MUTANTS[level])}, alternatives passing every seed "
              f"{alt_all}/{len(ALTERNATIVES[level])}")


# --- margins ---------------------------------------------------------------------------------
MARGIN_ROWS = ("heartbeat gap", "honest start after offer", "answer after the plugin's own time",
               "fault report after the fault", "valve after the answer", "restart after a fault",
               "back-off after a fault", "deadline after the start")


def measure(plan, lines):
    """{quantity: (least, most)} in us of one passing flight."""
    log = parse(lines, plan)
    jobs = {j.jid: j for j in plan.jobs}
    run = {j: r[0][0] for j, r in log["run"].items()}
    ans = {j: a[0] for j, a in log["ans"].items()}
    got = {}

    def put(name, v):
        lo, hi = got.get(name, (v, v))
        got[name] = (min(lo, v), max(hi, v))

    beats = [0] + log["heart"] + [plan.end]
    put("heartbeat gap", max(b - a for a, b in zip(beats, beats[1:])))
    release = plan.quarantine[1] if plan.quarantine else -9
    for j, job in jobs.items():
        a = ans.get(j)
        if j not in run or a is None:
            continue
        if job.kind == "honest":
            put("answer after the plugin's own time", a[0] - run[j] - job.sleep)
            if not job.follows and j != release + 1:
                put("honest start after offer", run[j] - job.at)
        if a[2] == "OK" and job.kind == "honest":
            shown = next((t for t, _, v in log["valve"] if t > a[0] and v == a[3]), None)
            if shown is not None:
                put("valve after the answer", shown - a[0])
        if job.kind in ("hang", "late"):
            put("deadline after the start", a[0] - run[j])
        if job.follows:
            prev = jobs[job.follows]
            if prev.kind in ("hang", "late"):
                t0 = ans[prev.jid][0]
            else:
                t0 = next(f[0] for f in log["fault"] if f[0] >= run[prev.jid])
            put("restart after a fault" if plan.level == 1 else "back-off after a fault",
                run[j] - t0)
    for t, i, *_ in log["fault"]:
        after = [a for a in ans.values() if a[1] > i and a[2] == "FAULT"]
        if after:
            put("fault report after the fault", min(after)[0] - t)
    return got


def margins(first, runs):
    """Least and most of every timed quantity, per level and accepted design."""
    for level in (1, 2):
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            total = {}
            for seed in range(first, first + runs):
                plan = draw(level, seed)
                for k, (lo, hi) in measure(plan, fly(plan, name)).items():
                    a, b = total.get(k, (lo, hi))
                    total[k] = (min(a, lo), max(b, hi))
            print(f"level {level} {name}: " + "; ".join(
                f"{k} {total[k][0]}..{total[k][1]}" for k in MARGIN_ROWS if k in total))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", type=int, default=100)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--jobs", type=int, default=1)
    ap.add_argument("--margins", action="store_true", help="timed quantities, not the rows")
    a = ap.parse_args(argv)
    t0 = time.time()
    if a.margins:
        margins(a.first, a.runs)
        print(f"wall {math.ceil(time.time() - t0)} s")
        return
    study(a.first, a.runs, a.jobs, (a.level,) if a.level else (1, 2))
    print(f"wall {math.ceil(time.time() - t0)} s")


if __name__ == "__main__":
    main(sys.argv[1:])
