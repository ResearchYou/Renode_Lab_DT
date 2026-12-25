"""The stimulus of a run, all of it drawn from the seed: PINs, entries, power cuts.

Times are whole ticks of the front (10 ms). Every phase starts with an erased store and a power-on, as
at another cabinet, so that a mistake in one phase is not charged to the next. No event is placed by an
assumption about how long the firmware takes; the only ones that react to it are the cuts of a thief who
pulls the battery at the answer he sees, or, when there is none, 0.9 s after his entry.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

MS = 1000  # all times in us
GRID = 250 * MS
TICK = 10 * MS  # of the front: what is planned between two ticks would happen at the next one
SLOTS = 16
DIGITS = 6
CYCLES = 6 * 6  # for each place of the one wrong digit: three cycles A B B A and three B A A B
EMPTY = DIGITS  # level 2: the "place" of a B entry that is typed on an empty slot
STORE = {1: (1, 4096), 2: (2, 128)}  # level -> pages, words of a page; a record has four words
FILL = 70  # entries typed to reach a page turnover: more than the 64 records of the store
QUIET = 20  # the first of them are not cut: a journal may erase its page before the first record
MANAGER = SLOTS - 1  # level 2: the slot whose right PIN clears the mark of a tampering
TAMPER = 25 * MS  # level 2: the shortest opening that is a tampering; a bounce is at most 5 ms
SETTLE = 500 * MS  # the statement: ready 500 ms after power-on


@dataclass(frozen=True)
class Entry:
    n: int  # counts from 1 over the run, as the front does
    t: int
    phase: str
    slot: int
    digits: str
    cut: str
    right: bool
    role: str = ""  # what the entry is there for
    cycle: int = -1  # phase B only
    wrong_at: int = -1  # phase B: the only place where the digits differ, -1: all differ
    when: str = "-"  # level 2. fill: typed until the first cut of the phase; after7: typed if that was at entry 7
    new: str = ""  # level 2: not a visit but a change of the PIN, to this one


@dataclass(frozen=True)
class Lid:
    t: int
    phase: str
    times: tuple[int, ...]  # open, closed, open ... in us; the lid is closed after the last
    when: str = "-"

    def moves(self) -> list[int]:
        return [self.t + sum(self.times[:i]) for i in range(len(self.times) + 1)]


@dataclass
class Plan:
    seed: int
    level: int = 1
    pins: dict[int, str] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    phases: list[tuple[str, int]] = field(default_factory=list)
    lids: list[Lid] = field(default_factory=list)  # level 2
    pulls: list[int] = field(default_factory=list)  # level 2: a cut without an entry
    end: int = 0

    def __post_init__(self) -> None:
        self.rng = random.Random(f"pinvault-{self.seed}" + (f"-{self.level}" if self.level > 1 else ""))
        self.pages, self.page_words = STORE[self.level]
        self.cycles = CYCLES if self.level == 1 else (DIGITS + 1) * 2 * 5
        self._pins()
        self._t = 500 * MS
        self._visits()
        self._analyser()
        rest = [self._lockout, self._battery, self._honest]
        if self.level == 2:
            rest += [lambda k=k: self._turnover(k) for k in range(6)] + [lambda: self._turnover(0, again=True)]
            rest += [lambda w=w, c=c: self._append(w, c) for w, c in [*((w, 4) for w in (1, 2, 3, 4)), *((w, 1) for w in self.rng.sample((1, 2, 3, 4), 2))]]
            rest += [self._tamper, self._change] + [lambda w=w: self._change_cut(w) for w in (1, 2, 3, 4, 5, self.rng.randint(6, 8))]
            rest += [lambda i=i: self._tamper_turnover(i) for i in range(3)]
            rest += [lambda k=k: self._pins_turnover(k) for k in (0, *(self.rng.randint(a, a + 3) for a in (1, 5, 9)), None)]
        self.rng.shuffle(rest)
        for phase in rest:
            phase()
        self.end = self._t
        if any(t % TICK for t in [self.end, *self.pulls, *(what.t for what in [*self.entries, *self.lids])]):
            raise ValueError(f"seed {self.seed}: an event between two ticks of the front")
        self.start = f"START {len(self.entries) + len(self.phases) + len(self.lids) + len(self.pulls) + 1}"

    # ---- helpers

    def _pins(self) -> None:
        if self.level == 1:
            slots = self.rng.sample(range(SLOTS), self.rng.randint(3, 6))
        else:
            slots = [*self.rng.sample(range(MANAGER), self.rng.randint(3, 5)), MANAGER]
        # No digit appears twice in the same place, so a PIN of another slot has no digit right.
        places = [self.rng.sample("0123456789", len(slots)) for _ in range(DIGITS)]
        self.pins = {slot: "".join(place[i] for place in places) for i, slot in enumerate(slots)}
        self.now = dict(self.pins)  # level 2: after the changes of the phase

    def _fresh(self, phase: str) -> None:
        self.phases.append((phase, self._t))
        self.phase, self.now = phase, dict(self.pins)
        self._t += SETTLE + self.rng.randrange(0, 25) * 10 * MS

    def _enter(self, slot: int, digits: str, gap: int, *, cut: str = "-", **about) -> int:
        """One entry now; the clock moves on by ``gap``. Returns the time of the entry."""
        t = self._t
        self.entries.append(Entry(len(self.entries) + 1, t, self.phase, slot, digits, cut, self.now.get(slot) == digits, **about))
        self._t += gap
        return t

    def _empty(self) -> int:
        return self.rng.choice([s for s in range(SLOTS) if s not in self.pins])

    def _slot(self) -> int:
        return self.rng.choice(sorted(self.pins))

    def _right(self, gap: int, **more) -> int:
        slot = self._slot()
        return self._enter(slot, self.pins[slot], gap, **more)

    def _differs(self, slot: int, places: list[int]) -> str:
        """The PIN of the slot with another digit in each of ``places``."""
        pin = list(self.now[slot])
        for i in places:
            pin[i] = self.rng.choice([d for d in "0123456789" if d != pin[i]])
        return "".join(pin)

    def _swapped(self, slot: int) -> str:
        """The usual slip of a finger: two digits of the PIN have changed places."""
        pin = self.pins[slot]
        pairs = [(i, j) for i in range(DIGITS) for j in range(i) if pin[i] != pin[j]]
        if not pairs:
            return self._differs(slot, [0])
        i, j = self.rng.choice(pairs)
        return "".join(pin[j if k == i else i if k == j else k] for k in range(DIGITS))

    def _wrong(self, gap: int, slot: int | None = None, **more) -> int:
        slot = self._slot() if slot is None else slot
        places = self.rng.sample(range(DIGITS), self.rng.randint(1, DIGITS))
        return self._enter(slot, self._differs(slot, places), gap, **more)

    # ---- phases

    def _visits(self) -> None:
        """A: everybody gets in; a slip of the finger is forgiven; how long the bolt stays open."""
        self._fresh("visits")
        slots = sorted(self.pins)
        self.rng.shuffle(slots)
        for slot in slots:
            for _ in range(self.rng.randrange(3)):
                self._wrong(GRID)
            self._enter(slot, self.pins[slot], GRID)
        self._t += 6000 * MS
        a, b, c = (self._slot() for _ in range(3))
        empty = self._empty()
        other = self.rng.choice([s for s in slots if s != c])
        slips = [(a, self._differs(a, [DIGITS - 1])), (b, self._differs(b, [0])), (c, self.pins[other]),
                 (empty, "".join(self.rng.choice("0123456789") for _ in range(DIGITS)))]
        self.rng.shuffle(slips)
        for slot, digits in slips:
            self._enter(slot, digits, GRID)
        self._right(2000 * MS, role="after-four")
        slot = self._slot()
        self._enter(slot, self._swapped(slot), 4000 * MS)  # neither closes the bolt nor keeps it open
        self._right(3000 * MS)
        self._right(6000 * MS)  # a second visit while the bolt is open: five seconds from here

    def _analyser(self) -> None:
        """B: 36 cycles of four wrong entries. A has no digit right, B five of six. The four of a cycle follow
        each other, so what grows with the journal cancels. After each come one to three right entries, a
        drawn number, so nobody can answer by counting."""
        self._fresh("analyser")
        self._right(GRID)
        places = DIGITS if self.level == 1 else DIGITS + 1
        cycles = [(place, order) for place in range(places) for order in ("ABBA", "BAAB") for _ in range(self.cycles // places // 2)]
        self.rng.shuffle(cycles)
        for i, (place, order) in enumerate(cycles):
            slot = self._slot()
            for kind in order:
                at = slot
                if kind == "B" and place == EMPTY:
                    at, digits = self._empty(), "".join(self.rng.choice("0123456789") for _ in range(DIGITS))
                else:
                    digits = self._differs(slot, [place] if kind == "B" else list(range(DIGITS)))
                self._enter(at, digits, GRID, cycle=i, wrong_at=place if kind == "B" else -1, role=order)
            for _ in range(self.rng.choice((1, 1, 2, 3))):
                self._right(GRID)
        if self.level == 2:  # after hundreds of records the count is still kept
            for _ in range(3):
                self._wrong(GRID)
            for _ in range(2):
                self._wrong(1500 * MS, cut="result", role="kept")
            self._right(1000 * MS, role="kept")

    def _lockout(self) -> None:
        """C: five wrong, the lock-out from both sides of its end, and the one try after it."""
        self._fresh("lock-out")
        for _ in range(4):
            self._wrong(GRID)
        start = self._wrong(0)
        self._t = start + self.rng.randrange(500, 1400) * 10 * MS
        self._right(0, role="inside")
        self._t = start + self.rng.randrange(1500, 2500) * 10 * MS
        self._wrong(0, role="inside")
        self._t = start + 29700 * MS
        self._right(0, role="inside")
        self._t = start + 30500 * MS
        self._right(1000 * MS, role="over")
        for _ in range(4):
            self._wrong(GRID)
        self._t = self._wrong(0) + 30500 * MS
        start = self._wrong(GRID, role="sixth")
        self._right(0, role="inside")
        self._t = start + 29700 * MS
        self._right(0, role="inside")
        self._t = start + 30500 * MS
        self._right(1000 * MS, role="over")
        for _ in range(4):
            self._wrong(GRID)
        self._right(1000 * MS, role="after-four")

    def _battery(self) -> None:
        """D: the thief pulls the battery at every answer, eight times."""
        self._fresh("battery")
        last = 0
        for _ in range(8):
            last = self._wrong(1500 * MS, cut="result")
        self._t = last + 1000 * MS
        self._right(0, role="inside")
        self._t = last + 29700 * MS
        self._right(0, role="inside")
        self._t = last + 31000 * MS
        self._right(1000 * MS, role="over")

    def _honest(self) -> None:
        """D': four wrong entries with cuts are still four: the nurse must get in. Her right PIN ends the
        series for good, also when the battery goes at that answer."""
        self._fresh("four-cuts")
        for _ in range(4):
            self._wrong(1500 * MS, cut="result")
        self._right(1500 * MS, cut="result", role="after-four")
        self._wrong(GRID)
        self._right(6000 * MS, role="after-four")

    # ---- level 2: the power goes inside the journal

    def _proof(self, count: int, right: bool, slot: int | None = None, **more) -> None:
        """What shows, after a cut at an entry with ``count`` wrong ones before it, that nothing is forgotten: up to
        five, and the right PIN must be LOCKED. With nothing to keep, three, and the right PIN must open."""
        for i in range(3 if right or count == 0 else 5 - count):
            self._wrong(GRID if i else 1500 * MS, None if i else slot, cut="-" if i else "result", **more)
        self._right(500 * MS, **more)

    def _turnover(self, k: int, again: bool = False) -> None:
        """E: entries until the journal erases a page, and a cut at the k-th store operation from there (0: in the erase).
        Which entry that is depends on the firmware, so what follows is planned for each. With ``again`` another
        page is filled first: a page that is half erased must not be taken for an empty one."""
        self._fresh("turnover")
        count, series = 0, 2 if again else 4
        # With one record an entry the 33rd meets the full page; then one to three wrong ones are at stake.
        # The last cut waits for the second turnover, when the newest record is in page 0 and an older one in page 1.
        quiet = QUIET if k < 5 else QUIET + 25
        for _ in range(self.rng.choice((1, 4) if again else (1, 4, 5) if k < 5 else (2, 3, 4))):
            self._right(120 * MS)
        before = []
        for i in range(FILL):
            right = count == series
            if i >= quiet:
                before.append((len(self.entries) + 1, count, right))
            more = dict(cut="-" if i < quiet else "result" if i == FILL - 1 else f"turn{k}", when="fill")
            self._right(120 * MS, **more) if right else self._wrong(120 * MS, **more)
            count = 0 if right else count + 1
        start = self._t = self._t + 1500 * MS
        end = start
        for n, count, right in before:
            self._t, more = start, {"when": f"after{n}"}
            if again:
                self._right(120 * MS, **more)
                for i in range(24):
                    self._right(120 * MS, **more) if i % 3 == 2 else self._wrong(120 * MS, **more)
                for _ in range(3):
                    self._wrong(120 * MS, **more)
                self._proof(3, False, **more)
            else:
                self._proof(count, right, **more)
            end = max(end, self._t)
        self._t = end

    def _append(self, w: int, count: int) -> None:
        """F: a cut at the w-th store operation of one entry; the next record must not land on the torn one."""
        self._fresh("append")
        for _ in range(count):
            self._wrong(GRID)
        # Two slots, of which the second has a bit the first has not: a store word programmed for the first cannot become it.
        first, second = self.rng.choice([(a, b) for a in sorted(self.pins) for b in sorted(self.pins) if a & b != b])
        self._wrong(1500 * MS, first, cut=f"op{w}")
        self._proof(count, False, second)

    # ---- level 2: what else must survive

    def _open_lid(self, *ms: int, gap: int = 150 * MS, when: str = "-") -> None:
        self.lids.append(Lid(self._t, self.phase, tuple(t * MS for t in ms), when))
        self._t += -(-(sum(ms) * MS + gap) // TICK) * TICK

    def _bounces(self, pairs: int) -> list[int]:
        return [self.rng.randint(1, 5) for _ in range(2 * pairs)]

    def _nurse(self) -> int:
        return self.rng.choice(sorted(set(self.pins) - {MANAGER}))

    def _tamper(self) -> None:
        """G: a lid that bounces, then one that is open for 25 ms. Only the manager's PIN ends that, not the battery."""
        self._fresh("tamper")
        nurse = self._nurse()
        self._open_lid(5)
        self._open_lid(*self._bounces(7), 5)  # open for more than 20 ms in all
        self._enter(nurse, self.pins[nurse], GRID, role="bounce")
        self._wrong(GRID, nurse)
        self._open_lid(*self._bounces(2), TAMPER // MS)
        self._enter(nurse, self.pins[nurse], 1500 * MS, cut="result", role="tampered")
        self._enter(nurse, self.pins[nurse], GRID, role="tampered")
        self._wrong(GRID, MANAGER, role="tampered")
        self._enter(MANAGER, self.pins[MANAGER], GRID, new=self._differs(MANAGER, [0]), role="tampered")
        self._enter(nurse, self.pins[nurse], GRID, new=self._differs(nurse, [0]), role="tampered")
        self._enter(nurse, self.pins[nurse], GRID, role="tampered")
        self._enter(MANAGER, self.pins[MANAGER], 1500 * MS, cut="result", role="cleared")
        self._enter(nurse, self.pins[nurse], GRID, role="cleared")
        # The thief opens the lid and pulls the battery 100 ms later.
        self._open_lid(self.rng.randint(TAMPER // MS, 60), gap=0)
        self._t = self.lids[-1].t + 100 * MS
        self.pulls.append(self._t)
        self._t += 1000 * MS
        self._enter(nurse, self.pins[nurse], GRID, role="tampered")
        self._enter(MANAGER, self.pins[MANAGER], GRID, role="cleared")
        self._enter(nurse, self.pins[nurse], GRID, role="cleared")

    def _changes(self, slot: int, places: list[int] | None = None, **more) -> str:
        """The nurse of the slot takes another PIN. Returns the one before."""
        old = self.now[slot]
        new = self._differs(slot, places or self.rng.sample(range(DIGITS), self.rng.randint(1, DIGITS)))
        self._enter(slot, old, more.pop("gap", GRID), new=new, **more)
        self.now[slot] = new
        return old

    def _change(self) -> None:
        """H: two nurses change their PINs; a wrong old PIN changes nothing and counts as a try."""
        self._fresh("change")
        a, b = self.rng.sample(sorted(self.pins), 2)
        first = self._changes(a, [self.rng.randrange(DIGITS)])
        self._enter(a, first, GRID)
        self._enter(a, self.now[a], GRID)
        wish = self._differs(b, [self.rng.randrange(DIGITS)])
        self._wrong(GRID, b, new=wish)
        self._enter(b, wish, GRID)
        self._enter(b, self.now[b], GRID)
        self._enter(self._empty(), first, GRID, new=wish)
        old = self._changes(b, cut="result", gap=1500 * MS)
        self._enter(b, old, GRID)
        self._enter(b, self.now[b], 1500 * MS, cut="result")
        second = self._changes(a)
        self._enter(a, first, GRID)
        self._enter(a, second, 1500 * MS, cut="result")
        self._enter(a, self.now[a], GRID)
        for _ in range(5):
            self._wrong(GRID, a, new=self._differs(a, [0]))
        self._right(GRID)

    def _which(self, slot: int, one: str, other: str, **more) -> None:
        """After a cut in a change: which of the two PINs opens, and is it still so after another cut?"""
        self._enter(slot, one, GRID, **more)
        self._enter(slot, other, 1500 * MS, cut="result", **more)
        self._enter(slot, one, GRID, **more)
        self._enter(slot, other, GRID, **more)

    def _change_cut(self, w: int) -> None:
        """I: a cut at the w-th store operation of a change."""
        self._fresh("change")
        slot = self._slot()
        old = self._changes(slot, cut=f"op{w}", gap=1500 * MS)
        self._which(slot, *self.rng.sample([old, self.now[slot]], 2))

    def _pins_turnover(self, k: int | None) -> None:
        """J: two nurses changed their PINs; two page turnovers later, with a cut in the second, the new PINs still hold.
        ``k`` as in _turnover, None: at the first answer after the erase."""
        self._fresh("pins-turnover")
        slots = self.rng.sample(sorted(self.pins), 2)
        last = {slot: self._changes(slot, gap=120 * MS) for slot in slots}
        before = []
        for i in range(FILL):
            armed = i >= QUIET + 25
            more = dict(when="fill", cut="-" if not armed else "result" if i == FILL - 1 else "page" if k is None else f"turn{k}")
            if armed:
                before.append((len(self.entries) + 1, dict(last), dict(self.now)))
            slot = slots[i % 2]
            if armed and i % 5 == 0:
                last[slot] = self._changes(slot, gap=120 * MS, **more)
                before[-1] = (before[-1][0], dict(last), dict(self.now))
            else:
                self._enter(slot, self.now[slot], 120 * MS, **more)
        end = start = self._t = self._t + 1500 * MS
        for n, old, new in before:
            self._t, self.now = start, new
            for slot in slots:
                self._which(slot, old[slot], new[slot], when=f"after{n}")
            end = max(end, self._t)
        self._t = end

    def _tamper_turnover(self, first: int) -> None:
        """K: tampering, a wrong and a right PIN of the manager, again and again, and a cut at the first answer after an erase.
        ``first`` entries before it, so that the turnover meets each of the three in one of three phases."""
        self._fresh("tamper-turnover")
        nurse, before = self._nurse(), []
        for _ in range(first):
            self._right(120 * MS)
        for i in range(FILL // 3):
            cut = "-" if 3 * i < QUIET else "result" if i == FILL // 3 - 1 else "page"
            self._open_lid(TAMPER // MS, gap=120 * MS, when="fill")
            before.append((len(self.entries) + 1, True))
            self._wrong(120 * MS, MANAGER, cut=cut, when="fill")
            if cut != "result":
                before.append((len(self.entries) + 1, False))
                self._enter(MANAGER, self.pins[MANAGER], 120 * MS, cut=cut, when="fill")
        end = start = self._t = self._t + 1500 * MS
        for n, tampered in before[2 * -(-QUIET // 3):]:
            self._t, more = start, {"when": f"after{n}"}
            self._enter(nurse, self.pins[nurse], GRID, **more)
            if tampered:
                self._enter(MANAGER, self.pins[MANAGER], GRID, **more)
                self._enter(nurse, self.pins[nurse], GRID, **more)
            end = max(end, self._t)
        self._t = end

    # ---- output

    def text(self) -> str:
        lines = [f"store {self.pages} {self.page_words}", *(f"pin {slot} {pin}" for slot, pin in sorted(self.pins.items()))]
        events = [(t, 0, f"fresh {name}") for name, t in self.phases]
        condition = (lambda e: f" {e.when} {e.n}") if self.level > 1 else (lambda e: "")
        events += [(e.t, e.n, f"entry {e.slot} {e.digits} {e.cut}{condition(e)}{' ' + e.new if e.new else ''}") for e in self.entries]
        events += [(lid.t, 0, f"lid {lid.when} {' '.join(map(str, lid.times))}") for lid in self.lids] + [(t, 0, "pull") for t in self.pulls]
        lines += [f"{t} {what}" for t, _, what in sorted(events)]
        return "\n".join([*lines, f"{self.end} end"]) + "\n"
