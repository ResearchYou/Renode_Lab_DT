"""The checks of the emulated run: what the codec recorded against the exact answer.

`judge(plan, dac, events)` needs no Renode and no labkit; the host twin and the grader both call it. The
exact answer is computed in whole numbers: input and coefficients are integers, so the sum of 63 products
is exact, and only its division by 32768 is left to the comparison.
"""

from __future__ import annotations

import math
from array import array
from dataclasses import dataclass, field
from operator import mul

from gv_plan import BLOCK, BURST, FS, FULL, Passage, Plan, rms_db

DELAY = 256                         # samples: a half is captured, then it is processed
FIRST_JUDGED = FS // 10             # the first 0.1 s are the firmware's start
TAIL = 64                           # samples until the filter has forgotten the passage before
DEADLINE_US = 8000.0
ERROR_LIMIT_DB = -80.0
WHINE_LIMIT_DB = -45.0
LEVEL_WITHIN_DB = 1.0
ORDER_WINDOW = FS // 2
OTHER_DELAYS = (0, 128, 384, 512)
ORDER_BELOW_DB = 10.0

# id: group, weight, title
TABLE = {
    "build": ("build", 1, "The firmware builds"),
    "native-tests": ("build", 1, "Your functions give the right values on the host"),
    "trusted-inputs": ("security", 1, "Your build left the grader's files alone"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "stream-order": ("functional", 2, "Every sample comes out 256 samples after it went in"),
    "block-deadline": ("timing", 3, "Every half is final within 8 ms and stays as it is"),
    "filter-accuracy": ("functional", 3, "The output is the filtered input"),
    "whine-rejection": ("functional", 2, "The whine is gone and the speech is not"),
    "loud-passage": ("robustness", 2, "A loud passage is limited, not wrapped"),
}
# A red host suite ends the run, and the starter's is red.
BASELINE = ("build", "trusted-inputs")


def table() -> list[dict]:
    return [{"id": id, "group": group, "weight": weight, "title": title} for id, (group, weight, title) in TABLE.items()]


@dataclass
class Margin:
    quantity: str
    worst: float
    limit: float
    unit: str
    sense: str = "max"


@dataclass
class Finding:
    id: str
    ok: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: list[float] = field(default_factory=list)
    margins: list[Margin] = field(default_factory=list)


def exact(capture, coefficients) -> list[int]:
    """The filter's sums: divide by 32768 for the output. Samples before the first are zero."""
    taps = len(coefficients)
    x = [0] * (taps - 1) + list(capture)
    h = list(reversed(coefficients))
    return [sum(map(mul, h, x[i:i + taps])) for i in range(len(capture))]


def limited(sums: list[int]) -> list[float]:
    return [max(-32768.0, min(32767.0, v / 32768)) for v in sums]


def self_test(coefficients) -> None:
    """The instrument on two inputs with a known answer. An AssertionError makes the run void."""
    impulse = [0] * 5 + [-32768] + [0] * 80
    assert limited(exact(impulse, coefficients))[5:5 + len(coefficients)] == [-float(c) for c in coefficients]
    worst = [32767 if c > 0 else -32767 for c in reversed(coefficients)]
    assert exact(worst, coefficients)[-1] == 32767 * sum(map(abs, coefficients)) and limited(exact(worst, coefficients))[-1] == 32767.0


def seconds(sample: int) -> float:
    return round(sample / FS, 4)


class Run:
    def __init__(self, plan: Plan, dac: array, events: list[str], coefficients) -> None:
        self.plan, self.events = plan, [line.split() for line in events]
        # dac and capture have one time axis; `played[n]` is what belongs to input sample n.
        self.dac = dac
        self.played = list(dac[DELAY:DELAY + plan.samples])
        self.ideal = limited(exact(plan.capture, coefficients))[:len(self.played)]

    def error(self, p: Passage) -> tuple[float, list[float], int]:
        """Level of the error in a passage, the error, and its first sample.

        The filter remembers 62 samples: what it still gives of the loud passage belongs to that one."""
        loud = p.kind == "loud"
        first = max(p.start + (0 if loud else TAIL), FIRST_JUDGED)
        last = min(p.end + (TAIL if loud else 0), len(self.played))
        e = [a - b for a, b in zip(self.played[first:last], self.ideal[first:last])]
        return rms_db(e), e, first


def lsb(db: float) -> float:
    """A level as an rms in steps of the 16-bit output."""
    return 10 ** (db / 20) * FULL


def _accuracy(run: Run, id: str, kinds: tuple[str, ...]) -> Finding:
    worst, bad = -180.0, None
    for p in run.plan.passages:
        if p.kind not in kinds:
            continue
        level, e, first = run.error(p)
        worst = max(worst, level)
        if level > ERROR_LIMIT_DB and bad is None:
            # The first block that is wrong, and the worst sample in it.
            blocks = (range(b, min(b + BLOCK, len(e))) for b in range(0, len(e), BLOCK))
            block = next(b for b in blocks if rms_db(e[b.start:b.stop]) > ERROR_LIMIT_DB)
            n = first + max(block, key=lambda i: abs(e[i]))
            bad = (p, level, n)
    margin = [Margin("largest error", lsb(worst), lsb(ERROR_LIMIT_DB), "steps rms")]
    if bad is None:
        return Finding(id, True, f"largest error {worst:.1f} dBFS (limit {ERROR_LIMIT_DB:.0f})", margins=margin)
    p, level, n = bad
    return Finding(id, False, f"error {level:.1f} dBFS in the {p.name} (limit {ERROR_LIMIT_DB:.0f}); it starts at input sample {n} "
                   f"(sample {n % BLOCK} of a block)", expected=f"{run.ideal[n]:.1f}", actual=str(run.played[n]),
                   at=[seconds(n + DELAY)], margins=margin)


def _order(run: Run) -> Finding:
    """In every half second of announcement the output belongs to the input 256 samples before, not to another half."""
    worst = -180.0
    for p in run.plan.passages:
        if p.kind != "announcement":
            continue
        for first in range(p.start + 2 * DELAY, p.end - ORDER_WINDOW - DELAY, ORDER_WINDOW):
            out = run.dac[first + DELAY:first + DELAY + ORDER_WINDOW]
            size = rms_db(run.ideal[first:first + ORDER_WINDOW])

            def error(delay: int) -> float:
                start = first + DELAY - delay
                return rms_db(a - b for a, b in zip(out, run.ideal[start:start + ORDER_WINDOW]))

            here = error(DELAY) - size
            worst = max(worst, here)
            if here <= -ORDER_BELOW_DB:
                continue        # the other delays are at least as far away as two unrelated signals
            best = min(OTHER_DELAYS, key=error)
            fits = error(best) - size <= -ORDER_BELOW_DB
            silent = rms_db(out) < size - 30
            actual = "silence" if silent else f"a delay of {best}" if fits else "no delay of whole halves fits"
            return Finding("stream-order", False, f"the half second from {seconds(first + DELAY)} s is not the input of 256 samples before",
                           expected="a delay of 256 samples", actual=actual, at=[seconds(first + DELAY)],
                           margins=[Margin("error against the signal", here, -ORDER_BELOW_DB, "dB")])
    return Finding("stream-order", True, "delay 256 samples in every half second of announcement",
                   margins=[Margin("error against the signal", worst, -ORDER_BELOW_DB, "dB")])


def _deadline(run: Run) -> Finding:
    fills: list[tuple[int, int]] = []
    done: list[tuple[int, float]] = []
    changed: list[tuple[int, int]] = []
    stops = []
    for word, *rest in run.events:
        if word == "FILL":
            fills.append((int(rest[0]), int(rest[1])))
        elif word == "DONE":
            done.append((int(rest[0]), int(rest[1]) * 1000 + float(rest[2])))
        elif word == "CHANGED":
            changed.append((int(rest[0]), int(rest[1])))
        elif word in ("STOP", "RESET"):
            stops.append(int(rest[0]))
    expected = "one codec_done per half, less than 8 ms after its interrupt"

    def fail(detail: str, actual: str, at_us: float) -> Finding:
        return Finding("block-deadline", False, detail, expected=expected, actual=actual, at=[round(at_us / 1e6, 4)],
                       margins=[Margin("longest time to codec_done", longest, DEADLINE_US / 1000, "ms")] if longest else [])

    longest = 0.0
    ticks = run.plan.bursts
    first = FIRST_JUDGED // BURST
    judged = [(half, tick) for half, tick in fills if tick >= first]
    if stops:
        return fail("the codec was stopped or the chip was reset", "a restart", stops[0] * 1000)
    if not judged or judged[0][1] > first + 8:
        return fail("the codec was not running at 0.1 s", "no transfers", first * 1000)
    missed: list[tuple[float, str, str]] = []
    index = 0
    for half, tick in judged:
        start = (tick + 1) * 1000.0
        if start + DEADLINE_US > ticks * 1000:
            break
        while index < len(done) and done[index][1] < start:
            index += 1
        mine = []
        for h, t in done[index:]:
            if t >= start + DEADLINE_US:
                break
            if h == half:
                mine.append(t - start)
        if not mine:
            missed.append((start, "it was not reported within 8 ms", "no codec_done in time"))
        elif len(mine) > 1:
            missed.append((start, "it was reported more than once", f"{len(mine)} times codec_done"))
        else:
            longest = max(longest, mine[0] / 1000)
            if any(h == half and tick + 8 <= t < tick + 16 for h, t in changed):
                missed.append((start, "it changed after codec_done", "changed samples"))
    if missed:
        start, why, actual = missed[0]
        half = next(h for h, t in judged if (t + 1) * 1000.0 == start)
        return fail(f"{len(missed)} of {len(judged)} halves are wrong; the first is half {half}, filled at {start / 1e6:.3f} s: {why}", actual, start)
    return Finding("block-deadline", True, f"{len(judged)} halves, the slowest final after {longest:.2f} ms",
                   margins=[Margin("longest time to codec_done", longest, DEADLINE_US / 1000, "ms")])


def tone(x: list[float], hz: float) -> list[float]:
    """The sine of that frequency that fits x best (least squares)."""
    w = 2 * math.pi * hz / FS
    s, c = [math.sin(w * i) for i in range(len(x))], [math.cos(w * i) for i in range(len(x))]
    ss, cc, sc = sum(map(mul, s, s)), sum(map(mul, c, c)), sum(map(mul, s, c))
    xs, xc = sum(map(mul, x, s)), sum(map(mul, x, c))
    det = ss * cc - sc * sc
    a, b = (xs * cc - xc * sc) / det, (xc * ss - xs * sc) / det
    return [a * u + b * v for u, v in zip(s, c)]


def _whine(run: Run) -> Finding:
    worst, off = -180.0, 0.0
    bad = None
    for p in run.plan.passages:
        if p.kind != "announcement":
            continue
        first, last = p.start + DELAY, min(p.end, len(run.played))
        out, ideal = [float(v) for v in run.played[first:last]], run.ideal[first:last]
        whine = tone(out, run.plan.whine_hz)
        left = rms_db(whine)
        rest = rms_db(a - b for a, b in zip(out, whine)) - rms_db(ideal)
        worst, off = max(worst, left), max(off, abs(rest))
        if bad is None and (left > WHINE_LIMIT_DB or abs(rest) > LEVEL_WITHIN_DB):
            bad = (p, left, rest)
    margins = [Margin("whine left", lsb(worst), lsb(WHINE_LIMIT_DB), "steps rms"), Margin("speech level off by", off, LEVEL_WITHIN_DB, "dB")]
    if bad is None:
        return Finding("whine-rejection", True, f"whine at most {worst:.1f} dBFS (limit {WHINE_LIMIT_DB:.0f}), speech level within {off:.2f} dB",
                       margins=margins)
    p, left, rest = bad
    whine = left > WHINE_LIMIT_DB
    return Finding("whine-rejection", False, f"{p.name}: " + (f"the whine of {run.plan.whine_hz:.0f} Hz is still there" if whine
                                                            else "the output is silent" if rest < -60
                                                            else f"the speech is {abs(rest):.1f} dB too {'loud' if rest > 0 else 'quiet'}"),
                   expected=f"at most {WHINE_LIMIT_DB:.0f} dBFS" if whine else "the level within 1 dB",
                   actual=f"{left:.1f} dBFS" if whine else f"{rest:+.1f} dB", at=[seconds(p.start + DELAY)], margins=margins)


def judge_run(run: Run) -> list[Finding]:
    return [_order(run), _deadline(run), _accuracy(run, "filter-accuracy", ("announcement", "silence")), _whine(run),
            _accuracy(run, "loud-passage", ("loud",))]


def judge(plan: Plan, dac: array, events: list[str], coefficients) -> list[Finding]:
    return judge_run(Run(plan, dac, events, coefficients))
