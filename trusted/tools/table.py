"""The QuietTick check table (SPEC section 5): level, group, weight and title of every check.

Level 2 lists every check of level 1 plus pulse-cost, period-change and deferred-deadline
(SPEC section 5 and L2-SUBJECT section 3). Weights are the SPEC's plus one for trusted-inputs:
21 points at level 1, 29 at level 2.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    weight: int
    level: int          # the lowest level that judges it
    title: str
    expected: str       # what a failure report states as expected


ROWS = (
    Row("build", "build", 1, 1, "Your files build",
        "west build of your files with the given ones ends with an ELF"),
    Row("host-tests", "build", 1, 1, "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, 1, "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("answers", "functional", 3, 1, "Every request is answered once with the right bytes",
        "one answer to each request, after its last byte, with its nonce and check value"),
    Row("answer-deadline", "functional", 2, 1, "Every answer comes in time",
        "the first answer byte within 2000 us of the request's last byte"),
    Row("deferred-deadline", "functional", 3, 2, "A deferred answer comes in its window",
        "the first answer byte from t to t + 1600 us after the request's last byte"),
    Row("pulse-count", "functional", 3, 1, "The pulse count is right",
        "every pulse up to the request, at most every pulse up to the answer"),
    Row("temp-value", "functional", 2, 1, "The temperature is the last one read",
        "the answer carries the last temperature read"),
    Row("temp-grid", "functional", 3, 1, "The temperature is read on the grid and only there",
        "one read from 600 us before to 2000 us after each grid instant, no other"),
    Row("idle-cost", "functional", 4, 1, "The processor rests when there is nothing to do",
        "instructions a second in the quiet windows within the level's limit, while working"),
    Row("pulse-cost", "functional", 2, 2, "A burst of pulses is cheap",
        "at most 5000 instructions a pulse, and the pulses taken during the burst"),
    Row("period-change", "functional", 3, 2, "The period command changes the grid without losing a read",
        "the next instant of the old grid, then every new period from it; the command answered"),
    Row("run-completes", "build", 1, 1, "The simulation runs to its end",
        "the run reaches 30 virtual s within its processor budget"),
)
BY_ID = {row.id: row for row in ROWS}

# The scenario's declared baseline per level (scenario.yaml): what the graded untouched starter passes.
BASELINE = {1: ["build", "trusted-inputs"], 2: ["build", "trusted-inputs"]}


def rows(level: int) -> tuple[Row, ...]:
    """The rows of a level, in the order of the report."""
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    """The checks judged from the run."""
    return tuple(row.id for row in rows(level) if row.id not in ("build", "host-tests", "trusted-inputs"))


def table(level: int) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]
