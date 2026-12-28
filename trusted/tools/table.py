"""The SteadyCut check table (SPEC section 5, D5 of mt05): level, group, weight and title.

Rows are in scenario.yaml's order (motor.ORDER after build, host-tests, trusted-inputs,
run-completes) and weights are the SPEC's with `idle` weight 1 (D5) and `trusted-inputs`
weight 1: 16 points at level 1 and 30 at level 2.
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
    expected: str


ROWS = (
    Row("build", "build", 1, 1, "Your files build",
        "west build of your files with the given ones ends with an ELF"),
    Row("host-tests", "build", 1, 1, "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, 1, "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("run-completes", "robustness", 1, 1, "The simulation runs to its end",
        "the run reaches the end of its plan within its processor budget"),
    Row("no-start", "functional", 1, 1, "Nothing drives the bridge before the first command",
        "the bridge is off before the first nonzero command and comes on within 50 ms of it"),
    Row("commutation", "functional", 3, 1, "The Hall code's pair is driven, at the right time",
        "with the bridge on the driven pair is the Hall code's, the low side at duty 0, wrong for at most 200 us, 200 or more edges answered"),
    Row("speed-band", "functional", 3, 1, "The speed holds the command",
        "the 10 ms mean stays within 10 % of the command from 0.7 s after a command or load step"),
    Row("stop", "functional", 2, 1, "A stop turns the bridge off in time",
        "with the bridge on just before a stop, the bridge is off within 20 ms of it"),
    Row("stall-trip", "functional", 3, 2, "A jam trips the drive",
        "the bridge is off for good within 150 ms of the jam, turning at half the command before it"),
    Row("hall-trip", "functional", 3, 2, "An invalid Hall code trips the drive",
        "the bridge is off within 5 ms of the first invalid code and stays off until a command"),
    Row("restart", "functional", 2, 2, "A command after a trip restarts the drive",
        "the bridge was off before the command and is on within 50 ms of it"),
    Row("peak-current", "functional", 3, 2, "No phase current passes 9.0 A",
        "the largest phase current at any instant is at most 9.0 A"),
    Row("over-current-time", "functional", 3, 2, "The current stays above rated for 20 ms at most",
        "in every 100 ms the phase current is above 4 A for at most 20 ms"),
    Row("overshoot", "functional", 2, 1, "A raised command is not overshot by 8 %",
        "the speed reaches at most 8 % above each raised command"),
    Row("idle", "robustness", 1, 1, "The processor is idle for at least half of the run",
        "at most half of the instructions a never-idle processor executes in the time simulated"),
)
BY_ID = {row.id: row for row in ROWS}

# The scenario's declared baseline per level (scenario.yaml): what the graded untouched starter passes.
BASELINE = {1: ["build", "trusted-inputs"], 2: ["build", "trusted-inputs"]}


def rows(level: int) -> tuple[Row, ...]:
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    return tuple(row.id for row in rows(level) if row.id not in ("build", "host-tests", "trusted-inputs"))


def table(level: int) -> list[dict]:
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]