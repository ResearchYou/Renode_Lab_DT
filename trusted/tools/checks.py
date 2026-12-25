"""The verdict, from the front's log alone.

``read`` turns the log into entries with their answers; ``judge`` gives one Finding for each check of
the emulated run. What a right lock answers is computed here from the script and from the moments the
power really came back; nothing the firmware prints is read.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from vault_plan import CYCLES, DIGITS, Entry, Plan  # noqa: E402

NS = 1e9
MS = 1_000_000  # ns
OPEN, WRONG, LOCKED = 1, 2, 3
NAMES = {OPEN: "OPEN", WRONG: "WRONG", LOCKED: "LOCKED"}

# The numbers of the statement, section 5.
FREE_TRIES = 5
ANSWER_NS = 100 * MS
LOCKOUT_NS = 30_000 * MS
BOLT_MIN_NS, BOLT_MAX_NS = 4_700 * MS, 5_300 * MS
LEAK_LIMIT = 0.5  # instructions
MIN_OPENINGS = 3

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
}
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
    want: int = 0
    wrong_before: int = 0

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


def table() -> list[dict]:
    return [{"id": i, "title": title, "group": group, "weight": weight} for i, (group, weight, title) in TABLE.items()]


def read(plan: Plan, lines: list[str]) -> Run:
    """Parse the log and compare it with the script: everything planned must have happened."""
    run = Run(plan, [], [], [], [], 0, 0, False, 0)
    phases, power_due = [], False
    if not lines or lines[0] != f"START {len(plan.entries) + len(plan.phases) + 1}":
        raise EvidenceError("the front's log does not begin with its START line")
    for number, line in enumerate(lines[1:], 2):
        kind, *w = line.split(" ")
        try:
            t = int(w[0])
            if kind == "ENTRY":
                planned = plan.entries[len(run.seen)]
                if (int(w[1]), int(w[2]), w[3]) != (planned.n, planned.slot, planned.digits) or abs(t - planned.t * 1000) > MS:
                    raise EvidenceError(f"line {number}: entry {planned.n} is not the planned one: {line!r}")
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
            elif kind not in ("NV", "ERASE"):
                raise EvidenceError(f"line {number}: unknown event {line!r}")
        except (IndexError, ValueError) as error:
            raise EvidenceError(f"line {number} cannot be read: {line!r}") from error
    if run.flood:
        return run  # the log stops there; grade.py says whose doing it was
    if not run.end or power_due or len(run.seen) != len(plan.entries) or [p for p, _ in phases] != [p for p, _ in plan.phases]:
        raise EvidenceError(f"the front logged {len(run.seen)} of {len(plan.entries)} entries and {len(phases)} of "
                            f"{len(plan.phases)} phases, end {'seen' if run.end else 'missing'}")
    expect(run, phases)
    return run


def expect(run: Run, phases: list[tuple[str, int]]) -> None:
    """The answer a right lock gives to each entry. A try counts from the moment its answer was shown;
    an entry that got no answer is counted here as wrong too, for its own check fails anyway."""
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


# ---- the checks

def _s(t: float) -> float:
    return round(t / NS, 3)


def _answer(id_: str, group: list[Seen], extra: str = "") -> Finding:
    """Every entry of the group answered once, in time and right."""
    bad: list[tuple[Seen, str, str]] = []
    slowest = 0
    for s in group:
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
        kind = "right PIN" if s.entry.right else "wrong PIN"
        return f"{_s(s.t):.2f} s, slot {s.entry.slot}, {kind}, {s.wrong_before} wrong before it: expected {want}, got {got}"

    return Finding(id_, False, f"{len(bad)} of {len(group)} entries; first: {say(*bad[0])}", bad[0][1], bad[0][2],
                   [_s(s.t) for s, *_ in bad[:5]], [say(*row) for row in bad[:20]], margins)


def _answers(run: Run) -> Finding:
    found = _answer("answers", [s for s in run.seen if s.entry.phase in ("visits", "analyser")])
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
    ends = sorted([t * 1000 for _, t in run.plan.phases] + run.powers + [run.end])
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


def leak(run: Run, column: int = 2) -> dict[int, float] | None:
    """For each place of the wrong digit: how much longer an entry with five right digits took than one
    with none, in the unit of the column (2: instructions, 3: ns). None: an entry is missing or was not WRONG.

    A cycle is A B B A or B A A B. What depends on the position in the cycle has opposite signs in the two
    orders, what grows with the journal cancels inside each; the median of three drops one disturbed cycle."""
    cycles: dict[int, list[Seen]] = {}
    for s in run.seen:
        if s.entry.cycle >= 0:
            cycles.setdefault(s.entry.cycle, []).append(s)
    sums: dict[tuple[int, str], list[int]] = {}
    for rows in cycles.values():
        if any(s.answer != WRONG or s.answers[0][column] < 0 for s in rows):
            return None
        place = max(s.entry.wrong_at for s in rows)
        sums.setdefault((place, rows[0].entry.role), []).append(
            sum(s.answers[0][column] * (1 if s.entry.wrong_at >= 0 else -1) for s in rows))
    if len(cycles) != CYCLES:
        return None
    middle = {key: sorted(d)[len(d) // 2] for key, d in sums.items()}
    return {place: (middle[place, "ABBA"] + middle[place, "BAAB"]) / 4 for place in range(DIGITS)}


def _constant_time(run: Run) -> Finding:
    found = leak(run)
    if found is None:
        return Finding("constant-time", False, "not measurable: a wrong entry of the analyser was not answered WRONG, or its digits were not read",
                       f"{4 * CYCLES} wrong entries answered WRONG", "fewer")
    place = max(found, key=lambda p: abs(found[p]))
    worst = abs(found[place])
    margins = [Margin("largest difference", worst, LEAK_LIMIT, "instructions")]
    evidence = [f"only digit {p + 1} wrong: {v:+.2f} instructions against all six wrong" for p, v in found.items()]
    if worst <= LEAK_LIMIT:
        return Finding("constant-time", True, f"largest difference {worst:.2f} instructions over {CYCLES} cycles", evidence=evidence, margins=margins)
    first = next(s for s in run.seen if s.entry.wrong_at == place)
    return Finding("constant-time", False, f"with five digits right (only digit {place + 1} wrong) the answer takes {abs(found[place]):.2f} instructions "
                   f"{'more' if found[place] > 0 else 'less'} than with none", "at most 0.5 instructions of difference",
                   f"{found[place]:+.2f} instructions", [_s(first.t)], evidence, margins)


def judge(run: Run) -> list[Finding]:
    return [_answers(run), _bolt(run), _lockout(run), _battery(run), _constant_time(run)]
