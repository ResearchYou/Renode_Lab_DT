"""Cases of the HelioCharge host suite for the pure functions of hc_pure.c (SPEC section 3).

Expected values stay on this side: the driver returns only what the participant's function
returned and labkit.hostjudge decides. The corners the statement names are enumerated; the
rest is drawn with the run's random source. No line ever says what was expected. Both levels
have the same pure functions and the same cases.
"""

from __future__ import annotations

import dataclasses
import random
import struct
from fractions import Fraction

from labkit.hostjudge import Case

LIM_MV, BULK_MV, DUTY_MAX = 14400, 14200, 950
FULL = (60000, 2000, 20000)
RAWS = (0, 1, 2, 1000, 2047, 2048, 3000, 4094, 4095)

# The rows of results.json, in reading order: the first word of a case id -> what the row is about.
GROUPS = {
    "counts": "hc_counts_to_mv, the named counts of the three full scales, to the nearest",
    "power": "hc_power_mw, to the nearest milliwatt, half up, up to 60 V x 2 A",
    "mean": "hc_mean_power_mw, 1, 2, 32 and 64 readings, within 1 mW of the exact mean",
    "track": "hc_step, the voltage moved against the last duty step and the power rose or fell",
    "ends": "hc_step at and near the ends of the duty, 0 and 950",
    "stage": "hc_charge_stage, 14400 mV starts the hold and below 14200 mV ends it",
}


def _counts_cases() -> list[Case]:
    return [Case(f"counts-{full}-{raw}", "counts", (raw, full),
                 (raw * full * 2 + 4095) // 8190, show=f"arguments raw={raw}, full_mv={full}")
            for full in FULL for raw in RAWS]


def _power_cases(rng: random.Random) -> list[Case]:
    pairs = [(0, 0), (12500, 1), (12499, 1), (1500, 1), (26000, 1400), (60000, 2000),
             (33333, 777)]
    pairs += [(rng.randrange(0, 60001), rng.randrange(0, 2001)) for _ in range(12)]
    return [Case(f"power-{k}", "power", (mv, ma), (mv * ma + 500) // 1000,
                 show=f"arguments mv={mv}, ma={ma}")
            for k, (mv, ma) in enumerate(pairs)]


def _pack(values) -> bytes:
    return struct.pack(f"<{len(values)}i", *values)


def _mean_case(name: str, mv: list, ma: list, how: str) -> Case:
    n = len(mv)
    exact = Fraction(sum(v * i for v, i in zip(mv, ma)), 1000 * n)

    def within(values):
        got, guard = values
        return guard == 0 and abs(got - exact) <= 1

    return Case(f"mean-{name}", "mean", (_pack(mv), _pack(ma), n), within,
                show=f"arguments n={n}, {how}; the second number is 0 when nothing was written "
                     "into or around the arrays")


def _regular(name: str, n: int, a: int, s: int, b: int, t: int) -> Case:
    mv = [a + (7 * k) % s for k in range(n)]
    ma = [b + (11 * k) % t for k in range(n)]
    return _mean_case(name, mv, ma, f"mv[k]={a}+(7*k)%{s}, ma[k]={b}+(11*k)%{t}")


def _mean_cases(rng: random.Random) -> list[Case]:
    out = []
    for n, v, i in ((1, 27000, 1400), (2, 27001, 1399), (32, 36000, 1500), (64, 55000, 1900)):
        mv = [v + k % 3 for k in range(n)]
        ma = [i - k % 2 for k in range(n)]
        out.append(_mean_case(f"fixed-{n}", mv, ma, f"mv[k]={v}+k%3, ma[k]={i}-k%2"))
    out.append(_mean_case("full-scale", [60000] * 64, [2000] * 64, "mv[k]=60000, ma[k]=2000"))
    out.append(_mean_case("odd-pair", [1999, 2999], [1, 1], "mv={1999, 2999}, ma={1, 1}"))
    for n in (1, 2, 32, 64):
        for j in range(3):
            out.append(_regular(f"drawn-{n}-{j}", n, rng.randrange(1000, 59000),
                                rng.randrange(2, 999), rng.randrange(1, 1900),
                                rng.randrange(2, 99)))
    return out


def _draw_track(rng: random.Random, last: int, rose: bool):
    """A move on which perturb-and-observe and incremental conductance agree: the voltage
    moved against the last duty step, by at least 1 %, and the power changed by 3 to 10 %."""
    while True:
        v0 = rng.randrange(15000, 40001)
        i0 = rng.randrange(300, 1601)
        dv = -last * rng.randrange(v0 // 100, v0 // 25)
        v1 = v0 + dv
        ratio = 1 + (1 if rose else -1) * rng.uniform(0.03, 0.10)
        i1 = round(v0 * i0 * ratio / v1)
        dp = v1 * i1 - v0 * i0
        di = i1 - i0
        firsts = (v1 * di + i1 * dv, v0 * di + i0 * dv)
        if (0 < i1 <= 2000 and abs(dp) >= 200_000 and abs(di * dv) * 3 <= abs(dp)
                and all(f * dp > 0 and abs(f) * 2 >= abs(dp) for f in firsts)):
            return v0, i0, v1, i1


def _step_case(name: str, prev_now, duty: int, last: int, step: int, check) -> Case:
    v0, i0, v1, i1 = prev_now
    return Case(name, "step", (v0, i0, v1, i1, duty, last, step), check,
                show=f"arguments v_prev={v0}, i_prev={i0}, v_now={v1}, i_now={i1}, "
                     f"duty={duty}, *dir={last}, step={step}; returned are the duty, *dir "
                     "after the call and 0 when nothing was written around *dir")


def _moves(duty: int, want: int, step: int):
    """The judge of one step that asks for the direction `want`."""
    asked = duty + want * step
    if 0 <= asked <= DUTY_MAX:
        return lambda values: values == (asked, want, 0)
    # outward at an end: to the end, stay, or turn back
    allowed = {DUTY_MAX if want > 0 else 0, duty, duty - want * step}
    return lambda values: values[0] in allowed and values[1] in (-1, 1) and values[2] == 0


def _track_cases(rng: random.Random) -> list[Case]:
    out = []
    for last in (1, -1):
        for rose in (True, False):
            want = last if rose else -last
            for j in range(5):
                duty, step = rng.randrange(100, 851), rng.randrange(1, 11)
                out.append(_step_case(f"track-{'up' if last > 0 else 'down'}-"
                                      f"{'rose' if rose else 'fell'}-{j}",
                                      _draw_track(rng, last, rose), duty, last, step,
                                      _moves(duty, want, step)))
    return out


def _ends_cases(rng: random.Random) -> list[Case]:
    out = []
    for end, outward in ((DUTY_MAX, 1), (0, -1)):
        for want in (1, -1):
            for j, off in enumerate((0, 0, rng.randrange(1, 10))):
                duty = end - outward * off
                last = rng.choice((1, -1))
                rose = last == want
                step = rng.randrange(10, 11) if off else rng.randrange(1, 11)
                out.append(_step_case(f"ends-{end}-{'up' if want > 0 else 'down'}-{j}",
                                      _draw_track(rng, last, rose), duty, last, step,
                                      _moves(duty, want, step)))
    return out


def _stage_cases(rng: random.Random) -> list[Case]:
    calls = [(stage, mv) for stage in (0, 1)
             for mv in (13000, 14199, 14200, 14300, 14399, 14400, 15000)]
    calls += [(rng.randrange(2), rng.randrange(12000, 16001)) for _ in range(8)]
    out = []
    for k, (stage, mv) in enumerate(calls):
        want = int(mv >= LIM_MV) if stage == 0 else int(mv >= BULK_MV)
        out.append(Case(f"stage-{k}", "stage", (stage, mv), want,
                        show=f"arguments stage={stage}, vbat_mv={mv}"))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    all_cases = (_counts_cases() + _power_cases(rng) + _mean_cases(rng) + _track_cases(rng)
                 + _ends_cases(rng) + _stage_cases(rng))
    return [dataclasses.replace(c, group=c.id.split("-")[0]) for c in all_cases]


def lines(verdict, asked: list[Case]) -> list[str]:
    """One line per group of cases, in GROUPS' order: how many are right and, of the first wrong
    one, the function, its arguments and what it returned or why it did not answer."""
    by_id = {c.id: c for c in asked}
    out = []
    for word, title in GROUPS.items():
        found = [r for r in verdict.results if r.id.split("-")[0] == word]
        if not found:
            continue
        wrong = [r for r in found if not r.ok]
        text = f"{title}: {len(found) - len(wrong)} of {len(found)} right"
        if wrong:
            first = wrong[0]
            if first.values is None:        # a crash or a hang: say what was asked
                case = by_id[first.id]
                text += f"; first: {case.call}: {first.detail}, {case.show}"
            else:
                text += f"; first: {first.detail}"
        out.append(text)
    return out


def check(results, verdict, asked: list[Case], title: str, **kwargs) -> bool:
    """Write the `host-tests` row into labkit's Results: evidence is one line per group."""
    total, wrong = len(verdict.results), len(verdict.failed)
    return results.check("host-tests", title, verdict.ok, group=kwargs.pop("group", "build"),
                         detail=f"{total - wrong} of {total} cases right",
                         evidence=lines(verdict, asked), **kwargs)
