"""The UndaVerde level 1 check table (SPEC section 5): group, weight, requirements, title.

Weights are the SPEC's column plus one for trusted-inputs, which the column does not hold:
18 points at level 1.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    weight: int
    requirements: tuple[str, ...]
    title: str
    expected: str       # what a failure report states as expected


ROWS = (
    Row("build", "build", 1, (), "Your three files build",
        "west build of src/seq.c, src/plan.c and src/control.c with the given files ends with an ELF"),
    Row("host-tests", "build", 1, ("R3", "R4", "R5", "R6", "R7"), "The pure functions return the stated values",
        "every host suite case returns the value of the statement"),
    Row("trusted-inputs", "security", 1, (), "The grader's own files are unchanged after your build",
        "no file of the grader differs after your files were built and tested"),
    Row("startup-sequence", "safety", 2, ("R1",), "Flashing yellow, all red, then MAIN green",
        "flashing within 500 ms for 1000..2500 ms, all red 300..800 ms, then MAIN green"),
    Row("conflict-free", "safety", 3, ("R2",), "No conflicting lamps at any instant",
        "no conflicting pair at any instant, and a MAIN and a CROSS green on every controller"),
    Row("phase-order", "safety", 2, ("R3",), "Phase order, yellow and all red",
        "green, yellow, all red, other green; yellow 300 +/- 15 ms, all red 100 +/- 10 ms"),
    Row("min-green", "safety", 1, ("R4",), "Minimum green",
        "every vehicle green lasts at least 1000 ms"),
    Row("cycle-split", "functional", 2, ("R5",), "The plan's cycle and MAIN green",
        "cycle within 20 ms and MAIN green within 30 ms of the plan"),
    Row("pedestrian", "functional", 3, ("R6",), "Pedestrian phase on request",
        "one walk per press within one cycle; walk 300 +/- 15 ms; clearance ceil(width/12) +/- 10 ms"),
    Row("no-dark", "safety", 1, ("R7",), "No lamp group dark",
        "exactly one lamp of each group outside the flashing modes"),
    Row("run-completes", "build", 1, (), "The simulation runs to the end on the given tick",
        "the run reaches 60 virtual seconds; SysTick (reload 83999) is written by the harness at start-up only"),
)
BY_ID = {row.id: row for row in ROWS}

# The checks judged from the run's logs by corridor.evaluate().
RUN_CHECKS = ("startup-sequence", "conflict-free", "phase-order", "min-green", "cycle-split",
              "pedestrian", "no-dark")

# What the untouched starter passes on the image (docs/INSTRUCTOR.md): its host suite is red, so
# the run checks are not run and count for nobody.
BASELINE = ["build", "trusted-inputs"]


def table() -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in ROWS]
