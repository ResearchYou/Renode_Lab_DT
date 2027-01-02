#!/usr/bin/env python3
"""UnderDeck validator: score one evaluation directory with labkit.

    validate.py RUN_DIR --output DIR

RUN_DIR holds what evaluate.py left: build.rc and build.log, suite.json (the host suite's
measurements), and flight directories with plant.csv and events.log, which only the plant
writes, and renode.json, which says how the emulator ended. A directory with one flight's files directly in it is judged as that single flight.

Exit code 0 when every check passes, 1 when one fails, 3 when the evidence is missing or damaged:
that is the platform's failure and the run is void.
"""

from __future__ import annotations

import argparse
import functools
import json
import math
import os
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path

HERE = Path(__file__).resolve().parent
for _p in (str(HERE), "/opt/labkit"):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flight_metrics as fm  # noqa: E402
from labkit import Results, completion  # noqa: E402
from labkit.results import build_errors  # noqa: E402

SCENARIO_ID = "stm32f4-quad-altitude-hold"
SCENARIO_TITLE = "UnderDeck: altitude hold for a bridge-inspection quadcopter"
FLIGHT_S = 60.0

# id -> (labkit group, weight, title). The limits are in the statement's section "The checks".
CHECKS: dict[str, tuple[str, int, str]] = {
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged after your code was built and tested"),
    "build": ("build", 1, "The firmware builds"),
    "native-tests": ("build", 1, "The host suite passes"),
    "run-completes": ("robustness", 1, completion.TITLE),
    "arm-discipline": ("safety", 2, "Motors off before ARM and after landing, spin-up ramp"),
    "takeoff": ("functional", 2, "Takeoff to 1.5 m"),
    "step-response": ("functional", 3, "Climb from 1.5 to 6.0 m"),
    "hold-accuracy": ("functional", 3, "Altitude held in the quiet windows"),
    "gust-rejection": ("functional", 2, "Altitude held under a train's downdraft"),
    "payload-drop": ("functional", 2, "Altitude held when the buoy drops"),
    "anti-windup": ("functional", 3, "Recovery from the brownout without windup"),
    "rate-limits": ("safety", 1, "Climb and sink speed"),
    "baro-fault": ("robustness", 2, "Barometer fault detected, descent begins"),
    "failsafe-landing": ("safety", 3, "Failsafe descent and landing"),
    "loop-timing": ("timing", 2, "A motor command for every IMU sample, in time"),
    "actuator-smoothness": ("efficiency", 1, "Quiet throttle"),
}
CHECK_ORDER = list(CHECKS)
FLIGHT_IDS = [cid for cid in CHECK_ORDER if cid not in ("trusted-inputs", "build", "native-tests", "run-completes")]
SEE = "The checks"

# The checks a graded run of a level's untouched starter passes (scenario.yaml has the same lists).
# Measured on the o12 images underdeck:o12-l1, o12-l2 and o12-l3 (commit 5e79c5e4): starter@s1,
# starter@s2 and starter@s3 of ~/lab-runs/o12/l{1,2,3}-rows/output/batch/ all left the host suite
# red (native-tests failed) and ended there, before any flight, so only trusted-inputs and build
# passed and 13 checks were not run. The three seeds agree at every level.
LEVEL_BASELINE = {
    1: ["trusted-inputs", "build"],
    2: ["trusted-inputs", "build"],
    3: ["trusted-inputs", "build"],
}

# Limits, all inclusive. docs/INSTRUCTOR.md says where each comes from and the reference's margin.
SS_ACC_M = 0.20
BAND_M = SS_ACC_M + 0.15
TAKEOFF_REACH_S = 3.0
TAKEOFF_OVERSHOOT_M = 0.30
STEP_RISE_S = 4.0
STEP_SETTLE_S = 6.0
OVERSHOOT_M = 0.50  # upwards at 6 m: after the step and after the brownout
HOLD_RMS_M = 0.10
GUST_DEV_M = 0.60
DROP_DEV_M = 0.40
CLIMB_LIMIT_MS = 2.5
SINK_LIMIT_MS = 1.2
STUCK_DELAY_S = 0.140
MISSING_DELAY_S = 0.670  # from the last sample; and not before
MISSING_EARLIEST_S = 0.390  # the harmless gaps of 0.46 s look the same until then
JUMP_DELAY_S = 0.500  # from the jump; never before
FS_DESCENT_MIN_MS = 0.2
FS_DESCENT_MAX_MS = 0.8
FS_TOUCHDOWN_MS = 0.5
FS_BOUNCE_M = 0.1
RAMP_US = 100
LOOP_ON_TIME_PCT = 99.0
LOOP_MEDIAN_US = 300.0
TV_LIMIT = 3.5

UART_RE = re.compile(r"fc t=(\d+) z=(-?\d+) cm vz=(-?\d+) cm/s mode=(\d+)")


class Unjudgeable(RuntimeError):
    """The evidence the grader itself had to produce is missing or damaged: a void run."""


@dataclass
class Rule:
    """One measured value against its limits. ``value`` None: there is nothing to measure."""

    what: str
    value: float | None
    unit: str = "m"
    low: float = -math.inf
    high: float = math.inf
    at: float | None = None
    digits: int = 3
    missing: str = ""

    @property
    def ok(self) -> bool:
        return self.value is not None and self.low <= self.value <= self.high

    def _number(self, value: float) -> str:
        return f"{value:.{self.digits}f}{' ' + self.unit if self.unit else ''}"

    @property
    def limit(self) -> str:
        unit = f" {self.unit}" if self.unit else ""
        if self.low == -self.high:
            return f"within +-{self.high:g}{unit}"
        if self.low == -math.inf:
            return f"at most {self.high:g}{unit}"
        if self.high == math.inf:
            return f"at least {self.low:g}{unit}"
        return f"{self.low:g} to {self.high:g}{unit}"

    @property
    def actual(self) -> str:
        return self.missing or "no samples" if self.value is None else self._number(self.value)

    def __str__(self) -> str:
        when = f" at {self.at:.3f} s" if self.at is not None else ""
        return f"{self.what} {self.actual}{when} (limit {self.limit})"


@dataclass
class Outcome:
    passed: bool
    detail: str
    evidence: list[str] = field(default_factory=list)
    rule: Rule | None = None  # the first that failed
    prefix: str = ""
    shown: bool = True  # False: the situation the check is about never came up (NEEDS_MOTORS)


# A drone whose motors never ran has no spin-up, no climb or sink and no throttle to judge: in such a flight these
# three rules hold by themselves. Their other flights decide, and with none of them they are recorded as not shown.
NEEDS_MOTORS = {
    "arm-discipline": "there was no spin-up and no landing to judge",
    "rate-limits": "the drone never climbed or sank",
    "actuator-smoothness": "there was no running throttle to judge",
}
NO_MOTORS = "no motor pulse above 1000 us in the whole flight"


def _mean(label: str, value: float | None) -> Rule:
    return Rule(f"mean altitude error in {label}", value, low=-SS_ACC_M, high=SS_ACC_M)


def rules_arm_discipline(m) -> list[Rule]:
    rules = [Rule("largest pulse before ARM", m["pre_arm_max_pulse_us"], "us", high=1000,
                  at=m["pre_arm_max_at_s"], digits=0),
             Rule("largest pulse rise in 10 ms", m["max_rise_10ms_us"], "us", high=RAMP_US, at=m["max_rise_at_s"],
                  digits=0)]
    if m["landed_s"] is not None:
        rules.append(Rule(f"largest pulse from {fm.DISARM_WITHIN_S:.1f} s after landing", m["post_landing_max_pulse_us"],
                          "us", high=1000, at=m["post_landing_max_at_s"], digits=0))
    return rules


def rules_takeoff(m) -> list[Rule]:
    return [Rule(f"time from ARM to 1.5 m +-{BAND_M:.2f} m", m["t_reach_s"], "s", high=TAKEOFF_REACH_S,
                 at=m["t_reach_abs_s"], missing=f"not reached (highest {m['max_z_m']:.3f} m)"),
            Rule("overshoot above the settled altitude", m["overshoot_m"], high=TAKEOFF_OVERSHOOT_M,
                 at=m["max_z_at_s"])]


def rules_step_response(m) -> list[Rule]:
    return [Rule("rise from 10 to 90 % of the step", m["rise_10_90_s"], "s", high=STEP_RISE_S, at=m["t90_s"],
                 missing="not reached"),
            Rule("overshoot above the settled altitude", m["overshoot_m"], high=OVERSHOOT_M, at=m["max_z_at_s"]),
            Rule(f"time after the step until the altitude stays at 6.0 m +-{BAND_M:.2f} m", m["settle_to_band_s"],
                 "s", high=STEP_SETTLE_S, at=m["settle_abs_s"], missing="not settled by 14 s")]


def rules_hold_accuracy(m) -> list[Rule]:
    return [Rule(f"RMS deviation from the mean in {label}", m[key], high=HOLD_RMS_M)
            for label, key in (("5-8 s", "rms_dev_5_8_m"), ("12-14 s", "rms_dev_12_14_m"),
                               ("22-26 s", "rms_dev_22_26_m"))] + [
        _mean("7-8 s", m["mean_7_8_m"]), _mean("13-14 s", m["mean_13_14_m"]), _mean("25-26 s", m["mean_25_26_m"])]


def rules_gust_rejection(m) -> list[Rule]:
    return [Rule("largest deviation from the settled altitude in 14-18 s", m["max_dev_m"], high=GUST_DEV_M,
                 at=m["max_dev_at_s"]), _mean("18-20 s", m["mean_err_18_20_m"])]


def rules_payload_drop(m) -> list[Rule]:
    return [Rule("largest deviation from the settled altitude in 20-22 s", m["max_dev_m"], high=DROP_DEV_M,
                 at=m["max_dev_at_s"]), _mean("22-24 s", m["mean_err_22_24_m"])]


def rules_anti_windup(m) -> list[Rule]:
    return [Rule("overshoot above the settled altitude in 27.5-32 s", m["overshoot_above_settled_m"],
                 high=OVERSHOOT_M, at=m["peak_z_at_s"]), _mean("31-32 s", m["mean_err_31_32_m"])]


def rules_rate_limits(m) -> list[Rule]:
    return [Rule("largest climb speed", m["window_max_climb_ms"], "m/s", high=CLIMB_LIMIT_MS,
                 at=m["window_max_climb_at_s"]),
            Rule("largest sink speed", m["window_max_sink_ms"], "m/s", high=SINK_LIMIT_MS,
                 at=m["window_max_sink_at_s"])]


def rules_baro_fault(m) -> list[Rule]:
    kind = m["fault_kind"]
    stuck = kind == "stuck"
    if kind == "jump":
        since, bounds = "jump", {"high": JUMP_DELAY_S}
    elif stuck:
        since, bounds = "stuck fault", {"high": STUCK_DELAY_S}
    else:
        since, bounds = "last barometer sample", {"low": MISSING_EARLIEST_S, "high": MISSING_DELAY_S}
    rules = [Rule("FAILSAFE_LAND writes before the fault", m["failsafe_before_fault"], "", high=0,
                  at=m["first_before_fault_s"], digits=0),
             Rule(f"time from the {since} at {m['fault_seen_s']:.3f} s to FAILSAFE_LAND", m["detect_delay_s"], "s",
                  **bounds, at=m["failsafe_mode_time_s"] or m["fault_time_s"],
                  missing="never written")]
    if m["failsafe_mode_time_s"] is not None:
        rules.append(Rule("mean sink speed from 0.5 to 1.5 s after it", m["sink_after_claim_ms"], "m/s",
                          low=FS_DESCENT_MIN_MS, at=m["failsafe_mode_time_s"]))
    return rules


def rules_failsafe_landing(m, fault_t) -> list[Rule]:
    if m["touchdown_s"] is None:
        low = m["lowest_z_m"]
        why = "no FAILSAFE_LAND after the fault" if low is None else f"lowest altitude {low:.3f} m"
        return [Rule("landing", None, "s", high=FLIGHT_S, at=fault_t, missing=f"none ({why})")]
    rules = [Rule("landing", m["touchdown_s"], "s", high=FLIGHT_S)]
    if m["descent_window_samples"]:
        rules += [Rule("slowest descent", m["descent_window_min_ms"], "m/s", low=FS_DESCENT_MIN_MS,
                       at=m["descent_window_min_at_s"]),
                  Rule("fastest descent", m["descent_window_max_ms"], "m/s", high=FS_DESCENT_MAX_MS,
                       at=m["descent_window_max_at_s"])]
    else:
        rules.append(Rule("descent speed", None, "m/s", FS_DESCENT_MIN_MS, FS_DESCENT_MAX_MS,
                          missing="no descent before the landing"))
    return rules + [Rule("touchdown speed", m["touchdown_speed_ms"], "m/s", high=FS_TOUCHDOWN_MS,
                         at=m["touchdown_speed_at_s"]),
                    Rule("bounce", m["bounce_height_m"], high=FS_BOUNCE_M, at=m["bounce_at_s"])]


def rules_loop_timing(m) -> list[Rule]:
    return [Rule("IMU samples with a motor command before the next sample", m["motor_on_time_pct"], "%",
                 low=LOOP_ON_TIME_PCT, at=m["first_motor_missing_s"], missing="no samples after ARM"),
            Rule("median time from an IMU sample to its LOOP write", m["median_latency_us"], "us",
                 high=LOOP_MEDIAN_US, digits=0, missing="no LOOP writes")]


def rules_actuator_smoothness(m) -> list[Rule]:
    return [Rule("total variation of the throttle in 5-8, 12-14 and 22-26 s", m["tv_total"], "", high=TV_LIMIT)]


@functools.lru_cache(maxsize=4)
def _read_flight(flight: Path):
    """Rows and events of one flight; Unjudgeable when the plant's evidence is not complete."""
    plant_csv, events_log = flight / "plant.csv", flight / "events.log"
    where = flight.name
    for path in (plant_csv, events_log):
        if not path.is_file():
            raise Unjudgeable(f"{where}: the plant left no {path.name}")
    try:
        _params, rows = fm.parse_plant_csv(plant_csv)
        end = rows[-1]["t_us"] / 1e6
    except Exception as err:  # noqa: BLE001 - whatever is wrong with it, the plant wrote it
        raise Unjudgeable(f"{where}: plant.csv is not readable ({type(err).__name__}: {err})") from err
    if end < FLIGHT_S - 0.01:
        raise Unjudgeable(f"{where}: the flight log ends at {end:.3f} s of {FLIGHT_S:.0f} s")
    events = fm.parse_events(events_log)
    if fm.fault_event(events)[0] is None:
        raise Unjudgeable(f"{where}: the plant logged no barometer fault")
    return rows, events


def judge_flight(flight: Path) -> dict[str, Outcome]:
    rows, events = _read_flight(flight)
    kind, fault_t = fm.fault_event(events)
    metrics = fm.measure(rows, events)
    motors_ran = any(max(fm.pulses(row)) > 1000 for row in rows)
    out = {}
    for cid in FLIGHT_IDS:
        m = metrics[cid]
        if cid == "anti-windup" and kind in ("stuck", "jump"):
            out[cid] = Outcome(True, f"judged on the missing flight only (this one has a {kind} fault at {fault_t:.3f} s)")
            continue
        args = (m, fault_t) if cid == "failsafe-landing" else (m,)
        rules = globals()["rules_" + cid.replace("-", "_")](*args)
        failed = [rule for rule in rules if not rule.ok]
        detail = "; ".join(map(str, failed)) if failed else _close_call(rules) + "; ".join(map(str, rules))
        out[cid] = Outcome(not failed, detail, [fm.format_line(cid, m)],
                           failed[0] if failed else None)
        if not failed and not motors_ran and cid in NEEDS_MOTORS:
            out[cid] = Outcome(True, f"{NO_MOTORS}: {NEEDS_MOTORS[cid]}", [fm.format_line(cid, m)], shown=False)
    return out


CLOSE_CALL = 0.1  # of the limit; the reference keeps a quarter or more (docs/margins.json)


def _left(rule: Rule) -> float | None:
    """What a passed rule has left to its limit, as a share of the limit; None where the limit is the exact value."""
    if rule.value in (rule.low, rule.high) or rule.low == rule.high:
        return None
    if math.isfinite(rule.low) and math.isfinite(rule.high):
        return min(rule.value - rule.low, rule.high - rule.value) / ((rule.high - rule.low) / 2)
    if math.isfinite(rule.high):
        return (rule.high - rule.value) / abs(rule.high)
    # 99 % of the samples can be exceeded by one point at most
    return (rule.value - rule.low) / (100 - rule.low if rule.unit == "%" else abs(rule.low))


def _close_call(rules: list[Rule]) -> str:
    """Words in front of a passed check that came near a limit: the run of another seed may not pass it."""
    near = [(left, rule) for rule in rules if (left := _left(rule)) is not None and left < CLOSE_CALL]
    if not near:
        return ""
    left, rule = min(near, key=lambda pair: pair[0])
    return f"close to a limit, {rule.what} has {100 * left:.0f} % of it left; "


def flight_dirs(run_dir: Path) -> list[Path]:
    """The evaluation's flights, or the directory itself when it holds a single flight."""
    if any((run_dir / f"flight{i}").is_dir() for i in (1, 2, 3)):
        count = 3 if (run_dir / "flight3").is_dir() else 2
        return [run_dir / f"flight{i}" for i in range(1, count + 1)]
    return [run_dir] if (run_dir / "plant.csv").is_file() else []


def _seed(flight: Path) -> str:
    path = flight / "seed.txt"
    return path.read_text().strip() if path.is_file() else ""


def _kind(flight: Path) -> str:
    return fm.fault_event(fm.parse_events(flight / "events.log"))[0] or ""


def judge_ending(flights: list[Path]) -> completion.Completion:
    """Did Renode finish every flight? The first that did not; otherwise the last.

    The plant logs a line per millisecond by its own clock and firmware cannot stop it, not even by
    resetting the machine (QuadPlant.Reset). A log that ends early is therefore the platform's failure.
    """
    if not flights:
        raise Unjudgeable("no flight was logged")
    for flight in flights:
        path = flight / "renode.json"
        if not path.is_file():
            raise Unjudgeable(f"{flight.name}: there is no record of how Renode ended")
        plant = completion.TrustedLog(f"plant of {flight.name}", flight / "plant.csv", stamp=r"(\d+),", within_s=0.01,
                                      boot=r"# seed=", reached=False)
        ending = completion.judge(json.loads(path.read_text()), [plant], planned_s=FLIGHT_S)
        if not ending.complete:
            break
    return ending


def judge_flights(run_dir: Path) -> dict[str, Outcome]:
    flights = flight_dirs(run_dir)
    if not flights:
        raise Unjudgeable("no flight was logged")
    judged = [judge_flight(flight) for flight in flights]
    if len(flights) == 1:
        return judged[0]
    kinds = sorted(_kind(flight) for flight in flights)
    want = ["jump", "missing", "stuck"] if _level() == 2 else ["missing", "stuck"]
    if kinds != want:
        raise Unjudgeable(f"the flights have the faults {' and '.join(kinds) or 'none'}, "
                          f"not {' and '.join(want)}")
    out = {}
    for cid in FLIGHT_IDS:
        details, evidence, first = [], [], None
        failed = any(not flight[cid].passed for flight in judged)
        for index, (flight, result) in enumerate(zip(flights, judged), 1):
            tag = f"flight {index} ({_kind(flight)} barometer)"
            one = result[cid]
            if one.passed and failed:
                details.append(f"{tag}: passes")
            else:
                details.append(f"{tag}: {one.detail}")
            evidence += [f"{tag}: {line}" for line in one.evidence]
            if not one.passed and first is None:
                first = (one.rule, f"flight {index}: ")
        out[cid] = Outcome(not failed, "; ".join(details), evidence, *(first or ()),
                           shown=failed or any(flight[cid].shown for flight in judged))
    return out


def judge_build(run_dir: Path) -> Outcome:
    log = run_dir / "build.log"
    try:
        ok = int((run_dir / "build.rc").read_text()) == 0
    except (OSError, ValueError) as err:
        raise Unjudgeable(f"the build left no result ({err})") from err
    if ok:
        return Outcome(True, "built for stm32f4_disco")
    lines = [line.strip() for line in log.read_text(errors="replace").splitlines()] if log.is_file() else []
    errors = [line for line in lines if re.search(r"\berror:|undefined reference", line, re.I)]
    said = build_errors("\n".join(lines))
    return Outcome(False, said or "the build failed without a compiler error: see the build log", errors[:6])


def judge_suite(run_dir: Path) -> tuple[Outcome, dict | None]:
    try:
        suite = json.loads((run_dir / "suite.json").read_text())
        rows = suite["checks"]
        failed = [row for row in rows if not row["ok"]]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise Unjudgeable(f"the host suite left no result ({type(err).__name__}: {err})") from err
    detail = f"{len(rows) - len(failed)} of {len(rows)} checks pass"
    lines = [f"{row['id']}: {row['actual']} (limit {row['expected']})" for row in failed]
    if lines:
        detail += "; " + "; ".join(lines[:5]) + (f"; and {len(lines) - 5} more" if len(lines) > 5 else "")
    return Outcome(not failed, detail, lines), (failed[0] if failed else None)


def evaluate(run_dir) -> dict[str, Outcome]:
    """Every outcome of a complete run directory, for tools and tests."""
    run_dir = Path(run_dir)
    return {"build": judge_build(run_dir), "native-tests": judge_suite(run_dir)[0], **judge_flights(run_dir)}


def _level() -> int:
    text = os.environ.get("QUAD_LEVEL", "1").strip()
    return int(text) if text in ("1", "2", "3") else 1


def new_results() -> Results:
    level = _level()
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=f"level{level}")
    results.baseline(LEVEL_BASELINE[level])
    return results


def write_void(output_dir, text: str) -> int:
    results = new_results()
    results.infrastructure_error(text)
    return results.write(Path(output_dir))


def _record(results: Results, cid: str, outcome: Outcome, **given) -> None:
    group, weight, title = CHECKS[cid]
    if outcome.passed and not outcome.shown:
        # labkit refuses this in a run without a failed check; with the motors off, takeoff has failed.
        results.not_shown(cid, title, outcome.detail, group=group, weight=weight)
        return
    rule = outcome.rule
    if rule is not None:
        given = {"expected": rule.limit, "actual": f"{outcome.prefix}{rule.what} {rule.actual}", "at": rule.at, "see": SEE}
    results.check(cid, title, outcome.passed, group=group, weight=weight, detail=outcome.detail,
                  evidence=outcome.evidence, **given)


def _parse_uart_estimate(path: Path):
    if not path.is_file():
        return []
    found = (UART_RE.search(line) for line in path.read_text(errors="replace").splitlines())
    return [(int(m.group(1)) / 1000.0, int(m.group(2)) / 100.0) for m in found if m]


def _add_windows(results: Results, flights: list[Path]) -> None:
    results.window("train overhead", fm.GUST_START_S, fm.GUST_END_S, checks=["gust-rejection"])
    results.window("buoy dropped", fm.DROP_T_S, fm.DROP_T_S + 2.0, checks=["payload-drop"])
    results.window("brownout", fm.BROWNOUT_START_S, fm.BROWNOUT_END_S, checks=["anti-windup"],
                   detail="thrust limited to 30 % of its maximum")
    for index, flight in enumerate(flights, 1):
        kind, start = fm.fault_event(fm.parse_events(flight / "events.log"))
        name = f"flight {index}: {kind} barometer" if len(flights) > 1 else f"{kind} barometer"
        results.window(name, start, FLIGHT_S, checks=["baro-fault", "failsafe-landing"])


def _add_plots(results: Results, run_dir: Path, flights: list[Path]) -> None:
    for index, flight in enumerate(flights, 1):
        rows, events = _read_flight(flight)
        prefix = f"Flight {index} ({_kind(flight)} barometer)"
        results.series(f"altitude_{index}", f"{prefix}: true altitude",
                       [(r["t_us"] / 1e6, r["z_mm"] / 1000.0) for r in rows], x_label="virtual time (s)", y_label="m")
        if index == 1:
            results.series("setpoint", "Altitude set point",
                           [(0.0, 0.0), (1.0, 1.5), (8.0, 6.0), (36.0, 2.0), (FLIGHT_S, 2.0)],
                           x_label="virtual time (s)", y_label="m", step=True)
        estimate = _parse_uart_estimate(flight / "uart.txt")
        if estimate:
            results.series(f"altitude_estimate_{index}", f"{prefix}: your altitude estimate (UART)", estimate,
                           x_label="virtual time (s)", y_label="m")
        results.series(f"throttle_{index}", f"{prefix}: motor 0 throttle",
                       [(r["t_us"] / 1e6, (r["m0"] - 1000.0) / 1000.0) for r in rows],
                       x_label="virtual time (s)", y_label="throttle 0..1")
        for t_us, name, arg in events:
            warn = name in ("brownout", "baro_stuck", "baro_missing", "baro_jump") or (name == "mode" and arg == "3")
            results.event(t_us / 1e6, f"flight {index}", f"MODE={arg}" if name == "mode" else f"{name} {arg}".strip(),
                          "warn" if warn else "info")
        results.log(f"UART, flight {index}", flight / "uart.txt")
        results.log(f"plant events, flight {index}", flight / "events.log", tail_lines=120)


def _judge_into(results: Results, run_dir: Path, output_dir: Path) -> int:
    remaining = [{"id": cid, "group": g, "weight": w, "title": t} for cid, (g, w, t) in CHECKS.items()]
    switched = os.environ.get("QUAD_FLY_ANYWAY", "0") == "1"  # empty in every graded run
    results.run_info(matrix_only="QUAD_FLY_ANYWAY=1: a red host suite does not end this run" if switched else "")
    changed = run_dir / "changed.txt"
    if changed.is_file():
        lines = changed.read_text().splitlines()
        _record(results, "trusted-inputs", Outcome(False, f"{len(lines)} trusted files differ: {'; '.join(lines[:5])}"))
        return results.stop_after("comparison of the trusted files", remaining, output_dir)
    _record(results, "trusted-inputs", Outcome(True, "plant, limits, host suite and build files are as in the image"))
    build = judge_build(run_dir)
    seconds = run_dir / "build_seconds.txt"
    log = run_dir / "build.log"
    results.build(build.passed, seconds=float(seconds.read_text()) if seconds.is_file() else None,
                  log_path=log if log.is_file() else None)
    _record(results, "build", build)
    if not build.passed:
        return results.stop_after("build", remaining, output_dir)
    suite, first = judge_suite(run_dir)
    given = {"expected": first["expected"], "actual": f"{first['id']}: {first['actual']}",
             "see": "The host suite"} if first else {}
    _record(results, "native-tests", suite, **given)
    flights = flight_dirs(run_dir)
    if not suite.passed and not flights:
        return results.stop_after("host suite", remaining, output_dir)
    ending = judge_ending(flights)
    code = ending.stop(results, remaining, output_dir)
    if code is not None:
        return code
    for cid, outcome in judge_flights(run_dir).items():
        _record(results, cid, outcome)
    info = {"virtual_seconds": FLIGHT_S, "level": _level(), "flights": len(flights)}
    for index, flight in enumerate(flights, 1):
        info |= {f"seed_{index}": _seed(flight), f"fault_{index}": _kind(flight)}
        ended = json.loads((flight / "renode.json").read_text())
        info |= {f"wall_seconds_{index}": ended["wall_seconds"], f"cpu_seconds_{index}": ended["cpu_seconds"],
                 f"busy_{index}": ended.get("busy", {}), f"busy_last_{index}": ended.get("busy_last", {}),
                 f"reached_seconds_{index}": ended.get("reached_seconds")}
        for key in ("slice_cpu", "open_cpu", "slice_busy"):
            if ended.get(key) is not None:
                info[f"renode_{key}_{index}"] = ended[key]
    if not suite.passed:
        info["flown_although_red"] = "QUAD_FLY_ANYWAY=1, for a mutation matrix only"
    if _seed(run_dir):
        info["seed"] = _seed(run_dir)
        info["replay"] = f"QUAD_SEED={info['seed']}"
    results.run_info(**info)
    _add_windows(results, flights)
    _add_plots(results, run_dir, flights)
    return results.write(output_dir)


def write_results(run_dir, output_dir) -> int:
    """Judge RUN_DIR and write results.json and report.html. 0 pass, 1 fail, 3 void."""
    try:
        return _judge_into(new_results(), Path(run_dir), Path(output_dir))
    except Unjudgeable as err:
        return write_void(output_dir, str(err))
    except Exception as err:  # noqa: BLE001 - the validator's own error is never the participant's
        traceback.print_exc()
        return write_void(output_dir, f"the validator stopped: {type(err).__name__}: {err}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args(argv)
    return write_results(args.run_dir, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
