"""SlideStage's check table and the thin wrapper around judge.judge (stage.evaluate).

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

# id -> group, weight, title (SPEC section 5, reading order; weights equal stage.WEIGHT)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R9: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "R14: STAMP, END, Renode's exit, script marker"),
    "answers": ("functional", 3, "R1: every request is answered once with the right status"),
    "position": ("functional", 3, "R2: true position at ANS is the rounded target"),
    "reported": ("functional", 2, "R3: ANS position converts back to the true displacement"),
    "no-loss": ("functional", 3, "R4: no lost step during the run"),
    "enable": ("functional", 2, "R5: every STEP pulse has ENABLE high"),
    "soft-limit": ("functional", 2, "R6: soft limits refused with no motion"),
    "pause": ("functional", 2, "R7: 20 ms pause after a change of direction"),
    "deadline": ("functional", 2, "R8: every move answered within its deadline"),
    "home": ("functional", 3, "R10: homes on a bouncing switch, back-off and slow approach"),
    "path": ("functional", 3, "R11: straight-line move within 2.0 steps of the line"),
    "stop": ("functional", 3, "R12: STOP ramps down within the limits"),
    "slip": ("functional", 3, "R13: drawn slip faults and the next home recovers"),
    "idle": ("robustness", 2, "R16: the processor is idle for at least half of the run"),
}

ONLY_LEVEL_2 = ("home", "path", "stop", "slip")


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
    reading order; a failed row's detail is the validator's first reason. A void run has no rows.
    """
    why, bad, verdict = judge.judge(lines, plan)
    if verdict == "void":
        return [], "void", bad
    judged = judge.stage.CHECKS[plan.level]
    out = [{"id": i, "ok": why.get(i) is None, "detail": why.get(i) or "passed"}
           for i in ids(plan.level) if i in judged]
    return out, verdict, ""


def record(results, lines, plan) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(lines, plan)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        results.check(row["id"], title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, why
