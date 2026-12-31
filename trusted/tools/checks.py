"""CargoLog's check table and the thin wrapper around judge.judge_run (cargo.evaluate).

The verdict on a flown log is made only by judge.judge_run; this module turns its result into
rows in the reading order of SPEC section 5. It does not judge again.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import judge  # noqa: E402

# id -> group, weight, title (SPEC section 5, reading order; weights equal cargo.WEIGHT)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R9: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "The run reaches its end and the simulation closes properly"),
    "answers": ("functional", 3, "R1: every write is answered done"),
    "stored": ("functional", 3, "R2: when done is answered the chip holds the page"),
    "program-once": ("functional", 2, "R6: no program of a page that is not blank"),
    "marks": ("functional", 2, "R7: a marked sector is neither programmed nor erased"),
    "durable": ("functional", 3, "R3: a read returns the last acknowledged write after cuts"),
    "torn": ("functional", 2, "R4: a write cut reads old or new, whole"),
    "correct": ("functional", 2, "R5: one flipped bit is put right"),
    "image": ("functional", 3, "R8: the depot reads the last acknowledged writes"),
    "retire": ("functional", 3, "R11: a failed sector is marked before the next answer"),
    "double": ("functional", 2, "R10: two flipped bits: damaged or the right data"),
    "erases": ("functional", 2, "R13: at most 250 erase commands in the run"),
    "answer-time": ("functional", 2, "R12: every request is answered within 400 ms"),
}

ONLY_LEVEL_2 = ("retire", "double", "erases", "answer-time")


def ids(level: int) -> tuple[str, ...]:
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    other = ONLY_LEVEL_2 if level == 1 else ()
    return tuple(i for i in TABLE if i not in other)


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]}
            for i in ids(level)]


def rows(directory) -> tuple[list[dict], str, str]:
    """Call judge.judge_run once and return (rows, verdict, void text).

    One row {"id", "ok", "detail"} per run check the validator judges at the plan's level, in
    reading order; a failed row's detail is the validator's first reason. A void run has no rows.
    """
    plan, verdict, _, why = judge.judge_run(directory)
    if verdict == "void":
        return [], "void", why.get("void", "")
    judged = judge.cargo.CHECKS[plan.level]
    out = [{"id": i, "ok": i not in why, "detail": why.get(i, "passed")}
           for i in ids(plan.level) if i in judged]
    return out, verdict, ""


def record(results, directory) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(directory)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        results.check(row["id"], title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, why
