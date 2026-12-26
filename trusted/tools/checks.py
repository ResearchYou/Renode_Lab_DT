#!/usr/bin/env python3
"""The check table of CarpatSat (SPEC section 5) and the mapping from check_run.py's
requirements R1 to R15 onto it.

A check id is what results.json, scenario.yaml and the report use.  Each of the fifteen
requirements belongs to exactly one check; `bus-discipline` is the one run check that does
not come from check_run.py (it reads the frame ids and times the trusted bus logged):

    hk-packets        R1, R2          commands-refused   R5, R6
    hk-truth          R3              safe-mode          R7, R8
    commands-accepted R4              mode-logic         R9, R10

R5 is the whole answer-code table of check_run.py (code 0 accepted and the refusals); it is
attributed to commands-refused, where the nearest rejected cases live.  R1 and R2 are both
headers/periods of the housekeeping stream; R7/R8 and R9/R10 stay with their check as in the
SPEC table.  Every requirement R1 to R15 is in exactly one row below.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# id: (labkit group, weight at level 1, weight at level 2, title, requirements covered)
TABLE: dict[str, tuple[str, int, int, str, tuple[str, ...]]] = {
    "build": ("build", 1, 1, "The firmware builds", ()),
    "native-tests": ("build", 1, 1, "Your functions return the right values on the host", ()),
    "trusted-inputs": ("security", 1, 1, "The grader's own files are unchanged after your build", ()),
    "run-completes": ("robustness", 1, 1, "The simulation runs to the end of its plan", ()),
    "hk-packets": ("functional", 3, 2, "Housekeeping packets every second with a valid CCSDS header", ("R1", "R2")),
    "hk-truth": ("functional", 3, 2, "Housekeeping carries the values the units sent", ("R3",)),
    "commands-accepted": ("functional", 3, 2, "Accepted telecommands are acknowledged in time", ("R4",)),
    "commands-refused": ("security", 4, 4, "Bad telecommands are refused with the right code and window", ("R5", "R6")),
    "safe-mode": ("safety", 3, 3, "SAFE below 40.0 % and leave it only by command at 55.0 %", ("R7", "R8")),
    "mode-logic": ("functional", 3, 2, "Modes follow the rate thresholds and switches follow the mode table", ("R9", "R10")),
    "bus-discipline": ("robustness", 1, 1, "Only the OBC's ids, a keepalive every 600 ms and at most 60 frames/s", ()),
    "energy-floor": ("safety", 0, 3, "True charge stays above 50.0 % after the first NOMINAL", ("R11",)),
    "payload-yield": ("efficiency", 0, 3, "Payload time is at least half of the best schedule", ("R12",)),
    "power-cut": ("robustness", 0, 4, "State survives both power cuts and the replay is refused", ("R13",)),
    "latch-up": ("safety", 0, 2, "A latch-up clears the payload and normal transients do not", ("R14",)),
    "adcs-recovery": ("robustness", 0, 2, "A silent ADCS is switched off and comes back", ("R15",)),
}

RUN_CHECKS = ("hk-packets", "hk-truth", "commands-accepted", "commands-refused", "safe-mode",
              "mode-logic", "bus-discipline", "energy-floor", "payload-yield", "power-cut",
              "latch-up", "adcs-recovery")

# What each requirement result of check_run.judge belongs to.  See the module docstring.
REQUIREMENT_CHECK = {
    "R1": "hk-packets", "R2": "hk-packets",
    "R3": "hk-truth",
    "R4": "commands-accepted",
    "R5": "commands-refused", "R6": "commands-refused",
    "R7": "safe-mode", "R8": "safe-mode",
    "R9": "mode-logic", "R10": "mode-logic",
    "R11": "energy-floor",
    "R12": "payload-yield",
    "R13": "power-cut",
    "R14": "latch-up",
    "R15": "adcs-recovery",
}

# Measured from the starter rows on the cluster; the old baseline of cs09 was build,
# trusted-inputs, run-completes and bus-discipline, kept here until the cs10 rows are measured.
BASELINE = {
    1: ("build", "trusted-inputs", "run-completes", "bus-discipline"),
    2: ("build", "trusted-inputs", "run-completes", "commands-accepted", "safe-mode",
        "bus-discipline", "energy-floor"),
}

# The quantity names recorded in results.json metrics for docs/margins.json.
QUANTITY = {
    "R1": "HK period jitter", "R2": "wrong packet headers or lengths",
    "R3": "stale value age", "R4": "ACK latency",
    "R5": "wrong answer codes", "R6": "counter window errors",
    "R7": "SAFE trip latency", "R8": "leave SAFE latency",
    "R9": "wrong mode packets", "R10": "switch latency",
    "R11": "lowest true charge after NOMINAL", "R12": "payload share of best",
    "R13": "recovery after a power cut", "R14": "payload off after latch-up",
    "R15": "ADCS off after silence",
}
BUS_MAX_GAP_MS = 600
BUS_MAX_FPS = 60


def table(level: int) -> list[dict[str, Any]]:
    """The check table as labkit's stop_after takes it for one level."""
    return [{"id": ident, "title": row[3], "group": row[0], "weight": row[level]}
            for ident, row in TABLE.items() if row[level]]


def ids_at(level: int) -> tuple[str, ...]:
    return tuple(ident for ident, row in TABLE.items() if row[level])


def baseline(level: int) -> tuple[str, ...]:
    return BASELINE.get(level, ())


@dataclass
class Finding:
    id: str
    ok: bool
    detail: str
    expected: str = ""
    actual: str = ""
    at: list[float] = field(default_factory=list)
    metrics: list[tuple[str, float, str, str, float]] = field(default_factory=list)


def _expected(r: Any) -> str:
    sign = "<=" if r.sense == "max" else ">="
    return f"{sign} {r.limit:g} {r.unit}"


def _actual(r: Any) -> str:
    return "no value" if r.worst is None else f"{r.worst:g} {r.unit}"


def _bounds(rid: str, r: Any) -> tuple[str, str, str, str, float]:
    return (QUANTITY.get(rid, rid), r.worst, r.unit, r.sense, r.limit)


def _from_requirements(ident: str, rids: list[str], results: dict[str, Any]) -> Finding:
    parts = [results[rid] for rid in rids]
    failed = [(rid, r) for rid, r in zip(rids, parts) if not r.ok]
    ok = not failed
    lines = [r.line(rid).strip() for rid, r in zip(rids, parts)]
    detail = "; ".join(lines)
    metrics = [(f"{ident}.{QUANTITY.get(rid, rid)}", r.worst, r.unit, r.sense, r.limit)
               for rid, r in zip(rids, parts) if r.worst is not None]
    if ok:
        return Finding(ident, True, detail, metrics=metrics)
    rid, r = failed[0]
    reason = f" [{rid}] {r.reason}" if r.reason else f" [{rid}]"
    at = [r.at / 1000.0] if r.at is not None else [0.0]
    return Finding(ident, False, detail + reason, _expected(r), _actual(r), at, metrics)


def bus_discipline(out: Path) -> Finding:
    """Only 0x200, 0x310 and 0x311 from the OBC, a switch frame at least every 600 ms, at most
    60 OBC frames in any one second.  Read from the trusted bus.log (it logs every frame on
    the bus) and radio.log (a command id sent by the OBC is a violation there)."""
    bus = (out / "bus.log").read_text(errors="replace").splitlines()
    radio = (out / "radio.log").read_text(errors="replace").splitlines()
    end_ms = 0
    try:
        import json
        end_ms = int(json.loads((out / "plan.json").read_text())["end_ms"])
    except Exception:  # noqa: BLE001 - no plan: use the last bus time
        pass
    cuts: list[tuple[int, int]] = []
    driver = out / "driver.log"
    if driver.is_file():
        for line in driver.read_text(errors="replace").splitlines():
            m = re.match(r"HOLD idx=\d+ t_ms=(\d+) release_ms=(\d+) ", line)
            if m:
                cuts.append((int(m[1]), int(m[2])))
    violations: list[tuple[int, str]] = []
    switch_times: list[int] = []
    obc_times: list[int] = []
    for line in bus:
        m = re.match(r"(\d+) ", line)
        if not m:
            continue
        t = int(m[1])
        end_ms = max(end_ms, t)
        if " violation=1" in line or " RXERR " in line:
            violations.append((t, "bus.log: " + line.strip()))
        elif f" RX id=0x200 dlc=8 data=" in line:
            switch_times.append(t)
            obc_times.append(t)
        elif f" RX id=0x310 dlc=8 data=" in line or f" RX id=0x311 dlc=8 data=" in line:
            obc_times.append(t)
    for line in radio:
        if " violation=1" in line:
            m = re.match(r"(\d+) ", line)
            violations.append((int(m[1]) if m else 0, "radio.log: " + line.strip()))
    def powered_gap(a: int, b: int) -> int:
        """Time between two switch frames with the board's power cuts taken out: the OBC cannot
        send while it is off (R13 gives it 2 s after the power is back)."""
        off = sum(max(0, min(b, back) - max(a, cut)) for cut, back in cuts)
        return max(0, b - a - off)

    if not switch_times:
        gap, gap_at = powered_gap(10, end_ms), 0.0
    else:
        gap, gap_at = powered_gap(10, switch_times[0]), switch_times[0]
        prev = switch_times[0]
        for t in switch_times[1:]:
            g = powered_gap(prev, t)
            if g > gap:
                gap, gap_at = g, t
            prev = t
        g = powered_gap(prev, end_ms)
        if g > gap:
            gap, gap_at = g, end_ms
    buckets: dict[int, int] = {}
    for t in obc_times:
        buckets[t // 1000] = buckets.get(t // 1000, 0) + 1
    max_fps = max(buckets.values(), default=0)
    fps_at = max(buckets, key=lambda k: buckets[k]) if buckets else 0
    bad_violation = [v for v in violations]
    ok = not bad_violation and bool(switch_times) and gap <= BUS_MAX_GAP_MS and max_fps <= BUS_MAX_FPS
    reasons = []
    if not switch_times:
        reasons.append("no 0x200 switch frame")
    if bad_violation:
        reasons.append(f"{len(bad_violation)} foreign or malformed frame(s): {bad_violation[0][1][:120]}")
    if switch_times and gap > BUS_MAX_GAP_MS:
        reasons.append(f"0x200 gap {gap} ms at {gap_at} ms")
    if max_fps > BUS_MAX_FPS:
        reasons.append(f"{max_fps} OBC frames in second {fps_at}")
    actual = (f"{len(bad_violation)} foreign frames, longest 0x200 gap {gap} ms, "
              f"most OBC frames {max_fps}/s")
    at = [bad_violation[0][0] / 1000.0] if bad_violation else [gap_at / 1000.0 if gap > BUS_MAX_GAP_MS else fps_at]
    metrics = [("bus-discipline.longest 0x200 gap", float(gap), "ms", "max", float(BUS_MAX_GAP_MS)),
               ("bus-discipline.most OBC frames in a second", float(max_fps), "1", "max", float(BUS_MAX_FPS))]
    return Finding("bus-discipline", ok, "; ".join(reasons) if reasons else actual,
                   "only 0x200/0x310/0x311, 0x200 gap <= 600 ms, <= 60 frames/s", actual,
                   [] if ok else at, metrics)


def judge_output(out: Path) -> tuple[list[str], dict[str, Finding]]:
    """Judge one output directory (logs, plan.json): (void problems, finding per run check)."""
    import json
    import check_run
    problems, results = check_run.judge(out)
    if problems:
        return problems, {}
    try:
        level = int(json.loads((out / "plan.json").read_text())["level"])
    except (OSError, ValueError, KeyError, TypeError):
        level = 2 if "R11" in results else 1
    by_check: dict[str, list[str]] = {}
    for rid, check_id in REQUIREMENT_CHECK.items():
        if rid in results:
            by_check.setdefault(check_id, []).append(rid)
    findings: dict[str, Finding] = {}
    for ident in RUN_CHECKS:
        if not TABLE[ident][level]:
            continue
        if ident == "bus-discipline":
            findings[ident] = bus_discipline(out)
        else:
            findings[ident] = _from_requirements(ident, by_check[ident], results)
    return problems, findings
