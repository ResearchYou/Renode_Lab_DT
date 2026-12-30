"""Cases of the MedPanel host suite for the four pure functions of mp_pure.c.

Expected values come from trusted/model/panel.py. Random inputs are drawn with the run's
``random.SystemRandom`` (or another random source with the same interface), so a table from an
earlier report is worth nothing. The driver returns raw values and labkit.hostjudge decides.
The cases are the same at both levels.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "panel.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import panel  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

# Plant ranges of the five pump fields (SPEC section 2), used for random alarm values.
RANGE = {"flow": (0, 140), "res": (0, 500), "pressure": (0, 500),
         "air": (0, 120), "batt": (0, 100)}
COND = {"OCCL": "pressure", "AIR": "air", "RES": "res", "BAT": "batt"}


def _pump_args(p: dict) -> tuple[int, ...]:
    """mp_pump struct order: flow, reservoir, pressure, air, battery."""
    return (p["flow"], p["res"], p["pressure"], p["air"], p["batt"])


def _side_value(rng: random.Random, cond: str, active: bool) -> int:
    """A value of ``cond``'s field on the active or inactive side of its trip threshold."""
    trip = panel.TRIP[cond]
    lo, hi = RANGE[COND[cond]]
    if active:
        return rng.randrange(trip, hi + 1) if panel.DIRN[cond] == "high" else rng.randrange(lo, trip + 1)
    return rng.randrange(lo, trip) if panel.DIRN[cond] == "high" else rng.randrange(trip + 1, hi + 1)


def _decode_cases() -> list[Case]:
    out = []
    for prev in range(4):
        for cur in range(4):
            out.append(Case(f"decode-{prev}-{cur}", "mp_decode_step", (prev, cur),
                            panel.decode_step(prev, cur)))
    return out


def _priority_cases() -> list[Case]:
    out = []
    for mask in range(16):
        flags = [bool((mask >> i) & 1) for i in range(4)]
        args = tuple(1 if f else 0 for f in flags)
        out.append(Case(f"priority-{mask:04b}", "mp_priority", args, panel.priority_idx(flags)))
    return out


def _alarm_cases(rng: random.Random) -> list[Case]:
    out = []
    for index, cond in enumerate(panel.CONDS):
        field = COND[cond]
        trip = panel.TRIP[cond]
        lo, hi = RANGE[field]
        own = [trip - 1, trip, trip + 1]
        own += [rng.randrange(lo, hi + 1) for _ in range(5)]
        labels = ["below", "at", "above"] + [f"random-{i}" for i in range(5)]
        for k, (label, value) in enumerate(zip(labels, own)):
            p = {"flow": rng.randrange(RANGE["flow"][0], RANGE["flow"][1] + 1)}
            for j, other in enumerate(panel.CONDS):
                if other == cond:
                    p[COND[other]] = value
                else:
                    # EITHER side of its own threshold, both sides covered across the 8 cases.
                    active = ((k + index + j) % 2) == 0
                    p[COND[other]] = _side_value(rng, other, active)
            expect = panel.alarm_raw(cond, p)
            out.append(Case(f"alarm-{cond}-{k}-{label}", "mp_alarm_true", (index, *(_pump_args(p))),
                            1 if expect else 0))
    return out


def _debounce_sequences(rng: random.Random) -> list[tuple[str, list[tuple[int, int]]]]:
    """12 sequences of 8..20 calls with strictly rising times below 2**32."""
    sequences: list[tuple[str, list[tuple[int, int]]]] = []

    def base() -> int:
        return rng.randrange(100_000, 5_000_000, 1_000)

    # Three sequences whose new value is decided at exactly 30000 us.
    for i in range(3):
        b = base()
        t1 = b + 10_000
        steps = [(0, b), (0, b + 5_000), (1, t1), (1, t1 + 10_000),
                 (1, t1 + 20_000), (1, t1 + 30_000), (1, t1 + 35_000),
                 (0, t1 + 40_000), (0, t1 + 70_000), (0, t1 + 80_000)]
        # one sequence gets extra calls on a still later hold, still 8..20 calls
        if i == 1:
            steps += [(1, b + 120_000), (1, b + 150_000)]
        if i == 2:
            steps = steps[:8] + [(0, t1 + 65_000), (1, t1 + 75_000), (1, t1 + 105_000),
                                 (1, t1 + 115_000)]
        sequences.append((f"debounce-exact30000-{i}", steps))

    # Three sequences where a value is held for exactly 29999 us and does not decide.
    for i in range(3):
        b = base()
        t1 = b + 10_000
        steps = [(0, b), (0, b + 5_000), (1, t1), (1, t1 + 10_000),
                 (1, t1 + 20_000), (0, t1 + 29_999), (0, t1 + 35_000),
                 (1, t1 + 45_000), (1, t1 + 55_000), (1, t1 + 75_000),
                 (1, t1 + 80_000)]
        if i == 2:
            steps += [(0, t1 + 90_000)]
        sequences.append((f"debounce-exact29999-{i}", steps))

    # Three bounce sequences: every change is 5..20 ms apart, then a held value decides.
    for i in range(3):
        b = base()
        now = b
        steps = [(0, now)]
        raw = 0
        bounces = rng.randrange(7, 12)
        for _ in range(bounces):
            now += rng.randrange(5_000, 20_001)
            raw ^= 1
            steps.append((raw, now))
        # Hold the final value so it is decided, without adding a bounce interval over 20 ms.
        now += 30_000
        steps.append((raw, now))
        now += 5_000
        steps.append((raw, now))
        now += 10_000
        steps.append((raw, now))
        assert 8 <= len(steps) <= 20
        sequences.append((f"debounce-bounce-{i}", steps))

    # Three mixed sequences, each 8..20 calls with rising times.
    for i in range(3):
        b = base()
        now = b
        raw = 0
        steps = [(0, now)]
        length = rng.randrange(8, 21)
        while len(steps) < length:
            dt = rng.choice((1_000, 5_000, 10_000, 15_000, 20_000, 29_999, 30_000, 45_000))
            now += dt
            if rng.randrange(3) == 0:
                raw ^= 1
            steps.append((raw, now))
        sequences.append((f"debounce-mixed-{i}", steps))
    return sequences


def _debounce_cases(rng: random.Random) -> list[Case]:
    out: list[Case] = []
    for name, steps in _debounce_sequences(rng):
        d = panel.Debounce()
        out.append(Case(f"{name}-init", "debounce_init", (), (), group=name))
        for k, (raw, now) in enumerate(steps):
            changed = d.step(raw, now)
            out.append(Case(f"{name}-{k:02d}", "debounce_step", (raw, now),
                            (1 if changed else 0, int(d.stable)), group=name))
    return out


def cases(rng: random.Random, level: int | None = None) -> list[Case]:
    """All host-suite cases: the same at both levels."""
    if level not in (None, 1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    if not hasattr(rng, "randrange"):
        raise TypeError("cases needs a random source with randrange")
    return _decode_cases() + _priority_cases() + _alarm_cases(rng) + _debounce_cases(rng)
