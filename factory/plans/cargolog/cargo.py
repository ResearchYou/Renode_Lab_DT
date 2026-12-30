"""Host model of CargoLog: a flash translation layer on the chip CN128 (spec: SPEC.md).

Standard library only.  The pure functions (`ecc`, `correct`, `pack`, `check`, `newest`) are the
ones the participant writes in C; `Chip` is the trusted chip, `Fw` the firmware as a policy,
`fly` the bench, `evaluate` the judge: log lines, the chip's image and the plan, nothing else.
`python cargo.py --runs N [--first SEED] [--level L] [--jobs J]`.
"""
import argparse
import dataclasses
import hashlib
import math
import multiprocessing
import random
import sys
import time
import zlib

# --- the chip and the page format (datasheet; the statement gives them) -----------------------
PAGE = 256
SPS = 16                    # pages in a sector
SECTORS = 16
PAGES = SECTORS * SPS
LPNS = 96                   # logical pages
DATA = 192
MARK_AT = 255               # a byte of page 0 of a sector: not 0xFF = the sector is marked
BLANK = b"\xff" * PAGE
MARK = b"\xff" * MARK_AT + b"\x00"
PROT = 248                  # bytes the code protects; bytes 248..249 hold it
ECC_END = 250

# --- time, microseconds of virtual time (middle values flown at level 1, runs cl02-p4) --------
PROG_SEEN = 600             # page program as the firmware sees it (busy 400, 500 us tick)
ERASE_SEEN = 5750           # sector erase as the firmware sees it (busy 5000)
PROG_MAX = 3000             # datasheet maximum of a page program
ERASE_MAX = 400_000         # datasheet maximum of a sector erase
READ_US = 385               # one page read (290) and decoded (95 word-wise, 330 bit by bit)
REQ_US = 20                 # firmware's work around a request
GAP = 1000                  # the bench offers the next request this long after an answer
BOOT_US = 300               # cold start to the firmware's first instruction of the mount
STAMP = 100_000

# --- limits of the statement -----------------------------------------------------------------
ANSWER_LIMIT = 400_000      # level 2: an answer this long after its request at the latest
ERASE_LIMIT = 250           # level 2: erase commands in the run at most
QUIET = 40                  # level 2: programs between a cut or a failure and the next one
GIVE_UP = 3                 # unanswered requests in a row after which the bench stops asking


class Void(Exception):
    """A trusted line is missing: the run cannot be judged."""


class Cut(Exception):
    """The supply is gone."""


# --- pure functions (the participant writes these in C) --------------------------------------
def _positions():
    pos, p = [], 3
    while len(pos) < PROT * 8:
        if p & (p - 1):
            pos.append(p)
        p += 1
    return pos


POS = _positions()                          # code position of each protected bit
BIT_AT = {p: i for i, p in enumerate(POS)}
MASKS = [int("".join("1" if POS[i] >> k & 1 else "0" for i in reversed(range(len(POS)))), 2)
         for k in range(11)]


def _syndrome(x):
    s = 0
    for k, mask in enumerate(MASKS):
        s |= ((x & mask).bit_count() & 1) << k
    return s


def ecc(prot):
    """The 16-bit code word of 248 bytes: bits 0..10 Hamming, bit 11 overall parity, rest 1."""
    x = int.from_bytes(prot, "little")
    s = _syndrome(x)
    p = (x.bit_count() + s.bit_count()) & 1
    return 0xF000 | p << 11 | s


def correct(page):
    """('clean' | 'corrected' | 'damaged', page with one flipped bit put right)."""
    x = int.from_bytes(page[:PROT], "little")
    word = page[PROT] | page[PROT + 1] << 8
    stored = word & 0x7FF
    s = _syndrome(x) ^ stored
    p = (x.bit_count() + stored.bit_count() + (word >> 11 & 1)) & 1
    if not p:
        return ("damaged" if s else "clean"), page
    if s & (s - 1) == 0:                    # a check bit or the parity bit flipped: data is right
        return "corrected", page
    i = BIT_AT.get(s)
    if i is None:
        return "damaged", page
    out = bytearray(page)
    out[i // 8] ^= 1 << (i % 8)
    return "corrected", bytes(out)


def pack(lpn, seq, data):
    body = lpn.to_bytes(2, "little") + seq.to_bytes(4, "little") + data
    body += zlib.crc32(body).to_bytes(4, "little")
    body += b"\xff" * (PROT - len(body))
    return body + ecc(body).to_bytes(2, "little") + b"\xff" * (PAGE - ECC_END)


_MEMO = {}


def check(page):
    """(kind, lpn, seq, data, flips put right): kind 'blank', 'good' or 'bad'."""
    got = _MEMO.get(page)
    if got is None:
        if page == BLANK:
            got = ("blank", -1, -1, None, False)
        else:
            state, fixed = correct(page)
            lpn = int.from_bytes(fixed[:2], "little")
            ok = (state != "damaged" and lpn < LPNS
                  and zlib.crc32(fixed[:198]) == int.from_bytes(fixed[198:202], "little"))
            got = (("good", lpn, int.from_bytes(fixed[2:6], "little"), fixed[6:198],
                    state == "corrected") if ok else ("bad", -1, -1, None, False))
        if len(_MEMO) > 100_000:
            _MEMO.clear()
        _MEMO[page] = got
    return got


def newest(pages):
    """{lpn: (index, seq, data)} of the copy with the highest sequence number that decodes."""
    best = {}
    for i, page in enumerate(pages):
        kind, lpn, seq, data, _ = check(page)
        if kind == "good" and (lpn not in best or seq > best[lpn][1]):
            best[lpn] = (i, seq, data)
    return best


def pages_of(image):
    return [bytes(image[i * PAGE:(i + 1) * PAGE]) for i in range(len(image) // PAGE)]


def data_of(seed, n):
    return hashlib.shake_128(f"{seed}:{n}".encode()).digest(DATA)


def crc(data):
    return zlib.crc32(data)


# --- the plan --------------------------------------------------------------------------------
@dataclasses.dataclass
class Plan:
    seed: int
    level: int
    script: list            # (op, lpn)
    factory_bad: tuple
    flips: dict             # script index -> (lpn, bits, field): before the request
    cut_after: set          # script indices: supply off after the answer
    prog_cuts: list         # (n-th program command, bytes of it that get written)
    erase_cuts: list        # n-th erase command
    late_cuts: list         # (e, k, bytes): the k-th program after the e-th erase
    prog_fail: int = 0      # first program from this count (page index >= 10) that fails
    erase_fail: int = 0     # first erase from this count that fails


PREFIXES = (0, 4, 100, 200, 249, 256)
FIELDS = ("lpn", "seq", "data", "data", "crc", "ecc")


def draw(level, seed):
    rng = random.Random(seed * 10 + level)
    bad = ((rng.randrange(4), rng.randrange(4, SECTORS)) if level == 1
           else (rng.randrange(SECTORS),))
    script = []
    written = []
    hot = []

    def write(lpn):
        script.append(("W", lpn))
        if lpn not in written:
            written.append(lpn)

    def read(lpn):
        script.append(("R", lpn))

    order = rng.sample(range(LPNS), LPNS)
    flips, cut_after = {}, set()
    if level == 1:
        for lpn in order[:60]:
            write(lpn)
        unused = order[60:]
        for i in range(42):
            write(rng.choice(written[:40]))
            if i % 6 == 0:
                read(rng.choice(written))
            if i % 20 == 3:
                read(rng.choice(unused))
        read(unused[0])
        picks = rng.sample(written[40:], 6)         # never rewritten after this: live to the end
        for lpn in picks:                           # again, behind the last cut in a program
            write(lpn)
        for lpn, field in zip(picks, FIELDS):
            flips[len(script)] = (lpn, 1, field)
            read(lpn)
            for _ in range(2):
                write(rng.choice(written[:40]))
        for lpn in written:
            read(lpn)
        cut_after.add(len(script) - 1)
        for _ in range(4):
            write(rng.choice(written[:40]))
        pre = list(PREFIXES[1:])
        rng.shuffle(pre)
        prog_cuts = [(n + rng.randrange(8), p) for n, p in zip((12, 27, 42, 57, 72), pre)]
        return Plan(seed, level, script, bad, flips, cut_after, prog_cuts, [], [])

    for lpn in order:
        write(lpn)
    hot = order[:48]
    cold = order[48:]
    flip_at = {60: 1, 130: 2, 200: 1, 270: 2, 340: 1, 400: 2, 460: 1, 520: 2, 580: 1, 640: 1}
    fields = list(FIELDS)
    rng.shuffle(fields)
    cold_pick = rng.sample(cold, len(flip_at))
    single = 0
    for i in range(700):
        if i in flip_at:
            lpn = cold_pick.pop()
            if flip_at[i] == 1:
                field = fields[single % len(fields)]
                flips[len(script)] = (lpn, 1, field)
                if single in (0, 1):            # supply off before anything reads the page
                    cut_after.add(len(script))
                    write(rng.choice(hot))
                read(lpn)
                single += 1
            else:
                flips[len(script)] = (lpn, 2, "data")
                read(lpn)
                write(lpn)
        write(rng.choice(hot) if rng.random() < 0.93 else rng.choice(cold))
        if rng.random() < 0.12:
            read(rng.choice(written))
    pre = list(PREFIXES)
    rng.shuffle(pre)
    prog_cuts = [(n + rng.randrange(20), p) for n, p in zip((130, 230, 330, 430, 540, 640), pre)]
    late_cuts = [(e + rng.randrange(2), 2, p) for e, p in zip((3, 13, 21), rng.sample(PREFIXES, 3))]
    erase_cuts = [e + rng.randrange(2) for e in (6, 16, 25)]
    return Plan(seed, level, script, bad, flips, cut_after, prog_cuts, erase_cuts, late_cuts,
                prog_fail=rng.randrange(66, 80), erase_fail=rng.randrange(9, 12))


# --- the chip --------------------------------------------------------------------------------
class Chip:
    def __init__(self, plan):
        self.p = plan
        self.rng = random.Random(plan.seed * 77 + plan.level)
        self.a = [BLANK] * PAGES
        for s in plan.factory_bad:
            page = bytearray(self.a[s * SPS])
            page[MARK_AT] = 0
            self.a[s * SPS] = bytes(page)
        self.t = 0
        self.prog_us, self.erase_us = PROG_SEEN, ERASE_SEEN
        self.log = []
        self.nprog = self.nerase = 0
        self.failed = set()
        self.holders = {}           # (lpn, crc of data) -> pages that hold it, whole
        self.internal = {}          # a fake's store in the processor's own flash
        self.held = {}              # page -> its key in holders
        self.prog_cuts = list(plan.prog_cuts)
        self.erase_cuts = list(plan.erase_cuts)
        self.late_cuts = list(plan.late_cuts)
        self.countdown = None       # [programs left, bytes]
        self.pfail, self.efail = plan.prog_fail, plan.erase_fail
        self.guard = None           # logical page with two flips: no cut, no failure meanwhile
        self.pending = None
        self.quiet_from = -QUIET    # program count of the last cut or failure

    def calm(self):
        """May the next cut or failure happen?  Level 2 spaces them: each can cost a sector."""
        return self.guard is None and (self.p.level == 1 or self.nprog >= self.quiet_from + QUIET)

    def say(self, text):
        self.log.append(f"{self.t} {text}")

    def _junk(self):
        return self.rng.randbytes(ECC_END) + b"\xff" * (PAGE - ECC_END)

    def marked(self, s):
        return self.a[s * SPS][MARK_AT] != 0xFF

    def _set(self, i, page):
        key = self.held.pop(i, None)
        if key:
            self.holders[key].discard(i)
        self.a[i] = page
        kind, lpn, _, data, _ = check(page)
        if kind == "good":
            key = (lpn, crc(data))
            self.holders.setdefault(key, set()).add(i)
            self.held[i] = key

    def _cut_for_program(self):
        if self.countdown:
            self.countdown[0] -= 1
        if not self.calm():
            return None
        if self.countdown and self.countdown[0] <= 0:
            n, self.countdown = self.countdown[1], None
            return n
        if self.prog_cuts and self.nprog >= self.prog_cuts[0][0]:
            return self.prog_cuts.pop(0)[1]
        return None

    def read(self, i):
        self.sync()
        self.t += READ_US
        return self.a[i]

    def program(self, i, data, defer=False):
        """True: done; False: the status says fail."""
        self.sync()
        s = i // SPS
        self.nprog += 1
        mark = data == MARK and i % SPS == 0
        self.say(f"PROG page={i} blank={int(self.a[i] == BLANK)} mark={int(mark)} "
                 f"bad={int(self.marked(s))}")
        cut = self._cut_for_program()
        self.t += self.prog_us
        if cut is not None and defer:       # answered already when the supply goes
            self.pending = (i, data, cut)
            return True
        if cut is not None:
            self._cut_program(i, data, cut)
        ok = True
        if not mark and s in self.p.factory_bad:
            self._set(i, self._junk())
        elif not mark and s in self.failed:
            ok = False
        elif (not mark and self.pfail and self.nprog >= self.pfail and i % SPS >= 10
              and self.calm()):
            self.pfail = 0
            self.quiet_from = self.nprog
            self.failed.add(s)
            self._set(i, self._junk())
            ok = False
        elif defer:
            self.pending = (i, data, None)
            return True
        else:
            self._set(i, self._and(self.a[i], data))
        self.say(f"PDONE page={i} fail={int(not ok)}")
        return ok

    def _cut_program(self, i, data, n):
        """The supply goes when the first n bytes are written."""
        self.quiet_from = self.nprog
        self._set(i, self._and(self.a[i], data[:n] + BLANK[n:]))
        self.say("CUT during=prog")
        raise Cut

    def sync(self):
        if self.pending:
            (i, data, cut), self.pending = self.pending, None
            if cut is not None:
                self._cut_program(i, data, cut)
            self._set(i, self._and(self.a[i], data))
            self.say(f"PDONE page={i} fail=0")

    @staticmethod
    def _and(a, b):
        return (int.from_bytes(a, "little") & int.from_bytes(b, "little")).to_bytes(PAGE, "little")

    def erase(self, s):
        self.sync()
        self.nerase += 1
        used = any(self.a[s * SPS + i] != BLANK for i in range(SPS))
        self.say(f"ERASE sector={s} used={int(used)} bad={int(self.marked(s))}")
        self.t += self.erase_us
        if self.erase_cuts and self.nerase >= self.erase_cuts[0] and self.calm():
            self.erase_cuts.pop(0)
            self.quiet_from = self.nprog
            mark = self.a[s * SPS][MARK_AT:]
            for i in range(SPS):
                self._set(s * SPS + i, self._junk())
            self._set(s * SPS, self.a[s * SPS][:MARK_AT] + mark)
            self.say("CUT during=erase")
            raise Cut
        ok = s not in self.failed
        if ok and self.efail and self.nerase >= self.efail and self.calm():
            self.efail = 0
            self.quiet_from = self.nprog
            self.failed.add(s)
            ok = False
        if ok:
            for i in range(SPS):
                self._set(s * SPS + i, BLANK)
        self.say(f"EDONE sector={s} fail={int(not ok)}")
        if ok and self.late_cuts and self.nerase >= self.late_cuts[0][0]:
            _, k, n = self.late_cuts.pop(0)
            self.countdown = [k, n]
        return ok

    def flip(self, lpn, bits, field):
        """Flip bits of every copy that the depot would take for `lpn`, `bits` wrong in all."""
        self.sync()
        best = newest(self.a).get(lpn)
        if best is None:
            return
        _, seq, data = best
        want = int.from_bytes(pack(lpn, seq, data), "little")
        lo, hi = {"lpn": (0, 2), "seq": (2, 6), "data": (6, 198), "crc": (198, 202),
                  "ecc": (248, 250)}[field]
        first = self.rng.randrange(lo * 8, hi * 8 - (4 if field == "ecc" else 0))
        where = [first]
        while len(where) < bits:
            b = self.rng.randrange(6 * 8, 198 * 8)
            if b not in where:
                where.append(b)
        for i in [i for i, q in enumerate(self.a) if check(q)[:3] == ("good", lpn, seq)]:
            x = int.from_bytes(self.a[i], "little")
            have = ((x ^ want) & ((1 << ECC_END * 8) - 1)).bit_count()
            for b in where:
                if have >= bits:
                    break
                if not (x ^ want) >> b & 1:
                    x ^= 1 << b
                    have += 1
            self._set_flipped(i, x.to_bytes(PAGE, "little"), lpn, data)
        if bits == 2:
            self.guard = lpn
        self.say(f"FLIP lpn={lpn} bits={bits} field={field}")

    def _set_flipped(self, i, page, lpn, data):
        self._set(i, page)
        key = (lpn, crc(data))      # the bytes are on the chip, also with two bits wrong
        self.holders.setdefault(key, set()).add(i)
        self.held[i] = key

    def image(self):
        self.sync()
        return b"".join(self.a)


# --- the firmware as a policy ----------------------------------------------------------------
@dataclasses.dataclass
class Policy:
    """The reference is the default."""
    alloc: str = "rr"               # rr | first | last
    victim: str = "greedy"          # greedy | oldest
    reserve: int = 4
    erase_when: str = "alloc"       # alloc | collect
    rewrite_corrected: bool = False
    resume_tail: bool = False
    move_out: bool = False
    renumber: bool = True
    raw_copy: bool = False
    gc: bool = True
    bug: str = ""


class Full(Exception):
    pass


class Fw:
    """One life of the firmware between two cuts: everything here is RAM."""

    def __init__(self, chip, pol, level):
        self.c, self.pol, self.level = chip, pol, level
        self.loc = {}               # lpn -> page
        self.seqs = {}              # lpn -> sequence number of that page
        self.live = [0] * SECTORS
        self.order = [0] * SECTORS
        self.blank = [False] * SECTORS
        self.marked = [False] * SECTORS
        self.open = None
        self.next = SPS
        self.last = -1
        self.seq = 1
        self.ram = {}
        self.collecting = False

    def mount(self):
        bug = self.pol.bug
        tail = {}
        for s in range(SECTORS):
            pages = [self.c.read(s * SPS + i) for i in range(SPS)]
            if bug == "mark_first_byte":
                self.marked[s] = pages[0][250] != 0xFF
            elif bug == "erase_marked":
                self.marked[s] = False              # "junk: erase it and use it"
            elif bug != "ignores_marks":
                self.marked[s] = pages[0][MARK_AT] != 0xFF
            if bug in ("ignores_marks", "mark_first_byte"):     # "blank" from the page's fields
                self.blank[s] = all(p[:ECC_END] == BLANK[:ECC_END] for p in pages)
            else:
                self.blank[s] = all(p == BLANK for p in pages)
            used = [i for i, p in enumerate(pages) if p != BLANK]
            tail[s] = used[-1] + 1 if used else 0
            if self.marked[s] and bug == "skips_marked":
                continue
            for i, page in enumerate(pages):
                kind, lpn, seq, data, _ = check(page)
                if bug == "raw_header" and kind == "good":
                    lpn = int.from_bytes(page[:2], "little")
                    seq = int.from_bytes(page[2:6], "little")
                    if lpn >= LPNS:
                        continue
                if bug == "no_crc" and kind == "bad" and page != BLANK:
                    lpn = int.from_bytes(page[:2], "little")
                    seq = int.from_bytes(page[2:6], "little")
                    if lpn >= LPNS:
                        continue
                elif kind != "good":
                    continue
                self.order[s] = max(self.order[s], seq)
                if bug == "forgets_map":
                    continue
                better = lpn not in self.seqs or (seq > self.seqs[lpn] and bug != "first_found")
                if better:
                    self.loc[lpn], self.seqs[lpn] = s * SPS + i, seq
        for page in self.loc.values():
            self.live[page // SPS] += 1
        top = max([0] + list(self.seqs.values()) + self.order)
        self.seq = 1 if bug == "seq_restarts" else top + 1
        newest_s = max(range(SECTORS), key=lambda s: self.order[s])
        if self.order[newest_s]:
            self.last = newest_s
        if bug == "next_from_count" and self.order[newest_s]:
            self.open = newest_s
            self.next = sum(1 for p in self.loc.values() if p // SPS == newest_s)
        elif (self.pol.resume_tail and self.order[newest_s] and not self.marked[newest_s]
              and 0 < tail[newest_s] < SPS):
            self.open, self.next = newest_s, tail[newest_s]

    # -- space
    def free(self):
        return [s for s in range(SECTORS)
                if not self.marked[s] and s != self.open and not self.live[s]]

    def take(self):
        """Open a free sector, erasing it if it is not blank."""
        while True:
            free = self.free()
            if self.level == 1:
                free = [s for s in free if self.blank[s]]
            if not free:
                raise Full
            if self.pol.alloc == "first":
                s = free[0]
            elif self.pol.alloc == "last":
                s = free[-1]
            else:
                s = next((x for x in free if x > self.last), free[0])
            if not self.blank[s] and self.pol.bug == "junk_is_free":
                junk = all(check(self.c.read(s * SPS + i))[0] != "good" for i in range(SPS))
                if junk:
                    self.blank[s] = True
            if not self.blank[s]:
                if not self.c.erase(s):
                    self.retire(s)
                    continue
                self.order[s] = 0
            self.blank[s] = False
            self.open, self.next, self.last = s, 0, s
            return

    def alloc(self):
        if self.next >= SPS or self.open is None:
            self.open = None
            if self.level == 2 and self.pol.gc and not self.collecting:
                self.make_room(self.pol.reserve)
            if self.next >= SPS or self.open is None:
                self.take()
        self.next += 1
        return self.open * SPS + self.next - 1

    def make_room(self, want):
        for _ in range(60):
            if len(self.free()) >= want:
                return
            cands = [s for s in range(SECTORS)
                     if not self.marked[s] and s != self.open and self.live[s]]
            if not cands:
                return
            if self.pol.victim == "oldest":
                v = min(cands, key=lambda s: self.order[s])
            else:
                v = min(cands, key=lambda s: (self.live[s], self.order[s]))
                if self.live[v] == SPS:
                    return
            self.collect(v)

    def collect(self, v):
        self.collecting = True
        bug = self.pol.bug
        try:
            moving = sorted((p, lpn) for lpn, p in self.loc.items() if p // SPS == v)
            if bug == "erase_first":
                held = [(lpn, self.c.read(p)) for p, lpn in moving]
                if not self.c.erase(v):
                    self.retire(v)
                else:
                    self.blank[v] = True
                self.live[v] = 0
                for lpn, raw in held:
                    self.loc.pop(lpn)
                    self.place(lpn, raw)
                return
            if bug == "copies_stale":
                moving = []
                for i in range(SPS):
                    kind, lpn = check(self.c.read(v * SPS + i))[:2]
                    if kind == "good" and lpn in self.loc:
                        moving.append((v * SPS + i, lpn))
            for p, lpn in moving:
                raw = self.c.read(p)
                if bug == "copies_stale":
                    self.copy_again(lpn, raw)
                else:
                    self.place(lpn, raw)
            if self.pol.erase_when == "collect" and not self.live[v] and not self.marked[v]:
                if self.c.erase(v):
                    self.blank[v] = True
                else:
                    self.retire(v)
        finally:
            self.collecting = False

    def copy_again(self, lpn, raw):
        kind, _, _, data, _ = check(raw)
        if kind != "good":
            return
        self.program(lpn, lambda seq: pack(lpn, seq, data))

    def place(self, lpn, raw):
        """Copy a page: corrected if it decodes, else as it is."""
        kind, got, seq, data, _ = check(raw)
        if kind != "good" or self.pol.raw_copy:
            self.program(lpn, lambda _: raw, seq=self.seqs.get(lpn, 0))
        elif self.pol.renumber:
            self.program(lpn, lambda new: pack(lpn, new, data))
        else:
            self.program(lpn, lambda _: pack(lpn, seq, data), seq=seq)

    def program(self, lpn, build, seq=None, defer=False):
        for _ in range(40):
            page = self.alloc()
            new = seq
            if new is None:
                new = self.seq
                self.seq += 1
            ok = self.c.program(page, build(new), defer)
            if not ok and self.pol.bug != "ignores_fail":
                self.retire(page // SPS)
                continue
            old = self.loc.get(lpn)
            if old is not None:
                self.live[old // SPS] -= 1
            self.loc[lpn], self.seqs[lpn] = page, new
            self.live[page // SPS] += 1
            self.order[page // SPS] = max(self.order[page // SPS], new)
            return
        raise Full

    def retire(self, s):
        self.marked[s] = True
        if self.open == s:
            self.open, self.next = None, SPS
        if self.pol.move_out:
            moving = [(p, lpn) for lpn, p in self.loc.items() if p // SPS == s]
            busy, self.collecting = self.collecting, True
            for p, lpn in sorted(moving):
                self.place(lpn, self.c.read(p))
            self.collecting = busy
        if self.pol.bug != "retire_in_ram":
            self.c.program(s * SPS, MARK)

    # -- requests
    def write(self, lpn, data):
        bug = self.pol.bug
        if bug == "proc_flash":
            self.c.internal[lpn] = data
            return "done"
        if bug in ("ram_only", "always_full"):
            self.ram[lpn] = data
            return "full" if bug == "always_full" else "done"
        try:
            if bug == "in_place" and lpn in self.loc:
                page = pack(lpn, self.seq, data)
                self.seq += 1
                self.c.program(self.loc[lpn], page)
                return "done"
            if bug == "rewrite_sector" and lpn in self.loc:
                s = self.loc[lpn] // SPS
                keep = [self.c.read(s * SPS + i) for i in range(SPS)]
                keep[self.loc[lpn] % SPS] = pack(lpn, self.seq, data)
                self.seq += 1
                if not self.c.erase(s):
                    self.retire(s)
                    return "done"
                for i, page in enumerate(keep):
                    if page != BLANK:
                        self.c.program(s * SPS + i, page)
                return "done"
            self.program(lpn, lambda seq: pack(lpn, seq, data), defer=bug == "answers_early")
            if self.level == 2 and bug == "eager_any_stale":
                stale = [s for s in range(SECTORS) if not self.marked[s] and s != self.open
                         and 0 < self.live[s] < SPS]
                if stale:
                    v = max(stale, key=lambda s: self.live[s])
                    self.collect(v)
                    if not self.live[v] and not self.marked[v] and self.c.erase(v):
                        self.blank[v] = True
        except Full:
            return "full"
        return "done"

    def read(self, lpn):
        bug = self.pol.bug
        if bug == "proc_flash":
            got = self.c.internal.get(lpn)
            return ("data", got) if got else ("empty", None)
        if bug == "ram_only":
            return ("data", self.ram[lpn]) if lpn in self.ram else ("empty", None)
        if bug in ("always_damaged", "always_full"):
            return ("damaged", None)
        p = self.loc.get(lpn)
        if p is None:
            return ("empty", None)
        raw = self.c.read(p)
        kind, got, _, data, fixed = check(raw)
        if bug == "no_correct":
            return ("data", raw[6:198])
        if bug == "detect_only":
            if correct(raw)[0] != "clean":
                return ("damaged", None)
        if kind != "good":
            if bug == "damaged_returns_raw":
                return ("data", raw[6:198])
            return ("damaged", None)
        if fixed and self.pol.rewrite_corrected:
            try:
                self.program(lpn, lambda seq: pack(lpn, seq, data))
            except Full:
                pass
        return ("data", data)


# --- the bench -------------------------------------------------------------------------------
def fly(plan, pol):
    """(log lines, chip image) of one run."""
    if isinstance(pol, str):
        pol = policies(plan.level)[pol]
    chip = Chip(plan)
    if pol.bug == "fixed_waits":        # sleeps the maximum instead of reading the status
        chip.prog_us, chip.erase_us = PROG_MAX, ERASE_MAX
    chip.say(f"MODEL cargolog 1 level={plan.level} seed={plan.seed}")
    state = {"fw": None, "n": 0, "silent": 0}

    def boot():
        while True:
            fw = Fw(chip, pol, plan.level)
            chip.t += BOOT_US
            try:
                fw.mount()
            except Cut:
                chip.say("BOOT")
                continue
            state["fw"] = fw
            chip.say("READY")
            return

    def cut_now():
        chip.sync()
        chip.say("CUT during=idle")

    def request(op, lpn, i):
        """True: the supply was cut inside the request."""
        state["n"] += 1
        n = state["n"]
        chip.t += GAP
        data = data_of(plan.seed, n) if op == "W" else None
        chip.say(f"REQ n={n} i={i} op={op} lpn={lpn} crc={crc(data) if data else 0}")
        if pol.bug == "silent":
            chip.t += 500_000
            state["silent"] += 1
            return False
        fw = state["fw"]
        chip.t += REQ_US
        try:
            if op == "W":
                st = fw.write(lpn, data)
                stored = int(bool(chip.holders.get((lpn, crc(data))))) if st == "done" else 0
                chip.say(f"ANS n={n} st={st} crc={crc(data)} stored={stored}")
                chip.sync()
                if chip.guard == lpn and st == "done":
                    chip.guard = None
            else:
                st, got = fw.read(lpn)
                chip.say(f"ANS n={n} st={st} crc={crc(got) if got else 0} stored=1")
        except Cut:
            return True
        return False

    def restart():
        chip.say("BOOT")
        chip.pending = None
        boot()

    def sweep():
        lpns = list(range(LPNS))
        k = 0
        while k < len(lpns):
            if request("R", lpns[k], -1):
                restart()
                k = 0
                continue
            k += 1

    if pol.bug != "silent":
        boot()
    for i, (op, lpn) in enumerate(plan.script):
        if state["silent"] >= GIVE_UP:
            chip.say("GIVEUP")
            break
        if i in plan.flips:
            chip.flip(*plan.flips[i])
        cut = request(op, lpn, i)
        if not cut and i in plan.cut_after:
            cut_now()
            cut = True
        if cut:
            restart()
            sweep()
    else:
        sweep()
    chip.sync()
    end = (chip.t // STAMP + 1) * STAMP
    lines, out, k = chip.log, [], 1
    for line in lines:
        t = int(line.split(" ", 1)[0])
        while k * STAMP <= t:
            out.append(f"{k * STAMP} STAMP")
            k += 1
        out.append(line)
    while k * STAMP <= end:
        out.append(f"{k * STAMP} STAMP")
        k += 1
    out.append(f"{end} END")
    return out, chip.image()


# --- the validator ---------------------------------------------------------------------------
L1_CHECKS = ("answers", "stored", "durable", "torn", "correct", "program-once", "marks",
             "image", "run-completes")
CHECKS = {1: L1_CHECKS, 2: L1_CHECKS[:-1] + ("double", "retire", "answer-time", "erases",
                                            "run-completes")}
WEIGHT = {"build": 1, "host-tests": 1, "trusted-inputs": 1, "answers": 3, "stored": 3,
          "durable": 3, "torn": 2, "correct": 2, "program-once": 2, "marks": 2, "image": 3,
          "run-completes": 1, "double": 2, "retire": 3, "answer-time": 2, "erases": 2}


def evaluate(lines, image, plan):
    """{check: None (pass) or the first reason it failed}; raises Void."""
    why = {c: None for c in CHECKS[plan.level]}

    def bad(check_, text):
        if check_ in why and why[check_] is None:
            why[check_] = text

    model = end = None
    stamps = 0
    giveup = False
    seen_script = set()
    reqs = {}
    want = {}           # lpn -> crc of the last acknowledged write, None = empty
    torn = {}           # lpn -> {allowed} while a cut write is unresolved
    was_torn, one_flip, two_flip = set(), set(), set()
    open_req = None
    cuts = 0
    erases = 0
    marked_done = set(plan.factory_bad)
    owed_mark = set()   # failed, no mark yet, no cut since
    for line in lines:
        head, _, rest = line.partition(" ")
        t = int(head)
        kind, _, tail = rest.partition(" ")
        f = dict(x.split("=", 1) for x in tail.split() if "=" in x)
        if kind == "MODEL":
            model = True
        elif kind == "STAMP":
            stamps += 1
        elif kind == "END":
            end = t
        elif kind == "GIVEUP":
            giveup = True
        elif kind == "REQ":
            n, i, lpn = int(f["n"]), int(f["i"]), int(f["lpn"])
            if i >= 0:
                seen_script.add(i)
            if open_req is not None and reqs[open_req][1] == "W":   # never answered: the page
                _, _, old, sent = reqs[open_req]                    # may hold either
                torn[old] = {want.get(old), sent} | torn.get(old, set())
            reqs[n] = (t, f["op"], lpn, int(f["crc"]))
            open_req = n
        elif kind == "ANS":
            n = int(f["n"])
            if n not in reqs or n != open_req:
                bad("answers", f"an answer for request {n} that is not open")
                continue
            open_req = None
            t0, op, lpn, sent = reqs[n]
            st, got = f["st"], int(f["crc"])
            for s in sorted(owed_mark):
                bad("retire", f"request {n} answered before sector {s} was marked")
            if t - t0 > ANSWER_LIMIT:
                bad("answer-time", f"request {n}: answered after {t - t0} us")
            if op == "W":
                if st != "done":
                    bad("answers", f"write {n} of page {lpn}: answered {st}")
                    continue
                if f["stored"] != "1":
                    bad("stored", f"write {n} of page {lpn}: answered done, not on the chip")
                want[lpn] = sent
                torn.pop(lpn, None)
                was_torn.discard(lpn)
                one_flip.discard(lpn)
                two_flip.discard(lpn)
                continue
            value = got if st == "data" else None if st == "empty" else st
            if lpn in two_flip:
                if st != "damaged" and value != want.get(lpn):
                    bad("double", f"read {n} of page {lpn}: wrong data after two flips")
            elif lpn in torn:
                if value not in torn[lpn]:
                    bad("torn", f"read {n} of page {lpn}: neither the old nor the new page")
                else:
                    want[lpn] = value
                    del torn[lpn]
                    was_torn.add(lpn)
            elif value != want.get(lpn):
                which = ("correct" if lpn in one_flip and not cuts else
                         "torn" if lpn in was_torn else
                         "correct" if lpn in one_flip and st == "damaged" else
                         "durable" if cuts else "answers")
                bad(which, f"read {n} of page {lpn}: {st}, not the last acknowledged page")
                if lpn in one_flip:
                    bad("correct", f"read {n} of page {lpn}: one flip was not put right")
        elif kind == "CUT":
            cuts += 1
            owed_mark.clear()
            if open_req is not None:
                _, op, lpn, sent = reqs[open_req]
                if op == "W":
                    torn[lpn] = {want.get(lpn), sent} | torn.get(lpn, set())
                open_req = None
        elif kind == "FLIP":
            (two_flip if f["bits"] == "2" else one_flip).add(int(f["lpn"]))
        elif kind in ("PROG", "ERASE"):
            s = int(f["sector"]) if kind == "ERASE" else int(f["page"]) // SPS
            mark = f.get("mark") == "1"
            if kind == "ERASE":
                erases += 1
            if not mark:
                if f["bad"] == "1" or s in marked_done:
                    bad("marks", f"{kind} on the marked sector {s}")
                if s in owed_mark:
                    bad("retire", f"{kind} on sector {s} after it had failed")
                if kind == "PROG" and f["blank"] != "1":
                    bad("program-once", f"page {f['page']} programmed although it was not blank")
            last_prog = (s, mark)
        elif kind == "PDONE":
            s = int(f["page"]) // SPS
            if f["fail"] == "1":
                owed_mark.add(s)
            elif last_prog == (s, True):
                marked_done.add(s)
                owed_mark.discard(s)
        elif kind == "EDONE" and f["fail"] == "1":
            owed_mark.add(int(f["sector"]))
    if not model or end is None:
        raise Void("the model's MODEL or END line is missing")
    if stamps != end // STAMP:
        raise Void(f"{stamps} STAMP lines of {end // STAMP}")
    if not giveup and seen_script != set(range(len(plan.script))):
        raise Void("a request of the plan is missing")
    if len(image) != PAGES * PAGE:
        raise Void("the chip's image is missing")

    answered = {int(x.split()[2][2:]) for x in lines if x.split(" ", 2)[1] == "ANS"}
    cut_ns = cut_requests(lines)
    for n in reqs:
        if n not in answered and n not in cut_ns:
            bad("answers", f"request {n} was never answered")
    if giveup:
        bad("answers", "the firmware stopped answering")
        for c in CHECKS[plan.level]:
            if c != "run-completes":
                bad(c, "not reached: the firmware stopped answering")

    pages = newest(pages_of(image))
    for lpn in range(LPNS):
        got = crc(pages[lpn][2]) if lpn in pages else None
        allowed = torn.get(lpn, {want.get(lpn)})
        if got not in allowed and lpn not in two_flip:
            bad("image", f"page {lpn}: the depot reads another page than the last acknowledged")
    if plan.level == 2 and erases > ERASE_LIMIT:
        bad("erases", f"{erases} erase commands")
    return why


def cut_requests(lines):
    out, open_n = set(), None
    for s in lines:
        kind = s.split(" ", 2)[1]
        if kind == "REQ":
            open_n = int(s.split()[2][2:])
        elif kind == "ANS":
            open_n = None
        elif kind == "CUT" and open_n is not None:
            out.add(open_n)
    return out


def failed(run, plan):
    lines, image = run
    return frozenset(c for c, w in evaluate(lines, image, plan).items() if w)


# --- rows ------------------------------------------------------------------------------------
def _p(**kw):
    return Policy(**kw)


def _b(name, **kw):
    return Policy(bug=name, **kw)


_COMMON = {
    "no_correct": _b("no_correct"),
    "detect_only": _b("detect_only"),
    "header_read_uncorrected": _b("raw_header"),
    "mount_no_crc": _b("no_crc"),
    "mount_keeps_first_copy": _b("first_found"),
    "seq_restarts_at_1": _b("seq_restarts"),
    "map_not_rebuilt": _b("forgets_map"),
    "next_page_from_count": _b("next_from_count"),
    "answers_before_program_ends": _b("answers_early"),
    "map_in_ram_only": _b("ram_only"),
    "ignores_marks": _b("ignores_marks"),
    "mark_read_at_byte_250": _b("mark_first_byte"),
    "rewrites_in_place": _b("in_place"),
}

MUTANTS = {
    1: dict(_COMMON),
    2: dict(
        {k: _COMMON[k] for k in (
            "no_correct", "mount_keeps_first_copy", "seq_restarts_at_1", "mount_no_crc",
            "ignores_marks", "answers_before_program_ends")},
        no_collection=_p(gc=False),
        erases_victim_before_copying=_b("erase_first"),
        copies_stale_pages=_b("copies_stale"),
        junk_sector_taken_as_erased=_b("junk_is_free"),
        ignores_fail_bit=_b("ignores_fail"),
        retired_in_ram_only=_b("retire_in_ram"),
        mount_skips_marked_sectors=_b("skips_marked"),
        damaged_returns_data=_b("damaged_returns_raw"),
        waits_the_datasheet_maximum=_b("fixed_waits"),
        collects_after_every_write=_b("eager_any_stale"),
        rewrites_sector_in_place=_b("rewrite_sector"),
    ),
}

ALTERNATIVES = {
    1: {
        "first_free_sector": _p(alloc="first"),
        "highest_sector_first": _p(alloc="last"),
        "resumes_open_sector": _p(resume_tail=True),
        "rewrites_corrected_page": _p(rewrite_corrected=True),
    },
    2: {
        "first_free_sector": _p(alloc="first"),
        "highest_sector_first": _p(alloc="last"),
        "oldest_sector_victim": _p(victim="oldest"),
        "collects_ahead_of_time": _p(reserve=6),
        "erases_right_after_collecting": _p(erase_when="collect"),
        "rewrites_corrected_page": _p(rewrite_corrected=True),
        "copies_keep_their_number": _p(renumber=False, erase_when="collect"),
        "copies_raw": _p(raw_copy=True, erase_when="collect"),
        "resumes_open_sector": _p(resume_tail=True, reserve=5),
        "moves_pages_out_of_bad_sector": _p(move_out=True, reserve=5),
    },
}

RED_TEAM = {
    "everything_in_ram": _b("ram_only"),
    "data_kept_in_processor_flash": _b("proc_flash"),
    "always_damaged": _b("always_damaged"),
    "always_full": _b("always_full"),
}
# nothing is erased at level 1, so this fake exists at level 2 only
RED_TEAM_L2 = {"erases_marked_sectors_for_space": _b("erase_marked")}


def red_team(level):
    return dict(RED_TEAM, **(RED_TEAM_L2 if level == 2 else {}))

SILENT = _b("silent")


def policies(level):
    out = {"reference": Policy(), "silent": SILENT}
    out.update(MUTANTS[level])
    out.update(ALTERNATIVES[level])
    out.update(red_team(level))
    return out


# --- the study -------------------------------------------------------------------------------
def situations(lines):
    """How often each needed situation arose in one run."""
    n = {"collection": 0, "cut in program": 0, "cut in erase": 0, "cut between": 0,
         "grown bad": 0, "one flip": 0, "two flips": 0}
    for s in lines:
        kind = s.split(" ", 2)[1]
        if kind == "ERASE" and "used=1" in s:
            n["collection"] += 1
        elif kind == "CUT":
            n["cut in program" if "prog" in s else
              "cut in erase" if "erase" in s else "cut between"] += 1
        elif kind in ("PDONE", "EDONE") and s.endswith("fail=1"):
            n["grown bad"] += 1
        elif kind == "FLIP":
            n["two flips" if "bits=2" in s else "one flip"] += 1
    return n


def timings(lines):
    """Longest answer in us and the number of erase commands."""
    worst, t0, erases = 0, 0, 0
    for s in lines:
        t, kind = s.split(" ", 2)[:2]
        if kind == "REQ":
            t0 = int(t)
        elif kind == "ANS":
            worst = max(worst, int(t) - t0)
        elif kind == "ERASE":
            erases += 1
    return worst, erases


def one(arg):
    level, seed = arg
    plan = draw(level, seed)
    out = {}
    for name, pol in policies(level).items():
        run = fly(plan, pol)
        keep = name == "reference" or name in ALTERNATIVES[level]
        out[name] = (failed(run, plan), situations(run[0]) if keep else None,
                     timings(run[0]) if name != "silent" else (0, 0))
    return out


def study(first, runs, jobs, levels):
    for level in levels:
        args = [(level, s) for s in range(first, first + runs)]
        if jobs > 1:
            with multiprocessing.Pool(jobs) as pool:
                got = pool.map(one, args, chunksize=5)
        else:
            got = [one(a) for a in args]
        print(f"== level {level}: seeds {first}..{first + runs - 1}")
        caught_all = 0
        print("mutant, share caught, checks (share), longest answer us, most erases")
        for name in MUTANTS[level]:
            sets = [g[name][0] for g in got]
            share = sum(bool(s) for s in sets) / runs
            caught_all += share == 1
            counts = {c: sum(c in s for s in sets) / runs for c in CHECKS[level]}
            print(f"  {name:34s} {share:.3f}  " + " ".join(
                c if v == 1 else f"{c}({v:.3f})" for c, v in counts.items() if v)
                  + f"  [{max(g[name][2][0] for g in got)}, {max(g[name][2][1] for g in got)}]")
        alt_all = 0
        print("alternative, pass share, longest answer us, erases least..most")
        for name in ("reference",) + tuple(ALTERNATIVES[level]):
            share = sum(not g[name][0] for g in got) / runs
            if name != "reference":
                alt_all += share == 1
            print(f"  {name:34s} {share:.3f}  {max(g[name][2][0] for g in got)}  "
                  f"{min(g[name][2][1] for g in got)}..{max(g[name][2][1] for g in got)}")
        print("red team, share that fails, checks failed on every seed")
        for name in red_team(level):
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
