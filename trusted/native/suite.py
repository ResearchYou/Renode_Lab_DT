"""Cases of the host suite and what they expect. No participant code here.

A case asks only what the statement says: an output may differ from the exact value by one, so that every
way of rounding passes. Signals are drawn per run: a table copied from an earlier report is worth nothing.
"""

from __future__ import annotations

import random
import re
import sys
from array import array
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / part) for part in ("model", "tools")]
import checks  # noqa: E402
from gv_plan import BLOCK  # noqa: E402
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


def _pack(samples: list[int]) -> bytes:
    return array("h", samples).tobytes()


def _filter(name: str, blocks: list[list[int]], show: str, which: list[int] | None = None) -> list[Case]:
    """Blocks through filter 0, or through the filters `which` names, after a reset of both."""
    group = f"fir-{name}"
    which = which or [0] * len(blocks)
    out = [Case(f"{group}-dirty", "dirty", (), (), group=group)]
    out += [Case(f"{group}-reset-{f}", "fir_reset", (f,), (), group=group) for f in sorted(set(which))]
    past: dict[int, list[int]] = {f: [] for f in which}
    for n, (f, block) in enumerate(zip(which, blocks)):
        past[f] += block
        want = checks.limited(checks.exact(past[f], H))[-BLOCK:]

        def near(values: tuple, want: list[float] = want) -> bool:
            got = array("h", values[0]) if len(values) == 1 and isinstance(values[0], bytes) else []
            return len(got) == BLOCK and all(abs(a - b) <= 1.0 for a, b in zip(got, want))

        out.append(Case(f"{group}-block-{n + 1}", "fir_block", (f, _pack(block)), near, group=group, show=show))
    return out


def cases(r: random.Random) -> list[Case]:
    out = []
    values = [0, 1, -1, 32766, 32767, 32768, 32769, -32767, -32768, -32769, -32770, 65535, 65536, -65536, 2**31 - 1, -2**31,
              r.randrange(-32768, 32768), r.randrange(32770, 2**31), r.randrange(-2**31, -32770)]
    for v in values:
        want = max(-32768, min(32767, v))
        out.append(Case(f"q15-sat-of-{v}", "q15_sat", (v,), want, show="outside the 16-bit range the nearest limit is wanted"))

    def noise(size: int) -> list[int]:
        return [r.randint(-size, size) for _ in range(BLOCK)]

    out += _filter("one-block", [noise(8000)], "the past is all zeros here")
    out += _filter("three-blocks", [noise(8000) for _ in range(3)], "the first samples of a block need the block before")
    # A single full-scale sample shows every coefficient, on both sides of the edge between two blocks. Sample 66
    # is the oldest one the next block still needs.
    for at in (0, BLOCK - TAPS + 1, r.randrange(BLOCK - TAPS + 2, BLOCK - 1), BLOCK - 1):
        pulse = [0] * BLOCK
        pulse[at] = 32767
        out += _filter(f"pulse-at-{at}", [pulse, [0] * BLOCK, [0] * BLOCK], f"a single 32767 at sample {at} of the first block must give the coefficients")
    # The signs of the coefficients at full scale: the largest sum there is, and the smallest.
    for name, sign in (("largest-sum", 1), ("smallest-sum", -1)):
        worst = [(32767 if c > 0 else -32767) * sign for c in reversed(H)]
        out += _filter(name, [[0] * (BLOCK - 40) + worst[:40], worst[40:] + [0] * (BLOCK - 23)],
                       "the output must stop at the 16-bit limits, and no sum on the way may overflow")
    period = r.randrange(14, 24)
    square = [32767 if (i // (period // 2)) % 2 else -32768 for i in range(2 * BLOCK)]
    out += _filter("full-scale-square", [square[:BLOCK], square[BLOCK:]], "the output must stop at the 16-bit limits")
    out += _filter("two-filters", [noise(8000) for _ in range(4)], "two filters must not share their past: it belongs into struct fir", [0, 1, 0, 1])
    return out


def explain(cases: list[Case], verdict: Verdict) -> Verdict:
    """Say of a wrong block which output is wrong, instead of 128 values in hexadecimal."""
    results = []
    past: dict[tuple[str, int], list[int]] = {}
    for case, result in zip(cases, verdict.results):
        if case.call == "fir_block":
            seen = past.setdefault((case.group, case.args[0]), [])
            seen += array("h", case.args[1])
            if not result.ok and result.values and isinstance(result.values[0], bytes) and len(result.values[0]) == 2 * BLOCK:
                want = checks.limited(checks.exact(seen, H))[-BLOCK:]
                got = array("h", result.values[0])
                wrong = [i for i in range(BLOCK) if abs(got[i] - want[i]) > 1.0]
                i = wrong[0]
                result = replace(result, detail=f"{len(wrong)} of {BLOCK} outputs are wrong, the first is out[{i}] = {got[i]}, "
                                                f"exact {want[i]:.2f}; {case.show}")
        results.append(result)
    return replace(verdict, results=results)
