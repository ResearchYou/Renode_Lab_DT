"""RailLock's check table and the thin wrapper around judge.judge (yard.evaluate).

The verdict on a flown log is made only by judge.judge; this module turns its result into rows
in the reading order of SPEC section 5. It does not judge again.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import judge  # noqa: E402

# id -> group, weight, title (SPEC section 5, reading order; weights equal yard.WEIGHT)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R10: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "R11: the model's clock lines, and the run ends by itself"),
    "answers": ("functional", 3, "R1: every request is answered once with the right status"),
    "points": ("functional", 3, "R2, R12: points driven only as needed, never under a train"),
    "aspect": ("functional", 3, "R3: a signal is green only while its route is proved and free"),
    "lock": ("functional", 3, "R4: conflicting and occupied routes are refused"),
    "release": ("functional", 3, "R5, R6, R13: the panel holds each section until its release"),
    "grant": ("functional", 2, "R8: every grantable request is cleared in time"),
    "safety": ("robustness", 3, "R9: no accident, and every train gets where it goes"),
    "debounce": ("functional", 3, "R6: a flickering track circuit releases nothing"),
    "cancel": ("functional", 3, "R7: cancel releases at once, or after 8 s under a train"),
}

ONLY_LEVEL_2 = ("debounce", "cancel")


def ids(level: int) -> tuple[str, ...]:
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    other = ONLY_LEVEL_2 if level == 1 else ()
    return tuple(i for i in TABLE if i not in other)


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]}
            for i in ids(level)]


def rows(lines, plan) -> tuple[list[dict], str, str]:
    """Call judge.judge once and return (rows, verdict, void text).

    One row {"id", "ok", "detail"} per run check the validator judges at the plan's level, in
    reading order; a failed row's detail is the validator's first reason. `ok` is None for a check whose
    situation did not come up in a run that failed elsewhere. A void run has no rows.
    """
    verdict, _, why = judge.judge(lines, plan)
    if verdict == "void":
        return [], "void", why
    judged = judge.yard.CHECKS[plan.level]
    out = [{"id": i, "ok": None if isinstance(why.get(i), judge.yard.NotShown) else why.get(i) is None,
            "detail": str(why.get(i) or "passed")}
           for i in ids(plan.level) if i in judged]
    return out, verdict, ""


def record(results, lines, plan) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(lines, plan)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        if row["ok"] is None:  # its situation never came up, beside a real failure
            results.not_shown(row["id"], title, row["detail"], group=group, weight=weight)
        else:
            results.check(row["id"], title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, why
