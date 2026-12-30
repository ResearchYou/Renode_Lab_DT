"""MedPanel check table and the thin wrapper around judge.judge (panel.evaluate).

The verdict on a flown log is made only by judge.judge; this module turns its result into the
check rows of SPEC section 5 with a detail line naming the first event that went wrong and its
time, exactly as judge.py prints it. It does not judge again.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import judge  # noqa: E402

# id -> group, weight, title (SPEC section 5, reading order; weights equal panel.WEIGHT)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "The pure functions return the right values on the host"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "encoder": ("functional", 3, "R1: the set rate follows the decoded quarter steps"),
    "step": ("functional", 3, "R15: the push switch toggles the rate step"),
    "status": ("functional", 2, "R2: row 0 shows the set rate and the measured flow"),
    "alarm": ("functional", 3, "R3: row 1 shows the condition past its trip threshold"),
    "priority": ("functional", 2, "R3, R6: the highest-priority condition is shown"),
    "onset": ("functional", 3, "R5: each condition's onset is shown and sounded"),
    "hysteresis": ("functional", 3, "R7: hysteresis keeps the alarm line steady in the band"),
    "spike": ("functional", 2, "R7: a spike shorter than 100 ms raises nothing"),
    "latch": ("functional", 3, "R8: a cleared condition stays annunciated until acknowledged"),
    "ack": ("functional", 3, "R9: acknowledge clears latches and keeps active conditions"),
    "silence": ("functional", 3, "R10: silence mutes the buzzer but not the display or lamp"),
    "resound": ("functional", 2, "R11: the buzzer sounds again when silence expires"),
    "buzzer": ("functional", 2, "R12: the buzzer follows the priority's pattern"),
    "lamp": ("functional", 1, "R13: the lamp is on while anything is annunciated"),
}

ONLY_LEVEL_2 = ("onset", "hysteresis", "spike", "latch", "ack", "silence", "resound",
                "buzzer", "lamp")
ONLY_LEVEL_1 = ("alarm",)


def ids(level: int) -> tuple[str, ...]:
    if level == 1:
        return tuple(i for i in TABLE if i not in ONLY_LEVEL_2)
    if level == 2:
        return tuple(i for i in TABLE if i not in ONLY_LEVEL_1)
    raise ValueError(f"level must be 1 or 2, not {level!r}")


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]}
            for i in ids(level)]


def rows(lines: list[str], plan: dict) -> tuple[list[dict], str, str]:
    """Call judge.judge once and return (rows, verdict, void text).

    Each row is {"id", "ok", "detail"}; detail for a failed check is judge.judge's first
    reason (``t=<us> ...``), for a passing check "passed". On void there are no rows.
    """
    result, meas, verdict = judge.judge(lines, plan)
    if verdict == "void":
        return [], "void", str(meas.get("void", "the run is void"))
    out = []
    for id_, why in result.items():
        out.append({"id": id_, "ok": not why,
                    "detail": "passed" if not why else str(why)})
    return out, verdict, ""


def record(results, lines: list[str], plan: dict, level: int) -> tuple[str, str]:
    """Record the emulated-run check rows from rows() into Results; return (verdict, void text)."""
    found, verdict, why = rows(lines, plan)
    if verdict == "void":
        return verdict, why
    known = set(ids(level))
    for row in found:
        id_ = row["id"]
        if id_ == "run-completes":  # completion.judge already recorded it
            continue
        if id_ not in known:
            raise KeyError(f"check {id_!r} is not in the level {level} table")
        group, weight, title = TABLE[id_]
        results.check(id_, title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, ""
