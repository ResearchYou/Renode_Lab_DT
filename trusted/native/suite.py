"""Cases of the SlideStage host suite for the pure functions of ss_pure.c (SPEC section 7).

Expected values come from trusted/model/stage.py for the integer functions; the interval
expectation is the exact real formula computed with Decimal (D3), within 10 us. Inputs are
drawn with the run's random.SystemRandom. The driver returns raw values and labkit.hostjudge
decides. Both levels have the same pure functions and the same cases.
"""

from __future__ import annotations

import random
import sys
from decimal import Decimal, getcontext
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "stage.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import stage  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

getcontext().prec = 60
TOL_US = 10
LIMITS = (stage.V_START, stage.V_MAX, stage.ACCEL)
CAL = (200, 2000, 10000)


def _to_steps_cases(rng: random.Random) -> list[Case]:
    out = []
    for um in (0, 10, 15, 21, -10):
        out.append(Case(f"um_to_steps-fixed-{um}", "um_to_steps", (um,),
                        stage.um_to_steps(um)))
    # two integer um values beside each of three drawn half-step boundaries, both signs
    for i in range(3):
        k = rng.randrange(1, 400)
        base = 83 * (2 * k + 1) // 16
        sign = rng.choice((1, -1))
        for j, um in enumerate((sign * base, sign * (base + 1))):
            out.append(Case(f"um_to_steps-near-{i}-{j}", "um_to_steps", (um,),
                            stage.um_to_steps(um), show=f"um {um}"))
    for um in (stage.SOFT_UM, -stage.SOFT_UM):
        out.append(Case(f"um_to_steps-soft-{um}", "um_to_steps", (um,),
                        stage.um_to_steps(um)))
    for i in range(12):
        if i < 4:
            um = rng.choice((1, -1)) * rng.randrange(20000, 1000001)
        else:
            um = rng.randrange(-1000000, 1000001)
        out.append(Case(f"um_to_steps-drawn-{i}", "um_to_steps", (um,),
                        stage.um_to_steps(um), show=f"um {um}"))
    return out


def _to_um_cases(rng: random.Random) -> list[Case]:
    out = []
    for s in (0, 1, 2, 8, -3):
        out.append(Case(f"steps_to_um-fixed-{s}", "steps_to_um", (s,), stage.steps_to_um(s)))
    for i in range(8):
        if i < 4:
            # exact ties: steps = 4 mod 8, two of each sign
            s = (1 if i % 2 == 0 else -1) * (rng.randrange(1, 2000) * 8 + 4)
        else:
            s = rng.randrange(-100000, 100001)
        out.append(Case(f"steps_to_um-drawn-{i}", "steps_to_um", (s,),
                        stage.steps_to_um(s), show=f"steps {s}"))
    return out


def _ramp_cases(rng: random.Random) -> list[Case]:
    out = []
    for name, (v0, vmax, a) in (("limits", LIMITS), ("cal", CAL)):
        out.append(Case(f"ramp_steps-{name}", "ramp_steps", (v0, vmax, a),
                        stage.ramp_steps(v0, vmax, a)))
        out.append(Case(f"ramp_steps-{name}-equal", "ramp_steps", (v0, v0, a),
                        stage.ramp_steps(v0, v0, a)))
        out.append(Case(f"ramp_steps-{name}-below", "ramp_steps", (vmax, v0, a),
                        stage.ramp_steps(vmax, v0, a)))
    return out


def _shape_expect(total: int, want):
    def check(values):
        up, cr, dn, vp = values
        if total == 0:
            return (up, cr, dn) == (want.n_up, want.n_cruise, want.n_down)
        return ((up, cr, dn) == (want.n_up, want.n_cruise, want.n_down)
                and abs(vp - want.v_peak) <= 1)
    return check


def _shape_cases(rng: random.Random) -> list[Case]:
    out = []
    for name, (v0, vmax, a) in (("limits", LIMITS), ("cal", CAL)):
        r = stage.ramp_steps(v0, vmax, a)
        named = [0, 1, 2, 3, 2 * r - 1, 2 * r, 2 * r + 1]
        for total in named:
            want = stage.move_shape(total, v0, vmax, a)
            out.append(Case(f"move_shape-{name}-n{total}", "move_shape",
                            (total, v0, vmax, a),
                            _shape_expect(total, want),
                            show=f"total {total}; expected {want.n_up}/{want.n_cruise}/"
                                 f"{want.n_down}, v_peak {want.v_peak}"))
        for i in range(6):
            total = rng.randrange(1, 2 * r)
            want = stage.move_shape(total, v0, vmax, a)
            out.append(Case(f"move_shape-{name}-below-{i}", "move_shape",
                            (total, v0, vmax, a), _shape_expect(total, want),
                            show=f"total {total}"))
        for i in range(4):
            total = rng.randrange(2 * r + 1, 5001)
            want = stage.move_shape(total, v0, vmax, a)
            out.append(Case(f"move_shape-{name}-above-{i}", "move_shape",
                            (total, v0, vmax, a), _shape_expect(total, want),
                            show=f"total {total}"))
    return out


def _exact_interval(n: int, want, v0: int, a: int) -> Decimal:
    if n < want.n_up:
        k = n
        s0 = Decimal(v0 * v0 + 2 * a * k).sqrt()
        s1 = Decimal(v0 * v0 + 2 * a * (k + 1)).sqrt()
        return (s1 - s0) / Decimal(a) * Decimal(1000000)
    if n < want.n_up + want.n_cruise:
        v = Decimal(v0 * v0 + 2 * a * want.n_up).sqrt()
        return Decimal(1000000) / v
    j = n - want.n_up - want.n_cruise
    k = want.n_down - 1 - j
    s0 = Decimal(v0 * v0 + 2 * a * k).sqrt()
    s1 = Decimal(v0 * v0 + 2 * a * (k + 1)).sqrt()
    return (s1 - s0) / Decimal(a) * Decimal(1000000)


def _interval_expect(n: int, shape, v0: int, a: int):
    exact = _exact_interval(n, shape, v0, a)
    cruise_vs = []
    if shape.n_up <= n < shape.n_up + shape.n_cruise:
        cruise_real = Decimal(1000000) / Decimal(v0 * v0 + 2 * a * shape.n_up).sqrt()
        cruise_shape = Decimal(1000000) / Decimal(shape.v_peak) if shape.v_peak else None
        cruise_vs = [cruise_real] + ([cruise_shape] if cruise_shape is not None else [])

    def check(values):
        got = values[0]
        if cruise_vs:
            return any(abs(Decimal(got) - x) <= TOL_US for x in cruise_vs)
        return abs(Decimal(got) - exact) <= TOL_US
    return check


def _interval_case(cid: str, n: int, total: int, v0: int, vmax: int, a: int,
                   drawn: bool) -> Case:
    sh = stage.move_shape(total, v0, vmax, a)
    args = (n, sh.n_up, sh.n_cruise, sh.n_down, sh.v_peak, v0, a)
    show = f"n {n} of total {total}" if drawn else \
        f"n {n} of total {total} (up {sh.n_up}, cruise {sh.n_cruise}, down {sh.n_down}, " \
        f"v_peak {sh.v_peak})"
    return Case(cid, "interval_us", args, _interval_expect(n, sh, v0, a), show=show)


def _interval_cases(rng: random.Random) -> list[Case]:
    out = []
    for name, (v0, vmax, a) in (("limits", LIMITS), ("cal", CAL)):
        total = 1000
        sh = stage.move_shape(total, v0, vmax, a)
        pts = (0, sh.n_up - 1, sh.n_up, sh.n_up + sh.n_cruise - 1,
               sh.n_up + sh.n_cruise, total - 1)
        labels = ("first-up", "last-up", "first-cruise", "last-cruise",
                  "first-down", "last-down")
        for lab, n in zip(labels, pts):
            out.append(_interval_case(f"interval_us-{name}-{lab}", n, total, v0, vmax, a,
                                      drawn=False))
    for m in range(3):
        v0, vmax, a = rng.choice((LIMITS, CAL))
        total = rng.randrange(1, 5001)
        for i in range(8):
            n = rng.randrange(0, total)
            out.append(_interval_case(f"interval_us-drawn-{m}-{i}", n, total, v0, vmax, a,
                                      drawn=True))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    return (_to_steps_cases(rng) + _to_um_cases(rng) + _ramp_cases(rng)
            + _shape_cases(rng) + _interval_cases(rng))
