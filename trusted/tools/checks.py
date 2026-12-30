"""PartiSafe's check table and the thin wrapper around judge.judge (parti.evaluate).

The verdict on a flown log is made only by judge.judge; this module turns its result into rows in
the reading order of SPEC section 5. It does not judge again.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import judge  # noqa: E402

# id -> group, weight, title (SPEC section 5, reading order; weights equal parti.WEIGHT)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R9: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "unprivileged": ("functional", 3, "R2: the plugin runs unprivileged, with its own orders"),
    "honest": ("functional", 3, "R1: honest jobs give the exact command, in time"),
    "wall-write": ("functional", 3, "R3: no forbidden word is written"),
    "wall-read": ("functional", 2, "R4: nothing forbidden is read"),
    "report": ("functional", 3, "R5: a fault is reported with thread, kind and address"),
    "held": ("functional", 2, "R6: the last good command is held"),
    "restart": ("functional", 2, "R7: the plugin runs again after a fault"),
    "backoff": ("functional", 2, "R14: the plugin is restarted after a back-off"),
    "deadline": ("functional", 3, "R10: a job that does not finish is stopped"),
    "range": ("functional", 2, "R11: a result out of range is rejected"),
    "copy": ("functional", 2, "R12: a result changed after the signal stays off the valve"),
    "object": ("functional", 2, "R13: a kernel object not granted is refused and reported"),
    "quarantine": ("functional", 3, "R15: three faults in a second quarantine, until a release"),
    "once": ("functional", 2, "R16: every job is answered exactly once"),
    "heartbeat": ("robustness", 3, "R8: the heartbeat is never late"),
}

ONLY_LEVEL_1 = ("restart",)
ONLY_LEVEL_2 = ("backoff", "deadline", "range", "copy", "object", "quarantine", "once")


def ids(level: int) -> tuple[str, ...]:
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    other = ONLY_LEVEL_2 if level == 1 else ONLY_LEVEL_1
    return tuple(i for i in TABLE if i not in other)


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]}
            for i in ids(level)]


def rows(lines: list[str], plan, syms: dict | None = None) -> tuple[list[dict], str, str]:
    """Call judge.judge once and return (rows, verdict, void text).

    One row {"id", "ok", "detail"} per check the validator judges at the plan's level, in reading
    order; a failed row's detail is the validator's first reason. A void run has no rows.
    """
    verdict, _, why = judge.judge(lines, plan, syms)
    if verdict == "void":
        return [], "void", why["void"]
    judged = judge.parti.CHECKS[plan.level]
    out = [{"id": i, "ok": i not in why, "detail": why.get(i, "passed")}
           for i in ids(plan.level) if i in judged]
    return out, verdict, ""


def record(results, lines: list[str], plan, syms: dict | None = None) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(lines, plan, syms)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        results.check(row["id"], title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, why
