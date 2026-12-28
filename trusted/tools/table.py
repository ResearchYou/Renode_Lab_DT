"""The StackWatch check table (SPEC section 5): level, group, weight and title of every check.

Level 2 lists every check of level 1. Weights are the model's, plus one for trusted-inputs:
24 points at level 1, 36 at level 2.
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
    Row("build", "build", 1, 1, "Your two files build",
        "west build of your two files with the given ones ends with an ELF"),
    Row("host-tests", "build", 1, 1, "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, 1, "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("record-written", "functional", 3, 1, "Every crash leaves one new valid record",
        "exactly one new valid record in the store at the reset"),
    Row("record-content", "functional", 3, 1, "The record says what happened",
        "the kind, context, job, code, pc and lr of the crash"),
    Row("ring-sequence", "functional", 3, 1, "The records are numbered and the last ones are kept",
        "the number grows by one a crash; the last three records survive everything"),
    Row("boot-report", "functional", 3, 1, "Every boot reports the newest record",
        "one 39-byte report with the newest valid record, within 20 ms of the reset"),
    Row("safe-state", "functional", 3, 1, "The pump is off at once when the firmware dies",
        "the pump off within 1000 us of the fault and not on again in that life"),
    Row("restart-hold", "functional", 3, 1, "The pump waits for the acknowledgement",
        "pump off while a record is not acknowledged, on within 20 ms otherwise"),
    Row("quiet-life", "functional", 2, 1, "A healthy life changes nothing",
        "no record changes and the pump stays on in a life without a fault"),
    Row("overflow", "functional", 3, 2, "A stack overflow is recorded",
        "the pump off within 3000 us of the last depth line and a record of kind 3 with the job"),
    Row("supervision", "functional", 3, 2, "A job that does not return is recorded",
        "the pump off within 100 ms of the job's start and a record of kind 4; no healthy job taken for hung"),
    Row("cut", "functional", 3, 2, "A cut write loses nothing older",
        "after a torn record the report names the newest complete one and the slot is used again"),
    Row("silent-death", "functional", 3, 2, "A death that left nothing is named at the next boot",
        "one record of kind 5 naming the job, complete before the boot report, which carries it"),
    Row("run-completes", "build", 1, 1, "The simulation runs to its end",
        "the run reaches the end of its plan within its processor budget"),
)
BY_ID = {row.id: row for row in ROWS}

# The scenario's declared baseline per level (scenario.yaml): what the graded untouched starter passes.
BASELINE = {1: ["build", "trusted-inputs"],
            2: ["build", "host-tests", "trusted-inputs", "record-written", "record-content", "ring-sequence",
                "boot-report", "safe-state", "quiet-life", "cut", "run-completes"]}


def rows(level: int) -> tuple[Row, ...]:
    """The rows of a level, in the order of the report."""
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    """The checks judged from the run."""
    return tuple(row.id for row in rows(level) if row.id not in ("build", "host-tests", "trusted-inputs"))


def table(level: int) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]
