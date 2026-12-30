"""MeterLink check table and the thin wrapper around judge.judge (link.evaluate).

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

# id -> group, weight, title (SPEC section 5)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "The pure functions return the right values on the host"),
    "framing": ("functional", 3, "R1: frames have the right flag, stuffing, check and address"),
    "connect": ("functional", 3, "R2, R3: connect, disconnect and refusal"),
    "reads": ("functional", 3, "R4: short register reads return the requested value"),
    "split": ("functional", 3, "R5: split requests are reassembled and acknowledged"),
    "sequence": ("functional", 3, "R6: sequence numbers are modulo 8 and in order"),
    "ignores": ("functional", 3, "R7: damaged and foreign frames are ignored"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "long": ("functional", 3, "R4, R8: long register reads are returned whole in frames"),
    "frame-size": ("functional", 2, "R8: information frames respect the announced maximum"),
    "window-limit": ("functional", 3, "R9: no more than the announced window is in flight"),
    "window-used": ("functional", 3, "R10: the announced window is actually used"),
    "not-ready": ("functional", 3, "R11, R12: not ready pauses the burst and ready resumes it"),
    "retransmit": ("functional", 3, "R13: lost frames and acknowledgements are retransmitted in time"),
    "once": ("functional", 2, "R14: a repeated request is answered without reading the register again"),
    "idle-end": ("functional", 3, "R15: silence gives the association up; short silence does not"),
}

ONLY_LEVEL_2 = ("long", "frame-size", "window-limit", "window-used", "not-ready", "retransmit",
                "once", "idle-end")


def ids(level: int) -> tuple[str, ...]:
    return tuple(i for i in TABLE if level == 2 or i not in ONLY_LEVEL_2)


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
    for row in found:
        id_ = row["id"]
        if id_ == "run-completes":  # completion.judge already recorded it
            continue
        group, weight, title = TABLE[id_]  # a check the table does not know is an error, not a skip
        results.check(id_, title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, ""