#!/usr/bin/env python3
"""StackWatch host model: a crash recorder that survives the reset. THE model of the scenario.

Copied from the hub (factory/plans/stackwatch/watch.py, commit e627963e0f9e5cbdff70c7b3fbdbd736cd38c6d1) and changed by task sw03
to the decisions D1 to D6 and the constants sw02 measured. The hub copy is history.

Three parts, kept apart on purpose:
  draw()      what the bench decides from the seed (the firmware never sees it);
  Bench       the trusted side: runs a firmware *policy* over the lives, keeps the store, writes the
              log and takes the store's dump at every reset;
  evaluate()  the validator: log lines, dumps and plan only, so it can judge files read back.
The reference policy is built from the pure functions the participant writes (section "pure").
Mutants and accepted alternatives are variants of it.

Every behaviour the model gives the twin is a constant or rule marked "measured, <run>" (sk02 is
../../spikes/fault-probe, sw01 ../../spikes/stackwatch-probe), "chosen" (the bench's own number) or
"assumed, step 1 measures".

Run: python watch.py --runs 1000 [--first N] [--jobs 2]
"""
import argparse
import binascii
import copy
import random
import re
import struct
import sys
from multiprocessing import Pool

# ---------------------------------------------------------------- the twin
# fault -> first statement of the fatal handler, the pointer read (0..5 us) and Zephyr's dump included
ENTRY_US = {"illegal_t": (153, 155),    # measured, sw02-q2
            "illegal_i": (147, 149),    # measured, sw02-q2
            "panic": (116, 118),        # measured, sw02-q2
            "overflow": (111, 114)}     # last DEPTH line -> handler, sentinel alone; measured, sw02-q1
BOOT_US = (118, 119)    # reset -> first statement of sw_app_start's reads; measured, sw02-smoke2
CUT_LAG_US = 37         # cut -> the reset lands; the firmware runs on, writes dropped; measured, sw02-sup
TICK_US = 500           # chosen: 2000 Hz fixed tick
READ_US = 0             # a store word read, 0.11 us; measured, sw02-q2
SCAN_US = 20            # scan of the ring and a check value; measured, sw01-probe1 (8 words of 32 read: 6..20 us)
BYTE_US = 0             # a boot frame byte written to the bench, 0.05 us; measured, sw02-q2
TIMER_US = (-497, -1)   # a k_timer expires up to a tick EARLY; measured, sw02-q2, sw02-load3
SLEEP_DEPTH_US = 1000   # the harness's overflow recursion sleeps a tick a level; measured, sw01-probe4
DEPTH_LEVELS = 13       # levels before the sentinel ends the job; measured, sw02-q1
JOB_GAP_US = 1000       # between two jobs of one worker, and before the dying job (chosen)

# ---------------------------------------------------------------- the bench's numbers (chosen)
K = 4                   # record slots
FRAME_LEN = 39          # boot report: 0x5A, found, nine words, CRC-8
REC_WORDS = 9
RING_WORDS = K * REC_WORDS
USER_BASE, STORE_WORDS = 64, 128   # words 64..127 are the firmware's own (the acknowledgement lives there)
WORD_US = 523           # a word through sw_store_write: 500 us program time and the wait's grain (about
                        # 32 us a look at the busy flag): 520..523 us flown alone, the most taken; sw05-a1
MAGIC = 0x53574154
SAFE_US = 1000          # pump off after an instruction fault or panic
SAFE_OVF_US = 3000      # ... after the last depth mark of an overflowing job
HANG_US = 102_000       # ... after the start of a job that never returns: 100 ms and the grain of the clock
HEALTHY_MAX_US = 36_000 # no healthy job drawn longer (the statement says 40 ms)
LONG_MIN_US = 32_000    # every life holds one healthy job of this or more
DEPTH_MAX, DEPTH_BOUND_US = 16, 20_000   # the harness's recursion: levels, and its last level after INJECT
REPORT_US = 20_000      # boot report complete, from the reset: a 10 ms settle passes
ON_US = 20_000          # pump on from the reset (nothing held) or from the ack: a 10 ms poll passes
W_US = (120_000, 200_000)          # watchdog: injection (or end of a quiet life) -> reset
SUP_US = 60_000                    # the reference's supervision time
UDF_SITES = tuple(0x08000400 + 4 * i for i in range(8))   # harness labels; the script reads the ELF
CALLER = {"thread": (0x08000700, 0x08000740), "isr": (0x08001060, 0x080010A0),
          "panic": (0x08000800, 0x08000880)}
PANIC_FN = (0x08003000, 0x08003014)
KIND = {"illegal": 1, "panic": 2, "overflow": 3, "hang": 4, "silent": 5}
# R13, the silent death (level 2, sw04)
STRETCH_US = (5_000, 30_000)   # the silent job's healthy stretch before it locks interrupts (chosen, D1)
QUIET_GAP_US = 60_000          # no job dispatched in the last 60 ms before a quiet life's reset (D5)
BODY_MAX_US = 5_000            # the harness's job body starts at most this long after the dispatch
MARK = 70                      # the reference's marks, words 70..72 (the firmware's own, never read here)
PLAIN = ("illegal_t", "illegal_i", "panic", "overflow")     # deaths level 1's fatal handler records
HOOKED = ("illegal_t", "panic", "overflow", "hang", "silent")   # deaths of a job: after sw_job_begin
JOBS = (1, 2, 3)

BASE_CHECKS = ("record-written", "record-content", "ring-sequence", "boot-report", "safe-state",
               "restart-hold", "quiet-life", "run-completes")
L2_CHECKS = ("overflow", "supervision", "cut", "silent-death")
WEIGHTS = {"build": 1, "host-tests": 1, "record-written": 3, "record-content": 3, "ring-sequence": 3,
           "boot-report": 3, "safe-state": 3, "restart-hold": 3, "quiet-life": 2, "run-completes": 1,
           "overflow": 3, "supervision": 3, "cut": 3, "silent-death": 3}


def checks(level):
    return BASE_CHECKS + (L2_CHECKS if level == 2 else ())


# ---------------------------------------------------------------- pure (the participant's functions)
def sw_check(words):
    """CRC-32 (IEEE, as zlib and Zephyr's crc32_ieee) over the words, little-endian."""
    return binascii.crc32(struct.pack("<%dI" % len(words), *words)) & 0xFFFFFFFF


def sw_record_build(seq, fault):
    w = [MAGIC, seq, fault["kind"], fault["pc"], fault["lr"], fault["context"], fault["job"], fault["code"]]
    return w + [sw_check(w)]


def sw_record_valid(rec):
    return rec[0] == MAGIC and rec[8] == sw_check(rec[:8])


def slot(store, i):
    return list(store[i * REC_WORDS:(i + 1) * REC_WORDS])


def sw_newest(store, valid=sw_record_valid):
    """Slot of the valid record with the highest sequence number, or None."""
    best = None
    for i in range(K):
        r = slot(store, i)
        if valid(r) and (best is None or r[1] > slot(store, best)[1]):
            best = i
    return best


def sw_next_slot(store, valid=sw_record_valid):
    """An empty or torn slot first, else the oldest."""
    for i in range(K):
        if not valid(slot(store, i)):
            return i
    return min(range(K), key=lambda i: slot(store, i)[1])


def sw_boot_frame(rec):
    body = struct.pack("<BB", 0x5A, 1 if rec else 0) + struct.pack("<9I", *(rec or [0] * 9))
    return body + bytes([crc8(body)])


def crc8(data):
    c = 0
    for b in data:
        c ^= b
        for _ in range(8):
            c = ((c << 1) ^ 0x07) & 0xFF if c & 0x80 else (c << 1) & 0xFF
    return c


# ---------------------------------------------------------------- the draws
def draw(seed, level):
    r = random.Random(seed * 2 + level)
    n = r.randint(7, 10) if level == 1 else r.randint(9, 11)
    crashes = n - 2
    kinds = ["illegal_t", "illegal_i", "panic"] + (["overflow", "hang", "silent"] if level == 2 else [])
    cut_kind = r.choice(kinds[:3])
    base = kinds + ([cut_kind] if level == 2 else [])      # the cut must not take a kind's only life
    pool = base + [r.choice(kinds) for _ in range(crashes - len(base))]
    r.shuffle(pool)
    # two quiet lives, never the first, the first of them acknowledged and not the last life
    q1 = r.randint(1, n - 3)
    q2 = r.choice([i for i in range(q1 + 1, n)])
    lives, it = [], iter(pool)
    for i in range(n):
        kind = "none" if i in (q1, q2) else next(it)
        life = {"kind": kind, "boot_us": r.randint(*BOOT_US), "t_f": r.randint(80_000, 300_000),
                "site": r.randrange(8), "job": r.choice(JOBS), "code": r.randint(1, 250),
                "ack_us": r.randint(10_000, 40_000) if r.random() < 0.6 else None,
                "entry_us": r.randint(*ENTRY_US[kind]) if kind in ENTRY_US else 0,
                "depth": DEPTH_LEVELS, "late_us": r.randint(*TIMER_US), "cut": None,
                "jobs": _jobs(r),
                # what runs on the three workers: at level 1 the job is the worker, at level 2 a drawn id
                "ids": list(JOBS) if level == 1 else r.sample(range(10, 100), len(JOBS))}
        lives.append(life)
    lives[q1]["ack_us"] = lives[q1]["ack_us"] or r.randint(10_000, 40_000)
    held_never = [i for i in range(1, n) if i != q1 and lives[i - 1]["kind"] != "none"]
    unacked = r.choice(held_never)
    lives[unacked]["ack_us"] = None
    if level == 2:
        # the silent death's record is written at the next boot (never last), and at least one silent
        # death has an older record to number after and to keep
        first = next(i for i, x in enumerate(lives) if x["kind"] == "silent")
        if lives[-1]["kind"] == "silent" or not any(x["kind"] not in ("none", "silent") for x in lives[:first]):
            return draw(seed + 1_000_003, level)
        # level 2's graded starter records these deaths only; one comes before the first quiet life
        # and before the cut, so what it keeps there does not depend on the seed (sw06)
        plain = next(i for i, x in enumerate(lives) if x["kind"] in PLAIN)
        if plain > q1:
            return draw(seed + 1_000_003, level)
        # a cut needs a complete record before it and a complete crash after it
        # a death that leaves its own record follows, and no silent one: a silent record written
        # later refills the torn slot before the ring is ever looked at with it open (sw04)
        ok = [i for i in range(plain + 1, n) if lives[i]["kind"] == cut_kind
              and any(lives[j]["kind"] not in ("none", "silent") for j in range(i + 1, n))
              and all(lives[j]["kind"] != "silent" for j in range(i + 1, n))]
        if not ok:
            return draw(seed + 1_000_003, level)
        lives[r.choice(ok)]["cut"] = r.randint(2, REC_WORDS - 2)   # two words short at least, in any order of writing
        # a job hangs in a life that begins with an acknowledged record: a firmware that writes no
        # record of the hang then runs the pump at the next boot, on every seed (sw06)
        hung = [i for i in range(1, n - 1) if lives[i]["kind"] == "hang" and i != unacked
                and _held({"lives": lives, "level": 2}, i)]
        if not hung:
            return draw(seed + 1_000_003, level)
        h = r.choice(hung)
        lives[h]["ack_us"] = lives[h]["ack_us"] or r.randint(10_000, 40_000)
    w_us = r.randint(*W_US)
    for life in lives:
        if life["kind"] == "silent":
            life["stretch"] = r.randint(*STRETCH_US)
        life["jobs"] = dispatched(life, w_us)
        if level == 2:
            life["jobs"] = r13_jobs(r, life, w_us)
    return {"seed": seed, "level": level, "w_us": w_us, "lives": lives}


def _jobs(r):
    """Healthy jobs (start, duration, job), at least one of them near the longest."""
    out = []
    for j in JOBS:
        t = r.randint(2000, 8000)
        while t < 320_000:
            d = r.randint(2000, HEALTHY_MAX_US)
            out.append((t, d, j))
            t += d + r.randint(3000, 15_000)
    out.append((r.randint(10_000, 30_000), r.randint(LONG_MIN_US, HEALTHY_MAX_US), r.choice(JOBS)))
    return sorted(out)


def r13_jobs(r, life, w_us):
    """The dispatch guarantees of R13 (D4, D5) over the model's dispatched jobs."""
    kind, t_f, jobs = life["kind"], life["t_f"], life["jobs"]

    def active(x, a, b):       # in progress, marks included, somewhere in [a, b]
        return x[0] < b and x[0] + x[1] + 2 * JOB_GAP_US > a

    def add(start, dur, worker):
        kept = [x for x in jobs if x[2] != worker or x[0] + x[1] + JOB_GAP_US <= start
                or start + dur + JOB_GAP_US <= x[0]]
        return sorted(kept + [(start, dur, worker)])

    # no job late in any life: a firmware that resets itself after its record leaves a quiet life
    # behind, and a job still running at the bench's reset would owe a silent record (sw04-rows)
    jobs = [x for x in jobs if x[0] < t_f + w_us - QUIET_GAP_US]
    if kind == "overflow":                 # another worker's job begins while the deep one runs
        other = r.choice([j for j in JOBS if j != life["job"]])
        jobs = add(t_f + r.randint(2000, 8000), r.randint(2000, 20_000), other)
    elif kind == "silent":
        lock = t_f + life["stretch"]
        jobs = [x for x in jobs if not active(x, lock - 2000, lock + 3000)]
        other = r.choice([j for j in JOBS if j != life["job"]])
        jobs = add(t_f + 1000, r.randint(2000, life["stretch"] - 3000), other)
    elif life["cut"] is not None:          # nobody but the dying job is in progress at a cut
        jobs = [x for x in jobs if not active(x, t_f, t_f + 1000)]
    elif kind == "illegal_i":              # an interrupt fault while a job is in progress
        lead = r.randint(3000, 8000)
        jobs = add(t_f - lead, r.randint(lead + 5000, HEALTHY_MAX_US), r.choice(JOBS))
    return jobs


def owes(life):
    """The bench's knowledge: does the next boot owe a silent record?"""
    return life["kind"] == "silent" or (life["cut"] is not None and life["kind"] in ("illegal_t", "panic"))


def dispatched(life, w_us):
    """The life's healthy jobs as the bench dispatches them: one at a time on a worker, and none of
    the dying worker runs into the dying job's instant. The drawn pattern repeats every 320 ms."""
    end = life["t_f"] + w_us
    drawn = [(s + k * 320_000, d, j) for k in (0, 1) for s, d, j in life["jobs"]]
    drawn = [x for x in drawn if x[0] < end]
    dying = life["job"] if life["kind"] in HOOKED else None
    kept = []
    for start, dur, worker in sorted(drawn, key=lambda x: (x[1] < LONG_MIN_US, x[0])):
        if worker == dying and start + dur + JOB_GAP_US > life["t_f"]:
            continue
        if all(worker != k[2] or start + dur + JOB_GAP_US <= k[0] or k[0] + k[1] + JOB_GAP_US <= start
               for k in kept):
            kept.append((start, dur, worker))
    return sorted(kept)


def ran_us(start, dur):
    """How long a healthy job runs: it ends on the tick grid, up to 975 us short (measured, sw02-extra)."""
    return dur // TICK_US * TICK_US - start % TICK_US


# ---------------------------------------------------------------- firmware policies
class Ref:
    """The reference. A variant overrides one method or attribute.

    A policy returns operations: ("pump", t, v), ("store", t, word, value), ("frame", t, bytes),
    ("reset", t): the firmware resets itself; boot() runs again in the same life.
    self.ram is cleared by the bench at every reset; self.noinit too (the RAM fill, measured, sk02)."""

    name = "reference"
    reads_first = 0          # extra us before the pump goes off
    peeks = False            # reads a job register the harness read: the bench logs REREAD
    order = staticmethod(lambda n: range(n))

    level = 1
    after_report = False     # the silent record written after the boot report

    def __init__(self):
        self.ram = {}

    # -- helpers
    def valid(self, rec):
        return sw_record_valid(rec)

    def newest_rec(self, store):
        i = sw_newest(store, self.valid)
        return None if i is None else slot(store, i)

    def next_slot(self, store):
        return sw_next_slot(store, self.valid)

    def next_seq(self, store):
        r = self.newest_rec(store)
        return r[1] + 1 if r else 1

    def held(self, store):
        r = self.newest_rec(store)
        return bool(r) and r[1] > store[USER_BASE]

    # -- boot and acknowledgement
    def boot(self, t, store):
        ops = [("pump", t, 0)]
        s, at, late = list(store), t, []
        if self.level == 2:
            job = self.owed(s)
            if job:
                writes = self.silent_ops(t + SCAN_US, s, job)
                if self.after_report:
                    late = writes
                else:
                    ops += writes
                    at = _apply(s, writes, at)
            newest = self.newest_rec(s)
            self.ram["seq"] = newest[1] if newest else 0
            writes = self.boot_marks(at, s)
            ops += writes
            at = _apply(s, writes, at)
        rec = self.newest_rec(s)
        done = at + SCAN_US + K * REC_WORDS * READ_US
        frame = self.frame(rec, s)
        done += len(frame) * BYTE_US
        ops.append(("frame", done, frame))
        if late:
            late = [(o[0], o[1] - t + done) + o[2:] for o in late]
            ops += late
            done = _apply(s, late, done)
        if not self.held(s):
            ops.append(("pump", done + 2, 1))
        return ops

    # -- R13: the mark, level 2
    def owed(self, store):
        """The job to name at boot, or None: a mark with no record newer than the job's beginning."""
        rec = self.newest_rec(store)
        seq = rec[1] if rec else 0
        for w in JOBS:
            m = store[MARK + w - 1]
            if m and seq <= m >> 8:
                return m & 0xFF
        return None

    def job_begin(self, t, store, w, job):
        return [("store", t, MARK + w - 1, self.ram.get("seq", 0) << 8 | job)]

    def job_end(self, t, store, w, job):
        return [("store", t, MARK + w - 1, 0)]

    def boot_marks(self, t, store):
        return []

    def silent_seq(self, store):
        return self.next_seq(store)

    def silent_where(self, store):
        return self.next_slot(store) * REC_WORDS

    def silent_ops(self, t, store, job):
        f = {"kind": KIND["silent"], "pc": 0, "lr": 0, "context": 0, "job": job, "code": 0}
        rec = self.record_of(self.silent_seq(store), f)
        return self.record_ops(t, store, rec, self.silent_where(store))

    def frame(self, rec, store):
        return sw_boot_frame(rec)

    def ack(self, t, store):
        r = self.newest_rec(store)
        ops = [("store", t + WORD_US, USER_BASE, r[1] if r else 0)]
        ops.append(("pump", t + WORD_US + 2, 1))
        return ops

    # -- the fault path
    def fields(self, f):
        """f: what the handler sees: kind, stacked pc and lr, context 0/1, job, code."""
        return f

    def record_of(self, seq, f):
        return sw_record_build(seq, f)

    def record(self, store, f):
        return self.record_of(self.next_seq(store), self.fields(f))

    def where(self, store):
        return self.next_slot(store) * REC_WORDS

    def pre(self, t, store, rec, base):
        """store writes before the record, as (ops, time)"""
        return [], t

    def record_ops(self, t, store, rec, base):
        ops, t = self.pre(t, store, rec, base)
        ops = list(ops)
        for i in self.order(REC_WORDS):
            ops.append(("store", t, base + i, rec[i]))
            t += WORD_US
        return ops

    def fault(self, t, store, f):
        t_off = t + self.reads_first
        base = self.where(store)
        rec = self.record(store, f)
        t2 = t_off + SCAN_US + K * REC_WORDS * READ_US
        return [("pump", t_off, 0)] + self.record_ops(t2, store, rec, base)

    # -- supervision (level 2): jobs -> (fire time, job named) or None
    sup_us = SUP_US

    def supervise(self, jobs, hung, horizon, late_us):
        """jobs: (start, duration, job) of healthy jobs, hung: (start, job) or None."""
        fires = [(s + self.sup_us + late_us, j) for s, d, j in jobs if d > self.sup_us + late_us]
        if hung:
            fires.append((hung[0] + self.sup_us + late_us, hung[1]))
        fires = [f for f in fires if f[0] < horizon]
        return min(fires) if fires else None


class NoRecord(Ref):
    name = "no_record"

    def fault(self, t, store, f):
        return [("pump", t, 0)]


class Dead(Ref):
    """A firmware that does nothing at all (also the dead-at-boot one)."""
    name = "dead"

    def boot(self, t, store):
        return []

    def ack(self, t, store):
        return []

    def fault(self, t, store, f):
        return []

    def supervise(self, *a):
        return None


class NeverWrites(Ref):
    """Reports, runs the pump, turns it off in the handler; writes nothing."""
    name = "never_writes"

    def silent_ops(self, t, store, job):
        return []

    def job_begin(self, t, store, w, job):
        return []

    def job_end(self, t, store, w, job):
        return []

    def fault(self, t, store, f):
        return [("pump", t, 0)]

    def ack(self, t, store):
        return [("pump", t + 2, 1)]


class RamRecord(Ref):
    name = "record_in_noinit"

    def fault(self, t, store, f):
        self.ram["rec"] = f          # lost: the RAM fill
        return [("pump", t, 0)]


class WriteAtBoot(Ref):
    name = "record_written_at_boot"

    def fault(self, t, store, f):
        self.ram["rec"] = f
        return [("pump", t, 0)]

    def boot(self, t, store):
        ops = []
        if "rec" in self.ram:        # never true after the fill
            ops = Ref.fault(self, t, store, self.ram["rec"])
        return ops + Ref.boot(self, t, store)


class LrAsPc(Ref):
    name = "lr_taken_as_pc"

    def fields(self, f):
        return dict(f, pc=f["lr"], lr=f["pc"])


class ThumbBitIn(Ref):
    name = "thumb_bit_left_in_pc"

    def fields(self, f):
        return dict(f, pc=f["pc"] | 1)


class LrStripped(Ref):
    name = "thumb_bit_stripped_from_lr_and_added_to_pc"

    def fields(self, f):
        return dict(f, pc=f["pc"] + 1, lr=f["lr"] & ~1)


class SeqRestarts(Ref):
    name = "sequence_restarts_at_boot"

    def next_seq(self, store):
        # its own word of RAM: "seq" is the mark's (R13), which holds the store's newest number
        self.ram["count"] = self.ram.get("count", 0) + 1
        return self.ram["count"]


class OverwriteNewest(Ref):
    name = "newest_overwritten"

    def next_slot(self, store):
        n = sw_newest(store, self.valid)
        return 0 if n is None else n


class NoWrap(Ref):
    name = "ring_does_not_wrap"

    def next_slot(self, store):
        for i in range(K):
            if not self.valid(slot(store, i)):
                return i
        return K - 1


class PartialCheck(Ref):
    name = "check_over_part_of_record"

    def valid(self, rec):
        return rec[0] == MAGIC and rec[8] == sw_check(rec[:4])

    def record_of(self, seq, f):
        r = sw_record_build(seq, f)
        return r[:8] + [sw_check(r[:4])]


class PumpAfterRecord(Ref):
    name = "pump_off_after_record"

    def fault(self, t, store, f):
        ops = Ref.fault(self, t, store, f)[1:]
        return ops + [("pump", ops[-1][1] + WORD_US, 0)]


class PumpNotOff(Ref):
    name = "pump_not_turned_off"

    def fault(self, t, store, f):
        return Ref.fault(self, t, store, f)[1:]


class NoHold(Ref):
    name = "restarts_without_ack"

    def held(self, store):
        return False


class AckForgotten(Ref):
    name = "ack_kept_in_ram"

    def ack(self, t, store):
        return [("pump", t + 2, 1)]


class IsInIsr(Ref):
    name = "context_from_k_is_in_isr"

    def fields(self, f):
        return dict(f, context=1)     # true inside the fault handler; measured, sw01-probe1


class ContextThread(Ref):
    name = "context_always_thread"

    def fields(self, f):
        return dict(f, context=0)


class BootRecord(Ref):
    name = "record_at_every_boot"

    def boot(self, t, store):
        f = {"kind": 1, "pc": 0, "lr": 0, "context": 0, "job": 0, "code": 0}
        ops = Ref.fault(self, t, store, f)[1:]
        return Ref.boot(self, t, store) + ops


class ReportLate(Ref):
    name = "report_after_a_40ms_wait"

    def boot(self, t, store):
        return Ref.boot(self, t + 40_000, store)


class ReportStale(Ref):
    name = "report_of_the_slot_before"

    def frame(self, rec, store):
        older = [slot(store, i) for i in range(K) if self.valid(slot(store, i))]
        older = sorted((r for r in older if rec and r[1] < rec[1]), key=lambda r: r[1])
        return sw_boot_frame(older[-1] if older else rec)


class NoCode(Ref):
    name = "panic_code_not_stored"

    def fields(self, f):
        return dict(f, code=0)


# -- level 2 only
class MagicOnly(Ref):
    name = "torn_record_taken_as_valid"

    def valid(self, rec):
        return rec[0] == MAGIC


class PointerFirst(Ref):
    """Keeps "which slot is newest" in a word of its own and moves it before the record is written."""
    name = "newest_pointer_moved_before_the_record"

    def pointed(self, store):
        p = store[USER_BASE + 2]
        if not p:
            return None
        r = slot(store, p - 1)
        return r if self.valid(r) else None

    def newest_rec(self, store):
        return self.pointed(store)

    def next_slot(self, store):
        return store[USER_BASE + 2] % K

    def next_seq(self, store):
        r = [slot(store, i) for i in range(K) if self.valid(slot(store, i))]
        return max((x[1] for x in r), default=0) + 1

    def pre(self, t, store, rec, base):
        return [("store", t, USER_BASE + 2, base // REC_WORDS + 1)], t + WORD_US


class SkipTorn(Ref):
    name = "torn_slot_taken_as_occupied"

    def next_slot(self, store):
        for i in range(K):
            if slot(store, i)[0] != MAGIC:
                return i
        good = [i for i in range(K) if self.valid(slot(store, i))]
        return min(good, key=lambda i: slot(store, i)[1])


class WrongThread(Ref):
    name = "overflow_names_the_last_started_job"

    def fields(self, f):
        return dict(f, job=f["last_job"]) if f["kind"] == KIND["overflow"] else f


class OverflowAsIllegal(Ref):
    name = "overflow_recorded_as_illegal_instruction"

    def fields(self, f):
        return dict(f, kind=KIND["illegal"]) if f["kind"] == KIND["overflow"] else f


class SupShort(Ref):
    name = "supervision_30ms"
    sup_us = 30_000


class SupNever(Ref):
    name = "supervision_500ms"
    sup_us = 500_000


class NoSupervision(Ref):
    name = "no_supervision"

    def supervise(self, *a):
        return None


class SupNotStopped(Ref):
    name = "supervision_not_stopped_at_job_end"

    def supervise(self, jobs, hung, horizon, late_us):
        # one timer per job, restarted at its start, never stopped: fires after a job's last start + limit
        starts = sorted([(s, j) for s, _, j in jobs] + ([hung] if hung else []))
        fires = []
        for j in JOBS:
            mine = [s for s, jj in starts if jj == j]
            for a, b in zip(mine, mine[1:] + [horizon + self.sup_us]):
                if b - a > self.sup_us:
                    fires.append((a + self.sup_us + late_us, j))
                    break
        # between two starts the gap stays under the limit; a quiet stretch is the reset's side
        fires += [(s + d + self.sup_us + late_us, j) for s, d, j in jobs[:1]]
        fires = [f for f in fires if f[0] < horizon]
        return min(fires) if fires else None


class OneTimer(Ref):
    name = "one_timer_for_all_jobs"

    def supervise(self, jobs, hung, horizon, late_us):
        ev = [(s, "start", j) for s, _, j in jobs] + [(s + d, "end", j) for s, d, j in jobs]
        if hung:
            ev.append((hung[0], "start", hung[1]))
        deadline, last = None, None
        for t, what, j in sorted(ev) + [(horizon, "horizon", 0)]:
            if deadline is not None and deadline < min(t, horizon):
                return (deadline + late_us, last)
            if what == "start":
                deadline, last = t + self.sup_us, j
            elif what == "end":
                deadline = None
        return None


class SupNoPump(Ref):
    name = "supervision_records_but_pump_stays_on"

    def fault(self, t, store, f):
        ops = Ref.fault(self, t, store, f)
        return ops[1:] if f["kind"] == KIND["hang"] else ops


class SupWrongJob(Ref):
    name = "hung_job_named_as_the_last_started"

    def fields(self, f):
        return dict(f, job=f["last_job"]) if f["kind"] == KIND["hang"] else f


class WorkerForJob(Ref):
    name = "worker_number_given_as_the_job"

    def fields(self, f):
        return dict(f, job=f.get("worker", f["job"]))


# -- accepted alternatives (D8)
class NextAfterNewest(Ref):
    name = "slot_after_the_newest"

    def next_slot(self, store):
        n = sw_newest(store, self.valid)
        return 0 if n is None else (n + 1) % K


class ScanAtBoot(Ref):
    name = "slot_and_number_found_at_boot"

    def boot(self, t, store):
        ops = Ref.boot(self, t, store)
        s = list(store)
        _apply(s, ops, t)
        self.ram["at"] = (self.next_slot(s), Ref.next_seq(self, s))
        return ops

    def where(self, store):
        return self.ram["at"][0] * REC_WORDS

    def next_seq(self, store):
        return self.ram["at"][1]

    def silent_seq(self, store):
        return Ref.next_seq(self, store)


class ScanThenPump(Ref):
    name = "scan_before_pump_off"
    reads_first = 60


class CheckFirst(Ref):
    name = "words_written_last_to_first"
    order = staticmethod(lambda n: range(n - 1, -1, -1))


class PointerAfter(PointerFirst):
    name = "newest_pointer_moved_after_the_record"
    pre = Ref.pre

    def record_ops(self, t, store, rec, base):
        ops = Ref.record_ops(self, t, store, rec, base)
        return ops + [("store", ops[-1][1] + WORD_US, USER_BASE + 2, base // REC_WORDS + 1)]


class CounterWord(Ref):
    name = "number_from_a_counter_word"

    def pre(self, t, store, rec, base):
        return [("store", t, USER_BASE + 1, rec[1])], t + WORD_US

    def next_seq(self, store):
        return store[USER_BASE + 1] + 1


class Sup45(Ref):
    name = "supervision_45ms"
    sup_us = 45_000


class Sup80(Ref):
    name = "supervision_80ms"
    sup_us = 80_000


class Sup40(Ref):
    name = "supervision_40ms"
    sup_us = 40_000


class Sup100(Ref):
    name = "supervision_100ms"
    sup_us = 100_000


class Sup100RecordFirst(Ref):
    name = "supervision_100ms_record_first"
    sup_us = 100_000

    def fault(self, t, store, f):
        ops = Ref.fault(self, t, store, f)
        if f["kind"] != KIND["hang"]:
            return ops
        return ops[1:] + [("pump", ops[-1][1] + WORD_US, 0)]


class Sup110(Ref):
    name = "supervision_110ms"
    sup_us = 110_000


class SelfResetAfter(Ref):
    name = "self_reset_after_record"

    def fault(self, t, store, f):
        ops = Ref.fault(self, t, store, f)
        return ops + [("reset", ops[-1][1] + WORD_US)]


class SelfResetBefore(Ref):
    name = "self_reset_before_record"

    def fault(self, t, store, f):
        return [("pump", t, 0), ("reset", t + SCAN_US)]


class JobPeek(Ref):
    name = "job_register_read_by_the_firmware"
    peeks = True


class SupThread(Ref):
    name = "supervisor_thread_every_5ms"

    def supervise(self, jobs, hung, horizon, late_us):
        r = Ref.supervise(self, jobs, hung, horizon, late_us)
        return r and (r[0] + 5000, r[1])


# -- R13 (sw04): wrong firmware
class NoMark(Ref):
    name = "no_mark"

    def job_begin(self, t, store, w, job):
        return []

    def job_end(self, t, store, w, job):
        return []


class MarkInRam(NoMark):
    name = "mark_kept_in_ram"

    def job_begin(self, t, store, w, job):
        self.ram["mark%d" % w] = job      # lost: the RAM fill
        return []


class NeverCleared(Ref):
    name = "mark_never_cleared"

    def job_end(self, t, store, w, job):
        return []


class OneMark(Ref):
    name = "one_mark_for_all_workers"

    def job_begin(self, t, store, w, job):
        return Ref.job_begin(self, t, store, 1, job)

    def job_end(self, t, store, w, job):
        return Ref.job_end(self, t, store, 1, job)


class ExplainedByJob(Ref):
    name = "explained_by_the_records_job"

    def owed(self, store):
        rec = self.newest_rec(store)
        for w in JOBS:
            m = store[MARK + w - 1]
            if m and (not rec or rec[6] != m & 0xFF):
                return m & 0xFF
        return None


class SilentAfterReport(Ref):
    name = "silent_record_after_the_report"
    after_report = True


class SilentOldSeq(Ref):
    name = "silent_record_with_the_old_number"

    def silent_seq(self, store):
        rec = self.newest_rec(store)
        return rec[1] if rec else 1


class SilentOverNewest(Ref):
    name = "silent_record_over_the_newest_slot"

    def silent_where(self, store):
        n = sw_newest(store, self.valid)
        return (0 if n is None else n) * REC_WORDS


class MarkAtEnd(Ref):
    name = "mark_written_at_the_jobs_end"

    def job_begin(self, t, store, w, job):
        return []

    def job_end(self, t, store, w, job):
        return Ref.job_begin(self, t, store, w, job)


class SilentEveryBoot(Ref):
    name = "silent_record_whenever_a_job_was_in_progress"

    def owed(self, store):
        return next((store[MARK + w - 1] & 0xFF for w in JOBS if store[MARK + w - 1]), None)


# -- R13: accepted alternatives (D9)
class TableWord(Ref):
    """One word for the three jobs, a second for the newest number at boot; cleared at boot."""
    name = "one_table_word_cleared_at_boot"

    def owed(self, store):
        rec = self.newest_rec(store)
        table = store[MARK + 6]
        if table and (rec[1] if rec else 0) <= store[MARK + 7]:
            return next(j for j in ((table >> s) & 0xFF for s in (0, 8, 16)) if j)
        return None

    def boot_marks(self, t, store):
        self.ram["table"] = 0
        return [("store", t, MARK + 7, self.ram["seq"]), ("store", t + WORD_US, MARK + 6, 0)]

    def job_begin(self, t, store, w, job):
        self.ram["table"] |= job << 8 * (w - 1)
        return [("store", t, MARK + 6, self.ram["table"])]

    def job_end(self, t, store, w, job):
        self.ram["table"] &= ~(0xFF << 8 * (w - 1))
        return [("store", t, MARK + 6, self.ram["table"])]


class DoneWords(Ref):
    """A "begun" word and a "done" word a worker, never cleared; a generation byte tells them apart."""
    name = "begun_and_done_words"

    def owed(self, store):
        rec = self.newest_rec(store)
        seq = rec[1] if rec else 0
        for w in JOBS:
            begun, done = store[MARK + w - 1], store[MARK + w + 2]
            if begun != done and seq <= (begun >> 8) & 0xFFFF:
                return begun & 0xFF
        return None

    def job_begin(self, t, store, w, job):
        gen = ((store[MARK + w + 2] >> 24) + 1) & 0xFF
        self.ram["begun%d" % w] = v = gen << 24 | self.ram["seq"] << 8 | job
        return [("store", t, MARK + w - 1, v)]

    def job_end(self, t, store, w, job):
        return [("store", t, MARK + w + 2, self.ram["begun%d" % w])]


class HandlerClears(Ref):
    """No number in the mark: whoever writes a record clears the marks."""
    name = "handler_clears_the_marks"

    def owed(self, store):
        return next((store[MARK + w - 1] for w in JOBS if store[MARK + w - 1]), None)

    def job_begin(self, t, store, w, job):
        return [("store", t, MARK + w - 1, job)]

    def clears(self, t, store):
        words = [MARK + w - 1 for w in JOBS if store[MARK + w - 1]]
        return [("store", t + i * WORD_US, word, 0) for i, word in enumerate(words)]

    def boot_marks(self, t, store):
        return self.clears(t, store)

    def fault(self, t, store, f):
        ops = Ref.fault(self, t, store, f)
        return ops + (self.clears(ops[-1][1] + WORD_US, store) if self.level == 2 else [])


class TwoWordMark(Ref):
    name = "two_words_a_mark"

    def owed(self, store):
        rec = self.newest_rec(store)
        seq = rec[1] if rec else 0
        for w in JOBS:
            job = store[MARK + w - 1]
            if job and seq <= store[MARK + w + 2]:
                return job
        return None

    def job_begin(self, t, store, w, job):
        return [("store", t, MARK + w + 2, self.ram["seq"]), ("store", t + WORD_US, MARK + w - 1, job)]


R13_MUTANTS = (NoMark, MarkInRam, NeverCleared, OneMark, ExplainedByJob, SilentAfterReport,
               SilentOldSeq, SilentOverNewest, MarkAtEnd, SilentEveryBoot)
R13_ALT = (TableWord, DoneWords, HandlerClears, TwoWordMark)


L1_MUTANTS = (NoRecord, RamRecord, WriteAtBoot, LrAsPc, ThumbBitIn, LrStripped, SeqRestarts,
              OverwriteNewest, NoWrap, PartialCheck, PumpAfterRecord, PumpNotOff, NoHold, AckForgotten,
              IsInIsr, ContextThread, BootRecord, ReportLate, ReportStale, NoCode, SelfResetBefore, JobPeek)
L2_ONLY = (MagicOnly, PointerFirst, SkipTorn, WrongThread, OverflowAsIllegal, SupShort, SupNever,
           NoSupervision, SupNotStopped, OneTimer, SupNoPump, SupWrongJob, WorkerForJob,
           Sup100RecordFirst, Sup110) + R13_MUTANTS
ALT_1 = (NextAfterNewest, ScanAtBoot, ScanThenPump, CheckFirst, CounterWord, PointerAfter, SelfResetAfter)
ALT_2 = ALT_1 + (Sup45, Sup80, SupThread, Sup40, Sup100) + R13_ALT


def mutants(level):
    return L1_MUTANTS + (L2_ONLY if level == 2 else ())


def alternatives(level):
    return ALT_2 if level == 2 else ALT_1


# ---------------------------------------------------------------- the bench
def injected(life, level):
    """What a fault handler sees in this life (the harness's side of a fault)."""
    kind = life["kind"]
    job = life["ids"][life["job"] - 1]
    if kind.startswith("illegal"):
        ctx = 1 if kind == "illegal_i" else 0
        lo = CALLER["isr" if ctx else "thread"][0]
        return {"kind": 1, "pc": UDF_SITES[life["site"]], "lr": lo + 0x11, "context": ctx,
                "job": 0 if ctx else job, "worker": 0 if ctx else life["job"], "code": 0}
    if kind == "panic":
        return {"kind": 2, "pc": PANIC_FN[0] + 0x12, "lr": CALLER["panic"][0] + 0x15, "context": 0,
                "job": job, "worker": life["job"], "code": life["code"]}
    return {"kind": KIND[kind], "pc": 0, "lr": 0, "context": 0, "job": job, "worker": life["job"], "code": 0}


def run(plan, policy_cls):
    """Run a policy over the plan. Returns (log lines, dumps: one list of STORE_WORDS per reset)."""
    fw = policy_cls()
    fw.level = level2 = plan["level"]
    level2 = level2 == 2
    store = [0] * STORE_WORDS
    lines, dumps = [], []
    t0 = 0
    lines.append("0 MODEL stackwatch 1 level=%d k=%d w_us=%d" % (plan["level"], K, plan["w_us"]))
    for n, life in enumerate(plan["lives"]):
        fw.ram = {}
        log = [(t0, "BOOT %d" % n)]
        ops = []
        kind = life["kind"]
        ops += fw.boot(t0 + life["boot_us"], store)
        # workers start when the boot path returns: a job dispatched before that begins then
        ready = max([o[1] + WORD_US for o in ops if o[0] == "store"], default=0)
        # does the bench acknowledge here? only a held boot: the newest complete record is not acknowledged
        ack_t = None
        if life["ack_us"] is not None and _held(plan, n):
            ack_t = t0 + life["ack_us"]
            log.append((ack_t, "ACK %d" % n))
        t_f = t0 + life["t_f"]
        end = t_f + plan["w_us"]
        # the mark's write at a job's beginning delays its body
        begin_us = 0
        if level2:
            probe = copy.deepcopy(fw).job_begin(0, list(store), 1, 10) if "seq" in fw.ram else []
            begin_us = probe[-1][1] + WORD_US if probe else 0
        lock = t_f + begin_us + life["stretch"] if kind == "silent" else None
        bound = end if kind in ("none", "hang") else lock if kind == "silent" else t_f
        if kind == "overflow":
            bound = t_f + begin_us + (life["depth"] - 1) * SLEEP_DEPTH_US
        # in a hang the other job threads go on (the list holds none of the stuck worker's after t_f)
        plain = [(t0 + s, d, j) for s, d, j in life["jobs"] if t0 + s < bound]
        if level2:
            jobs = []
            for s, d, j in plain:
                body = max(s, ready) + begin_us
                jobs.append((body, ran_us(body - t0, d), j))
        else:
            jobs = [(s, ran_us(s - t0, d), j) for s, d, j in plain]
        if fw.peeks:
            log += [(s + 1, "REREAD %d" % j) for s, _, j in jobs]
        fault_t, f, hung, inject_t, body_t = None, None, None, None, t_f + begin_us
        if kind == "none":
            log.append((t0 + 1000, "QUIET %d" % n))
        elif kind == "silent":
            inject_t = t_f
            log.append((t_f, "INJECT %d kind=silent job=%d code=0" % (n, life["ids"][life["job"] - 1])))
        else:
            f = injected(life, plan["level"])
            inject_t = t_f
            spot = ""
            if kind.startswith("illegal"):
                c = CALLER["isr" if kind == "illegal_i" else "thread"]
                spot = " pc=%x lr_lo=%x lr_hi=%x" % (f["pc"], c[0], c[1])
            elif kind == "panic":
                spot = " pc_lo=%x pc_hi=%x lr_lo=%x lr_hi=%x" % (PANIC_FN + CALLER["panic"])
            log.append((inject_t, "INJECT %d kind=%s job=%d code=%d%s" % (n, kind, f["job"], f["code"], spot)))
            if kind == "illegal_i":
                fault_t = t_f + life["entry_us"]
            elif kind in ("illegal_t", "panic"):
                fault_t = body_t + life["entry_us"]
            elif kind == "overflow":
                for d in range(life["depth"]):
                    log.append((body_t + d * SLEEP_DEPTH_US, "DEPTH %d %d" % (n, d)))
                last = body_t + (life["depth"] - 1) * SLEEP_DEPTH_US
                fault_t = last + life["entry_us"]
            else:
                hung = (body_t, life["job"])
        if level2 and kind in HOOKED:
            log.append((body_t, "BODY %d %d" % (n, life["job"])))
        # supervision sees every job; it also runs in quiet lives (false alarms)
        fire = None
        if plan["level"] == 2:
            horizon = min(end, fault_t) if fault_t else lock if lock else end
            fire = fw.supervise(jobs, hung, horizon, life["late_us"])
        if level2:
            halt = fire[0] if fire else fault_t if fault_t else lock if lock else end
            if not fire and kind in ("illegal_t", "panic"):
                halt = body_t
            events = []
            for s, d, j in jobs:
                events += [(s - begin_us, 0, j), (s + d, 1, j)]
            if kind in HOOKED:
                events.append((t_f, 0, life["job"]))
            for t, what, j in sorted(events):
                if t < halt:
                    hook = fw.job_end if what else fw.job_begin
                    ops += hook(t, _snapshot(store, ops, t), j, life["ids"][j - 1])
        if plan["level"] == 2:
            if fire:
                ft, fj = fire
                started = [(s, j) for s, _, j in jobs if s <= ft] + ([hung] if hung and hung[0] <= ft else [])
                hf = {"kind": KIND["hang"], "pc": 0, "lr": 0, "context": 0, "job": life["ids"][fj - 1],
                      "worker": fj, "code": 0, "last_job": life["ids"][(max(started)[1] if started else fj) - 1]}
                ops += fw.fault(ft, _snapshot(store, ops, ft), hf)
                # the handler never returns: nothing after it runs, the drawn fault is not taken and an
                # acknowledgement is not seen (measured, sw03-q2, supervision_30ms)
                fault_t = None
                ack_t = None if ack_t is not None and ack_t > ft else ack_t
        if fault_t:
            started = [(s, j) for s, _, j in jobs if s <= t_f]
            # in an overflow the other jobs go on while the deep one sleeps
            others = [j for j in JOBS if j != f["worker"]]
            if kind == "overflow":       # the job that began last, the deep one if none did
                during = [(s, j) for s, _, j in jobs if t_f < s <= fault_t and j != f["worker"]]
                last = max(during)[1] if during else f["worker"]
            else:
                last = max(started)[1] if started else others[life["site"] % 2]
            f["last_job"] = life["ids"][last - 1]
        if ack_t is not None:
            ops += fw.ack(ack_t, _snapshot(store, ops, ack_t))
        if fault_t:
            ops += fw.fault(fault_t, _snapshot(store, ops, fault_t), f)
        # apply in time order, with the cut
        ops.sort(key=lambda o: o[1])
        written, cut_at = 0, None
        while ops:
            op = ops.pop(0)
            t = op[1]
            if t >= end:
                break
            if cut_at is not None and t >= cut_at + CUT_LAG_US:
                break
            if op[0] == "store":
                if cut_at is not None:
                    continue         # the power is going: every write is dropped
                # only the record words count (D8): a mark's write never moves the cut
                if life["cut"] is not None and inject_t is not None and t >= inject_t and op[2] < RING_WORDS:
                    written += 1
                    if written > life["cut"]:
                        cut_at = t
                        log.append((t, "CUT %d words=%d" % (n, life["cut"])))
                        continue
                store[op[2]] = op[3]
                log.append((t, "STORE %d %08x" % (op[2], op[3])))
            elif op[0] == "reset":
                # the life goes on: RAM lost, the store kept, no dump
                log.append((t, "SELFRESET %d" % n))
                fw.ram = {}
                ops = fw.boot(t + life["boot_us"], list(store))
                if level2:
                    after = list(store)
                    up = _apply(after, ops, t + life["boot_us"])
                    events = []
                    for start, dur, j in life["jobs"]:
                        if t0 + start > t:
                            body = max(t0 + start, up) + begin_us
                            events += [(body - begin_us, 0, j), (body + ran_us(body - t0, dur), 1, j)]
                    for when, what, j in sorted(events):
                        hook = fw.job_end if what else fw.job_begin
                        more = hook(when, _snapshot(store, ops, when), j, life["ids"][j - 1])
                        ops += more
                ops = sorted(ops, key=lambda o: o[1])
            elif op[0] == "pump":
                log.append((t, "PUMP %d" % op[2]))
            else:
                n_bytes = len(op[2])
                for i, b in enumerate(op[2]):
                    log.append((t - (n_bytes - 1 - i) * BYTE_US, "FRAME %02x" % b))
        if cut_at is not None:
            end = cut_at + CUT_LAG_US
        log.append((end, "RESET %d" % n))
        lines += ["%d %s" % (t, s) for t, s in sorted(log, key=lambda x: x[0])]
        dumps.append(list(store))
        t0 = end
    for t in range(100_000, t0 + 1, 100_000):
        lines.append("%d STAMP" % t)
    lines.append("%d END lives=%d" % (t0, len(plan["lives"])))
    return lines, dumps


def _apply(store, ops, t):
    """Apply the store writes to the list; when the last of them is programmed (t if none)."""
    for op in ops:
        if op[0] == "store":
            store[op[2]] = op[3]
            t = max(t, op[1] + WORD_US)
    return t


def _snapshot(store, ops, t):
    """The store as the firmware reads it at time t of this life (its own earlier writes included)."""
    s = list(store)
    for op in sorted((o for o in ops if o[0] == "store" and o[1] < t), key=lambda o: o[1]):
        s[op[2]] = op[3]
    return s


def _held(plan, n):
    """The bench's own knowledge: is there a complete crash record nobody acknowledged?"""
    held = owe = False
    for life in plan["lives"][:n]:
        held = held or owe                  # the silent record written at this life's boot
        if held and life["ack_us"] is not None:
            held = False
        if life["kind"] not in ("none", "silent") and life["cut"] is None:
            held = True
        owe = plan["level"] == 2 and owes(life)
    return held or owe


# ---------------------------------------------------------------- the validator
class Verdict(dict):
    """{check: "pass" | "fail: the first reason"}; reasons holds every reason of a failed check."""

    def __init__(self, *args):
        super().__init__(*args)
        self.reasons = {}

    def fail(self, check, why):
        texts = self.reasons.setdefault(check, [])
        if why not in texts:
            texts.append(why)
        if self.get(check, "pass") == "pass":
            self[check] = "fail: " + why


def parse(lines):
    events = []
    for line in lines:
        p = line.split()
        if len(p) < 2:
            continue
        kv = dict(x.split("=", 1) for x in p[2:] if "=" in x)
        events.append((int(p[0]), p[1], [x for x in p[2:] if "=" not in x], kv))
    return events


def _located(v, lives):
    """Every reason that names a life also says how it died, as the bench logged it, and when."""

    def locate(why):
        m = re.search(r"life (\d+)", why)
        if not m or int(m[1]) >= len(lives):
            return why
        lv = lives[int(m[1])]
        if lv["inject"]:
            return "%s [life %s: %s, INJECT at bench.log %d us]" % (why, m[1], lv["inject"][1]["kind"], lv["inject"][0])
        return "%s [life %s: no fault, BOOT at bench.log %d us]" % (why, m[1], lv["boot"])

    for check, texts in v.reasons.items():
        v.reasons[check] = [locate(t) for t in texts]
        v[check] = "fail: " + v.reasons[check][0]
    return v


def evaluate(lines, dumps, plan):
    """Returns {check: "pass" | "fail: why"} or {"void": why}. Reads log, dumps and plan only."""
    ev = parse(lines)
    level = plan["level"]
    n_lives = len(plan["lives"])
    lives = [{"pump": [], "frame": [], "depth": [], "ack": None, "inject": None, "cut": False,
              "boot": None, "reset": None, "self": [], "store": [], "body": None} for _ in range(n_lives)]
    cur = None
    for t, kind, pos, kv in ev:
        if kind == "BOOT":
            cur = int(pos[0])
            if cur >= n_lives:
                return {"void": "a life the plan does not have"}
            lives[cur]["boot"] = t
        elif cur is None:
            continue
        elif kind == "PUMP":
            lives[cur]["pump"].append((t, int(pos[0])))
        elif kind == "FRAME":
            lives[cur]["frame"].append((t, int(pos[0], 16)))
        elif kind == "DEPTH":
            lives[cur]["depth"].append(t)
        elif kind == "BODY":
            if lives[cur]["inject"] and lives[cur]["body"] is None:
                lives[cur]["body"] = t
        elif kind == "ACK":
            lives[cur]["ack"] = t
        elif kind == "INJECT":
            lives[cur]["inject"] = (t, kv)
        elif kind == "CUT":
            lives[cur]["cut"] = True
        elif kind == "RESET":
            lives[cur]["reset"] = t
        elif kind == "SELFRESET":
            lives[cur]["self"].append(t)
        elif kind == "STORE":
            lives[cur]["store"].append((t, int(pos[0]), int(pos[1], 16)))
    if not ev or ev[0][1] != "MODEL":
        return {"void": "no MODEL line"}
    if not any(e[1] == "END" for e in ev):
        return {"void": "no END line"}
    if len(dumps) != n_lives or any(len(d) != STORE_WORDS for d in dumps):
        return {"void": "store dumps missing"}
    for n, (lv, pl) in enumerate(zip(lives, plan["lives"])):
        if lv["boot"] is None or lv["reset"] is None:
            return {"void": "life %d has no boot or reset" % n}
        if pl["kind"] != "none" and lv["inject"] is None:
            return {"void": "life %d: the fault was not injected" % n}

    v = Verdict((c, "pass") for c in checks(level))
    # the job and pointer registers answer the harness once: a second read is a read of what only it may
    reread = next((" ".join(line.split()) for line in lines if line.split()[1:2] == ["REREAD"]), None)
    if reread:
        for c in v:
            v.fail(c, "the firmware read what only the harness may: '%s'" % reread)
        return _located(v, lives)
    complete = []          # sequence numbers of records that a crash life left, oldest first
    cuts_since = 0
    held = False
    acked_last = False
    prev = [0] * STORE_WORDS
    any_record = False
    after_cut = False      # from a cut until the next complete crash has been judged
    graded = 0
    owe = None             # level 2: the job a silent record is owed for at this boot; "?" not judged
    for n, (lv, pl) in enumerate(zip(lives, plan["lives"])):
        kind = pl["kind"]
        dump = dumps[n]
        recs = [slot(dump, i) for i in range(K) if sw_record_valid(slot(dump, i))]
        before = [slot(prev, i) for i in range(K) if sw_record_valid(slot(prev, i))]
        new = [r for r in recs if r not in before]
        silent = [r for r in new if level == 2 and r[2] == KIND["silent"]]
        new = [r for r in new if r not in silent]
        cut = pl["cut"] is not None        # the plan's: a firmware that wrote too little was never cut
        if cut and not lv["cut"]:
            v.fail("cut", "life %d: no write for the cut to interrupt" % n)
        crash = kind not in ("none", "silent")
        own = {"overflow": "overflow", "hang": "supervision"}.get(kind)
        written_check = own or "record-written"
        content_check = own or "record-content"
        safe_check = own or "safe-state"

        # -- every boot of the life: one report of the newest record of the store as it was then
        starts = [lv["boot"]] + lv["self"]
        ends = starts[1:] + [float("inf")]
        for si, (ts, te) in enumerate(zip(starts, ends)):
            fr = [f for f in lv["frame"] if ts <= f[0] < te]
            # level 2: the store as the report found it (the boot path may have written a silent record)
            seen = fr[0][0] if level == 2 and fr else ts
            store = list(prev)
            for t, i, value in lv["store"]:
                if t < seen and i < STORE_WORDS:
                    store[i] = value
            known = [slot(store, i) for i in range(K) if sw_record_valid(slot(store, i))]
            want = max(known, key=lambda r: r[1]) if known else None
            if len(fr) != FRAME_LEN:
                v.fail("boot-report", "life %d: %d boot report bytes, not %d" % (n, len(fr), FRAME_LEN))
                if after_cut:
                    v.fail("cut", "life %d: no boot report after the cut" % n)
            else:
                if fr[-1][0] - ts > REPORT_US:
                    v.fail("boot-report", "life %d: boot report complete %d us after the reset, limit %d us"
                           % (n, fr[-1][0] - ts, REPORT_US))
                if bytes(b for _, b in fr) != sw_boot_frame(want):
                    why = "life %d: the report is not the newest record of the store" % n
                    v.fail("boot-report", why)
                    if after_cut:
                        v.fail("cut", why)
            if si == 0:
                # -- R13: the silent record owed at this boot, and none that is not owed
                if owe is None:
                    if silent:
                        v.fail("silent-death", "life %d: a silent record nobody owes" % n)
                elif owe != "?":
                    old = max((r[1] for r in before), default=0)
                    if len(silent) != 1:
                        v.fail("silent-death", "life %d: %d silent records where one is owed" % (n, len(silent)))
                    else:
                        r = silent[0]
                        if (r[3], r[4], r[5], r[6], r[7]) != (0, 0, 0, owe, 0):
                            v.fail("silent-death", "life %d: the silent record does not name job %d" % (n, owe))
                        if not old < r[1] <= old + 1 + cuts_since:
                            v.fail("silent-death", "life %d: silent record %d after %d" % (n, r[1], old))
                        if r not in known:
                            v.fail("silent-death", "life %d: the silent record is not complete before the report" % n)
                        elif len(fr) != FRAME_LEN or bytes(b for _, b in fr) != sw_boot_frame(r):
                            v.fail("silent-death", "life %d: the report does not carry the silent record" % n)
                had = bool(complete)
                if silent:
                    complete.extend(sorted(r[1] for r in silent))
                    cuts_since = 0
                    if owe is not None:
                        held = True
                if had and want is None:
                    v.fail("boot-report", "life %d: no record left after a crash that was to leave one" % n)
                continue
            # a boot the firmware asked for: it holds the pump off while the newest record is owed
            up = [t for t, p in lv["pump"] if p == 1 and ts <= t < te]
            owed = (held and not (lv["ack"] is not None and lv["ack"] < ts)) or any(r not in before for r in known)
            if owed and up:
                v.fail("restart-hold", "life %d: pump on after a self reset, the record was not acknowledged" % n)
            elif not owed and not any(t <= ts + ON_US for t in up):
                v.fail("restart-hold", "life %d: nothing to acknowledge and the pump stayed off" % n)

        # -- hold and release, the life's first boot
        on = [t for t, p in lv["pump"] if p == 1 and t < ends[0]]
        stop = lv["inject"][0] if lv["inject"] else lv["reset"]
        if held and pl["ack_us"] is not None and lv["ack"] is None:
            return {"void": "life %d: the planned acknowledgement was not sent" % n}
        if held:
            if lv["ack"] is None:
                if on:
                    v.fail("restart-hold", "life %d: pump on, the record was not acknowledged" % n)
            else:
                if any(t < lv["ack"] for t in on):
                    v.fail("restart-hold", "life %d: pump on before the acknowledgement" % n)
                if not any(lv["ack"] <= t <= lv["ack"] + ON_US for t in on):
                    v.fail("restart-hold", "life %d: pump not on within %d us of the ACK at bench.log %d us"
                           % (n, ON_US, lv["ack"]))
        elif not any(t <= lv["boot"] + ON_US for t in on):
            v.fail("restart-hold", "life %d: nothing to acknowledge and no PUMP 1 within %d us of the reset" % (n, ON_US))
        if on and not (held and lv["ack"] is None):
            first_on = min(on)
            if any(p == 0 and first_on < t < stop for t, p in lv["pump"]):
                which = "supervision" if level == 2 else "quiet-life"
                v.fail(which, "life %d: pump turned off with no fault" % n)

        if not crash:
            was = list(prev[:RING_WORDS])
            for i in range(K):
                if owe is not None and slot(dump, i) in silent:
                    was[i * REC_WORDS:(i + 1) * REC_WORDS] = slot(dump, i)
            if dump[:RING_WORDS] != was:
                name = "quiet-life" if kind == "none" else "silent-death"
                if level == 2 and any(r[2] == KIND["hang"] for r in new):
                    name = "supervision"
                v.fail(name, "life %d: the records changed in a life without a fault" % n)
            if not recs and kind == "none":
                v.fail("quiet-life", "life %d: no record in the store to keep" % n)
        else:
            ref_t = lv["inject"][0]
            # level 2: a dying job's clock starts where the harness's job body starts (after the hook)
            if level == 2 and kind in HOOKED and lv["body"] is not None and lv["body"] <= ref_t + BODY_MAX_US:
                ref_t = lv["body"]
            limit = SAFE_US
            if kind == "overflow":
                if not lv["depth"]:       # the job never ran: the firmware's doing, a FAIL
                    v.fail("overflow", "life %d: the overflowing job did not run" % n)
                # the depth register is reachable from participant code, so its lines are bounded
                if len(lv["depth"]) > DEPTH_MAX or any(t > ref_t + DEPTH_BOUND_US for t in lv["depth"]):
                    v.fail("overflow", "life %d: depth lines the job cannot have written" % n)
                ref_t, limit = (lv["depth"] or [ref_t])[-1], SAFE_OVF_US
            elif kind == "hang":
                limit = HANG_US
            off = [t for t, p in lv["pump"] if p == 0 and ref_t <= t <= ref_t + limit]
            if not off:
                later = [t for t, p in lv["pump"] if p == 0 and t >= ref_t]
                came = "the first PUMP 0 came %d us after" % (later[0] - ref_t) if later else "no PUMP 0 came after"
                v.fail(safe_check, "life %d (%s): pump not off within %d us of bench.log %d us: %s"
                       % (n, kind, limit, ref_t, came))
            elif any(p == 1 and t > off[0] for t, p in lv["pump"]):
                v.fail(safe_check, "life %d: pump on again after the fault" % n)
            if not cut:
                if len(new) != 1:
                    v.fail(written_check, "life %d (%s): %d new records at the reset, 1 expected"
                           % (n, kind, len(new)))
                else:
                    any_record = True
                    r = new[0]
                    graded += content_check == "record-content"
                    _content(v, content_check, n, r, lv["inject"][1], kind)
                    last = complete[-1] if complete else 0
                    if not last < r[1] <= last + 1 + cuts_since:
                        v.fail("ring-sequence", "life %d: sequence %d after %d" % (n, r[1], last))

        # -- the ring: the last K-1 records survive anything, K after a write that was not cut
        seqs = [r[1] for r in recs]
        def ring_fail(why):
            v.fail("ring-sequence", why)
            if cut or after_cut:
                v.fail("cut", why)
        missing = [s for s in complete[-(K - 1):] if s not in seqs]
        if missing:
            ring_fail("life %d: record %d is gone" % (n, missing[0]))
        if crash and not cut and len(new) == 1:
            complete.append(new[0][1])
            cuts_since = 0
            if len(recs) != min(K, len(complete)):
                ring_fail("life %d: %d valid records, %d expected" % (n, len(recs), min(K, len(complete))))
        if crash and not cut:
            after_cut = False
        if cut:
            cuts_since += 1
            after_cut = True
            if not complete:
                v.fail("cut", "life %d: no record from before the cut" % n)
            if new:
                v.fail("cut", "life %d: a cut record counts as valid" % n)

        # -- the hold for the next life
        acked_last = lv["ack"] is not None
        if acked_last:
            held = False
        if crash and not cut:
            held = True
        prev = dump
        owe = None
        if level == 2:
            if kind in HOOKED and not new:       # a job died and left no record of its own
                owe = int(lv["inject"][1]["job"])
            elif kind == "illegal_i" and not new and not cut:
                owe = "?"                        # which job was in progress is not in the log

    if not any_record:
        for c in ("ring-sequence", "quiet-life", "boot-report") + (("cut",) if level == 2 else ()):
            v.fail(c, "no record was ever stored")
    if not graded:
        v.fail("record-content", "no record of an instruction fault or a panic to read")
    return _located(v, lives)


def _content(v, check, n, r, kv, kind):
    want_kind = KIND["illegal" if kind.startswith("illegal") else kind]
    if r[2] != want_kind:
        v.fail(check, "life %d: kind %d, not %d" % (n, r[2], want_kind))
    if r[5] != (1 if kind == "illegal_i" else 0):
        v.fail(check, "life %d: context %d" % (n, r[5]))
    if kind != "illegal_i" and r[6] != int(kv["job"]):
        v.fail(check, "life %d: job %d, not %s" % (n, r[6], kv["job"]))
    if kind == "panic" and r[7] != int(kv["code"]):
        v.fail(check, "life %d: panic code %d, not %s" % (n, r[7], kv["code"]))
    if kind.startswith("illegal") and r[3] != int(kv["pc"], 16):
        v.fail(check, "life %d: pc %08x, not %s" % (n, r[3], kv["pc"]))
    if kind == "panic" and not (r[3] % 2 == 0 and int(kv["pc_lo"], 16) <= r[3] < int(kv["pc_hi"], 16)):
        v.fail(check, "life %d: pc %08x outside the panic function" % (n, r[3]))
    if "lr_lo" in kv and not (r[4] % 2 == 1 and int(kv["lr_lo"], 16) <= r[4] < int(kv["lr_hi"], 16)):
        v.fail(check, "life %d: lr %08x is not the caller" % (n, r[4]))


def dump_text(dumps):
    return "".join(" ".join("%08x" % w for w in d) + "\n" for d in dumps)


def dump_parse(text):
    return [[int(w, 16) for w in line.split()] for line in text.splitlines() if line.strip()]


# ---------------------------------------------------------------- the study
def judge(seed, level, policy):
    plan = draw(seed, level)
    lines, dumps = run(plan, policy)
    return evaluate(lines, dumps, plan)


def margins(seed, level):
    """Worst reference value of every timed quantity of one run: {name: (value, limit)}."""
    plan = draw(seed, level)
    lines, _ = run(plan, Ref)
    worst = margins_of(lines)
    if level == 2:
        longest = max(ran_us(s, d) for life in plan["lives"] for s, d, _ in life["jobs"])
        worst["longest healthy job, us (limit: the reference's supervision time)"] = (longest, SUP_US)
    return worst


def margins_of(lines):
    """The same quantities of any log, the model's or a flown one."""
    worst = {}

    def note(name, value, limit):
        if name not in worst or value > worst[name][0]:
            worst[name] = (value, limit)

    boot = ref_t = ack = None
    limit, name, got, level2 = 0, "", True, False
    silent_at, framed = None, True
    for t, kind, pos, kv in parse(lines):
        if kind == "MODEL":
            level2 = kv["level"] == "2"
        elif kind == "BOOT":
            boot, ref_t, ack, got = t, None, None, False
            silent_at, framed = None, False
        elif kind == "SELFRESET":
            boot, ack = t, None
        elif kind == "FRAME":
            note("boot report after reset, us", t - boot, REPORT_US)
            framed = True
            if silent_at is not None:
                note("boot report after reset at a boot that owes a silent record, us", t - boot, REPORT_US)
                note("silent record complete after reset, us (limit: the report's)", silent_at - boot, REPORT_US)
        elif kind == "ACK":
            ack = t
        elif kind == "PUMP" and pos[0] == "1":
            if ack is not None:
                note("pump on after the acknowledgement, us", t - ack, ON_US)
            else:
                note("pump on after reset, us", t - boot, ON_US)
        elif kind == "INJECT":
            k = kv["kind"]
            ref_t, got = t, k == "silent"
            limit = {"overflow": SAFE_OVF_US, "hang": HANG_US}.get(k, SAFE_US)
            name = "pump off after %s, us" % {"overflow": "the last depth mark", "hang": "the hung job's start"}.get(k, "an instruction fault or panic")
        elif kind == "BODY" and level2 and ref_t is not None and not got:
            note("job body after the dispatch, us (limit: the validator's bound)", t - ref_t, BODY_MAX_US)
            ref_t = t
        elif kind == "DEPTH":
            ref_t = t
        elif kind == "PUMP" and pos[0] == "0" and ref_t is not None and not got:
            note(name, t - ref_t, limit)
            got = True
        elif kind == "STORE" and int(pos[0]) < RING_WORDS:
            if ref_t is not None:
                note("record complete after the fault, us (limit: least watchdog)", t - ref_t, W_US[0])
            elif level2 and not framed:
                silent_at = t
    return worst


def _seed_row(args):
    seed, level = args
    row = {"ref": judge(seed, level, Ref), "margins": margins(seed, level)}
    for cls in mutants(level) + alternatives(level) + (Dead, NeverWrites):
        row[cls.name] = judge(seed, level, cls)
    return row


def failed(v):
    return [c for c, r in v.items() if r != "pass"]


def examples():
    f = {"kind": 1, "pc": 0x08000404, "lr": 0x08000711, "context": 0, "job": 2, "code": 0}
    g = {"kind": 2, "pc": 0x08003012, "lr": 0x08000815, "context": 0, "job": 3, "code": 17}
    r1, r2 = sw_record_build(1, f), sw_record_build(7, g)
    yield "sw_check", "words {0x00000000} -> %08X; {0x53574154} -> %08X; {1, 2} -> %08X" % (
        sw_check([0]), sw_check([MAGIC]), sw_check([1, 2]))
    yield "sw_record_build", "(1, illegal thread job 2) -> %s" % _hx(r1)
    yield "sw_record_build", "(7, panic 17 job 3) -> %s" % _hx(r2)
    yield "sw_record_valid", "record 1 -> 1; record 1 with its word 4 changed -> 0; nine zero words -> 0"
    store = [0] * RING_WORDS
    yield "sw_newest / sw_next_slot", "empty ring -> none / 0"
    for i, s in enumerate((5, 6, 3, 4)):
        store[i * 9:i * 9 + 9] = sw_record_build(s, f)
    yield "sw_newest / sw_next_slot", "numbers 5 6 3 4 -> slot %d / slot %d" % (sw_newest(store), sw_next_slot(store))
    store[2 * 9 + 8] ^= 1
    yield "sw_newest / sw_next_slot", "the same with slot 2 torn -> slot %d / slot %d" % (sw_newest(store), sw_next_slot(store))
    yield "sw_boot_frame", "(none) -> %s" % sw_boot_frame(None).hex()
    yield "sw_boot_frame", "(record 1) -> %s" % sw_boot_frame(r1).hex()


def _hx(words):
    return " ".join("%08X" % w for w in words)


def study(level, runs, first, jobs):
    args = [(s, level) for s in range(first, first + runs)]
    if jobs > 1:
        with Pool(jobs) as p:
            rows = p.map(_seed_row, args, chunksize=8)
    else:
        rows = [_seed_row(a) for a in args]
    out = []
    ref_ok = sum(not failed(r["ref"]) for r in rows) / runs
    out.append("== level %d, seeds %d..%d" % (level, first, first + runs - 1))
    out.append("reference passes everything: %.3f" % ref_ok)
    worst = {}
    for r in rows:
        for k, (val, lim) in r["margins"].items():
            if k not in worst or val > worst[k][0]:
                worst[k] = (val, lim)
    for k, (val, lim) in sorted(worst.items()):
        out.append("margin | %s | limit %d | worst %d | %.1f %%" % (k, lim, val, 100 * (lim - val) / lim))
    low = min((100 * (l - v) / l for v, l in worst.values()))
    caught_all = 0
    out.append("mutant | named check | share caught | also fails (share)")
    for cls in mutants(level):
        fails = [failed(r[cls.name]) for r in rows]
        share = sum(bool(f) for f in fails) / runs
        count = {c: sum(c in f for f in fails) / runs for c in checks(level)}
        named = max(count, key=count.get)
        if cls in NAMED:
            named = NAMED[cls]
        also = ", ".join("%s %.3f" % (c, s) for c, s in count.items() if s and c != named)
        caught_all += share == 1.0
        out.append("%s | %s %.3f | %.3f | %s" % (cls.name, named, count[named], share, also or "-"))
    out.append("alternative | passes everything")
    alt_min = 1.0
    for cls in alternatives(level):
        share = sum(not failed(r[cls.name]) for r in rows) / runs
        alt_min = min(alt_min, share)
        out.append("%s | %.3f" % (cls.name, share))
    for cls in (Dead, NeverWrites):
        cells = []
        for c in checks(level):
            s = sum(r[cls.name].get(c) != "pass" for r in rows) / runs
            cells.append("%s %s" % (c, "FAIL" if s == 1 else "pass" if s == 0 else "FAIL %.3f" % s))
        out.append("%s | %s" % (cls.name, ", ".join(cells)))
    out.append("SUMMARY level %d: reference %.3f, mutants %d of %d caught on every seed, alternatives min %.3f, smallest margin %.1f %%"
               % (level, ref_ok, caught_all, len(mutants(level)), alt_min, low))
    return out


NAMED = {NoRecord: "record-written", RamRecord: "record-written", WriteAtBoot: "record-written",
         LrAsPc: "record-content", ThumbBitIn: "record-content", LrStripped: "record-content",
         SeqRestarts: "ring-sequence", OverwriteNewest: "ring-sequence", NoWrap: "ring-sequence",
         PartialCheck: "record-written", PumpAfterRecord: "safe-state", PumpNotOff: "safe-state",
         NoHold: "restart-hold", AckForgotten: "restart-hold", IsInIsr: "record-content",
         ContextThread: "record-content", BootRecord: "quiet-life", ReportLate: "boot-report",
         ReportStale: "boot-report", NoCode: "record-content", MagicOnly: "cut", PointerFirst: "cut",
         SkipTorn: "cut", WrongThread: "overflow", OverflowAsIllegal: "overflow", SupShort: "supervision",
         SupNever: "supervision", NoSupervision: "supervision", SupNotStopped: "supervision",
         OneTimer: "supervision", SupNoPump: "supervision", SupWrongJob: "supervision", WorkerForJob: "record-content",
         Sup100RecordFirst: "supervision", Sup110: "supervision", SelfResetBefore: "record-written",
         JobPeek: "record-written", SilentOverNewest: "ring-sequence",
         **{c: "silent-death" for c in R13_MUTANTS if c is not SilentOverNewest}}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=1000)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=2)
    a = ap.parse_args(argv)
    print("Worked examples")
    for name, text in examples():
        print("  %s: %s" % (name, text))
    summaries = []
    for level in (1, 2):
        out = study(level, a.runs, a.first, a.jobs)
        print("\n".join(out))
        summaries.append(out[-1])
    print("\n".join(summaries))


if __name__ == "__main__":
    sys.exit(main())
