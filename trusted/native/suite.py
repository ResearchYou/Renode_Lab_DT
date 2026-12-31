"""Cases of the host suite and what they expect. No participant code here.

A case asks only what the statement says: an output may differ from the exact value by one step (a notch: by 4,
three of them: by 6), so that every way of rounding passes. Signals are drawn per run: a table copied from an earlier report is worth nothing.
"""

from __future__ import annotations

import math
import random
import re
import sys
from array import array
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("model", "tools")]
import checks  # noqa: E402
from gv_plan import BLOCK, FS  # noqa: E402
from labkit.hostjudge import Case, Verdict  # noqa: E402

TAPS = 63


def coefficients(source: Path = ROOT / "given/src/coeffs.c") -> list[int]:
    """The grader's copy of the filter: the C file is the only place it is written down."""
    body = source.read_text(encoding="utf-8").split("{", 1)[1].split("}")[0]
    h = [int(v) for v in re.findall(r"-?\d+", body)]
    if len(h) != TAPS:
        raise RuntimeError(f"{len(h)} coefficients in {source}")
    return h


H = coefficients()


def _pack(samples: list[int], code: str = "h") -> bytes:
    return array(code, samples).tobytes()


# call: format of its block, format of its answer
FORMATS = {"fir_block": ("h", "i"), "notch_block": ("i", "i"), "gain_block": ("i", "h")}
NOTCH_WITHIN = {1: 4.0, 2: 6.0}     # steps: docs/SCENARIO.md, section 3


class _Exact:
    """What every filter and gain of the host suite must answer, call after call."""

    def __init__(self, level: int) -> None:
        self.level, self.past, self.notch, self.gain = level, {}, {}, {}

    def answer(self, call: str, args: tuple) -> tuple[list[float], list[float]]:
        """The exact values and how far from each an answer may be."""
        x = list(array(FORMATS[call][0], args[1]))
        who = args[0]
        if call == "fir_block":
            seen = self.past.setdefault(who, [])
            seen += x
            return [v / 32768 for v in checks.exact(seen, H)[-BLOCK:]], [1.0] * BLOCK
        if call == "notch_block":
            return checks.notched([float(v) for v in x], self.level, self.notch.setdefault(who, {})), [NOTCH_WITHIN[self.level]] * BLOCK
        now, target = self.gain.get(who, checks.UNITY), args[2]
        self.gain[who] = target
        ramp = [(now + (target - now) * (i + 1) / BLOCK) / checks.UNITY for i in range(BLOCK)]
        # One more sample of delay in the ramp is no click: the statement allows it.
        slack = abs(target - now) / BLOCK / checks.UNITY
        return checks.limited([v * g for v, g in zip(x, ramp)]), [1.0 + abs(v) * slack for v in x]


def _wrong(call: str, value: object, want: list[float], within: list[float]) -> list[int] | None:
    """The outputs that are too far away; None when it is not a block at all."""
    code = FORMATS[call][1]
    if not isinstance(value, bytes) or len(value) != BLOCK * array(code).itemsize:
        return None
    return [i for i, (a, b, d) in enumerate(zip(array(code, value), want, within)) if abs(a - b) > d]


def _blocks(name: str, level: int, call: str, blocks: list[tuple], show: str) -> list[Case]:
    """Calls (which, samples, more...) after a reset of everything they use."""
    unit = call.split("_")[0]
    group = f"{unit}-{name}"
    out = [Case(f"{group}-dirty", "dirty", (), (), group=group)]
    out += [Case(f"{group}-reset-{f}", f"{unit}_reset", (f,), (), group=group) for f in sorted({b[0] for b in blocks})]
    exact = _Exact(level)
    for n, (which, samples, *more) in enumerate(blocks):
        args = (which, _pack(samples, FORMATS[call][0]), *more)
        want, within = exact.answer(call, args)

        def near(values: tuple, want: list[float] = want, within: list[float] = within) -> bool:
            return len(values) == 1 and _wrong(call, values[0], want, within) == []

        out.append(Case(f"{group}-block-{n + 1}", call, args, near, group=group, show=show))
    return out


def cases(r: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []
    values = [0, 1, -1, 32766, 32767, 32768, 32769, -32767, -32768, -32769, -32770, 65535, 65536, -65536, 2**31 - 1, -2**31,
              r.randrange(-32768, 32768), r.randrange(32770, 2**31), r.randrange(-2**31, -32770)]
    for v in dict.fromkeys(values):     # a drawn value may be one of the fixed ones, and an id is asked once
        want = max(-32768, min(32767, v))
        out.append(Case(f"q15-sat-of-{v}", "q15_sat", (v,), want, show="outside the 16-bit range the nearest limit is wanted"))

    def noise(size: int) -> list[int]:
        return [r.randint(-size, size) for _ in range(BLOCK)]

    def fir(name: str, blocks: list[list[int]], show: str, which: list[int] | None = None) -> list[Case]:
        return _blocks(name, level, "fir_block", list(zip(which or [0] * len(blocks), blocks)), show)

    out += fir("one-block", [noise(8000)], "the past is all zeros here")
    out += fir("three-blocks", [noise(8000) for _ in range(3)], "the first samples of a block need the block before")
    # A single full-scale sample shows every coefficient, on both sides of the edge between two blocks. Sample 66
    # is the oldest one the next block still needs.
    for at in (0, BLOCK - TAPS + 1, r.randrange(BLOCK - TAPS + 2, BLOCK - 1), BLOCK - 1):
        pulse = [0] * BLOCK
        pulse[at] = 32767
        out += fir(f"pulse-at-{at}", [pulse, [0] * BLOCK, [0] * BLOCK], f"a single 32767 at sample {at} of the first block must give the coefficients")
    # The signs of the coefficients at full scale: the largest sum there is, and the smallest.
    for name, sign in (("largest-sum", 1), ("smallest-sum", -1)):
        worst = [(32767 if c > 0 else -32767) * sign for c in reversed(H)]
        out += fir(name, [[0] * (BLOCK - 40) + worst[:40], worst[40:] + [0] * (BLOCK - 23)],
                       "fir_block does not limit, and no sum on the way may overflow")
    period = r.randrange(14, 24)
    square = [32767 if (i // (period // 2)) % 2 else -32768 for i in range(2 * BLOCK)]
    out += fir("full-scale-square", [square[:BLOCK], square[BLOCK:]], "the output is beyond 16 bits here, and fir_block does not limit")
    out += fir("two-filters", [noise(8000) for _ in range(4)], "two filters must not share their past: it belongs into struct fir", [0, 1, 0, 1])
    def notch(name: str, blocks: list[list[int]], show: str, which: list[int] | None = None) -> list[Case]:
        return _blocks(name, level, "notch_block", list(zip(which or [0] * len(blocks), blocks)), show)

    out += notch("three-blocks", [noise(8000) for _ in range(3)], "the formula looks back to the block before")
    out += notch("beyond-16-bits", [[v * 60000 for v in ([1] * 64 + [-1] * 64)], noise(60000), [0] * BLOCK],
                 "the filter before does not limit: values up to 63958 come in")
    rate, phase = 2 * math.pi * 50 / FS, r.uniform(0, 6)
    wave = [round(12000 * math.sin(rate * i + phase)) for i in range(10 * BLOCK)]
    out += notch("hum", [wave[i:i + BLOCK] for i in range(0, len(wave), BLOCK)], "a tone of 50 Hz must die away as the formula says")
    out += notch("two-notches", [noise(8000) for _ in range(4)], "two notches must not share their past: it belongs into struct notch", [0, 1, 0, 1])
    if level == 2:
        def gain(name: str, blocks: list[tuple], show: str) -> list[Case]:
            return _blocks(name, level, "gain_block", blocks, show)

        flat = r.randrange(9000, 15000)
        out += gain("unity", [(0, noise(30000), 4096)], "4096 is 1.0")
        out += gain("ramp", [(0, [flat] * BLOCK, 8192), (0, [flat] * BLOCK, 8192), (0, [-flat] * BLOCK, 1024), (0, noise(30000), 1024)],
                    "the gain moves in a straight line over the block, and the next block starts where it ended")
        out += gain("limits", [(0, [60000, -60000] * 64, 2048), (0, [60000, -60000] * 64, 2048), (0, [20000, -20000] * 64, 8192),
                               (0, [63958, -63958] * 64, 8192)], "limit once, after the gain")
        out += gain("two-gains", [(0, [flat] * BLOCK, 2048), (1, [flat] * BLOCK, 8192), (0, [flat] * BLOCK, 2048), (1, [flat] * BLOCK, 8192)],
                    "the gain in use belongs into struct gain")
    return out


def explain(cases: list[Case], verdict: Verdict, level: int = 1) -> Verdict:
    """Say of a wrong block which output is wrong, instead of 128 values in hexadecimal."""
    results, exact = [], {}
    for case, result in zip(cases, verdict.results):
        if case.call in FORMATS:
            want, within = exact.setdefault(case.group, _Exact(level)).answer(case.call, case.args)
            wrong = None if result.ok or not result.values else _wrong(case.call, result.values[0], want, within)
            if wrong:
                i = wrong[0]
                got = array(FORMATS[case.call][1], result.values[0])
                result = replace(result, detail=f"{len(wrong)} of {BLOCK} outputs are wrong, the first is out[{i}] = {got[i]}, "
                                                f"exact {want[i]:.2f}; {case.show}")
        results.append(result)
    return replace(verdict, results=results)
