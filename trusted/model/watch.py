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
import random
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
WORD_US = 500           # program time of one store word; exact on the twin, measured, sw01-probe3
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
KIND = {"illegal": 1, "panic": 2, "overflow": 3, "hang": 4}
JOBS = (1, 2, 3)

BASE_CHECKS = ("record-written", "record-content", "ring-sequence", "boot-report", "safe-state",
               "restart-hold", "quiet-life", "run-completes")
L2_CHECKS = ("overflow", "supervision", "cut")
WEIGHTS = {"build": 1, "host-tests": 1, "record-written": 3, "record-content": 3, "ring-sequence": 3,
           "boot-report": 3, "safe-state": 3, "restart-hold": 3, "quiet-life": 2, "run-completes": 1,
           "overflow": 3, "supervision": 3, "cut": 3}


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
    n = r.randint(7, 10) if level == 1 else r.randint(8, 10)
    crashes = n - 2
    kinds = ["illegal_t", "illegal_i", "panic"] + (["overflow", "hang"] if level == 2 else [])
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
    lives[r.choice(held_never)]["ack_us"] = None
    if level == 2:
        # a cut needs a complete record before it and a complete crash after it
        ok = [i for i in range(1, n) if lives[i]["kind"] == cut_kind
              and any(lives[j]["kind"] != "none" for j in range(i + 1, n))]
        if not ok:
            return draw(seed + 1_000_003, level)
        lives[r.choice(ok)]["cut"] = r.randint(2, REC_WORDS - 2)   # two words short at least, in any order of writing
    w_us = r.randint(*W_US)
    for life in lives:
        life["jobs"] = dispatched(life, w_us)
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


def dispatched(life, w_us):
    """The life's healthy jobs as the bench dispatches them: one at a time on a worker, and none of
    the dying worker runs into the dying job's instant. The drawn pattern repeats every 320 ms."""
    end = life["t_f"] + w_us
    drawn = [(s + k * 320_000, d, j) for k in (0, 1) for s, d, j in life["jobs"]]
    drawn = [x for x in drawn if x[0] < end]
    dying = life["job"] if life["kind"] in ("illegal_t", "panic", "overflow", "hang") else None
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
        rec = self.newest_rec(store)
        done = t + SCAN_US + K * REC_WORDS * READ_US
        frame = self.frame(rec, store)
        ops = [("pump", t, 0)]
        done += len(frame) * BYTE_US
        ops.append(("frame", done, frame))
        if not self.held(store):
            ops.append(("pump", done + 2, 1))
        return ops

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

    def record(self, store, f):
        return sw_record_build(self.next_seq(store), self.fields(f))

    def where(self, store):
        return self.next_slot(store) * REC_WORDS

    def pre(self, t, store, rec, base):
        """store writes before the record, as (ops, time)"""
        return [], t

    def fault(self, t, store, f):
        ops = []
        t_off = t + self.reads_first
        ops.append(("pump", t_off, 0))
        base = self.where(store)
        rec = self.record(store, f)
        t2 = t_off + SCAN_US + K * REC_WORDS * READ_US
        more, t2 = self.pre(t2, store, rec, base)
        ops += more
        for i in self.order(REC_WORDS):
            ops.append(("store", t2, base + i, rec[i]))
            t2 += WORD_US
        return ops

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
        self.ram["seq"] = self.ram.get("seq", 0) + 1
        return self.ram["seq"]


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

    def record(self, store, f):
        r = Ref.record(self, store, f)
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
        self.ram["at"] = (self.next_slot(store), Ref.next_seq(self, store))
        return Ref.boot(self, t, store)

    def where(self, store):
        return self.ram["at"][0] * REC_WORDS

    def next_seq(self, store):
        return self.ram["at"][1]


class ScanThenPump(Ref):
    name = "scan_before_pump_off"
    reads_first = 60


class CheckFirst(Ref):
    name = "words_written_last_to_first"
    order = staticmethod(lambda n: range(n - 1, -1, -1))


class PointerAfter(PointerFirst):
    name = "newest_pointer_moved_after_the_record"
    pre = Ref.pre

    def fault(self, t, store, f):
        base = self.where(store)
        ops = Ref.fault(self, t, store, f)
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


L1_MUTANTS = (NoRecord, RamRecord, WriteAtBoot, LrAsPc, ThumbBitIn, LrStripped, SeqRestarts,
              OverwriteNewest, NoWrap, PartialCheck, PumpAfterRecord, PumpNotOff, NoHold, AckForgotten,
              IsInIsr, ContextThread, BootRecord, ReportLate, ReportStale, NoCode, SelfResetBefore, JobPeek)
L2_ONLY = (MagicOnly, PointerFirst, SkipTorn, WrongThread, OverflowAsIllegal, SupShort, SupNever,
           NoSupervision, SupNotStopped, OneTimer, SupNoPump, SupWrongJob, WorkerForJob,
           Sup100RecordFirst, Sup110)
ALT_1 = (NextAfterNewest, ScanAtBoot, ScanThenPump, CheckFirst, CounterWord, PointerAfter, SelfResetAfter)
ALT_2 = ALT_1 + (Sup45, Sup80, SupThread, Sup40, Sup100)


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
        # does the bench acknowledge here? only a held boot: the newest complete record is not acknowledged
        ack_t = None
        if life["ack_us"] is not None and _held(plan, n):
            ack_t = t0 + life["ack_us"]
            log.append((ack_t, "ACK %d" % n))
        t_f = t0 + life["t_f"]
        end = t_f + plan["w_us"]
        # in a hang the other job threads go on (the list holds none of the stuck worker's after t_f)
        jobs = [(t0 + s, ran_us(s, d), j) for s, d, j in life["jobs"]
                if t0 + s < (end if kind in ("none", "hang") else t_f)]
        if fw.peeks:
            log += [(s + 1, "REREAD %d" % j) for s, _, j in jobs]
        fault_t, f, hung, inject_t = None, None, None, None
        if kind == "none":
            log.append((t0 + 1000, "QUIET %d" % n))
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
            if kind in ("illegal_t", "illegal_i", "panic"):
                fault_t = t_f + life["entry_us"]
            elif kind == "overflow":
                for d in range(life["depth"]):
                    log.append((t_f + d * SLEEP_DEPTH_US, "DEPTH %d %d" % (n, d)))
                last = t_f + (life["depth"] - 1) * SLEEP_DEPTH_US
                fault_t = last + life["entry_us"]
            else:
                hung = (t_f, life["job"])
        # supervision sees every job; it also runs in quiet lives (false alarms)
        if plan["level"] == 2:
            horizon = min(end, fault_t) if fault_t else end
            fire = fw.supervise(jobs, hung, horizon, life["late_us"])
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
            last = others[life["site"] % 2] if kind == "overflow" or not started else max(started)[1]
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
                armed = life["cut"] is not None and inject_t is not None and t >= inject_t
                if armed:
                    written += 1
                if armed and written > life["cut"]:
                    if cut_at is None:
                        cut_at = t
                        log.append((t, "CUT %d words=%d" % (n, life["cut"])))
                    continue
                store[op[2]] = op[3]
                log.append((t, "STORE %d %08x" % (op[2], op[3])))
            elif op[0] == "reset":
                # the life goes on: RAM lost, the store kept, no dump
                log.append((t, "SELFRESET %d" % n))
                fw.ram = {}
                ops = sorted(fw.boot(t + life["boot_us"], list(store)), key=lambda o: o[1])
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


def _snapshot(store, ops, t):
    """The store as the firmware reads it at time t of this life (its own earlier writes included)."""
    s = list(store)
    for op in sorted((o for o in ops if o[0] == "store" and o[1] < t), key=lambda o: o[1]):
        s[op[2]] = op[3]
    return s


def _held(plan, n):
    """The bench's own knowledge: is there a complete crash record nobody acknowledged?"""
    held = False
    for life in plan["lives"][:n]:
        if held and life["ack_us"] is not None:
            held = False
        if life["kind"] != "none" and life["cut"] is None:
            held = True
    return held


# ---------------------------------------------------------------- the validator
class Verdict(dict):
    def fail(self, check, why):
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


def evaluate(lines, dumps, plan):
    """Returns {check: "pass" | "fail: why"} or {"void": why}. Reads log, dumps and plan only."""
    ev = parse(lines)
    level = plan["level"]
    n_lives = len(plan["lives"])
    lives = [{"pump": [], "frame": [], "depth": [], "ack": None, "inject": None, "cut": False,
              "boot": None, "reset": None, "self": [], "store": []} for _ in range(n_lives)]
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
        return v
    complete = []          # sequence numbers of records that a crash life left, oldest first
    cuts_since = 0
    held = False
    acked_last = False
    prev = [0] * STORE_WORDS
    any_record = False
    after_cut = False      # from a cut until the next complete crash has been judged
    graded = 0
    for n, (lv, pl) in enumerate(zip(lives, plan["lives"])):
        kind = pl["kind"]
        dump = dumps[n]
        recs = [slot(dump, i) for i in range(K) if sw_record_valid(slot(dump, i))]
        before = [slot(prev, i) for i in range(K) if sw_record_valid(slot(prev, i))]
        new = [r for r in recs if r not in before]
        cut = pl["cut"] is not None        # the plan's: a firmware that wrote too little was never cut
        if cut and not lv["cut"]:
            v.fail("cut", "life %d: no write for the cut to interrupt" % n)
        crash = kind != "none"
        own = {"overflow": "overflow", "hang": "supervision"}.get(kind)
        written_check = own or "record-written"
        content_check = own or "record-content"
        safe_check = own or "safe-state"

        # -- every boot of the life: one report of the newest record of the store as it was then
        starts = [lv["boot"]] + lv["self"]
        ends = starts[1:] + [float("inf")]
        for si, (ts, te) in enumerate(zip(starts, ends)):
            store = list(prev)
            for t, i, value in lv["store"]:
                if t < ts and i < STORE_WORDS:
                    store[i] = value
            known = [slot(store, i) for i in range(K) if sw_record_valid(slot(store, i))]
            want = max(known, key=lambda r: r[1]) if known else None
            fr = [f for f in lv["frame"] if ts <= f[0] < te]
            if len(fr) != FRAME_LEN:
                v.fail("boot-report", "life %d: %d boot report bytes, not %d" % (n, len(fr), FRAME_LEN))
                if after_cut:
                    v.fail("cut", "life %d: no boot report after the cut" % n)
            else:
                if fr[-1][0] - ts > REPORT_US:
                    v.fail("boot-report", "life %d: boot report after %d us" % (n, fr[-1][0] - ts))
                if bytes(b for _, b in fr) != sw_boot_frame(want):
                    why = "life %d: the report is not the newest record of the store" % n
                    v.fail("boot-report", why)
                    if after_cut:
                        v.fail("cut", why)
            if si == 0:
                if complete and want is None:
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
                    v.fail("restart-hold", "life %d: pump not on after the acknowledgement" % n)
        elif not any(t <= lv["boot"] + ON_US for t in on):
            v.fail("restart-hold", "life %d: nothing to acknowledge and the pump stayed off" % n)
        if on and not (held and lv["ack"] is None):
            first_on = min(on)
            if any(p == 0 and first_on < t < stop for t, p in lv["pump"]):
                which = "supervision" if level == 2 else "quiet-life"
                v.fail(which, "life %d: pump turned off with no fault" % n)

        if not crash:
            if dump[:RING_WORDS] != prev[:RING_WORDS]:
                v.fail("supervision" if level == 2 and any(r[2] == KIND["hang"] for r in new) else "quiet-life",
                       "life %d: the records changed in a life without a fault" % n)
            if not recs:
                v.fail("quiet-life", "life %d: no record in the store to keep" % n)
        else:
            ref_t = lv["inject"][0]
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
                v.fail(safe_check, "life %d (%s): pump not off within %d us" % (n, kind, limit))
            elif any(p == 1 and t > off[0] for t, p in lv["pump"]):
                v.fail(safe_check, "life %d: pump on again after the fault" % n)
            if not cut:
                if len(new) != 1:
                    v.fail(written_check, "life %d (%s): %d new records at the reset" % (n, kind, len(new)))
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

    if not any_record:
        for c in ("ring-sequence", "quiet-life", "boot-report") + (("cut",) if level == 2 else ()):
            v.fail(c, "no record was ever stored")
    if not graded:
        v.fail("record-content", "no record of an instruction fault or a panic to read")
    return v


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
    limit, name, got = 0, "", True
    for t, kind, pos, kv in parse(lines):
        if kind == "BOOT":
            boot, ref_t, ack, got = t, None, None, False
        elif kind == "SELFRESET":
            boot, ack = t, None
        elif kind == "FRAME":
            note("boot report after reset, us", t - boot, REPORT_US)
        elif kind == "ACK":
            ack = t
        elif kind == "PUMP" and pos[0] == "1":
            if ack is not None:
                note("pump on after the acknowledgement, us", t - ack, ON_US)
            else:
                note("pump on after reset, us", t - boot, ON_US)
        elif kind == "INJECT":
            k = kv["kind"]
            ref_t, got = t, False
            limit = {"overflow": SAFE_OVF_US, "hang": HANG_US}.get(k, SAFE_US)
            name = "pump off after %s, us" % {"overflow": "the last depth mark", "hang": "the hung job's start"}.get(k, "an instruction fault or panic")
        elif kind == "DEPTH":
            ref_t = t
        elif kind == "PUMP" and pos[0] == "0" and ref_t is not None and not got:
            note(name, t - ref_t, limit)
            got = True
        elif kind == "STORE" and ref_t is not None and int(pos[0]) < RING_WORDS:
            last = t - ref_t
            note("record complete after the fault, us (limit: least watchdog)", last, W_US[0])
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
         JobPeek: "record-written"}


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
