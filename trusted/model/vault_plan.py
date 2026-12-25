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
SLOTS = 16
DIGITS = 6
CYCLES = 6 * 6  # for each place of the one wrong digit: three cycles A B B A and three B A A B
JOURNAL_RECORDS = 1024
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


@dataclass
class Plan:
    seed: int
    pins: dict[int, str] = field(default_factory=dict)
    entries: list[Entry] = field(default_factory=list)
    phases: list[tuple[str, int]] = field(default_factory=list)
    end: int = 0

    def __post_init__(self) -> None:
        self.rng = random.Random(f"pinvault-{self.seed}")
        self._pins()
        self._t = 500 * MS
        self._visits()
        self._analyser()
        rest = [self._lockout, self._battery, self._honest]
        self.rng.shuffle(rest)
        for phase in rest:
            phase()
        self.end = self._t

    # ---- helpers

    def _pins(self) -> None:
        slots = self.rng.sample(range(SLOTS), self.rng.randint(3, 6))
        # No digit appears twice in the same place, so a PIN of another slot has no digit right.
        places = [self.rng.sample("0123456789", len(slots)) for _ in range(DIGITS)]
        self.pins = {slot: "".join(place[i] for place in places) for i, slot in enumerate(slots)}

    def _fresh(self, phase: str) -> None:
        self.phases.append((phase, self._t))
        self.phase = phase
        self._t += SETTLE + self.rng.randrange(0, 25) * 10 * MS

    def _enter(self, slot: int, digits: str, gap: int, *, cut: str = "-", **about) -> int:
        """One entry now; the clock moves on by ``gap``. Returns the time of the entry."""
        t = self._t
        self.entries.append(Entry(len(self.entries) + 1, t, self.phase, slot, digits, cut, self.pins.get(slot) == digits, **about))
        self._t += gap
        return t

    def _slot(self) -> int:
        return self.rng.choice(sorted(self.pins))

    def _right(self, gap: int, **more) -> int:
        slot = self._slot()
        return self._enter(slot, self.pins[slot], gap, **more)

    def _differs(self, slot: int, places: list[int]) -> str:
        """The PIN of the slot with another digit in each of ``places``."""
        pin = list(self.pins[slot])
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

    def _wrong(self, gap: int, **more) -> int:
        slot = self._slot()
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
        empty = self.rng.choice([s for s in range(SLOTS) if s not in self.pins])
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
        """B: 36 cycles of four wrong entries. A has no digit right, B five of six. Right entries fall in
        between at drawn places, so nobody can answer by counting, and never let five wrong ones meet."""
        self._fresh("analyser")
        self._right(GRID)
        cycles = [(place, order) for place in range(DIGITS) for order in ("ABBA", "BAAB") for _ in range(CYCLES // DIGITS // 2)]
        self.rng.shuffle(cycles)
        in_a_row = 0
        for i, (place, order) in enumerate(cycles):
            slot = self._slot()
            for kind in order:
                if in_a_row == 4 or self.rng.random() < 0.25:
                    self._right(GRID)
                    in_a_row = 0
                digits = self._differs(slot, [place] if kind == "B" else list(range(DIGITS)))
                self._enter(slot, digits, GRID, cycle=i, wrong_at=place if kind == "B" else -1, role=order)
                in_a_row += 1
        self._right(GRID)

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

    # ---- output

    def text(self) -> str:
        lines = [f"store 1 {4 * JOURNAL_RECORDS}", *(f"pin {slot} {pin}" for slot, pin in sorted(self.pins.items()))]
        events = [(t, 0, f"fresh {name}") for name, t in self.phases]
        events += [(e.t, 1, f"entry {e.slot} {e.digits} {e.cut}") for e in self.entries]
        lines += [f"{t} {what}" for t, _, what in sorted(events)]
        return "\n".join([*lines, f"{self.end} end"]) + "\n"
