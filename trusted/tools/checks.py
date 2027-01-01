"""StreamGate's check table and the thin wrapper around judge.judge (gate.evaluate).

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

gate = judge.gate

# id -> group, weight, title (SPEC section 5, reading order; weights equal gate.WEIGHTS)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R13: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "R12: the model's clock lines, and the run ends by itself"),
    "framing": ("functional", 3, "R2: every S->client stream is whole DATA and LOST frames"),
    "selection": ("functional", 3, "R3: DATA carries only a source in the latest HELLO mask"),
    "complete": ("functional", 3, "R4: every required record once and in order"),
    "bad-records": ("functional", 2, "R5: spoiled and repeated datagrams are never forwarded"),
    "latency": ("functional", 3, "R6: a good record reaches an always-reading client in 60 ms"),
    "reconnect": ("functional", 2, "R7: every planned connection served, at least ten, closed cleanly"),
    "loss-report": ("robustness", 3, "R9: a positive LOST with the exact missing count in each gap"),
    "catch-up": ("robustness", 3, "R8: the slow client stays open and catches up within 64 / newest 16 / 500 ms"),
    "silent": ("robustness", 3, "R10: an application that stops frames is closed after 3.0 to 4.0 s"),
    "full": ("robustness", 3, "R11: four concurrent clients, the fifth closed within 500 ms"),
}

ONLY_LEVEL_2 = ("loss-report", "catch-up", "silent", "full")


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

    `lines` is (plan_text, frame_lines, plog_lines), the three files of one flight. One row
    {"id", "ok", "detail"} per run check the validator judges at the plan's level, in reading
    order; a failed row's detail is the validator's first reason. A void run has no rows.
    """
    plan_text, frame_lines, plog_lines = lines
    result = judge.judge(plan_text, frame_lines, plog_lines)
    if "void" in result:
        return [], "void", result["void"]
    why = result["why"]
    out = [{"id": i, "ok": why.get(i) is None, "detail": str(why.get(i) or "passed")}
           for i in ids(plan.level) if i in gate.CHECKS[plan.level]]
    return out, ("pass" if not any(why.values()) else "fail"), ""


def record(results, lines, plan) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(lines, plan)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        results.check(row["id"], title, row["ok"], group=group, weight=weight, detail=row["detail"])
    return verdict, why
