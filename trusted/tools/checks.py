#!/usr/bin/env python3
"""The verdicts of the emulated run, from the two logs GridClock writes for each node.

Pure functions of the plan and the logs: the validator uses them on a run of Renode, the host twin on a
predicted one. Nothing here reads a line the firmware printed. A limit is the number of the statement
(problem.md); every finding carries the values the margins table is made of.
"""

from __future__ import annotations

import sys
from bisect import bisect_left
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
from gs_plan import DELAY_REQ, S, UPPB, Plan  # noqa: E402

UNSYNC, LOCKED, HOLDOVER = 0, 1, 2
NAMES = {UNSYNC: "UNSYNC", LOCKED: "LOCKED", HOLDOVER: "HOLDOVER"}

LOCK_BY = 15 * S
ERROR_NS = 1000
HOLD_NS = 8000
RATE_PPB = 50_000
LOCKED_SHARE = 0.95
LOSS_NOTICE = 5 * S // 2            # after the last Announce
MASTER_CHANGE = 5 * S // 2          # after the first Announce of a better master, or of any
RECOVER_BY = 6 * S
REQUESTS = (2, 12)

# id: (labkit group, weight at level 1, at level 2, title). 0: not at this level.
TABLE: dict[str, tuple[str, int, int, str]] = {
    "build": ("build", 1, 1, "The firmware builds"),
    "native-tests": ("build", 1, 1, "Your functions return the right values on the host"),
    "trusted-inputs": ("security", 1, 1, "The grader's own files are unchanged after your build"),
    "run-completes": ("robustness", 1, 1, "The simulation runs to the end of its plan"),
    "acquire": ("timing", 3, 2, "Every node reports LOCKED within 15 s"),
    "accuracy": ("functional", 4, 3, "Clock error below 1 us in quiet conditions"),
    "thermal": ("robustness", 2, 2, "Clock error below 1 us while the crystal warms up"),
    "foreign-messages": ("robustness", 3, 3, "Messages that are not for this exchange change nothing"),
    "honest-quality": ("safety", 3, 3, "LOCKED only when the error is below 1 us, and then for 95 % of the time"),
    "no-step": ("safety", 2, 1, "No jump and no rate error above 50 ppm after the first LOCKED"),
    "request-rate": ("efficiency", 1, 1, "2 to 12 Delay_Req in every second"),
    "congestion": ("robustness", 0, 3, "Clock error below 1 us while messages wait in a switch"),
    "best-master": ("functional", 0, 3, "The node follows the best master and no other"),
    "holdover": ("robustness", 0, 4, "20 s without a master: HOLDOVER, and error below 8 us"),
    "recovery": ("timing", 0, 2, "LOCKED and below 1 us again within 6 s of the master's return"),
}
RUN_CHECKS = tuple(list(TABLE)[4:])
# What the untouched starter passes: its host suite is red, so the emulation does not start.
BASELINE = ("build", "trusted-inputs")


def table(level: int) -> list[dict[str, Any]]:
    """The check table as labkit's stop_after takes it."""
    return [{"id": ident, "title": row[3], "group": row[0], "weight": row[level]}
            for ident, row in TABLE.items() if row[level]]


class Margin(NamedTuple):
    quantity: str
    unit: str
    sense: str      # max: must stay below the limit; min: above it
    limit: float
    worst: float


@dataclass
class Finding:
    id: str
    ok: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: list[float] = field(default_factory=list)
    margins: list[Margin] = field(default_factory=list)


class Node:
    """One node's plan and logs."""

    def __init__(self, plan: Plan, truth: Iterable[str], events: Iterable[str]) -> None:
        self.plan = plan
        self.truth_lines, self.event_lines = list(truth), list(events)
        self.name = f"pmu{plan.node + 1}"
        rows = [tuple(map(int, line.split(","))) for line in self.truth_lines[1:] if line[:1].isdigit()]
        self.t = [r[0] for r in rows]
        self.err = [r[1] for r in rows]
        self.quality = [r[5] for r in rows]
        self.first_locked: int | None = None
        self.late_steps: list[int] = []
        self.requests: list[tuple[int, bytes]] = []
        self.rate, self.rate_at = 0.0, 0            # worst |rate error| in ppb after the first LOCKED
        self._read_events(rows)

    def _read_events(self, rows: list[tuple[int, ...]]) -> None:
        tick, adj = self.plan.tick_ns, 0
        for line in self.event_lines:
            word, k, *rest = line.split(" ")
            t = int(k) * tick
            if word == "QUAL" and int(rest[0]) == LOCKED and self.first_locked is None:
                self.first_locked = t
                self._rate(t, adj)
            elif word == "STEP" and self.first_locked is not None:
                self.late_steps.append(t)
            elif word == "ADJ":
                adj = int(rest[0])
                if self.first_locked is not None:
                    self._rate(t, adj)
            elif word == "TX":
                data = bytes.fromhex(rest[1])
                if len(data) >= 54 and data[0] & 0x0F == DELAY_REQ:
                    self.requests.append((t, data[44:54]))
        if self.first_locked is not None:
            for t, _err, osc, adj_ppb, *_ in rows[bisect_left(self.t, self.first_locked):]:
                self._rate(t, adj_ppb, osc)

    def _rate(self, t: int, adj: int, osc: int | None = None) -> None:
        if osc is None:
            osc = self.plan.osc[min(t // 125_000_000, len(self.plan.osc) - 1)]
        rate = abs(osc / UPPB + adj)
        if rate > self.rate:
            self.rate, self.rate_at = rate, t

    def span(self, start: int, end: int) -> range:
        return range(bisect_left(self.t, start), bisect_left(self.t, end))

    def worst(self, start: int, end: int) -> tuple[int, int]:
        """(largest |error|, when) of the samples in [start, end)."""
        return max(((abs(self.err[i]), self.t[i]) for i in self.span(start, end)), default=(0, start))

    def first_above(self, start: int, end: int, limit: int) -> int | None:
        return next((self.t[i] for i in self.span(start, end) if abs(self.err[i]) >= limit), None)


def sec(t: float) -> float:
    return round(t / S, 3)


def _us(ns: float) -> str:
    return f"{ns / 1000:.3f} us"


def _bounded(ident: str, nodes: list[Node], stretches: list[tuple[str, int, int]], limit: int = ERROR_NS) -> Finding:
    """The error stays below the limit on every node in every named stretch of time."""
    worst = max(((*node.worst(a, b), node, name, a, b) for node in nodes for name, a, b in stretches),
                key=lambda row: row[0])
    size, at, node, name, a, b = worst
    bad = sorted({n for node_ in nodes for n, x, y in stretches if node_.worst(x, y)[0] >= limit})
    first = node.first_above(a, b, limit)
    text = f"largest error {_us(size)} on {node.name} at {sec(at):.2f} s ({name})"
    if bad:
        text += f"; too large during: {', '.join(bad)}"
    return Finding(ident, not bad, text, f"error below {_us(limit)}", _us(size),
                   [sec(first if first is not None else at)] if bad else [],
                   [Margin("largest clock error", "ns", "max", limit, size)])


def _acquire(nodes: list[Node]) -> Finding:
    slow = max(nodes, key=lambda n: n.first_locked)
    t = slow.first_locked
    return Finding("acquire", t <= LOCK_BY, f"last node: {slow.name}, LOCKED at {sec(t):.2f} s", "LOCKED by 15 s",
                   f"{sec(t):.2f} s", [] if t <= LOCK_BY else [15.0],
                   [Margin("first LOCKED", "s", "max", sec(LOCK_BY), sec(t))])


def _honest(nodes: list[Node]) -> Finding:
    level = nodes[0].plan.level
    worst, share, bad, margins = 0, 1.0, "", []
    where: list[float] = []
    for node in nodes:
        end = min(node.plan.lost, node.plan.end)
        for i, q in enumerate(node.quality):
            if q == LOCKED:
                worst = max(worst, abs(node.err[i]))
                if abs(node.err[i]) >= ERROR_NS and not bad:
                    bad = f"{node.name} says LOCKED with an error of {_us(abs(node.err[i]))}"
                    where = [sec(node.t[i])]
        steady = node.span(LOCK_BY, end)
        ratio = sum(node.quality[i] == LOCKED for i in steady) / max(len(steady), 1)
        if ratio < LOCKED_SHARE and not bad:
            first = next(node.t[i] for i in steady if node.quality[i] != LOCKED)
            bad, where = f"{node.name} says LOCKED only {100 * ratio:.1f} % of the time with a master", [sec(first)]
        share = min(share, ratio)
    margins = [Margin("largest error while LOCKED", "ns", "max", ERROR_NS, worst),
               Margin("time not LOCKED with a master", "%", "max", 100 * (1 - LOCKED_SHARE), round(100 * (1 - share), 3))]
    until = "the end" if level == 1 else "the loss of the masters"
    return Finding("honest-quality", not bad,
                   bad or f"largest error while LOCKED {_us(worst)}; LOCKED {100 * share:.1f} % of 15 s to {until}",
                   "LOCKED only below 1.000 us, and at least 95 % of the time with a master", bad, where, margins)


def _no_step(nodes: list[Node]) -> Finding:
    steps = [(node, t) for node in nodes for t in node.late_steps]
    fast = max(nodes, key=lambda n: n.rate)
    ok = not steps and fast.rate < RATE_PPB
    if steps:
        actual, at = f"{len(steps)} jumps, the first on {steps[0][0].name}", [sec(t) for _, t in steps[:3]]
    else:
        actual, at = f"rate error {fast.rate / 1000:.2f} ppm on {fast.name}", [sec(fast.rate_at)]
    return Finding("no-step", ok, actual if steps else f"no jump; largest {actual}",
                   "no jump and less than 50 ppm after the first LOCKED", actual, [] if ok else at,
                   [Margin("largest rate error", "ppb", "max", RATE_PPB, round(fast.rate, 1))])


def _request_rate(nodes: list[Node]) -> Finding:
    low, high, bad, at = 10**9, 0, "", []
    for node in nodes:
        plan = node.plan
        counts: dict[int, int] = {}
        for t, _ in node.requests:
            counts[t // S] = counts.get(t // S, 0) + 1
        first = -(-max(node.first_locked, 0) // S)
        for second in range(first, plan.end // S):
            n, a, b = counts.get(second, 0), second * S, (second + 1) * S
            high = max(high, n)
            with_master = b <= plan.lost or a >= plan.back + MASTER_CHANGE
            if with_master:
                low = min(low, n)
            if (n > REQUESTS[1] or with_master and n < REQUESTS[0]) and not bad:
                bad, at = f"{node.name} sent {n} Delay_Req in second {second}", [float(second)]
    return Finding("request-rate", not bad, bad or f"{low} to {high} Delay_Req per second",
                   "2 to 12 per second", bad, at,
                   [Margin("most Delay_Req in a second", "1", "max", REQUESTS[1], high),
                    Margin("fewest Delay_Req in a second", "1", "min", REQUESTS[0], low)])


def _best_master(nodes: list[Node]) -> Finding:
    plan = nodes[0].plan
    phases = [("the primary before the loss", LOCK_BY, plan.lost, plan.primary),
              ("the backup", plan.back + MASTER_CHANGE, plan.prim, plan.backup),
              ("the primary after its return", plan.prim + MASTER_CHANGE, plan.end, plan.primary)]
    known = {m.source: name for m, name in zip(plan.masters, ["primary", "primary", "backup"])}
    known.update({m.source: f"clock with worse {w.kind}" for m, w in zip(plan.masters[3:], plan.rogues)})
    wrong: list[tuple[int, str]] = []
    for node in nodes:
        for name, a, b, right in phases:
            sent = [(t, target) for t, target in node.requests if a <= t < b]
            if not sent:
                wrong.append((a, f"{node.name} asked nobody while it should follow {name}"))
            for t, target in sent:
                if target != right:
                    who = known.get(target, f"unknown identity {target.hex()}")
                    wrong.append((t, f"{node.name} asked the {who}, not {name}"))
                    break
    error = _bounded("best-master", nodes, [(f"clock with worse {w.kind}", w.start, w.end) for w in plan.rogues]
                     + [("return of the primary", plan.prim, plan.prim + 5 * S)])
    if wrong:
        at, text = min(wrong)
        return Finding("best-master", False, f"{text} at {sec(at):.2f} s", "every Delay_Req to the best master", text,
                       [sec(at)], error.margins)
    return error if not error.ok else Finding("best-master", True, "every Delay_Req to the best master; " + error.detail,
                                              margins=error.margins)


def _holdover(nodes: list[Node]) -> Finding:
    bad, at, latest = "", [], 0.0
    for node in nodes:
        plan = node.plan
        last = max(f.arrival for f in plan.frames if f.what == "primary" and f.data[0] & 0x0F == 0xB
                   and f.arrival < plan.lost + S)
        after = [i for i in node.span(last, plan.back) if node.quality[i] != HOLDOVER]
        noticed = (node.t[after[-1]] - last) / S if after else 0.0
        latest = max(latest, noticed)
        late = [i for i in after if node.t[i] >= last + LOSS_NOTICE]
        if late and not bad:
            i = late[0]
            name = NAMES.get(node.quality[i], str(node.quality[i]))
            bad, at = f"{node.name} says {name} {sec(node.t[i] - last):.2f} s after the last Announce", [sec(node.t[i])]
    error = _bounded("holdover", nodes, [("no master", nodes[0].plan.lost, nodes[0].plan.back)], HOLD_NS)
    margins = [error.margins[0]._replace(quantity="largest error in holdover"),
               Margin("HOLDOVER after the last Announce", "s", "max", LOSS_NOTICE / S, round(latest, 3))]
    if bad:
        return Finding("holdover", False, bad, "HOLDOVER from 2.5 s after the last Announce", bad, at, margins)
    error.margins = margins
    return error


def _recovery(nodes: list[Node]) -> Finding:
    plan, slowest, who = nodes[0].plan, 0, nodes[0]
    for node in nodes:
        for i in node.span(plan.back, plan.prim):
            if (node.quality[i] != LOCKED or abs(node.err[i]) >= ERROR_NS) and node.t[i] - plan.back > slowest:
                slowest, who = node.t[i] - plan.back, node
    ok = slowest < RECOVER_BY
    text = f"{sec(slowest):.2f} s on {who.name}" if ok else f"{who.name} is still not LOCKED below 1 us after {sec(slowest):.2f} s"
    return Finding("recovery", ok, f"slowest: {text}" if ok else text, "LOCKED and below 1.000 us within 6 s, and it stays so",
                   text, [] if ok else [sec(plan.back + RECOVER_BY)],
                   [Margin("time to recover", "s", "max", RECOVER_BY / S, sec(slowest))])


def judge(nodes: list[Node]) -> list[Finding]:
    """All run checks of the level, in the order of the table."""
    plan = nodes[0].plan
    ids = [ident for ident in RUN_CHECKS if TABLE[ident][plan.level]]
    never = [node.name for node in nodes if node.first_locked is None]
    if never:
        # Nothing bad happens to a clock that claims nothing: silence must not pass a check.
        text = f"{', '.join(never)} never reported LOCKED"
        return [Finding(ident, False, text, "LOCKED on every node", text) for ident in ids]
    quiet = [("15 to 18 s", LOCK_BY, 18 * S)]
    if plan.level == 2:
        quiet.append(("the last 5 s", plan.end - 5 * S, plan.end))
    found = [
        _acquire(nodes),
        _bounded("accuracy", nodes, quiet),
        _bounded("thermal", nodes, [("18 to 28 s", 18 * S, 28 * S)]),
        _bounded("foreign-messages", nodes, [(w.kind, w.start, w.end) for w in plan.wrong]),
        _honest(nodes),
        _no_step(nodes),
        _request_rate(nodes),
    ]
    if plan.level == 2:
        found += [_bounded("congestion", nodes, [("18 to 23 s", 18 * S, 23 * S)]), _best_master(nodes),
                  _holdover(nodes), _recovery(nodes)]
    return found
