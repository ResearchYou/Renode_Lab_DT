#!/usr/bin/env python3
"""docs/margins.json from the logs of reference runs: how far the worst run is from each limit.

    margins.py --image TAG [--image TAG] --commit SHA --level 1 DIR [--level 2 DIR ...] [-o docs/margins.json]

DIR is the --out of a `lab batch --full-output`; a level may have several. Its runs are the folders with
n1.log to n5.log whose row starts with "reference". The numbers come from the grader's own lines; where a
line has none, the grader runs again with a tighter limit until the run fails.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "trusted/tools"))

import plc_report

Lines = dict[str, str]


@dataclass
class Row:
    check: str
    quantity: str
    unit: str
    sense: str
    limit: float
    read: Callable[[Lines, Path], list[float]]
    scale: float | None = None  # the allowed range, where the size of the limit says nothing


def found(check: str, pattern: str, change: Callable[[float], float] = lambda value: value) -> Callable[[Lines, Path], list[float]]:
    return lambda lines, _: [change(float(value)) for value in re.findall(pattern, lines[check])]


def tightest(check: str, constant: str) -> Callable[[Lines, Path], list[float]]:
    """The smallest value of the grader's constant, in steps of 0.05 s, that the run still passes."""
    def read(_: Lines, logs: Path) -> list[float]:
        full = getattr(plc_report, constant)
        steps = round(full / 0.05)
        try:
            for step in range(steps - 1, -1, -1):
                setattr(plc_report, constant, step * 0.05)
                if judge(logs)[check].startswith("FAIL"):
                    return [(step + 1) * 0.05]
        finally:
            setattr(plc_report, constant, full)
        return [0.0]
    return read


def as_read(read: Callable[[Lines, Path], list[float]]) -> Callable[[Lines, Path], list[float]]:
    """The level times with the half STATE period the grader allows on top of LEVEL_REACT_S."""
    return lambda lines, logs: [value + plc_report.LEVEL_READ_SLACK_S for value in read(lines, logs)]


def coverage(lines: Lines, _: Path) -> list[float]:
    pairs = re.findall(r"scheduled (\d+) seen (\d+)", lines["poll-coverage"])
    return [max(0.0, 100 * (1 - int(seen) / int(due))) for due, seen in pairs]


def dose_error(lines: Lines, _: Path) -> list[float]:
    """Of the first dose after F10 where one number is asked for (a limit 2 mL/h wide)."""
    out = []
    for dose, low, high in re.findall(r"new dose (\d+) mL/h at [\d.]+ s \(limit ([\d.]+)\.\.([\d.]+)\)", lines["failsafe-dose"])[:1]:
        if float(high) - float(low) < 2.15:
            out.append(abs(float(dose) - (float(low) + float(high)) / 2))
    return out


def reopen_early(lines: Lines, _: Path) -> list[float]:
    return [max(0.0, 2.0 - float(quiet)) for quiet in re.findall(r"([\d.]+) s after the first answer", lines["interlock-invalid"])]


ROWS = [
    Row("poll-period", "lateness of a poll of 200 ms, p95", "ms", "max", 60, found("poll-period", r"p95 (\d+) ms", lambda ms: ms - 200)),
    Row("poll-period", "median period, distance from 200 ms", "ms", "max", 20, found("poll-period", r"median (\d+) ms", lambda ms: abs(ms - 200))),
    Row("poll-coverage", "scheduled requests of a unit that are missing", "%", "max", 10, coverage),
    Row("hmi-heartbeat", "mean gap between beats", "s", "max", 1.15, found("hmi-heartbeat", r"mean gap ([\d.]+) s")),
    Row("response-timeout", "longest distance of a retry", "ms", "max", 200, found("response-timeout", r"max (\d+)\)"), 150),
    Row("response-timeout", "shortest distance of a retry", "ms", "min", 50, found("response-timeout", r"min (\d+),"), 150),
    Row("response-timeout", "longest wait for a probe", "ms", "max", 1200, found("response-timeout", r"next probe (\d+) ms")),
    Row("corrupt-frame-rejected", "time to the next poll", "ms", "max", 300, found("corrupt-frame-rejected", r"(\d+) ms(?=,| \()")),
    Row("offline-detected", "bit 0 set after the silence begins", "ms", "max", 1000, found("offline-detected", r"bit 0 after (\d+) ms")),
    Row("offline-detected", "bit 0 cleared after the silence ends", "ms", "max", 1500, found("offline-detected", r"cleared after (\d+) ms")),
    Row("busy-retry", "wait after a busy answer", "ms", "min", 50, found("busy-retry", r"(\d+) ms shortest")),
    Row("busy-retry", "setpoint applied after the last busy answer", "ms", "max", 1000, found("busy-retry", r"applied (\d+) ms after")),
    Row("noise-resync", "next valid request after the burst", "ms", "max", 500, found("noise-resync", r"next request (\d+) ms")),
    Row("bus-utilization", "share of the time a byte is on the bus", "%", "max", 50, found("bus-utilization", r"^PASS\s+\S+\s+([\d.]+) %")),
    Row("level-band", "highest level", "mm", "max", 2200, found("level-band", r"\.\.(\d+) mm"), 400),
    Row("level-band", "lowest level", "mm", "min", 800, found("level-band", r"level (\d+)\.\."), 400),
    Row("level-hysteresis", "reaction to a level, read from STATE lines 0.2 s apart", "s", "max",
        plc_report.LEVEL_REACT_S + plc_report.LEVEL_READ_SLACK_S, as_read(tightest("level-hysteresis", "LEVEL_REACT_S"))),
    Row("chlorine-band", "time inside 0.50..1.00 mg/L", "%", "min", 82, found("chlorine-band", r"(\d+)% in"), 18),
    Row("chlorine-band", "longest time below 0.20 mg/L", "s", "max", 2.5, found("chlorine-band", r"low run ([\d.]+) s")),
    Row("chlorine-band", "settled chlorine, distance from 0.80 mg/L", "mg/L", "max", 0.02,
        lambda lines, _: [abs(int(value) - 80) / 100 for value in re.search(r"true cl (\d+)\.\.(\d+)", lines["chlorine-band"]).groups()]),  # type: ignore[union-attr]
    Row("dose-response", "rise of the dose in 10 s", "mL/h", "min", 16, found("dose-response", r"rise (-?\d+) mL/h")),
    Row("dose-antiwindup", "dose 0.7 s after the over-report", "mL/h", "min", 22, found("dose-antiwindup", r"over-report (\d+) mL/h")),
    Row("turbidity-interlock", "valve closed after the first reading above 4.00 NTU", "ms", "max", 500, found("turbidity-interlock", r"close (\d+) ms")),
    Row("interlock-invalid", "valve reopened before the 2 s are over", "s", "max", 0.1, reopen_early),
    Row("failsafe-dose", "180 mL/h after the silence begins", "s", "max", 1.0, tightest("failsafe-dose", "FAILSAFE_DELAY_S")),
    Row("failsafe-dose", "first new dose after F10, distance from 190 + 8 * error", "mL/h", "max", 1.0, dose_error),
    Row("alarm-word", "alarm word and state after the plant", "s", "max", 1.0, tightest("alarm-word", "ALARM_WORD_LAG_S")),
    Row("pump-overtemp", "pump off after the fault code", "s", "max", 1.0, tightest("pump-overtemp", "OVERTEMP_REACT_S")),
    Row("pump-cycling", "pump starts", "starts", "max", 6, found("pump-cycling", r"(\d+) pump starts")),
]
# they pass or fail on something that is there or not
NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes", "crc-valid", "register-map", "frame-gap",
               "scada-mirror", "dose-clamp", "level-invalid-hold"]


def judge(logs: Path) -> Lines:
    return {line.split()[1]: line for line in plc_report.report(logs)}


def margin(row: Row, worst: float) -> float:
    room = row.limit - worst if row.sense == "max" else worst - row.limit
    return round(room / (row.scale or abs(row.limit)), 3)


def table(runs: dict[str, Path], level: int, drawn: str) -> list[dict[str, Any]]:
    lines = {name: judge(logs) for name, logs in runs.items()}
    for name, verdicts in lines.items():
        bad = [line for line in verdicts.values() if line.startswith("FAIL")]
        if bad:
            raise SystemExit(f"{name} is no passing reference run: {bad[0]}")
    out = []
    for row in ROWS:
        values = [(value, name) for name, logs in runs.items() for value in row.read(lines[name], logs)]
        if not values:
            raise SystemExit(f"no run gives {row.check}: {row.quantity}")
        worst, name = (max if row.sense == "max" else min)(values)
        entry = {"check": row.check, "level": level, "quantity": row.quantity, "unit": row.unit, "sense": row.sense,
                 "limit": row.limit, "worst": round(worst, 3), "worst_draw": name, "draws": len(runs), "drawn": drawn,
                 "margin": margin(row, worst)}
        if row.scale:
            entry["scale"] = row.scale
        out.append(entry)
    return out


def reference_runs(folder: Path) -> dict[str, Path]:
    """Run folders under `folder`, named after the batch and the row."""
    found_runs = {}
    for log in sorted(folder.rglob("n5.log")):
        row = next((part for part in reversed(log.parts) if part.startswith("reference")), None)
        if row is not None:
            found_runs[f"{folder.name}/{row}"] = log.parent
    return found_runs


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", action="append", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("--level", nargs=2, action="append", required=True, metavar=("LEVEL", "DIR"))
    parser.add_argument("-o", "--output", type=Path, default=ROOT / "docs/margins.json")
    args = parser.parse_args()
    margins = []
    for level in sorted({level for level, _ in args.level}):
        runs: dict[str, Path] = {}
        for _, folder in (pair for pair in args.level if pair[0] == level):
            runs |= reference_runs(Path(folder))
        margins += table(runs, int(level), "rows " + ", ".join(runs))
    data = {"schema": "lab.margins/1", "commit": args.commit, "image": args.image if len(args.image) > 1 else args.image[0],
            "margins": margins, "not_numeric": NOT_NUMERIC}
    args.output.write_text(json.dumps(data, indent=1) + "\n")
    for entry in margins:
        print(f"{entry['margin']:7.3f} L{entry['level']} {entry['check']}: {entry['quantity']} {entry['worst']} (limit {entry['limit']} {entry['unit']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
