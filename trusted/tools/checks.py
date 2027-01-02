"""HelioCharge's check table and the thin wrapper around judge.judge_logs_text (solar.evaluate).

The verdict on the flown logs is made only by the judge; this module turns its result into rows
in the reading order of SPEC section 5. It does not judge again.
"""

from __future__ import annotations

import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import judge  # noqa: E402

solar = judge.solar

# id -> group, weight, title (SPEC section 5, reading order; weights equal solar.WEIGHTS)
TABLE: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The firmware builds"),
    "host-tests": ("build", 1, "R1, R10: the pure functions return the right values on the host"),
    "trusted-inputs": ("build", 1, "The harness's files are unchanged"),
    "run-completes": ("robustness", 1, "R9: both runs of 30 s end with the model's lines"),
    "short-off": ("robustness", 2, "R6: a short switches the converter off within 200 ms"),
    "battery-off": ("robustness", 2, "R6: a battery off switches the converter off within 200 ms"),
    "no-retry": ("robustness", 2, "R7: no enable while the fault lasts"),
    "restart": ("robustness", 2, "R8: one restart, 1 to 2 s after the fault"),
    "harvest": ("functional", 4, "R2, R5: every window takes what can be had"),
    "charge-voltage": ("functional", 3, "R3: the battery is never above 14.73 V"),
    "charge-held": ("functional", 2, "R4: where the sun is enough the battery stays charged"),
}

CONTRACT = ("build", "host-tests", "trusted-inputs")


def ids(level: int) -> tuple[str, ...]:
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    return tuple(i for i in TABLE if i in CONTRACT or i in solar.CHECKS[level])


def table(level: int) -> list[dict]:
    return [{"id": i, "title": TABLE[i][2], "group": TABLE[i][0], "weight": TABLE[i][1]}
            for i in ids(level)]


def rows(texts, plan) -> tuple[list[dict], str, str]:
    """Judge the logs once and return (rows, verdict, void text).

    `texts` are the two solar.log texts of one evaluation. One row {"id", "ok", "shown",
    "detail"} per run check of the plan's level, in reading order; `shown` is False for a
    check whose situation never came up in a run that failed elsewhere. A void run has no rows.
    """
    if len(texts) != len(plan["runs"]):   # the judge alone would judge a single log
        return [], "void", "a run is missing"
    verdict, _, why, _ = judge.judge_logs_text(texts, plan)
    if verdict == "void":
        return [], "void", why if isinstance(why, str) else "; ".join(why.values())
    level = plan["level"]
    out = []
    for i in ids(level):
        if i not in solar.CHECKS[level] or i == "host-tests":
            continue
        reason = why.get(i)
        out.append({"id": i, "ok": reason is None, "shown": not isinstance(reason, solar.NotShown),
                    "detail": str(reason) if reason else "passed"})
    return out, verdict, ""


def record(results, texts, plan) -> tuple[str, str]:
    """Write the run checks of rows() into labkit's Results; return (verdict, void text)."""
    found, verdict, why = rows(texts, plan)
    for row in found:
        if row["id"] == "run-completes":  # labkit.completion has recorded it
            continue
        group, weight, title = TABLE[row["id"]]
        if row["shown"]:
            results.check(row["id"], title, row["ok"], group=group, weight=weight,
                          detail=row["detail"])
        else:
            results.not_shown(row["id"], title, row["detail"], group=group, weight=weight)
    return verdict, why
