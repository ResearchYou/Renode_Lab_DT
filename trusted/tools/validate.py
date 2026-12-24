#!/usr/bin/env python3
"""UnderDeck validator: score one flight run directory with labkit.

    validate.py RUN_DIR --output DIR

RUN_DIR holds the trusted evidence: build.rc/build.log (west build), native_suite.log (the
trusted host suite), and after a successful build plant.csv, events.log and the participant
UART log uart.txt.  Only plant.csv and events.log are graded through flight_metrics.py.

Writes DIR/results.json and DIR/report.html, prints the labkit LAB_RESULT line and exits 0
only when every required check passes.
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
for _p in ("/opt/labkit",):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import flight_metrics as fm  # noqa: E402
from labkit import Results  # noqa: E402

SCENARIO_ID = "stm32f4-quad-altitude-hold"
SCENARIO_TITLE = "UnderDeck: altitude hold for a bridge-inspection quadcopter"

# SPEC section 7 ids in SPEC order: id -> (labkit group, weight, title)
CHECKS: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "fc.elf builds"),
    "native-tests": ("build", 1, "Trusted host suite passes"),
    "arm-discipline": ("safety", 2,
                       "Pulses are 1000 us before ARM and after disarm; spin-up ramp"),
    "takeoff": ("functional", 2,
                "Takeoff reaches 1.5 m +-0.35 m within 3 s with overshoot above settled < 0.30 m"),
    "step-response": ("functional", 3,
                      "Step 1.5 -> 6.0 m: rise < 4 s, overshoot < 0.50 m, settled within +-0.35 m by 6 s"),
    "hold-accuracy": ("functional", 3,
                      "RMS deviation from the window mean < 0.10 m and last-second mean error within +-0.20 m"),
    "gust-rejection": ("functional", 2,
                       "Downdraft deviation < 0.60 m from settled and mean error 18-20 s within +-0.20 m"),
    "payload-drop": ("functional", 2,
                     "Payload drop deviation < 0.40 m from settled and mean error 22-24 s within +-0.20 m"),
    "anti-windup": ("functional", 3,
                    "After brownout: overshoot < 0.40 m above settled and mean error 31-32 s within +-0.20 m"),
    "rate-limits": ("safety", 1,
                    "Climb < 2.5 m/s; sink < 1.2 m/s outside brownout and failsafe"),
    "baro-fault": ("robustness", 2,
                   "FAILSAFE_LAND within 300 ms (stuck) or 800 ms (missing) of the fault, descent follows"),
    "failsafe-landing": ("safety", 3,
                         "Failsafe descent 0.2-0.8 m/s, touchdown < 0.5 m/s, no bounce, disarmed"),
    "loop-timing": ("timing", 2,
                    ">= 99% of IMU samples get a new motor command before the next sample; median LOOP latency < 300 us"),
    "actuator-smoothness": ("efficiency", 1,
                            "Quiet-window throttle total variation below 3.50"),
}

CHECK_ORDER = list(CHECKS.keys())

# Checks the untouched starter passes per level (measured by qd09-starter-l1/l2);
# same lists as scenario.yaml baseline.  Level 1's starter has the given fusion.c and
# health.c; its control stub still leaves the same four checks passing.
STARTER_BASELINE = ["build", "arm-discipline", "rate-limits", "actuator-smoothness"]
LEVEL_BASELINE = {
    1: ["build", "arm-discipline", "rate-limits", "actuator-smoothness"],
    2: ["build", "arm-discipline", "rate-limits", "actuator-smoothness"],
}

BUILD_RE = re.compile(r"\berror:", re.IGNORECASE)
NATIVE_RE = re.compile(r"NATIVE_SUITE passed=(\d+) failed=(\d+) rc=(-?\d+)")
UART_RE = re.compile(r"fc t=(\d+) z=(-?\d+) cm vz=(-?\d+) cm/s mode=(\d+)")

# ONE steady-state accuracy requirement +-0.20 m: with the rangefinder out of range
# above 4 m the barometer (4 Pa = 0.336 m per 50 Hz sample) sets the estimate error.
# Over 2000 offline seeds the reference steady-window errors have pooled centered
# sigma 0.033 m (worst per-window sigma 0.0415 m) and the simple fixed-gain
# complementary-fixture pool 0.041 m; +-0.20 m is the smallest 0.05 m step that fits
# the <1/100000 (reference) and <1/1000 (simple) sensor-limited failure criterion.
SS_ACC_M = 0.20
# Transient checks measure relative to where the vehicle settles (or within a dynamic
# band around it), so the steady-state allowance is never counted as a transient.
ENVELOPE_SS_M = SS_ACC_M
TAKEOFF_BAND_M = SS_ACC_M + 0.15  # steady allowance + 0.15 m dynamic part (0.35 m)
TAKEOFF_OVERSHOOT_M = 0.30
STEP_RISE_S = 4.0
STEP_OVERSHOOT_M = 0.50
STEP_SETTLE_BAND_M = SS_ACC_M + 0.15  # steady allowance + 0.15 m dynamic part (0.35 m)
STEP_SETTLE_S = 6.0
HOLD_RMS_M = 0.10
HOLD_SS_M = SS_ACC_M
HOLD_SS_WINDOWS = (
    ("7.000-8.000 s", "mean_7_8_m"),
    ("13.000-14.000 s", "mean_13_14_m"),
    ("25.000-26.000 s", "mean_25_26_m"),
)
GUST_DEV_M = 0.60
GUST_ERR_M = SS_ACC_M
DROP_DEV_M = 0.40
DROP_ERR_M = SS_ACC_M
WINDUP_OVERSHOOT_M = 0.40
WINDUP_ERR_M = SS_ACC_M
CLIMB_LIMIT_MS = 2.5
SINK_LIMIT_MS = 1.2
BARO_DELAY_S = 0.300
BARO_MISSING_DELAY_S = 0.800  # 0.50 s missing-barometer timeout + 0.300 s margin
BARO_DESCENT_M = 1.7  # 2.0 m set point minus 0.3 m
BARO_DESCENT_S = 2.0
BARO_HIGH_CEILING_M = 4.0  # rangefinder ceiling; early stuck fault starts above it
BARO_HIGH_DESCENT_S = 11.0  # 2 m at the slowest allowed 0.2 m/s (10 s) + 1 s margin
FS_DESCENT_MIN_MS = 0.2
FS_DESCENT_MAX_MS = 0.8
FS_TOUCHDOWN_MS = 0.5
FS_BOUNCE_M = 0.1
FS_DISARM_S = 1.0
LOOP_ON_TIME_PCT = 99.0
LOOP_MEDIAN_US = 300.0
TV_LIMIT = 3.5


def _t(value) -> str:
    return "unknown time" if value is None else f"{value:.3f} s"


def _n(value, fmt: str = ".3f") -> str:
    return "none" if value is None else format(value, fmt)


def _read_build(run_dir: Path):
    log_path = run_dir / "build.log"
    rc_path = run_dir / "build.rc"
    seconds = None
    sec_path = run_dir / "build_seconds.txt"
    if sec_path.is_file():
        try:
            seconds = float(sec_path.read_text().strip())
        except ValueError:
            seconds = None
    text = log_path.read_text(errors="replace") if log_path.is_file() else ""
    errors = [line.strip() for line in text.splitlines() if BUILD_RE.search(line)]
    if rc_path.is_file():
        try:
            ok = int(rc_path.read_text().strip()) == 0
        except ValueError:
            ok = False
    elif log_path.is_file():
        ok = not errors and "FAILED:" not in text
    else:
        ok = (run_dir / "plant.csv").is_file()
    return ok, seconds, errors, (log_path if log_path.is_file() else None)


def evaluate_build(run_dir: Path):
    ok, _seconds, errors, _log = _read_build(run_dir)
    if ok:
        return True, "fc.elf built", []
    first = errors[0] if errors else "no compiler error line in build.log"
    return False, f"firmware build failed: {first}", errors[:6]


def evaluate_native(run_dir: Path):
    path = run_dir / "native_suite.log"
    if not path.is_file():
        return False, "native suite: native_suite.log missing", []
    text = path.read_text(errors="replace")
    fail_lines = [line.strip() for line in text.splitlines()
                  if line.startswith("NATIVE_FAIL ")][:3]
    err_lines = [line.strip() for line in text.splitlines()
                 if line.startswith("NATIVE_ERROR ")][:3]
    extras = fail_lines or err_lines
    m = NATIVE_RE.search(text)
    if not m:
        detail = "native suite: no NATIVE_SUITE passed=/failed=/rc= line in native_suite.log"
        if extras:
            detail += "; " + "; ".join(extras)
        return False, detail, extras
    passed, failed, rc = int(m.group(1)), int(m.group(2)), int(m.group(3))
    expected = None
    expected_path = HERE.parent / "native" / "EXPECTED_TOTAL"
    if expected_path.is_file():
        try:
            expected = int(expected_path.read_text().strip())
        except ValueError:
            expected = None
    total = passed + failed
    total_ok = expected is None or total == expected
    if rc == 0 and failed == 0 and passed > 0 and total_ok:
        detail = f"native suite passed {passed} of {expected or total} checks, failed 0, rc 0"
        return True, detail, []
    detail = f"native suite failed: passed={passed} failed={failed} rc={rc}"
    if expected is not None:
        detail += f" (total {total}, expected {expected})"
    if extras:
        detail += "; " + "; ".join(extras)
    return False, detail, extras


def check_arm_discipline(m):
    pre = m.get("pre_arm_max_pulse_us") or 0
    post = m.get("post_disarm_max_pulse_us") or 0
    rise = m.get("max_rise_10ms_us") or 0
    fails = []
    if pre > 1000:
        fails.append(f"pre-ARM pulse {pre} us at {_t(m.get('pre_arm_max_at_s'))}, limit 1000 us")
    if post > 1000:
        fails.append(f"post-disarm pulse {post} us at {_t(m.get('post_disarm_max_at_s'))}, limit 1000 us")
    if rise > 100:
        fails.append(f"pulse rise {rise} us per 10 ms at {_t(m.get('max_rise_at_s'))}, limit 100 us")
    detail = "; ".join(fails) if fails else (
        f"pre-ARM max {pre} us, post-disarm max {post} us, "
        f"max rise {rise} us per 10 ms at {_t(m.get('max_rise_at_s'))} "
        f"(limits 1000 us and 100 us)")
    return (not fails), detail, [fm.format_line("arm-discipline", m)]


def check_takeoff(m):
    t_reach = m.get("t_reach_s")
    overshoot = m.get("overshoot_m")
    max_z = m.get("max_z_m")
    max_at = m.get("max_z_at_s")
    settled = m.get("settled_m")
    fails = []
    if t_reach is None or t_reach > 3.0:
        if t_reach is None:
            fails.append(
                f"never reached 1.5 m +-{TAKEOFF_BAND_M:.2f} m within "
                f"3.000 s of ARM (max altitude {_n(max_z)} m at {_t(max_at)})")
        else:
            fails.append(
                f"reached the 1.5 m +-{TAKEOFF_BAND_M:.2f} m band at {t_reach:.3f} s after ARM "
                f"({_t(m.get('t_reach_abs_s'))}), limit 3.0 s")
    if overshoot is None or overshoot >= TAKEOFF_OVERSHOOT_M:
        fails.append(
            f"overshoot {_n(overshoot)} m above the settled altitude {_n(settled)} m "
            f"at {_t(max_at)}, limit {TAKEOFF_OVERSHOOT_M:.2f} m")
    detail = "; ".join(fails) if fails else (
        f"reached the 1.5 m +-{TAKEOFF_BAND_M:.2f} m band at "
        f"{t_reach:.3f} s after ARM ({_t(m.get('t_reach_abs_s'))}); "
        f"settled at {_n(settled)} m; overshoot {overshoot:.3f} m above settled at "
        f"{_t(max_at)} (limits 3.0 s, {TAKEOFF_OVERSHOOT_M:.2f} m)")
    return (not fails), detail, [fm.format_line("takeoff", m)]


def check_step_response(m):
    rise = m.get("rise_10_90_s")
    overshoot = m.get("overshoot_m")
    settle = m.get("settle_to_band_s")
    sb = m.get("settled_before_m")
    sa = m.get("settled_after_m")
    fails = []
    if rise is None or rise >= STEP_RISE_S:
        if rise is None:
            fails.append(
                f"never crossed 10%/90% of the settled step {_n(sb)} -> {_n(sa)} m "
                f"(t10 {_t(m.get('t10_s'))}, t90 {_t(m.get('t90_s'))}), "
                f"limit {STEP_RISE_S:.1f} s")
        else:
            fails.append(
                f"10-90% rise {rise:.3f} s ({_t(m.get('t10_s'))} to {_t(m.get('t90_s'))}), "
                f"limit {STEP_RISE_S:.1f} s")
    if overshoot is None or overshoot >= STEP_OVERSHOOT_M:
        fails.append(
            f"overshoot {_n(overshoot)} m above the settled altitude {_n(sa)} m "
            f"at {_t(m.get('max_z_at_s'))}, limit {STEP_OVERSHOOT_M:.2f} m")
    if settle is None or settle > STEP_SETTLE_S:
        if settle is None:
            fails.append(
                f"not within 6.0 m +-{STEP_SETTLE_BAND_M:.2f} m by 14.000 s "
                f"(6.0 s after the step); last outside at {_t(m.get('last_outside_s'))}, "
                f"limit {STEP_SETTLE_S:.1f} s")
        else:
            fails.append(
                f"settled within 6.0 m +-{STEP_SETTLE_BAND_M:.2f} m at {settle:.3f} s after "
                f"the step ({_t(m.get('settle_abs_s'))}), limit {STEP_SETTLE_S:.1f} s")
    detail = "; ".join(fails) if fails else (
        f"settled altitude {_n(sb)} -> {_n(sa)} m; rise {rise:.3f} s; "
        f"overshoot {overshoot:.3f} m above settled at {_t(m.get('max_z_at_s'))}; "
        f"settled within 6.0 m +-{STEP_SETTLE_BAND_M:.2f} m {settle:.3f} s after the step "
        f"({_t(m.get('settle_abs_s'))}) (limits {STEP_RISE_S:.1f} s, "
        f"{STEP_OVERSHOOT_M:.2f} m, {STEP_SETTLE_S:.1f} s)")
    return (not fails), detail, [fm.format_line("step-response", m)]


def check_hold_accuracy(m):
    windows = (
        ("5.0-8.0 s", m.get("rms_dev_5_8_m")),
        ("12.0-14.0 s", m.get("rms_dev_12_14_m")),
        ("22.0-26.0 s", m.get("rms_dev_22_26_m")),
    )
    fails = []
    for label, value in windows:
        if value is None:
            fails.append(f"no altitude samples in {label}, limit RMS deviation {HOLD_RMS_M:.2f} m")
        elif value >= HOLD_RMS_M:
            fails.append(f"RMS deviation {value:.3f} m about the window mean in {label}, "
                         f"limit {HOLD_RMS_M:.2f} m")
    steady = [(label, m.get(key)) for label, key in HOLD_SS_WINDOWS]
    for label, value in steady:
        if value is None:
            fails.append(f"no altitude samples in {label}, limit last-second mean "
                         f"error +-{HOLD_SS_M:.2f} m")
        elif abs(value) >= HOLD_SS_M:
            fails.append(f"mean altitude error {value:+.3f} m in {label}, "
                         f"limit +-{HOLD_SS_M:.2f} m")
    if fails:
        detail = "; ".join(fails)
    else:
        detail = ("RMS deviation " + " / ".join(f"{v:.3f}" for _l, v in windows) +
                  f" m about the window mean in 5.0-8.0, 12.0-14.0, 22.0-26.0 s "
                  f"(limit {HOLD_RMS_M:.2f} m); "
                  "last-second mean error " +
                  " / ".join(f"{v:+.3f}" for _l, v in steady) +
                  f" m in 7.000-8.000, 13.000-14.000, 25.000-26.000 s "
                  f"(limit +-{HOLD_SS_M:.2f} m)")
    return (not fails), detail, [fm.format_line("hold-accuracy", m)]


def check_gust_rejection(m):
    dev = m.get("max_dev_m")
    err = m.get("mean_err_18_20_m")
    fails = []
    if dev is None:
        fails.append("no altitude samples in 14.0-17.0 s, limit deviation 0.60 m")
    elif dev >= GUST_DEV_M:
        fails.append(
            f"gust deviation {dev:.3f} m from settled altitude {_n(m.get('settled_before_m'))} m "
            f"at {_t(m.get('max_dev_at_s'))} (14.0-17.0 s), limit {GUST_DEV_M:.2f} m")
    if err is None:
        fails.append(f"no altitude samples in 18.0-20.0 s, limit mean error +-{GUST_ERR_M:.2f} m")
    elif abs(err) > GUST_ERR_M:
        fails.append(
            f"mean altitude error {err:+.3f} m in 18.000-20.000 s (after the gust), "
            f"limit +-{GUST_ERR_M:.2f} m")
    detail = "; ".join(fails) if fails else (
        f"max deviation {dev:.3f} m from settled altitude {_n(m.get('settled_before_m'))} m "
        f"at {_t(m.get('max_dev_at_s'))} (limit {GUST_DEV_M:.2f} m); "
        f"mean error {err:+.3f} m in 18.000-20.000 s (limit +-{GUST_ERR_M:.2f} m)")
    return (not fails), detail, [fm.format_line("gust-rejection", m)]


def check_payload_drop(m):
    dev = m.get("max_dev_m")
    err = m.get("mean_err_22_24_m")
    fails = []
    if dev is None:
        fails.append("no altitude samples in 20.0-22.0 s, limit deviation 0.40 m")
    elif dev >= DROP_DEV_M:
        fails.append(
            f"drop deviation {dev:.3f} m from settled altitude {_n(m.get('settled_before_m'))} m "
            f"at {_t(m.get('max_dev_at_s'))} (20.0-22.0 s), limit {DROP_DEV_M:.2f} m")
    if err is None:
        fails.append(f"no altitude samples in 22.0-24.0 s, limit mean error +-{DROP_ERR_M:.2f} m")
    elif abs(err) > DROP_ERR_M:
        fails.append(
            f"mean altitude error {err:+.3f} m in 22.000-24.000 s (after the drop), "
            f"limit +-{DROP_ERR_M:.2f} m")
    detail = "; ".join(fails) if fails else (
        f"max deviation {dev:.3f} m from settled altitude {_n(m.get('settled_before_m'))} m "
        f"at {_t(m.get('max_dev_at_s'))} (limit {DROP_DEV_M:.2f} m); "
        f"mean error {err:+.3f} m in 22.000-24.000 s (limit +-{DROP_ERR_M:.2f} m)")
    return (not fails), detail, [fm.format_line("payload-drop", m)]


def check_anti_windup(m):
    overshoot = m.get("overshoot_above_settled_m")
    mean_err = m.get("mean_err_31_32_m")
    peak_at = m.get("peak_z_at_s")
    fails = []
    settled = m.get("settled_m")
    if overshoot is None:
        fails.append("no altitude samples from 27.5 s to 32.0 s, limit overshoot 0.40 m")
    elif overshoot >= WINDUP_OVERSHOOT_M:
        fails.append(
            f"overshoot {overshoot:.3f} m above the settled altitude {_n(settled)} m "
            f"at {_t(peak_at)}, limit {WINDUP_OVERSHOOT_M:.2f} m")
    if mean_err is None:
        fails.append(
            f"no altitude samples in 31.000-32.000 s, limit mean error +-{WINDUP_ERR_M:.2f} m")
    elif abs(mean_err) > WINDUP_ERR_M:
        fails.append(
            f"mean altitude error {mean_err:+.3f} m in 31.000-32.000 s (not settled "
            f"within +-{WINDUP_ERR_M:.2f} m by 31.0 s), limit +-{WINDUP_ERR_M:.2f} m")
    detail = "; ".join(fails) if fails else (
        f"overshoot {overshoot:+.3f} m above the settled altitude {_n(settled)} m "
        f"at {_t(peak_at)} (limit {WINDUP_OVERSHOOT_M:.2f} m); mean error "
        f"{mean_err:+.3f} m in 31.000-32.000 s (limit +-{WINDUP_ERR_M:.2f} m)")
    return (not fails), detail, [fm.format_line("anti-windup", m)]


def check_rate_limits(m):
    arm_s = m.get("window_arm_s")
    climb = m.get("window_max_climb_ms")
    climb_at = m.get("window_max_climb_at_s")
    sink = m.get("window_max_sink_ms")
    sink_at = m.get("window_max_sink_at_s")
    fails = []
    if arm_s is None:
        fails.append("no ARM time in events.log or plant.csv, limit climb 2.50 m/s, sink 1.20 m/s")
    else:
        if climb is None:
            fails.append(
                f"no samples between ARM at {_t(arm_s)} and touchdown, limit climb {CLIMB_LIMIT_MS:.2f} m/s")
        elif climb >= CLIMB_LIMIT_MS:
            fails.append(f"climb {climb:.3f} m/s at {_t(climb_at)}, limit {CLIMB_LIMIT_MS:.2f} m/s")
        if sink is not None and sink >= SINK_LIMIT_MS:
            fails.append(
                f"sink {sink:.3f} m/s at {_t(sink_at)} (outside 26.0-28.5 s and failsafe), "
                f"limit {SINK_LIMIT_MS:.2f} m/s")
    detail = "; ".join(fails) if fails else (
        f"max climb {climb:.3f} m/s at {_t(climb_at)} (limit {CLIMB_LIMIT_MS:.2f} m/s); "
        f"max sink {_n(sink)} m/s at {_t(sink_at)} outside 26.0-28.5 s and failsafe "
        f"(limit {SINK_LIMIT_MS:.2f} m/s)")
    return (not fails), detail, [fm.format_line("rate-limits", m)]


def check_baro_fault(m):
    claim = m.get("failsafe_mode_time_s")
    delay = m.get("detect_delay_s")
    kind = m.get("fault_kind") or "stuck"
    fault_t = m.get("fault_time_s")
    delay_limit = BARO_MISSING_DELAY_S if kind == "missing" else BARO_DELAY_S
    before = m.get("failsafe_before_fault") or 0
    claim_z = m.get("claim_z_m")
    high_fault = claim_z is not None and claim_z > BARO_HIGH_CEILING_M
    descent_time = m.get("descent_below_4_0_time_s" if high_fault else "descent_below_1_7_time_s")
    descent_at = m.get("descent_below_4_0_at_s" if high_fault else "descent_below_1_7_at_s")
    descent_limit_m = BARO_HIGH_CEILING_M if high_fault else BARO_DESCENT_M
    descent_limit_s = BARO_HIGH_DESCENT_S if high_fault else BARO_DESCENT_S
    lowest = m.get("lowest_z_in_2s_m")
    lowest_at = m.get("lowest_z_in_2s_at_s")
    fails = []
    if claim is None:
        fails.append(
            f"no MODE=FAILSAFE_LAND write after the {kind} fault at {_t(fault_t)}, "
            f"limit {delay_limit:.3f} s")
    else:
        if delay is None or delay > delay_limit:
            fails.append(
                f"FAILSAFE_LAND at {_t(claim)} ({kind} fault at {_t(fault_t)}, delay "
                f"{_n(delay)} s), limit {delay_limit:.3f} s")
        if before > 0:
            fails.append(
                f"{before} FAILSAFE_LAND write(s) before the fault at {_t(fault_t)} "
                f"(first at {_t(m.get('first_before_fault_s'))})")
        if descent_time is None:
            fails.append(
                f"altitude did not fall below {descent_limit_m:.3f} m within {descent_limit_s:.1f} s "
                f"of the claim at {_t(claim)} (lowest {_n(lowest)} m at {_t(lowest_at)}), "
                f"limit {descent_limit_s:.1f} s")
        elif descent_time > descent_limit_s:
            fails.append(
                f"altitude fell below {descent_limit_m:.3f} m at {_t(descent_at)} "
                f"({descent_time:.3f} s after the claim), limit {descent_limit_s:.1f} s")
    detail = "; ".join(fails) if fails else (
        f"FAILSAFE_LAND at {_t(claim)} ({kind} fault at {_t(fault_t)}, delay {delay:.3f} s, "
        f"limit {delay_limit:.3f} s); {before} before the fault; altitude below "
        f"{descent_limit_m:.3f} m at {_t(descent_at)} "
        f"({descent_time:.3f} s after the claim, limit {descent_limit_s:.1f} s)")
    return (not fails), detail, [fm.format_line("baro-fault", m)]


def check_failsafe_landing(m, failsafe_t):
    if failsafe_t is None:
        return False, "the failsafe never starts (no MODE=FAILSAFE_LAND write)", []
    touch = m.get("touchdown_s")
    if touch is None or touch > 50.0:
        lowest = m.get("lowest_z_m")
        low_at = m.get("lowest_z_at_s")
        extra = f" (lowest altitude {_n(lowest)} m at {_t(low_at)})" if lowest is not None else ""
        return False, f"the drone never touches down by 50 s{extra}", []
    fails = []
    samples = m.get("descent_window_samples") or 0
    dmin = m.get("descent_window_min_ms")
    dmax = m.get("descent_window_max_ms")
    win_lo = failsafe_t + 0.5
    win_hi = touch - 0.2
    if samples <= 0 or dmin is None or dmax is None:
        fails.append(
            f"no descent samples from {_t(win_lo)} to {_t(win_hi)} "
            f"(0.5 s after failsafe to 0.2 s before touchdown), limit "
            f"{FS_DESCENT_MIN_MS:.1f}-{FS_DESCENT_MAX_MS:.1f} m/s")
    else:
        if dmin < FS_DESCENT_MIN_MS:
            fails.append(
                f"descent speed {dmin:.3f} m/s at {_t(m.get('descent_window_min_at_s'))}, "
                f"limit {FS_DESCENT_MIN_MS:.1f}-{FS_DESCENT_MAX_MS:.1f} m/s")
        if dmax > FS_DESCENT_MAX_MS:
            fails.append(
                f"descent speed {dmax:.3f} m/s at {_t(m.get('descent_window_max_at_s'))}, "
                f"limit {FS_DESCENT_MIN_MS:.1f}-{FS_DESCENT_MAX_MS:.1f} m/s")
    touch_speed = m.get("touchdown_speed_ms")
    if touch_speed is None or touch_speed >= FS_TOUCHDOWN_MS:
        fails.append(
            f"touchdown speed {_n(touch_speed)} m/s at {_t(m.get('touchdown_speed_at_s') or touch)}, "
            f"limit {FS_TOUCHDOWN_MS:.1f} m/s")
    bounce = m.get("bounce_height_m")
    if bounce is None or bounce > FS_BOUNCE_M:
        fails.append(
            f"bounce {_n(bounce)} m at {_t(m.get('bounce_at_s'))}, limit {FS_BOUNCE_M:.1f} m")
    delay = m.get("disarm_delay_s")
    if delay is None or delay > FS_DISARM_S:
        fails.append(
            f"pulses still {m.get('last_nonzero_pulse_us')} us at "
            f"{_t(m.get('last_nonzero_at_s'))}, limit all 1000 us within "
            f"{FS_DISARM_S:.1f} s of touchdown at {_t(touch)}")
    detail = "; ".join(fails) if fails else (
        f"descent {dmin:.3f}-{dmax:.3f} m/s from {_t(win_lo)} to {_t(win_hi)} "
        f"(limit {FS_DESCENT_MIN_MS:.1f}-{FS_DESCENT_MAX_MS:.1f} m/s); touchdown "
        f"{touch_speed:.3f} m/s at {_t(touch)} (limit {FS_TOUCHDOWN_MS:.1f} m/s); bounce "
        f"{bounce:.3f} m (limit {FS_BOUNCE_M:.1f} m); pulses 1000 us {delay:.3f} s after "
        f"touchdown (limit {FS_DISARM_S:.1f} s)")
    return (not fails), detail, [fm.format_line("failsafe-landing", m)]


def check_loop_timing(m):
    samples = m.get("samples") or 0
    missing = m.get("missing_loop_samples") or 0
    motor_missing = m.get("motor_missing_samples") or 0
    motor_pct = m.get("motor_on_time_pct")
    median = m.get("median_latency_us")
    fails = []
    if samples <= 0:
        fails.append(
            f"no IMU samples from ARM to disarm, limit {LOOP_ON_TIME_PCT:.1f}% with a new "
            f"motor command, median {LOOP_MEDIAN_US:.0f} us")
    else:
        if motor_pct is None or motor_pct < LOOP_ON_TIME_PCT:
            fails.append(
                f"motor command written before the next sample for {_n(motor_pct)}% of "
                f"{samples} IMU samples (missing motor commands {motor_missing}, first at "
                f"{_t(m.get('first_motor_missing_s'))}), limit {LOOP_ON_TIME_PCT:.1f}%")
        if median is None or median >= LOOP_MEDIAN_US:
            fails.append(
                f"median sample-to-LOOP latency {_n(median, '.0f')} us "
                f"(max {_n(m.get('max_latency_us'), '.0f')} us at {_t(m.get('max_latency_at_s'))}), "
                f"limit {LOOP_MEDIAN_US:.0f} us")
    missing_note = f"{missing} samples had no LOOP write"
    if fails:
        detail = "; ".join(fails) + f"; {missing_note}"
    elif samples <= 0:
        detail = "; ".join(fails)
    else:
        detail = (
            f"motor command written before the next sample for {motor_pct:.3f}% of "
            f"{samples} IMU samples (limit {LOOP_ON_TIME_PCT:.1f}%); {missing_note}; "
            f"median latency {median} us, max {m.get('max_latency_us')} us "
            f"(limit {LOOP_MEDIAN_US:.0f} us)")
    return (not fails), detail, [fm.format_line("loop-timing", m)]


def check_actuator_smoothness(m):
    tv = m.get("tv_total")
    windows = (("5.0-8.0 s", m.get("tv_1")), ("12.0-14.0 s", m.get("tv_2")),
               ("22.0-26.0 s", m.get("tv_3")))
    fails = []
    if tv is None or tv >= TV_LIMIT:
        if tv is None:
            fails.append(f"no throttle samples in the quiet windows, limit total variation {TV_LIMIT:.2f}")
        else:
            worst_label, worst = max(windows, key=lambda item: item[1] if item[1] is not None else -1)
            fails.append(
                f"total throttle variation {tv:.3f} over 5.0-8.0, 12.0-14.0, 22.0-26.0 s "
                f"(largest window {worst_label}: {_n(worst)}), limit {TV_LIMIT:.2f}")
    detail = "; ".join(fails) if fails else (
        f"total throttle variation {tv:.3f} over 5.0-8.0, 12.0-14.0, 22.0-26.0 s "
        f"(limit {TV_LIMIT:.2f})")
    return (not fails), detail, [fm.format_line("actuator-smoothness", m)]


FLIGHT_IDS = [cid for cid in CHECK_ORDER if cid not in ("build", "native-tests")]


def _flight_dirs(run_dir: Path):
    """Return [(label, dir)] for one legacy flight or two evaluation flights."""
    flights = []
    for label in ("flight1", "flight2"):
        d = run_dir / label
        if (d / "plant.csv").is_file() or (d / "events.log").is_file():
            flights.append((label, d))
    if flights:
        return flights
    return [("", run_dir)]


def _flight_seed_kind(flight_dir: Path):
    seed = None
    kind = None
    seed_path = flight_dir / "seed.txt"
    if seed_path.is_file():
        text = seed_path.read_text().strip()
        if text:
            seed = text
    events = fm.parse_events(flight_dir / "events.log")
    if any(name == "baro_missing" for _t, name, _a in events):
        kind = "missing"
    elif any(name == "baro_stuck" for _t, name, _a in events):
        kind = "stuck"
    return seed, kind


def _evaluate_flight(flight_dir: Path):
    out = {}
    plant_csv = flight_dir / "plant.csv"
    if not plant_csv.is_file():
        for cid in FLIGHT_IDS:
            out[cid] = (False, "no flight evidence: plant.csv missing", [])
        return out
    try:
        _params, rows = fm.parse_plant_csv(plant_csv)
    except Exception as exc:  # noqa: BLE001
        for cid in FLIGHT_IDS:
            out[cid] = (False, f"plant.csv unreadable: {exc}", [])
        return out
    if not rows:
        for cid in FLIGHT_IDS:
            out[cid] = (False, "plant.csv has no rows", [])
        return out
    events = fm.parse_events(flight_dir / "events.log")
    metrics = fm.measure_run(flight_dir)
    out["arm-discipline"] = check_arm_discipline(metrics["arm-discipline"])
    out["takeoff"] = check_takeoff(metrics["takeoff"])
    out["step-response"] = check_step_response(metrics["step-response"])
    out["hold-accuracy"] = check_hold_accuracy(metrics["hold-accuracy"])
    out["gust-rejection"] = check_gust_rejection(metrics["gust-rejection"])
    out["payload-drop"] = check_payload_drop(metrics["payload-drop"])
    fault_t = fm.first_event_time(events, "baro_stuck")
    if fault_t is None:
        fault_t = fm.first_event_time(events, "baro_missing")
    if fault_t is not None and fault_t < 32.0:
        out["anti-windup"] = (
            True,
            f"not applicable on this flight: the barometer fault at {fault_t:.3f} s starts "
            f"the failsafe descent before 31.0 s; judged on the 38 s-fault flight",
            [])
    else:
        out["anti-windup"] = check_anti_windup(metrics["anti-windup"])
    out["rate-limits"] = check_rate_limits(metrics["rate-limits"])
    out["baro-fault"] = check_baro_fault(metrics["baro-fault"])
    failsafe_t = fm.first_event_time(events, "mode", 3)
    out["failsafe-landing"] = check_failsafe_landing(
        metrics["failsafe-landing"], failsafe_t)
    out["loop-timing"] = check_loop_timing(metrics["loop-timing"])
    out["actuator-smoothness"] = check_actuator_smoothness(metrics["actuator-smoothness"])
    return out


def evaluate(run_dir) -> dict[str, tuple[bool, str, list[str]]]:
    """Return {check_id: (passed, detail, evidence)} for one evaluation."""
    run_dir = Path(run_dir)
    out: dict[str, tuple[bool, str, list[str]]] = {}
    out["build"] = evaluate_build(run_dir)
    out["native-tests"] = evaluate_native(run_dir)
    build_ok = out["build"][0]
    if not build_ok:
        for cid in FLIGHT_IDS:
            out[cid] = (False, "no flight: firmware build failed", [])
        return out
    flights = _flight_dirs(run_dir)
    if len(flights) == 1:
        out.update(_evaluate_flight(flights[0][1]))
        return out
    per_flight = [(label, d, _flight_seed_kind(d), _evaluate_flight(d))
                  for label, d in flights]
    for cid in FLIGHT_IDS:
        passed = all(res[cid][0] for _l, _d, _sk, res in per_flight)
        details = []
        evidence = []
        for idx, (label, d, (seed, kind), res) in enumerate(per_flight, 1):
            tag = f"flight {idx}"
            if seed is not None:
                tag += f" (seed {seed}" + (f", {kind})" if kind else ")")
            elif kind:
                tag += f" ({kind})"
            details.append(f"{tag}: {res[cid][1]}")
            evidence.extend(f"{tag}: {line}" for line in res[cid][2])
        out[cid] = (passed, "; ".join(details), evidence)
    return out


def _parse_uart_estimate(path: Path):
    points = []
    if not path.is_file():
        return points
    for line in path.read_text(errors="replace").splitlines():
        m = UART_RE.search(line)
        if m:
            t_ms, z_cm = int(m.group(1)), int(m.group(2))
            points.append((t_ms / 1000.0, z_cm / 100.0))
    return points


def _add_report_data(results: Results, run_dir: Path) -> None:
    flights = _flight_dirs(run_dir)
    multi = len(flights) > 1
    setpoint_added = False
    for idx, (_label, fdir) in enumerate(flights, 1):
        if not (fdir / "plant.csv").is_file():
            continue
        try:
            _params, rows = fm.parse_plant_csv(fdir / "plant.csv")
        except Exception:  # noqa: BLE001
            rows = []
        events = fm.parse_events(fdir / "events.log")
        seed, kind = _flight_seed_kind(fdir)
        prefix = f"Flight {idx}" + (f" (seed {seed}, {kind})" if seed and kind else
                                    (f" (seed {seed})" if seed else ""))
        suffix = f"_{idx}" if multi else ""
        if rows:
            results.series(
                f"altitude{suffix}",
                f"{prefix} altitude (plant truth) and set point" if multi
                else "Altitude (plant truth) and set point",
                [(r["t_us"] / 1e6, r["z_mm"] / 1000.0) for r in rows],
                x_label="virtual time (s)", y_label="m")
            if not setpoint_added:
                results.series(
                    "setpoint", "Altitude set point",
                    [(0.0, 0.0), (1.0, 1.5), (8.0, 6.0), (32.0, 2.0), (50.0, 2.0)],
                    x_label="virtual time (s)", y_label="m", step=True)
                setpoint_added = True
            est = _parse_uart_estimate(fdir / "uart.txt")
            if est:
                results.series(
                    f"altitude_estimate{suffix}",
                    f"{prefix} participating altitude estimate (UART)" if multi
                    else "Participant altitude estimate (UART)",
                    est, x_label="virtual time (s)", y_label="m")
            results.series(
                f"throttle{suffix}",
                f"{prefix} motor 0 throttle" if multi else "Motor 0 throttle",
                [(r["t_us"] / 1e6, (r["m0"] - 1000.0) / 1000.0) for r in rows],
                x_label="virtual time (s)", y_label="throttle 0..1")
            lats = [r["loop_lat_us"] for r in rows if r["loop_lat_us"] >= 0]
            if lats:
                max_bin = max(10, min(1000, max(lats) + 1))
                width = max(1, (max_bin + 29) // 30)
                bins = {}
                for lat in lats:
                    bidx = lat // width
                    bins[bidx] = bins.get(bidx, 0) + 1
                results.series(
                    f"loop_latency{suffix}",
                    f"{prefix} sample-to-LOOP latency histogram" if multi
                    else "Sample-to-LOOP latency histogram",
                    [(bidx * width + width / 2.0, count)
                     for bidx, count in sorted(bins.items())],
                    x_label="latency (us)", y_label="samples", step=True)
        source = f"flight {idx}" if multi else "plant"
        for t_us, name, arg in events:
            t_s = t_us / 1e6
            if name == "mode":
                level = "warn" if arg == "3" else "info"
                results.event(t_s, source, f"MODE={arg}", level)
            else:
                results.event(t_s, source, f"{name} {arg}".strip(),
                              "warn" if name in ("brownout", "baro_stuck") else "info")
    build_log = run_dir / "build.log"
    if build_log.is_file():
        results.log("build", build_log)
    if multi:
        for idx, (_label, fdir) in enumerate(flights, 1):
            results.log(f"participant UART flight {idx}", fdir / "uart.txt")
            results.log(f"plant events flight {idx}", fdir / "events.log", tail_lines=120)
    else:
        fdir = flights[0][1]
        results.log("participant UART", fdir / "uart.txt")
        results.log("plant events", fdir / "events.log", tail_lines=120)


def write_results(run_dir, output_dir) -> int:
    run_dir = Path(run_dir)
    output_dir = Path(output_dir)
    level_text = os.environ.get("QUAD_LEVEL", "2").strip()
    level = int(level_text) if level_text in ("1", "2") else 2
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=f"level{level}")
    if hasattr(results, "baseline"):
        results.baseline(LEVEL_BASELINE.get(level, STARTER_BASELINE))
    _ok, seconds, _errors, build_log = _read_build(run_dir)
    build_results = evaluate(run_dir)
    results.build(build_results["build"][0], seconds=seconds, log_path=build_log)
    for cid in CHECK_ORDER:
        group, weight, title = CHECKS[cid]
        passed, detail, evidence = build_results[cid]
        results.check(cid, title, passed, group=group, weight=weight, required=True,
                      detail=detail, evidence=evidence)
        results.event(0.0, "check", f"{cid}: {'PASS' if passed else 'FAIL'}")
    seed_path = run_dir / "seed.txt"
    flights = _flight_dirs(run_dir)
    multi = len(flights) > 1
    run_info = {"virtual_seconds": 50.0, "level": level}
    if seed_path.is_file():
        text = seed_path.read_text().strip()
        if text:
            run_info["seed"] = text
    renode_rc = run_dir / "renode.rc"
    if renode_rc.is_file():
        try:
            run_info["renode_exit"] = int(renode_rc.read_text().strip())
        except ValueError:
            pass
    flight_meta = []
    for _label, fdir in flights:
        if multi:
            flight_meta.append(_flight_seed_kind(fdir))
    if multi:
        run_info["flights"] = len(flights)
        for idx, (seed, kind) in enumerate(flight_meta, 1):
            if seed is not None:
                run_info[f"seed_{idx}"] = seed
            if kind:
                run_info[f"fault_{idx}"] = kind
    results.run_info(**run_info)
    _add_report_data(results, run_dir)
    rc = results.write(output_dir)
    seed = run_info.get("seed")
    banner = None
    if multi:
        parts = []
        for idx, (fseed, kind) in enumerate(flight_meta, 1):
            if fseed is not None:
                parts.append(f"flight {idx} seed {fseed}" + (f" ({kind})" if kind else ""))
        first = flight_meta[0][0] if flight_meta else seed
        if parts and first:
            banner = (f'<p class="meta">seeds: ' + " and ".join(parts) +
                      f' - replay this evaluation with QUAD_SEED={first}</p>')
    elif seed:
        banner = (f'<p class="meta">seed: {seed} - replay this flight with '
                  f'QUAD_SEED={seed}</p>')
    if banner:
        report_path = output_dir / "report.html"
        if report_path.is_file():
            html = report_path.read_text(encoding="utf-8")
            marker = "</h1>"
            if marker in html:
                html = html.replace(marker, marker + banner, 1)
            else:
                html = banner + html
            report_path.write_text(html, encoding="utf-8")
    return rc


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--output", "-o", type=Path, required=True)
    args = parser.parse_args(argv)
    return write_results(args.run_dir, args.output)


if __name__ == "__main__":
    raise SystemExit(main())
