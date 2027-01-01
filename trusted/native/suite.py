"""Cases of the RailLock host suite for the pure functions of rl_pure.c (SPEC sections 3 and 7).

Expected values come from trusted/model/yard.py and stay on this side: the driver returns what
the participant's function returned and labkit.hostjudge decides. Everything enumerable is
enumerated; rl_aspect adds cases drawn with the run's random.SystemRandom. Both levels have the
same pure functions and the same cases.

Judged: routes 1..8 (rl_aspect also route 0), points P1 and P2, masks of the six sections and
detection pairs (0,0), (1,0), (0,1). rl_conflict, rl_admits and rl_aspect say yes with any
nonzero value; rl_points_need returns 0, 1 or 2 exactly. Not judged: both detection bits of a
point at 1, numbers outside those ranges, mask bits above 5.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "yard.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import yard  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

ROUTES = range(1, 9)
MASKS = range(64)
ALL = 63
HONEST = ((0, 0), (1, 0), (0, 1))  # (normal, reverse) of one point
DRAWN = 200

# The rows of results.json, in order: the first word of a case id -> what the row is about.
GROUPS = {
    "conflict_self": "rl_conflict, a route with itself",
    "conflict_pair": "rl_conflict, two different routes",
    "points_need": "rl_points_need, every route and point",
    "admits_entry": "rl_admits, routes 1..4 with every mask",
    "admits_exit": "rl_admits, routes 5..8 with every mask",
    "aspect_route0": "rl_aspect, no route (route 0)",
    "aspect_free": "rl_aspect, the route's sections all free",
    "aspect_own": "rl_aspect, one of the route's sections occupied",
    "aspect_other": "rl_aspect, one other section occupied",
    "aspect_drawn": "rl_aspect, drawn arguments",
}


def _yes(want: bool):
    return lambda values: (values[0] != 0) == want


def _mask_dict(mask: int) -> dict[str, bool]:
    return {s: bool(mask & yard.SEC_BIT[s]) for s in yard.SECTIONS}


def _conflict_cases() -> list[Case]:
    out = []
    for a in ROUTES:
        for b in ROUTES:
            word = "conflict_self" if a == b else "conflict_pair"
            out.append(Case(f"{word}-{a}-{b}", "conflict", (a, b), _yes(yard.conflict(a, b)),
                            show=f"arguments route {a}, route {b}"))
    return out


def _need_cases() -> list[Case]:
    return [Case(f"points_need-{r}-{name}", "points_need", (r, p), yard.points_need(r, name),
                 show=f"arguments route {r}, point {name}")
            for r in ROUTES for p, name in enumerate(yard.POINTS)]


def _admits_cases() -> list[Case]:
    out = []
    for r in ROUTES:
        word = "admits_entry" if r <= 4 else "admits_exit"
        for mask in MASKS:
            out.append(Case(f"{word}-{r}-{mask}", "admits", (r, mask),
                            _yes(yard.admits(r, _mask_dict(mask))),
                            show=f"arguments route {r}, free mask 0x{mask:02x}"))
    return out


def _aspect_case(cid: str, route: int, p1, p2, mask: int) -> Case:
    want = yard.aspect(route, {"P1": p1, "P2": p2}, _mask_dict(mask))
    return Case(cid, "aspect", (route, *p1, *p2, mask), _yes(bool(want)),
                show=f"arguments route {route}, P1 {p1[0]}/{p1[1]}, P2 {p2[0]}/{p2[1]}, "
                     f"free mask 0x{mask:02x}")


def _aspect_cases(rng: random.Random) -> list[Case]:
    out = []
    for i, p1 in enumerate(HONEST):
        for j, p2 in enumerate(HONEST):
            out.append(_aspect_case(f"aspect_route0-{i}-{j}", 0, p1, p2, ALL))
    for r in ROUTES:
        owned = sum(yard.SEC_BIT[s] for s in yard.ROUTE_SECTIONS[r])
        # the needed point in its three honest states (its needed bit 0 and 1), the other too
        for i, p1 in enumerate(HONEST):
            for j, p2 in enumerate(HONEST):
                tag = f"{r}-{i}-{j}"
                out.append(_aspect_case(f"aspect_free-{tag}", r, p1, p2, ALL))
                out.append(_aspect_case(f"aspect_free-{tag}-only", r, p1, p2, owned))
                for s, name in enumerate(yard.SECTIONS):
                    word = "aspect_own" if owned & (1 << s) else "aspect_other"
                    out.append(_aspect_case(f"{word}-{tag}-{name}", r, p1, p2, ALL & ~(1 << s)))
    for i in range(DRAWN):
        route = rng.randrange(0, 9)
        mask = rng.randrange(64)
        if route and i % 2:  # half of them with the route's sections free
            mask |= sum(yard.SEC_BIT[s] for s in yard.ROUTE_SECTIONS[route])
        out.append(_aspect_case(f"aspect_drawn-{i}", route, rng.choice(HONEST),
                                rng.choice(HONEST), mask))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    return _conflict_cases() + _need_cases() + _admits_cases() + _aspect_cases(rng)


def lines(verdict) -> list[str]:
    """One line per group of cases, in GROUPS' order: how many are right and, of the first wrong
    one, the function, its arguments and what it returned. Never an expected value."""
    out = []
    for word, title in GROUPS.items():
        found = [r for r in verdict.results if r.id.split("-")[0] == word]
        if not found:
            continue
        wrong = [r for r in found if not r.ok]
        text = f"{title}: {len(found) - len(wrong)} of {len(found)} right"
        if wrong:
            text += f"; first: {wrong[0].detail}"
        out.append(text)
    return out


def check(results, verdict, title: str, **kwargs) -> bool:
    """Write the `host-tests` row into labkit's Results: evidence is one line per group."""
    total, wrong = len(verdict.results), len(verdict.failed)
    return results.check("host-tests", title, verdict.ok, group=kwargs.pop("group", "build"),
                         detail=f"{total - wrong} of {total} cases right",
                         evidence=lines(verdict), **kwargs)
