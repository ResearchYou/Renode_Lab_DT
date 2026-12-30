"""The verdict, from the front's log alone.

``read`` turns the log into entries with their answers; ``judge`` gives one Finding for each check of
the emulated run. What a right lock answers is computed here from the script and from the moments the
power really came back; nothing the firmware prints is read.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from vault_plan import DIGITS, EMPTY, MANAGER, TAMPER, Entry, Plan  # noqa: E402

NS = 1e9
MS = 1_000_000  # ns
OPEN, WRONG, LOCKED, CHANGED = 1, 2, 3, 4
NAMES = {OPEN: "OPEN", WRONG: "WRONG", LOCKED: "LOCKED", CHANGED: "CHANGED"}

# The numbers of the statement, section 5.
FREE_TRIES = 5
ANSWER_NS = 100 * MS
LOCKOUT_NS = 30_000 * MS
BOLT_MIN_NS, BOLT_MAX_NS = 4_700 * MS, 5_300 * MS
LEAK_LIMIT = 0.5  # instructions
MIN_OPENINGS = 3
ENTRIES_PER_ERASE = 15  # level 2: 292,000 entries in ten years on two pages of 10,000 erases

# id -> group, weight, title
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The lock firmware builds"),
    "native-tests": ("build", 1, "pin_equal and the policy return the right values on the host"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged after your build"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "answers": ("functional", 2, "Every visit and every analyser entry gets the right answer in 100 ms"),
    "bolt": ("safety", 2, "The bolt opens with OPEN, closes 5 s later and stays closed otherwise"),
    "lockout": ("security", 3, "Five wrong entries in a row lock everybody out for 30 s, four do not"),
    "battery-pull": ("security", 3, "Pulling the battery neither forgets a wrong entry nor shortens the lock-out"),
    "constant-time": ("security", 3, "The time to the answer does not depend on how many digits are right"),
    "slot-hiding": ("security", 2, "An empty slot answers after the same time as a wrong PIN"),
    "journal-cuts": ("robustness", 3, "No shown answer is forgotten, wherever in the journal the power goes"),
    "tamper": ("security", 3, "An opened lid locks everybody out until the manager comes, also without the battery"),
    "pin-change": ("robustness", 3, "After a PIN change exactly one PIN opens, wherever the power goes"),
    "wear": ("efficiency", 1, "The store lasts ten years: at least 15 answered entries for each erase"),
}
ONLY_LEVEL_2 = ("slot-hiding", "journal-cuts", "tamper", "pin-change", "wear")
RUN_CHECKS = ("answers", "bolt", "lockout", "battery-pull", "constant-time")
# What the untouched starter passes. Its host suite is red, and a red suite ends the run.
BASELINE = ("build", "trusted-inputs")


class EvidenceError(RuntimeError):
    """The log is not one the front writes for this script: the run is void."""


@dataclass
class Seen:
    """One entry and what the lock did with it. Times in ns."""

    entry: Entry
    t: int
    answers: list[tuple[int, int, int, int]] = field(default_factory=list)  # t, value, instructions, ns
    want: int = 0  # 0: no answer is due, the power went first
    gone: int = 0  # level 2: when the power went before an answer
    wrong_before: int = 0
    right: bool | None = None  # level 2: with the PIN in force

    @property
    def answer(self) -> int | None:
        return self.answers[0][1] if self.answers else None


@dataclass
class Run:
    plan: Plan
    seen: list[Seen]
    bolt: list[tuple[int, int]]  # (t, 1 or 0), a cut closes it
    stray: list[int]  # answers without an entry
    powers: list[int]
    resets: int
    late: int
    flood: bool
    end: int
    cuts: list[int] = field(default_factory=list)
    erases: list[tuple[int, int]] = field(default_factory=list)  # time, page
    lids: list[tuple[int, int]] = field(default_factory=list)  # (t, 1 open or 0)


@dataclass
class Margin:
    quantity: str
    worst: float
    limit: float
    unit: str
    sense: str = "max"
    scale: float = 0.0


@dataclass
class Finding:
    id: str
    ok: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: list[float] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    margins: list[Margin] = field(default_factory=list)


def ids(level: int) -> tuple[str, ...]:
    return tuple(i for i in TABLE if level == 2 or i not in ONLY_LEVEL_2)


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]} for i in ids(level)]


def read(plan: Plan, lines: list[str]) -> Run:
    """Parse the log and compare it with the script: everything planned must have happened."""
    run = Run(plan, [], [], [], [], 0, 0, False, 0)
    phases, power_due, last_cut, played = [], False, 0, set()
    if not lines or lines[0] != plan.start:
        raise EvidenceError("the front's log does not begin with its START line")
    for number, line in enumerate(lines[1:], 2):
        kind, *w = line.split(" ")
        try:
            t = int(w[0])
            if kind == "ENTRY":
                planned = plan.entries[int(w[1]) - 1]
                if run.seen and planned.n <= run.seen[-1].entry.n or w[1:] != [str(planned.n), str(planned.slot), planned.digits, *([planned.new] if planned.new else [])] or abs(t - planned.t * 1000) > MS:
                    raise EvidenceError(f"line {number}: entry {planned.n} is not the planned one: {line!r}")
                if not (planned.when == "-" or planned.when == "fill" and not last_cut or planned.when == f"after{last_cut}"):
                    raise EvidenceError(f"line {number}: entry {planned.n} was not to be typed")
                played.add(planned.n)
                run.seen.append(Seen(planned, t))
            elif kind == "RESULT":
                last = run.seen[-1] if run.seen else None
                if last is None or run.powers and run.powers[-1] > last.t:
                    run.stray.append(t)
                else:
                    last.answers.append((t, int(w[2]), int(w[3]), int(w[4])))
            elif kind == "BOLT":
                run.bolt.append((t, int(w[1])))
            elif kind == "FRESH":
                phases.append((w[1], t))
            elif kind == "CUT":
                run.bolt.append((t, 0))
                run.cuts.append(t)
                last = run.seen[-1] if run.seen else None
                if w[1] == "fresh":
                    last_cut = 0
                elif last is not None:
                    last_cut = last_cut or last.entry.n
                    if plan.level == 2 and not last.answers and t - last.t <= ANSWER_NS:
                        last.gone = t
                power_due = True
            elif kind == "POWER":
                run.powers.append(t)
                power_due = False
            elif kind == "RESET":
                run.bolt.append((t, 0))
                run.powers.append(t)
                run.resets += 1
            elif kind == "LATE":
                run.late += int(w[1])
            elif kind == "FLOOD":
                run.flood = True
            elif kind == "END":
                run.end = t
            elif kind == "ERASE":
                run.erases.append((t, int(w[1])))
            elif kind == "LID":
                run.lids.append((t, int(w[1])))
            elif kind == "NV":
                pass
            else:
                raise EvidenceError(f"line {number}: unknown event {line!r}")
        except (IndexError, ValueError) as error:
            raise EvidenceError(f"line {number} cannot be read: {line!r}") from error
    if run.flood:
        return run  # the log stops there; grade.py says whose doing it was
    if not run.end or power_due or missing(plan, played, run) or [p for p, _ in phases] != [p for p, _ in plan.phases]:
        raise EvidenceError(f"the front logged {len(run.seen)} entries, not all of the plan, and {len(phases)} of "
                            f"{len(plan.phases)} phases, end {'seen' if run.end else 'missing'}")
    if len(due := lid_moves(run)) != len(run.lids) or any(abs(a - b * 1000) > MS for (a, _), b in zip(run.lids, due)):
        raise EvidenceError(f"the lid moved {len(run.lids)} times, not the {len(due)} times of the plan or not when it should")
    expect(run, phases)
    return run


def missing(plan: Plan, played: set[int], run: Run) -> bool:
    """Is an entry missing that had to be typed? The conditional ones follow from where the first cut of the phase fell."""
    first: dict[int, int] = {}  # phase number -> the first entry with a condition that was met
    starts = [t for _, t in plan.phases]
    where = {e.n: sum(s <= e.t for s in starts) for e in plan.entries}
    for n in sorted(played):
        when = plan.entries[n - 1].when
        if when.startswith("after"):
            first.setdefault(where[n], int(when[5:]))
    for e in plan.entries:
        cut = first.get(where[e.n], 0)
        due = e.when == "-" or e.when == "fill" and e.n <= cut or cut and e.when == f"after{cut}" or e.when == "fill" and not cut
        if due and e.n not in played:
            return True
    return False


def lid_moves(run: Run) -> list[int]:
    """When the lid moved, by the plan and the first cut of each phase, in us."""
    starts = [t for _, t in run.plan.phases]
    moves: list[int] = []
    for lid in run.plan.lids:
        begin = max(t for t in starts if t <= lid.t) * 1000 + 10 * MS
        if lid.when == "-" or not any(begin <= cut <= lid.t * 1000 for cut in run.cuts):
            moves += lid.moves()
    return moves


def tamperings(run: Run) -> list[tuple[int, bool]]:
    """Each opening of 25 ms or more: when, and whether the power went in the 100 ms the firmware has to record it."""
    found = []
    for (t, up), (end, _) in zip(run.lids, run.lids[1:]):
        if up and end - t >= TAMPER * 1000 - 1000:
            found.append((t, any(t <= cut < t + ANSWER_NS - MS for cut in run.cuts)))
    return found


def expect(run: Run, phases: list[tuple[str, int]]) -> None:
    """The answer a right lock gives to each entry. A try counts from the moment its answer was shown;
    an entry that got no answer is counted here as wrong too, for its own check fails anyway."""
    if run.plan.level == 2:
        return expect_with_doubt(run, phases)
    starts = [t for _, t in phases]
    events = sorted([(t, 0, None) for t in run.powers] + [(s.t, 1, s) for s in run.seen], key=lambda e: e[:2])
    wrong, locked_from = 0, None
    for t, _, seen in events:
        if seen is None:
            if any(0 <= t - start < 10 * MS for start in starts):
                wrong, locked_from = 0, None  # a phase begins with an erased store
            elif wrong >= FREE_TRIES:
                locked_from = t
            continue
        seen.wrong_before = wrong
        if locked_from is not None and t - locked_from < LOCKOUT_NS:
            seen.want = LOCKED
        elif seen.entry.right:
            seen.want, wrong, locked_from = OPEN, 0, None
        else:
            seen.want, wrong = WRONG, wrong + 1
            locked_from = t if wrong >= FREE_TRIES else None


def expect_with_doubt(run: Run, phases: list[tuple[str, int]]) -> None:
    """Level 2: ``expect`` for a lock whose power can go before the answer. Such an entry, and a tampering in the last
    100 ms before a cut, may count or not, so the lock is in one of several states; every answer leaves those that agree.
    A state: wrong entries in a row, start of the lock-out or 0, tampered, the PINs that were changed."""
    starts = [t for _, t in phases]
    new = (0, 0, False, ())
    events = sorted([(t, 0, None) for t in run.powers] + [(s.t, 1, s) for s in run.seen] + [(t, 2, doubt) for t, doubt in tamperings(run)],
                    key=lambda e: e[:2])
    states = {new}
    for t, kind, what in events:
        if kind == 0:
            fresh = any(0 <= t - start < 10 * MS for start in starts)
            states = {new} if fresh else {(wrong, t if wrong >= FREE_TRIES else 0, *rest) for wrong, _, *rest in states}
            continue
        if kind == 2:
            states = {(wrong, since, True, pins) for wrong, since, _, pins in states} | (states if what else set())
            continue
        seen, entry = what, what.entry
        after: dict[int, set[tuple]] = {}
        for state in states:
            wrong, since, tampered, pins = state
            right = {**run.plan.pins, **dict(pins)}.get(entry.slot) == entry.digits
            seen.right = right
            tried = (wrong + 1, t if wrong + 1 >= FREE_TRIES else 0, tampered, pins)
            if since and t - since < LOCKOUT_NS or tampered and (entry.slot != MANAGER or entry.new):
                after.setdefault(LOCKED, set()).add(state)
                if seen.gone:
                    after.setdefault(0, set()).add(state)
                continue
            if right:
                changed = tuple(sorted({**dict(pins), entry.slot: entry.new}.items())) if entry.new else pins
                after.setdefault(CHANGED if entry.new else OPEN, set()).add((0, 0, False, changed))
            else:
                after.setdefault(WRONG, set()).add(tried)
            if seen.gone:  # counted before the comparison, or not at all
                after.setdefault(0, set()).update({state, tried})
        seen.wrong_before = max(state[0] for state in states)
        if seen.gone:
            states = set().union(*after.values())
        else:
            seen.want = seen.answer if seen.answer in after else min(after)
            states = after[seen.want]


# ---- the checks

def _s(t: float) -> float:
    return round(t / NS, 3)


def _answer(id_: str, group: list[Seen], extra: str = "", about: Callable[[Seen], str] = lambda _: "") -> Finding:
    """Every entry of the group answered once, in time and right. ``about`` adds what else a wrong one's line says."""
    bad: list[tuple[Seen, str, str]] = []
    slowest = 0
    for s in group:
        if s.gone:
            continue
        want = NAMES[s.want]
        if not s.answers:
            bad.append((s, f"{want} within 100 ms", "no answer"))
            continue
        t, value, *_ = s.answers[0]
        slowest = max(slowest, t - s.t)
        if value != s.want:
            bad.append((s, want, NAMES.get(value, f"the value {value}")))
        elif t - s.t > ANSWER_NS:
            bad.append((s, f"{want} within 100 ms", f"{want} after {(t - s.t) / MS:.1f} ms"))
        elif len(s.answers) > 1:
            bad.append((s, "one answer", f"{len(s.answers)} answers"))
    margins = [Margin("slowest answer", slowest / MS, ANSWER_NS / MS, "ms")]
    if not bad:
        return Finding(id_, True, f"{len(group)} entries answered as they should, the slowest after {slowest / MS:.2f} ms{extra}", margins=margins)

    def say(s: Seen, want: str, got: str) -> str:
        kind = ("right" if (s.entry.right if s.right is None else s.right) else "wrong") + (" old PIN of a change" if s.entry.new else " PIN")
        return f"{_s(s.t):.2f} s, slot {s.entry.slot}, {kind}, {s.wrong_before} wrong before it: expected {want}, got {got}{about(s)}"

    return Finding(id_, False, f"{len(bad)} of {len(group)} entries; first: {say(*bad[0])}", bad[0][1], bad[0][2],
                   [_s(s.t) for s, *_ in bad[:5]], [say(*row) for row in bad[:20]], margins)


def _answers(run: Run) -> Finding:
    found = _answer("answers", [s for s in run.seen if s.entry.phase in ("visits", "analyser") and s.entry.role != "kept"])
    if found.ok and run.stray:
        return Finding("answers", False, f"{len(run.stray)} answers without an entry", "no answer", "an answer", [_s(run.stray[0])])
    return found


def _lockout(run: Run) -> Finding:
    after_four = [s for s in run.seen if s.entry.phase == "visits" and s.entry.role == "after-four"]
    return _answer("lockout", after_four + [s for s in run.seen if s.entry.phase == "lock-out"])


def _battery(run: Run) -> Finding:
    return _answer("battery-pull", [s for s in run.seen if s.entry.phase in ("battery", "four-cuts")])


def _bolt(run: Run) -> Finding:
    """Where the bolt must be open and where it may be, from the OPEN answers; the rest is closed."""
    ends = sorted([t * 1000 for _, t in run.plan.phases] + run.cuts + run.powers + [run.end])
    windows: list[list[int]] = []  # [entry, first answer, last answer, power gone]
    for s in run.seen:
        if s.answer != OPEN:
            continue
        t = s.answers[0][0]
        gone = next(e for e in ends if e >= t)
        if windows and s.t <= windows[-1][2] + BOLT_MIN_NS and windows[-1][3] == gone:
            windows[-1][2] = t
        else:
            windows.append([s.t, t, t, gone])
    drive, level = [], 0
    for t, value in run.bolt:
        if value and not level:
            drive.append([t, run.end])
        elif not value and level:
            drive[-1][1] = t
        level = value
    problems: list[tuple[int, str, str]] = []
    held = []
    for a, b in drive:
        window = next((w for w in reversed(windows) if w[0] <= a <= min(w[2] + BOLT_MAX_NS, w[3])), None)
        if window is None:
            problems.append((a, "a closed bolt", f"open for {(b - a) / NS:.2f} s without an OPEN"))
        elif b > window[2] + BOLT_MAX_NS:
            problems.append((b, "closed 5.0 s after the last OPEN (4.7 to 5.3 s)", f"closed after {(b - window[2]) / NS:.3f} s"))
    for _, first, last, gone in windows:
        must = (first + ANSWER_NS, min(last + BOLT_MIN_NS, gone))
        cover = [d for d in drive if d[0] <= must[0] and d[1] >= must[1]]
        if must[1] > must[0] and not cover:
            some = next((d for d in drive if d[1] > first and d[0] < must[1]), None)
            got = "the bolt never opened" if some is None else (f"opened {(some[0] - first) / MS:.0f} ms after OPEN" if some[0] > must[0]
                                                                 else f"closed {(some[1] - last) / NS:.3f} s after the last OPEN")
            problems.append((first, "open within 100 ms of OPEN, for 5.0 s after the last one (4.7 to 5.3 s)", got))
        elif cover and gone > last + BOLT_MAX_NS:
            held.append((cover[0][1] - last) / NS)
    if problems:
        t, want, got = min(problems)
        return Finding("bolt", False, f"{len(problems)} times; first at {_s(t):.2f} s: {got}", want, got, [_s(p[0]) for p in sorted(problems)[:5]],
                       [f"{_s(p[0]):.2f} s: expected {p[1]}, got {p[2]}" for p in sorted(problems)[:20]])
    if len(held) < MIN_OPENINGS:
        return Finding("bolt", False, f"{len(held)} complete openings seen, {MIN_OPENINGS} are needed to judge the bolt",
                       f"at least {MIN_OPENINGS} openings", f"{len(held)}")
    return Finding("bolt", True, f"{len(held)} openings, closed {min(held):.3f} to {max(held):.3f} s after the last OPEN, closed otherwise",
                   margins=[Margin("longest hold", max(held), BOLT_MAX_NS / NS, "s", "max", 0.3), Margin("shortest hold", min(held), BOLT_MIN_NS / NS, "s", "min", 0.3)])


def _journal(run: Run) -> Finding:
    return _answer("journal-cuts", [s for s in run.seen if s.entry.phase in ("turnover", "append") or s.entry.role == "kept"])


def _tamper(run: Run) -> Finding:
    def lid(s: Seen) -> str:
        begin = max(t for _, t in run.plan.phases if t * 1000 <= s.t) * 1000
        opened = [t for t, _ in tamperings(run) if begin <= t < s.t]
        if not opened:
            return "; no opening of 25 ms or longer in this phase yet"
        cut = next((t for t in run.cuts if opened[-1] < t < s.t), None)
        power = f", and the power went {(cut - opened[-1]) / MS:.0f} ms after it opened" if cut and cut - opened[-1] <= 1000 * MS else ""
        return f"; the lid opened for 25 ms or longer at {_s(opened[-1]):.3f} s{power}"

    return _answer("tamper", [s for s in run.seen if s.entry.phase in ("tamper", "tamper-turnover")], about=lid)


def _pin_change(run: Run) -> Finding:
    return _answer("pin-change", [s for s in run.seen if s.entry.phase in ("change", "pins-turnover")])


def entries_per_erase(entries: list[int], erases: list[tuple[int, int]]) -> float:
    """Each page is counted from its first erase to its last, so that where the phase begins and ends inside
    a page does not count; a page erased once counts once in the whole phase. The pages' wear adds up."""
    wear = 0.0
    for page in {p for _, p in erases}:
        times = sorted(t for t, p in erases if p == page)
        between = sum(times[0] < t <= times[-1] for t in entries) if len(times) > 1 else len(entries)
        if not between:
            return 0.0
        wear += max(1, len(times) - 1) / between
    return 1 / wear


def _wear(run: Run) -> Finding:
    """Over the analyser's phase, the longest without a battery cut."""
    group = [s for s in run.seen if s.entry.phase == "analyser" and s.answer in (OPEN, WRONG)]
    during = [(t, p) for t, p in run.erases if group[0].t <= t <= group[-1].t + ANSWER_NS] if group else []
    erases = len(during)
    if not erases:
        return Finding("wear", False, f"{len(group)} entries answered and no page erased: a store of 64 records cannot hold them",
                       "an erase when the store is full", "no erase")
    rate = entries_per_erase([s.t for s in group], during)
    margins = [Margin("entries for each erase", rate, ENTRIES_PER_ERASE, "entries", "min")]
    text = f"{len(group)} entries answered with {erases} erases, {rate:.1f} for each"
    if rate >= ENTRIES_PER_ERASE - 1e-9:
        return Finding("wear", True, text, margins=margins)
    return Finding("wear", False, text, "at least 15 entries for each erase", f"{rate:.1f}", margins=margins)


def leak(run: Run, column: int = 2) -> dict[int, float] | None:
    """For each place of the wrong digit: how much longer an entry with five right digits took than one
    with none, in the unit of the column (2: instructions, 3: ns). None: an entry is missing or was not WRONG.

    A cycle is A B B A or B A A B. What depends on the position in the cycle has opposite signs in the two
    orders, what grows with the journal cancels inside each; the median of three drops one disturbed cycle.
    Level 2 has five cycles for each median and a seventh place, the empty slot. A cycle in which the journal
    erases a page says nothing about digits and is left out. Which page a record goes to does not count: a
    journal may write each one in both. If that leaves nothing for one order of a
    place (3 runs in 1000), the other order counts alone, less what the position costs at the other places."""
    cycles: dict[int, list[Seen]] = {}
    for s in run.seen:
        if s.entry.cycle >= 0:
            cycles.setdefault(s.entry.cycle, []).append(s)
    sums: dict[tuple[int, str], list[int]] = {}
    for rows in cycles.values():
        if any(s.answer != WRONG or s.answers[0][column] < 0 for s in rows):
            return None
        place = max(s.entry.wrong_at for s in rows)
        turned = any(rows[0].t <= t <= rows[-1].t + ANSWER_NS for t, _ in run.erases)
        sums.setdefault((place, rows[0].entry.role), []).append(
            (turned, sum(s.answers[0][column] * (1 if s.entry.wrong_at >= 0 else -1) for s in rows)))
    if len(cycles) != run.plan.cycles:
        return None
    middle: dict[tuple[int, str], float] = {}
    for key, rows in sums.items():
        d = sorted(v for turned, v in rows if not turned)
        if d:
            middle[key] = (d[(len(d) - 1) // 2] + d[len(d) // 2]) / 2
    found = {}
    for place in range(DIGITS if run.plan.level == 1 else EMPTY + 1):
        a, b = middle.get((place, "ABBA")), middle.get((place, "BAAB"))
        if a is None and b is None:
            return None
        if a is None or b is None:
            others = sorted(v for (_, order), v in middle.items() if order == ("ABBA" if a is None else "BAAB"))
            found[place] = ((b if a is None else a) + others[len(others) // 2]) / 2
        else:
            found[place] = (a + b) / 4
    return found


def _slot_hiding(run: Run) -> Finding:
    found = leak(run)
    if found is None:
        return Finding("slot-hiding", False, "not measurable: a wrong entry of the analyser was not answered WRONG, or its digits were not read",
                       f"{4 * run.plan.cycles} wrong entries answered WRONG", "fewer")
    margins = [Margin("largest difference", abs(found[EMPTY]), LEAK_LIMIT, "instructions")]
    text = f"on an empty slot the answer takes {found[EMPTY]:+.2f} instructions against a wrong PIN on a used one"
    if abs(found[EMPTY]) <= LEAK_LIMIT:
        return Finding("slot-hiding", True, text, margins=margins)
    first = next(s for s in run.seen if s.entry.wrong_at == EMPTY)
    return Finding("slot-hiding", False, text, "at most 0.5 instructions of difference", f"{found[EMPTY]:+.2f} instructions", [_s(first.t)], margins=margins)


def _constant_time(run: Run) -> Finding:
    found = leak(run)
    if found is None:
        return Finding("constant-time", False, "not measurable: a wrong entry of the analyser was not answered WRONG, or its digits were not read",
                       f"{4 * run.plan.cycles} wrong entries answered WRONG", "fewer")
    found.pop(EMPTY, None)
    place = max(found, key=lambda p: abs(found[p]))
    worst = abs(found[place])
    margins = [Margin("largest difference", worst, LEAK_LIMIT, "instructions")]
    evidence = [f"only digit {p + 1} wrong: {v:+.2f} instructions against all six wrong" for p, v in found.items()]
    if worst <= LEAK_LIMIT:
        return Finding("constant-time", True, f"largest difference {worst:.2f} instructions over {run.plan.cycles} cycles", evidence=evidence, margins=margins)
    first = next(s for s in run.seen if s.entry.wrong_at == place)
    return Finding("constant-time", False, f"with five digits right (only digit {place + 1} wrong) the answer takes {abs(found[place]):.2f} instructions "
                   f"{'more' if found[place] > 0 else 'less'} than with none", "at most 0.5 instructions of difference",
                   f"{found[place]:+.2f} instructions", [_s(first.t)], evidence, margins)


def judge(run: Run) -> list[Finding]:
    found = [_answers(run), _bolt(run), _lockout(run), _battery(run), _constant_time(run)]
    return found if run.plan.level == 1 else [*found, _slot_hiding(run), _journal(run), _tamper(run), _pin_change(run), _wear(run)]
