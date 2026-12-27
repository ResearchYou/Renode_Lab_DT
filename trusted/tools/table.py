"""The UndaVerde check table (SPEC section 5 with uv12's split): level, group, weight,
requirements, title.

Levels add up: a level lists every check of the levels below it. Weights are the SPEC's column
plus one for trusted-inputs, which the column does not hold: 18, 34 and 39 points.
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
    level: int = 1      # the lowest level that judges it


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
        "the run reaches its virtual end; SysTick (reload 83999) is written by the harness at start-up only"),
    Row("bus-filter", "security", 2, ("R8",), "Bad and foreign frames have no effect",
        "no flash or restart from a frame with a bad CRC or another address; the cycle goes on", 2),
    Row("corridor-offset", "timing", 3, ("R9",), "MAIN green on the corridor grid",
        "every MAIN green from 14 s starts within 5 ms of its offset in corridor time", 2),
    Row("slew-limit", "timing", 2, ("R9",), "Corrections are gradual",
        "the cycle length changes by at most 6 ms from one cycle to the next", 2),
    Row("green-wave", "functional", 4, ("R10",), "The green wave",
        "a platoon from controller 0 finds green at 1, 2 and 3; band at least 75 % of MAIN green", 2),
    Row("holdover-silence", "robustness", 2, ("R13",), "Carry on when the centre is silent",
        "no flash while the centre is silent; MAIN greens stay within 5 ms of their offsets", 2),
    Row("fail-safe-flash", "safety", 3, ("R14",), "Fail-safe flash and RESET",
        "flashing within 200 ms of the lamp fault until RESET, then the start-up sequence", 2),
    Row("plan-change", "functional", 2, ("R11",), "A new plan at a cycle boundary",
        "a MAIN green on the new plan's grid within two new cycles of the PLAN frame", 3),
    Row("preemption", "safety", 3, ("R12",), "Emergency preemption",
        "commanded green within 2500 ms, held until RELEASE, back in the wave within two cycles", 3),
)
BY_ID = {row.id: row for row in ROWS}


def rows(level: int) -> tuple[Row, ...]:
    """The rows of a level, in the order of the report."""
    return tuple(row for row in ROWS if row.level <= level)


def run_checks(level: int) -> tuple[str, ...]:
    """The checks judged from the run's logs by corridor.evaluate()."""
    return tuple(row.id for row in rows(level)
                 if row.id not in ("build", "host-tests", "trusted-inputs", "run-completes"))


RUN_CHECKS = run_checks(1)

# What the untouched starter passes on the image (docs/INSTRUCTOR.md): its host suite is red, so
# the run checks are not run and count for nobody.
BASELINE = ["build", "trusted-inputs"]


def table(level: int = 1) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weight} for r in rows(level)]
