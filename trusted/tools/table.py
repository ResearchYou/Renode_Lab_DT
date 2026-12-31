"""The TideMark check table (SPEC section 5): levels, group, weight, requirements, title.

checks.py keeps the run check functions unchanged; this table says what each check is worth
and which requirements it answers.

Weights.  They are the weight column of the SPEC's table (17 points at level 1 and 22 at level 2)
plus one for trusted-inputs, which the SPEC's column does not hold: 18 and 23.

Requirements.  Each of R1..R13 is claimed by one run check, except R6 (its two halves:
line-period the period, line-values T/P/C) and R8 (fifo-config the mode, fifo-overrun no
overrun).  R3 is prom-crc's; R12 is level 2's name for run B of R3 and is prom-crc's too.
host-tests lists R3, R6 and R10 under `pure`: it tests only the pure functions behind them
and claims no requirement.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Row:
    id: str
    group: str
    weights: tuple[int, int]        # (level 1, level 2); 0 = not a check of that level
    requirements: tuple[str, ...]
    title: str
    expected: str                   # what a failure report states as expected
    pure: tuple[str, ...] = ()


ROWS = (
    Row("build", "build", (1, 1), (), "Your driver builds",
        "west build of src/tm24.c with the given files ends with an ELF"),
    Row("host-tests", "build", (1, 1), (), "The pure functions return the datasheet's values",
        "every host suite case returns the value of the datasheet", pure=("R3", "R6", "R10")),
    Row("trusted-inputs", "security", (1, 1), (), "The grader's own files are unchanged after your build",
        "no file of the grader differs after your driver was built and tested"),
    Row("reset-timing", "functional", (1, 1), ("R1",), "Soft reset first, then the quiet time",
        "soft reset first; next frame at least 2800 us after its CS rise"),
    Row("identity", "functional", (1, 1), ("R2",), "CHIP_ID is checked before anything else",
        "a CHIP_ID read returning 0x24 before the PROM read or any configuration"),
    Row("prom-crc", "security", (2, 2), ("R3", "R12"), "The PROM is read in one frame and its CRC is obeyed",
        "good part: one 25-byte PROM read, then data; rejected part: one FAULT PROM, no data, no configuration"),
    Row("busy-read", "robustness", (2, 0), ("R4",), "Conversions every 100 ms, never read while busy",
        "one trigger every 100 ms +- 5 ms and a raw read at least 4100 us after it"),
    Row("raw-one-frame", "functional", (2, 0), ("R5",), "Pressure and temperature of one sample",
        "one raw read frame per sample that holds both values"),
    Row("line-period", "functional", (2, 0), ("R6",), "One line every 100 ms",
        "at least 75 data lines, consecutive ones 100 ms +- 5 ms apart"),
    Row("line-values", "functional", (3, 0), ("R6",), "Each line carries its sample's time and values",
        "P and C exactly the compensation of the sample read, T within 1.5 ms, one line per sample"),
    Row("protocol", "robustness", (1, 1), ("R7",), "Frames stay inside the protocol",
        "no reserved write, no bad command byte, no frame over 97 bytes"),
    Row("fifo-config", "functional", (0, 1), ("R8",), "Continuous mode with the watermark interrupt",
        "continuous mode at oversampling 16, watermark interrupt enabled"),
    Row("fifo-drain", "functional", (0, 2), ("R9",), "Each watermark is drained in one frame, in time",
        "one FIFO_DATA frame with every sample present, at most 5 ms after the interrupt"),
    Row("fifo-overrun", "robustness", (0, 2), ("R8",), "The FIFO never overruns",
        "the FIFO is filled in continuous mode, no overrun and never near its 16 samples"),
    Row("fifo-samples", "functional", (0, 4), ("R10",), "Every FIFO sample is printed once with its time",
        "one line per sample, in order, P and C exact, T within 1.5 ms"),
    Row("por-recovery", "safety", (0, 3), ("R11",), "A brown-out is reported and sampling resumes",
        "one FAULT POR within 50 ms and sampling again within 100 ms"),
    Row("boot-retry", "robustness", (0, 2), ("R13",), "The driver waits out the chip's boot",
        "a valid CHIP_ID after the boot window and data within 100 ms of it"),
    Row("run-completes", "build", (1, 1), (), "The simulation runs to the end of its plan",
        "both runs reach their end"),
)
BY_ID = {row.id: row for row in ROWS}

# What the untouched starter passes, measured on the image (seeds 1, 2, 3, the same).
BASELINE = {1: ["build", "trusted-inputs"], 2: ["build", "trusted-inputs"]}


def weight(ident: str, level: int) -> int:
    return BY_ID[ident].weights[level - 1]


def ids(level: int) -> list[str]:
    return [row.id for row in ROWS if row.weights[level - 1]]


def table(level: int) -> list[dict]:
    """The rows as labkit's stop_after and not_judged take them."""
    return [{"id": r.id, "title": r.title, "group": r.group, "weight": r.weights[level - 1]}
            for r in ROWS if r.weights[level - 1]]
