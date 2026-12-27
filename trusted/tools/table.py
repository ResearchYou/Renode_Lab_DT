"""The TimeCage check table (SPEC section 5): level, group, weight and title of every check.

Levels add up: a level lists every check of the levels below it. Weights are the SPEC's column
plus one for trusted-inputs, which the column does not hold: 18, 34 and 38 points.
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
        "west build of src/sched.c and src/sched_pure.c with the given files ends with an ELF"),
    Row("host-tests", "build", 1, 1, "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, 1, "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("analysis", "functional", 3, 1, "The analysis of every table",
        "order, response times and verdict of every presented table, then START"),
    Row("release-once", "functional", 3, 1, "Every release runs exactly once",
        "each step once, none after CAGE_DONE, no start earlier than 400 us before it is due"),
    Row("release-latency", "functional", 2, 1, "Releases start on their grid",
        "the processor is never idle for more than 500 us while a release is due"),
    Row("deadline", "functional", 3, 1, "Every release meets its deadline",
        "every release that does not overrun completes within its relative deadline"),
    Row("priority", "functional", 3, 1, "Deadline-monotonic pre-emption",
        "at most one step of a lower priority job while a higher one is due and unfinished"),
    Row("critical-deadline", "safety", 4, 2, "The critical job never misses",
        "every release of the critical job meets its deadline while others overrun"),
    Row("budget-cut", "safety", 3, 2, "An overrunning release is cut at its budget",
        "an overrun is cut from its budget to one tick later; a release that behaves is never cut"),
    Row("overrun-report", "functional", 2, 2, "Each cut is reported once",
        "one report for each cut release, within 500 us of the cut, and no other"),
    Row("mode-change", "functional", 3, 2, "The emergency table",
        "from a trigger the emergency table applies to releases due one critical period later"),
    Row("mode-return", "functional", 2, 2, "The return to the normal table",
        "from command 0 the normal table applies to releases due one critical period later"),
    Row("miss-report", "robustness", 2, 2, "Late releases are reported",
        "one miss report for each late release, from its deadline to 1 ms after completion"),
    Row("stuck-cut", "safety", 4, 3, "A release that never returns is cut",
        "cut at most 3 ticks after its budget is used, nothing of it runs after the report"),
    Row("run-completes", "build", 1, 1, "The simulation runs to its end",
        "the run reaches 20 virtual s within its processor budget, without a flood of useless accesses"),
)
BY_ID = {row.id: row for row in ROWS}

# The scenario's declared baseline per level (scenario.yaml): what the graded untouched starter passes.
# Level 3 adds no pure function, so its starter's host suite is green and its run is flown.
BASELINE = {1: ["build", "trusted-inputs"],
            2: ["build", "trusted-inputs"],
            3: ["build", "host-tests", "trusted-inputs", "analysis", "run-completes"]}


def rows(level: int) -> tuple[Row, ...]:
    """The rows of a level, in the order of the report."""
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    """The checks judged from the run's log by cage.evaluate()."""
    return tuple(row.id for row in rows(level) if row.id not in ("build", "host-tests", "trusted-inputs"))


def table(level: int) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]
