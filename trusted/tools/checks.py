"""The checks of the emulated run: what the codec recorded against the exact answer.

`judge(plan, dac, events)` needs no Renode and no labkit; the host twin and the grader both call it. The
exact answer starts in whole numbers: input and coefficients are integers, so the sum of 63 products is
exact. The notches and the gain follow in double precision.
"""

from __future__ import annotations

import math
import re
from array import array
from dataclasses import dataclass, field
from operator import mul
from pathlib import Path

from gv_plan import BLOCK, BURST, FS, FULL, UNITY, Passage, Plan, rms_db

DELAY = 256                         # samples: a half is captured, then it is processed
FIRST_JUDGED = FS // 10             # the first 0.1 s are the firmware's start
SETTLE = 5120                       # samples until the notches have forgotten the passage before: 320 ms
AFTER_LOSS = 4000                   # 250 ms
MUTED = 15 * BURST                  # samples played after a loss before new sound can come
DEADLINE_US = 8000.0
ERROR_LIMIT_DB = -80.0
WHINE_LIMIT_DB = HUM_LIMIT_DB = -45.0
RAMP_LIMIT_DB = -55.0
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
    "hum-rejection": ("functional", 3, "The hum is gone and the speech is not"),
    "idle-noise": ("functional", 2, "Silence stays silent"),
    "loud-passage": ("robustness", 2, "A loud passage is limited, not wrapped"),
}
TABLE_2 = TABLE | {
    "gain-ramp": ("functional", 2, "A new gain comes without a click"),
    "clock-loss": ("robustness", 3, "After a power cut no scrap of an old message"),
}
# The notches of a level, as the statement gives them: Hz.
NOTCHES = {1: (50,), 2: (50, 150, 250)}
# A red host suite ends the run, and the starter's is red.
BASELINE = ("build", "trusted-inputs")


def checks_of(level: int) -> dict[str, tuple[str, int, str]]:
    return TABLE if level == 1 else TABLE_2


def table(level: int) -> list[dict]:
    return [{"id": id, "group": group, "weight": weight, "title": title} for id, (group, weight, title) in checks_of(level).items()]


def notch_coefficients(header: Path = Path(__file__).resolve().parents[1] / "given_l2/include/gara_audio.h") -> dict[int, tuple[float, float, float]]:
    """{Hz: (b0, b1, a2)} from the grader's copy of the given header, the only place where they are written down."""
    found = {(int(hz), name): float(value) for hz, name, value in
             re.findall(r"#define NOTCH_(\d+)_(B0|B1|A2) \(?(-?[\d.]+)", header.read_text(encoding="utf-8"))}
    return {hz: (found[hz, "B0"], found[hz, "B1"], found[hz, "A2"]) for hz in NOTCHES[2]}


NOTCH = notch_coefficients()


def notched(x: list[float], level: int, state: dict | None = None) -> list[float]:
    """The notches of the level, one after the other. `state` keeps their past from call to call."""
    state = {} if state is None else state
    for hz in NOTCHES[level]:
        b0, b1, a2 = NOTCH[hz]
        s1, s2 = state.get(hz, (0.0, 0.0))
        out = []
        for v in x:
            y = b0 * v + s1
            s1 = b1 * (v - y) + s2
            s2 = b0 * v - a2 * y
            out.append(y)
        state[hz] = s1, s2
        x = out
    return x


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


def limited(values: list[float]) -> list[float]:
    return [max(-32768.0, min(32767.0, v)) for v in values]


def self_test(coefficients) -> None:
    """The instrument on two inputs with a known answer. An AssertionError makes the run void."""
    impulse = [0] * 5 + [-32768] + [0] * 80
    assert exact(impulse, coefficients)[5:5 + len(coefficients)] == [-32768 * c for c in coefficients]
    assert limited([40000.0, -40000.0, 1.5]) == [32767.0, -32768.0, 1.5]
    # At its frequency a notch leaves nothing; a constant passes.
    for hz in NOTCHES[2]:
        n = 4 * FS // 10
        left = notched([1000.0 + 10000 * math.sin(2 * math.pi * hz * i / FS) for i in range(n)], 2)[-FS // 50:]
        assert max(abs(v - 1000) for v in left) < 1.0, hz


def seconds(sample: int) -> float:
    return round(sample / FS, 4)


class Run:
    def __init__(self, plan: Plan, dac: array, events: list[str], coefficients) -> None:
        self.plan, self.events = plan, [line.split() for line in events]
        # dac and capture have one time axis; `played[n]` is what belongs to input sample n.
        self.dac = dac
        self.played = list(dac[DELAY:DELAY + plan.samples])

        def ticks(word: str) -> list[int]:
            return [int(rest[-1]) for name, *rest in self.events if name == word]

        self.lost, self.back = ticks("LOST"), ticks("BACK")
        self.gain, self.ramps = self._gains(ticks("FILL"))
        self.ideal = self._ideal(coefficients)[:len(self.played)]

    def _gains(self, fills: list[int]) -> tuple[list[float], list[int]]:
        """The gain that belongs to every input sample, and the first samples of the blocks in which it moves."""
        gain, ramps, now = [1.0] * self.plan.samples, [], UNITY
        if self.plan.gains:
            done = 0
            for tick in fills:
                end = (tick + 1) * BURST
                first, target = end - BLOCK, self.plan.gain_at(tick)
                gain[done:first] = [now / UNITY] * (first - done)
                gain[first:end] = [(now + (target - now) * (i + 1) / BLOCK) / UNITY for i in range(BLOCK)]
                if target != now:
                    ramps.append(first)
                done, now = end, target
            gain[done:] = [now / UNITY] * (len(gain) - done)
        return gain, ramps

    def _ideal(self, coefficients) -> list[float]:
        """The exact output. After a loss of the clock everything starts from zeros."""
        out = [0.0] * self.plan.samples
        for first, last in zip([0, *(t * BURST for t in self.back)], [*(t * BURST for t in self.lost), self.plan.samples]):
            sums = exact(self.plan.capture[first:last], coefficients)
            out[first:last] = notched([v / 32768 for v in sums], self.plan.level)
        if self.plan.gains:
            out = [a * b for a, b in zip(out, self.gain)]
        return limited(out)

    def judged(self, p: Passage) -> tuple[int, int]:
        """The samples of a passage that count: without its first 320 ms, and what comes after a loss is a check of its own."""
        last = min(p.end, len(self.played))
        if p.kind == "losses" and self.lost:
            last = min(last, self.lost[0] * BURST - DELAY)
        return p.start + SETTLE, last

    def error(self, p: Passage) -> tuple[float, list[float], int]:
        """Level of the error in a passage, the error, and its first sample. Blocks with a moving gain are not in it."""
        first, last = self.judged(p)
        e = [a - b for a, b in zip(self.played[first:last], self.ideal[first:last])]
        for ramp in self.ramps:
            for i in range(max(0, ramp - first), min(len(e), ramp + BLOCK - first)):
                e[i] = 0.0
        return rms_db(e), e, first


def lsb(db: float) -> float:
    """A level as an rms in steps of the 16-bit output."""
    return 10 ** (db / 20) * FULL


def _heard(run: Run) -> Finding | None:
    """Silence counts only from a cabinet that also plays."""
    p = next(p for p in run.plan.passages if p.kind == "announcement")
    first, last = run.judged(p)
    if rms_db(run.played[first:last]) >= rms_db(run.ideal[first:last]) - 10:
        return None
    return Finding("idle-noise", False, "the announcement before the silence was not played", expected="the announcement, then silence",
                   actual="silence throughout", at=[seconds(first + DELAY)])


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
    if id == "idle-noise" and (heard := _heard(run)) is not None:
        return heard
    margin = [Margin("largest error", lsb(worst), lsb(ERROR_LIMIT_DB), "steps rms")]
    if bad is None:
        return Finding(id, True, f"largest error {worst:.1f} dBFS (limit {ERROR_LIMIT_DB:.0f})", margins=margin)
    p, level, n = bad
    return Finding(id, False, f"error {level:.1f} dBFS in the {p.name} (limit {ERROR_LIMIT_DB:.0f}); it starts at input sample {n}", expected=f"{run.ideal[n]:.1f}", actual=str(run.played[n]),
                   at=[seconds(n + DELAY)], margins=margin)


def _order(run: Run) -> Finding:
    """In every half second of announcement the output belongs to the input 256 samples before, not to another half."""
    worst = -180.0
    for p in run.plan.passages:
        if p.kind != "announcement":
            continue
        for first in range(p.start + SETTLE, p.end - ORDER_WINDOW - DELAY, ORDER_WINDOW):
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
    away = [(a * 1000.0, b * 1000.0) for a, b in zip(run.lost, [*run.back, ticks])]
    missed: list[tuple[float, str, str]] = []
    index = 0
    for half, tick in judged:
        start = (tick + 1) * 1000.0
        if start + DEADLINE_US > ticks * 1000:
            break
        if any(start < b and start + DEADLINE_US > a for a, b in away):
            continue        # the clock was lost before this half was due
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
        first, last = run.judged(p)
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


def _hum(run: Run) -> Finding:
    """The grid's tones in the output, fitted one after the other, and the speech beside them."""
    worst, off, bad = -180.0, 0.0, None
    for p in run.plan.passages:
        if p.kind != "announcement":
            continue
        first, last = run.judged(p)
        out, ideal = [float(v) for v in run.played[first:last]], run.ideal[first:last]
        hum = [0.0] * len(out)
        for hz in run.plan.hum_hz:
            hum = [a + b for a, b in zip(hum, tone(out, hz))]
        left, rest = rms_db(hum), rms_db(a - b for a, b in zip(out, hum)) - rms_db(ideal)
        worst, off = max(worst, left), max(off, abs(rest))
        if bad is None and (left > HUM_LIMIT_DB or abs(rest) > LEVEL_WITHIN_DB):
            bad = (p, left, rest)
    margins = [Margin("hum left", lsb(worst), lsb(HUM_LIMIT_DB), "steps rms"), Margin("speech level off by", off, LEVEL_WITHIN_DB, "dB")]
    names = " and ".join(f"{hz:.1f}" for hz in run.plan.hum_hz) + " Hz"
    if bad is None:
        return Finding("hum-rejection", True, f"hum at most {worst:.1f} dBFS (limit {HUM_LIMIT_DB:.0f}) at {names}, speech level within {off:.2f} dB",
                       margins=margins)
    p, left, rest = bad
    loud = left > HUM_LIMIT_DB
    return Finding("hum-rejection", False, f"{p.name}: " + (f"hum is left at {names}" if loud else "the output is silent" if rest < -60
                                                          else f"the speech is {abs(rest):.1f} dB too {'loud' if rest > 0 else 'quiet'}"),
                   expected=f"at most {HUM_LIMIT_DB:.0f} dBFS" if loud else "the level within 1 dB",
                   actual=f"{left:.1f} dBFS" if loud else f"{rest:+.1f} dB", at=[seconds(p.start + DELAY)], margins=margins)


def _ramp(run: Run) -> Finding:
    """The blocks in which the gain moves, while the quiet announcement plays."""
    p = run.plan.passages[4]
    first, last = run.judged(p)
    inside = [b for b in run.ramps if first <= b and b + BLOCK <= last]
    levels = [(rms_db(a - c for a, c in zip(run.played[b:b + BLOCK], run.ideal[b:b + BLOCK])), b) for b in inside]
    if len(levels) < 5:
        return Finding("gain-ramp", False, "the codec did not hand over every new gain: it was not running", expected="5 new gains",
                       actual=str(len(levels)), at=[seconds(first)])
    worst, _ = max(levels)
    margins = [Margin("largest error in such a block", lsb(worst), lsb(RAMP_LIMIT_DB), "steps rms")]
    for level, b in sorted(levels, key=lambda pair: pair[1]):
        if level > RAMP_LIMIT_DB:
            old, new = run.gain[b - 1], run.gain[b + BLOCK - 1]
            return Finding("gain-ramp", False, f"the gain goes from {old:g} to {new:g} in the block at {seconds(b + DELAY)} s: error {level:.1f} dBFS",
                           expected=f"at most {RAMP_LIMIT_DB:.0f} dBFS", actual=f"{level:.1f} dBFS", at=[seconds(b + DELAY)], margins=margins)
    return Finding("gain-ramp", True, f"{len(levels)} new gains, largest error {worst:.1f} dBFS (limit {RAMP_LIMIT_DB:.0f})", margins=margins)


def _losses(run: Run) -> Finding:
    """After each loss: the old message is gone, and 250 ms later the output is exact again."""
    want = len(run.plan.losses)
    if len(run.lost) < want or len(run.back) < want:
        return Finding("clock-loss", False, f"only {len(run.back)} of {want} power cuts reached a running codec", expected="a running codec",
                       actual="no transfers", at=[run.plan.losses[0][0] / 1000])
    worst = -180.0
    for number, back in enumerate(run.back):
        start = (back + 1) * BURST          # index in dac: before the first burst it holds one millisecond of zeros
        scraps = [i for i, v in enumerate(run.dac[start:start + MUTED]) if v]
        if scraps:
            return Finding("clock-loss", False, f"power cut {number + 1}: {len(scraps)} of the first {MUTED} samples afterwards are not zero, "
                           f"from sample {scraps[0]} on", expected="0", actual=str(run.dac[start + scraps[0]]), at=[seconds(start + scraps[0])])
        first = back * BURST + AFTER_LOSS
        last = run.lost[number + 1] * BURST - DELAY if number + 1 < len(run.lost) else len(run.played)
        level = rms_db(a - b for a, b in zip(run.played[first:last], run.ideal[first:last]))
        worst = max(worst, level)
        if level > ERROR_LIMIT_DB:
            silent = rms_db(run.played[first:last]) < rms_db(run.ideal[first:last]) - 30
            return Finding("clock-loss", False, f"power cut {number + 1}: from 250 ms after the return on " + ("nothing plays" if silent else
                           f"the error is {level:.1f} dBFS"), expected=f"at most {ERROR_LIMIT_DB:.0f} dBFS", actual="silence" if silent else f"{level:.1f} dBFS",
                           at=[seconds(first + DELAY)], margins=[Margin("error from 250 ms after the return", lsb(worst), lsb(ERROR_LIMIT_DB), "steps rms")])
    return Finding("clock-loss", True, f"{want} power cuts, no old sample, error from 250 ms on at most {worst:.1f} dBFS (limit {ERROR_LIMIT_DB:.0f})",
                   margins=[Margin("error from 250 ms after the return", lsb(worst), lsb(ERROR_LIMIT_DB), "steps rms")])


def judge_run(run: Run) -> list[Finding]:
    found = [_order(run), _deadline(run), _accuracy(run, "filter-accuracy", ("announcement", "losses")), _whine(run), _hum(run),
             _accuracy(run, "idle-noise", ("silence",)), _accuracy(run, "loud-passage", ("loud",))]
    return found + ([_ramp(run), _losses(run)] if run.plan.level == 2 else [])


def judge(plan: Plan, dac: array, events: list[str], coefficients) -> list[Finding]:
    return judge_run(Run(plan, dac, events, coefficients))
