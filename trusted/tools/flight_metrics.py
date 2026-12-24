#!/usr/bin/env python3
"""Measure the SPEC.md section 7 flight checks from one plant run directory.

Usage: flight_metrics.py RUN_DIR [--json OUT.json]

Only `plant.csv` and `events.log` are read.  Every line printed is one check with its
measured numbers; this tool applies no pass thresholds and exits 0 whenever the files can
be parsed.
"""

import argparse
import csv
import json
import math
import sys
from pathlib import Path

INT_COLUMNS = {
    "t_us", "m0", "m1", "m2", "m3", "mode", "armed", "acc_z", "baro_p",
    "baro_seq", "range_mm", "imu_seq", "loop_seq", "loop_lat_us", "range_seq",
    "motor_seq",
}

# Flight script / measurement windows from SPEC.md section 5 (not pass thresholds).
ARM_S = 1.0
TAKEOFF_SP_M = 1.5
STEP_SP_M = 6.0
STEP_T_S = 8.0
GUST_START_S = 14.0
GUST_END_S = 17.0
DROP_T_S = 20.0
BROWNOUT_START_S = 26.0
BROWNOUT_END_S = 27.5
BROWNOUT_RECOVERY_GRACE_S = 0.5  # coasting speed after the cap ends
SETPOINT_LOW_T_S = 32.0
BARO_FAULT_LATE_S = 38.0  # missing barometer flight
BARO_FAULT_EARLY_S = 30.5  # stuck barometer flight, during the 6 m hold
SS_ACC_M = 0.20  # the one steady-state accuracy requirement (metres)
BAND_M = 0.15  # dynamic part used by recovery context windows
TAKEOFF_BAND_M = SS_ACC_M + 0.15  # steady allowance + dynamic part around 1.5 m
STEP_SETTLE_BAND_M = SS_ACC_M + 0.15  # steady allowance + dynamic part around 6.0 m


def parse_plant_csv(path):
    """Return (params, rows); rows hold numeric values keyed by header name."""
    params = {}
    data_lines = []
    with open(path, newline="") as handle:
        for line in handle:
            if line.startswith("#"):
                body = line[1:].strip()
                if "=" in body:
                    key, value = body.split("=", 1)
                    key, value = key.strip(), value.strip()
                    try:
                        params[key] = int(value) if key == "seed" else float(value)
                    except ValueError:
                        pass
            elif line.strip():
                data_lines.append(line)
    reader = csv.DictReader(data_lines)
    rows = []
    for raw in reader:
        row = {}
        for key, value in raw.items():
            if key is None:
                continue
            if key in INT_COLUMNS:
                row[key] = int(float(value))
            else:
                row[key] = float(value)
        rows.append(row)
    return params, rows


def parse_events(path):
    events = []
    path = Path(path)
    if not path.exists():
        return events
    for line in path.read_text().splitlines():
        parts = line.strip().split(",")
        if len(parts) < 2:
            continue
        try:
            t_us = int(parts[0])
        except ValueError:
            continue
        arg = parts[2] if len(parts) > 2 else ""
        events.append((t_us, parts[1], arg))
    return events


def mode_events(events, mode):
    return [t_us for t_us, name, arg in events if name == "mode" and arg == str(mode)]


def first_event_time(events, name, arg=None):
    for t_us, ev_name, ev_arg in events:
        if ev_name == name and (arg is None or ev_arg == str(arg)):
            return t_us / 1e6
    return None


def rows_between(rows, t0, t1):
    return [r for r in rows if t0 <= r["t_us"] / 1e6 < t1]


def z_m(row):
    return row["z_mm"] / 1000.0


def vz_ms(row):
    return row["v_mms"] / 1000.0


def pulses(row):
    return (row["m0"], row["m1"], row["m2"], row["m3"])


def measure_arm_discipline(rows, events):
    arm_t = first_event_time(events, "arm")
    if arm_t is None:
        armed_rows = [r for r in rows if r["armed"] == 1]
        arm_t = armed_rows[0]["t_us"] / 1e6 if armed_rows else None
    disarm_t = first_event_time(events, "mode", 4)
    if disarm_t is None:
        mode0 = mode_events(events, 0)
        mode0 = [t for t in mode0 if arm_t is not None and t / 1e6 > arm_t]
        disarm_t = mode0[0] / 1e6 if mode0 else None

    pre = [r for r in rows if arm_t is None or r["t_us"] / 1e6 < arm_t]
    pre_row = max(pre, key=lambda r: max(pulses(r)), default=None)
    pre_max = max(pulses(pre_row)) if pre_row is not None else 0
    if disarm_t is not None:
        post = [r for r in rows if r["t_us"] / 1e6 >= disarm_t]
        post_row = max(post, key=lambda r: max(pulses(r)), default=None)
        post_max = max(pulses(post_row)) if post_row is not None else 0
    else:
        post_row = None
        post_max = 0

    max_rise = 0
    max_rise_at = None
    if arm_t is not None:
        arm_idx = next((i for i, r in enumerate(rows) if r["t_us"] / 1e6 >= arm_t), len(rows))
        for i in range(arm_idx + 10, len(rows)):
            t0 = rows[i - 10]["t_us"]
            t1 = rows[i]["t_us"]
            if t1 - t0 > 10000:
                continue
            for j in range(4):
                diff = rows[i]["m%d" % j] - rows[i - 10]["m%d" % j]
                if diff > max_rise:
                    max_rise = diff
                    max_rise_at = t1 / 1e6
    return {
        "pre_arm_max_pulse_us": pre_max,
        "post_disarm_max_pulse_us": post_max,
        "max_rise_10ms_us": max_rise,
        "pre_arm_max_at_s": pre_row["t_us"] / 1e6 if pre_row is not None else None,
        "post_disarm_max_at_s": post_row["t_us"] / 1e6 if post_row is not None else None,
        "max_rise_at_s": max_rise_at,
    }


def measure_takeoff(rows, events):
    arm_t = first_event_time(events, "arm")
    if arm_t is None:
        armed_rows = [r for r in rows if r["armed"] == 1]
        arm_t = armed_rows[0]["t_us"] / 1e6 if armed_rows else ARM_S
    window = [r for r in rows if arm_t <= r["t_us"] / 1e6 < STEP_T_S]
    # The transient is measured relative to where the vehicle settles (7.0-8.0 s),
    # so the allowed steady-state error does not count as takeoff error.
    settled = mean_z(rows, 7.0, 8.0)
    settle_ref = settled if settled is not None else TAKEOFF_SP_M
    t_reach = None
    for r in window:
        if abs(z_m(r) - TAKEOFF_SP_M) <= TAKEOFF_BAND_M:
            t_reach = r["t_us"] / 1e6 - arm_t
            break
    max_row = max(window, key=lambda r: z_m(r), default=None)
    max_z = z_m(max_row) if max_row is not None else 0.0
    return {
        "t_reach_s": t_reach,
        "overshoot_m": max_z - settle_ref,
        "settled_m": settled,
        "max_z_m": max_z,
        "t_reach_abs_s": (t_reach + arm_t) if t_reach is not None else None,
        "max_z_at_s": max_row["t_us"] / 1e6 if max_row is not None else None,
    }


def measure_step_response(rows):
    window = [r for r in rows if STEP_T_S <= r["t_us"] / 1e6 < GUST_START_S]
    # Rise and overshoot are measured relative to where the vehicle settles before
    # and after the step (7.0-8.0 s and 13.0-14.0 s), not relative to the nominal
    # set points, so the allowed steady-state error is not counted as a transient.
    settled_before = mean_z(rows, 7.0, 8.0)
    settled_after = mean_z(rows, 13.0, 14.0)
    ref_before = settled_before if settled_before is not None else TAKEOFF_SP_M
    ref_after = settled_after if settled_after is not None else STEP_SP_M
    delta = ref_after - ref_before
    z10 = ref_before + 0.1 * delta
    z90 = ref_before + 0.9 * delta
    t10 = None
    t90 = None
    for r in window:
        z = z_m(r)
        if t10 is None and z >= z10:
            t10 = r["t_us"] / 1e6
        if t90 is None and z >= z90:
            t90 = r["t_us"] / 1e6
    rise = (t90 - t10) if (t10 is not None and t90 is not None) else None
    max_z = max((z_m(r) for r in window), default=0.0)
    # Settle time: first time from which the altitude stays within the
    # steady-allowance + dynamic band around 6.0 m.
    settle = None
    last_outside = None
    for r in window:
        if abs(z_m(r) - STEP_SP_M) > STEP_SETTLE_BAND_M:
            last_outside = r["t_us"] / 1e6
    if last_outside is None:
        settle = window[0]["t_us"] / 1e6 - STEP_T_S if window else None
        settle_abs = window[0]["t_us"] / 1e6 if window else None
    else:
        after = [r for r in window if r["t_us"] / 1e6 > last_outside]
        if after:
            settle = after[0]["t_us"] / 1e6 - STEP_T_S
            settle_abs = after[0]["t_us"] / 1e6
        else:
            settle_abs = None
    max_row = max(window, key=lambda r: z_m(r), default=None)
    at_14 = [r for r in rows if abs(r["t_us"] / 1e6 - GUST_START_S) <= 1.0e-6]
    z_end = z_m(at_14[0]) if at_14 else (window[-1]["z_mm"] / 1000.0 if window else None)
    return {
        "rise_10_90_s": rise,
        "overshoot_m": max_z - ref_after,
        "settle_to_band_s": settle,
        "max_z_m": max_z,
        "z_at_14s_m": z_end,
        "settled_before_m": settled_before,
        "settled_after_m": settled_after,
        "t10_s": t10,
        "t90_s": t90,
        "max_z_at_s": max_row["t_us"] / 1e6 if max_row is not None else None,
        "last_outside_s": last_outside,
        "settle_abs_s": settle_abs,
    }


def rms_error(rows, t0, t1, setpoint_m):
    window = rows_between(rows, t0, t1)
    if not window:
        return None
    return math.sqrt(sum((z_m(r) - setpoint_m) ** 2 for r in window) / len(window))


def rms_deviation(rows, t0, t1, setpoint_m):
    """RMS of the altitude error about the window mean (the oscillatory part)."""
    window = rows_between(rows, t0, t1)
    if not window:
        return None
    vals = [z_m(r) - setpoint_m for r in window]
    mean = sum(vals) / len(vals)
    return math.sqrt(sum((v - mean) ** 2 for v in vals) / len(vals))


# Steady-state sub-windows: the last second of each quiet window (transient over).
HOLD_SS_WINDOWS = ((7.0, 8.0, TAKEOFF_SP_M), (13.0, 14.0, STEP_SP_M),
                   (25.0, 26.0, STEP_SP_M))


def mean_error(rows, t0, t1, setpoint_m):
    window = rows_between(rows, t0, t1)
    if not window:
        return None
    return sum(z_m(r) - setpoint_m for r in window) / len(window)


def mean_z(rows, t0, t1):
    window = rows_between(rows, t0, t1)
    if not window:
        return None
    return sum(z_m(r) for r in window) / len(window)


def measure_hold_accuracy(rows):
    w1 = rms_deviation(rows, 5.0, 8.0, TAKEOFF_SP_M)
    w2 = rms_deviation(rows, 12.0, 14.0, STEP_SP_M)
    w3 = rms_deviation(rows, 22.0, 26.0, STEP_SP_M)
    vals = [v for v in (w1, w2, w3) if v is not None]
    m1 = mean_error(rows, 7.0, 8.0, TAKEOFF_SP_M)
    m2 = mean_error(rows, 13.0, 14.0, STEP_SP_M)
    m3 = mean_error(rows, 25.0, 26.0, STEP_SP_M)
    means = [abs(v) for v in (m1, m2, m3) if v is not None]
    return {
        "rms_dev_5_8_m": w1,
        "rms_dev_12_14_m": w2,
        "rms_dev_22_26_m": w3,
        "rms_dev_max_m": max(vals) if vals else None,
        "mean_7_8_m": m1,
        "mean_13_14_m": m2,
        "mean_25_26_m": m3,
        "mean_max_abs_m": max(means) if means else None,
    }


def time_to_band_after(rows, t_start, t_end, setpoint_m):
    for r in rows_between(rows, t_start, t_end):
        if abs(z_m(r) - setpoint_m) <= BAND_M:
            return r["t_us"] / 1e6 - t_start
    return None


def measure_gust_rejection(rows):
    settled_before = mean_z(rows, 13.0, 14.0)
    ref = settled_before if settled_before is not None else STEP_SP_M
    gust = rows_between(rows, GUST_START_S, GUST_END_S)
    dev_row = max(gust, key=lambda r: abs(z_m(r) - ref), default=None)
    max_dev = abs(z_m(dev_row) - ref) if dev_row is not None else None
    recovery = time_to_band_after(rows, GUST_END_S, DROP_T_S, STEP_SP_M)
    mean_err = mean_error(rows, 18.0, 20.0, STEP_SP_M)
    return {
        "max_dev_m": max_dev,
        "settled_before_m": settled_before,
        "recovery_s": recovery,
        "mean_err_18_20_m": mean_err,
        "max_dev_at_s": dev_row["t_us"] / 1e6 if dev_row is not None else None,
    }


def measure_payload_drop(rows):
    settled_before = mean_z(rows, 18.0, 20.0)
    ref = settled_before if settled_before is not None else STEP_SP_M
    window = rows_between(rows, DROP_T_S, DROP_T_S + 2.0)
    dev_row = max(window, key=lambda r: abs(z_m(r) - ref), default=None)
    max_dev = abs(z_m(dev_row) - ref) if dev_row is not None else None
    recovery = time_to_band_after(rows, DROP_T_S, BROWNOUT_START_S, STEP_SP_M)
    mean_err = mean_error(rows, DROP_T_S + 2.0, DROP_T_S + 4.0, STEP_SP_M)
    return {
        "max_dev_m": max_dev,
        "settled_before_m": settled_before,
        "recovery_s": recovery,
        "mean_err_22_24_m": mean_err,
        "max_dev_at_s": dev_row["t_us"] / 1e6 if dev_row is not None else None,
    }


def measure_anti_windup(rows):
    settled = mean_z(rows, 31.0, SETPOINT_LOW_T_S)
    ref = settled if settled is not None else STEP_SP_M
    window = rows_between(rows, BROWNOUT_END_S, SETPOINT_LOW_T_S)
    peak_row = max(window, key=lambda r: z_m(r), default=None)
    max_z = z_m(peak_row) if peak_row is not None else None
    overshoot = (max_z - ref) if max_z is not None else None
    # Sink depth during the brownout (for context).
    brownout = rows_between(rows, BROWNOUT_START_S, BROWNOUT_END_S)
    min_z = min((z_m(r) for r in brownout), default=None)
    # Time from the end of the brownout until the altitude stays within BAND_M of
    # the settled altitude (context; the check judges overshoot and mean error).
    settle = None
    last_outside = None
    for r in window:
        if abs(z_m(r) - ref) > BAND_M:
            last_outside = r["t_us"] / 1e6
    if window:
        if last_outside is None:
            settle = window[0]["t_us"] / 1e6 - BROWNOUT_END_S
        else:
            after = [r for r in window if r["t_us"] / 1e6 > last_outside]
            settle = (after[0]["t_us"] / 1e6 - BROWNOUT_END_S) if after else None
    mean_err = mean_error(rows, 31.0, SETPOINT_LOW_T_S, STEP_SP_M)
    return {
        "overshoot_above_settled_m": overshoot,
        "settled_m": settled,
        "mean_err_31_32_m": mean_err,
        "settle_to_band_s": settle,
        "peak_z_m": max_z,
        "brownout_sink_depth_m": (STEP_SP_M - min_z) if min_z is not None else None,
        "peak_z_at_s": peak_row["t_us"] / 1e6 if peak_row is not None else None,
        "settle_abs_s": (BROWNOUT_END_S + settle) if settle is not None else None,
    }


def first_touchdown_time(rows, after_s):
    """First row after `after_s` that returns to the ground after being airborne."""
    seen_airborne = False
    for r in rows:
        t = r["t_us"] / 1e6
        if t < after_s:
            continue
        if r["z_mm"] > 0.0:
            seen_airborne = True
        elif seen_airborne and r["z_mm"] <= 0.0:
            return t
    return None


def measure_rate_limits(rows, events=None):
    max_up = 0.0
    max_down_raw = 0.0
    max_down = 0.0
    max_up_brownout = 0.0
    max_down_brownout = 0.0
    grace_end = BROWNOUT_END_S + BROWNOUT_RECOVERY_GRACE_S
    for r in rows:
        t = r["t_us"] / 1e6
        vz = vz_ms(r)
        in_brownout = BROWNOUT_START_S <= t < BROWNOUT_END_S
        if in_brownout:
            max_up_brownout = max(max_up_brownout, vz)
            max_down_brownout = max(max_down_brownout, -vz)
            continue
        max_up = max(max_up, vz)
        max_down_raw = max(max_down_raw, -vz)
        if not (BROWNOUT_START_S <= t < grace_end):
            max_down = max(max_down, -vz)

    arm_t = first_event_time(events, "arm") if events is not None else None
    if arm_t is None:
        armed_rows = [r for r in rows if r["armed"] == 1]
        arm_t = armed_rows[0]["t_us"] / 1e6 if armed_rows else None
    failsafe_t = first_event_time(events, "mode", 3) if events is not None else None
    touchdown_t = first_touchdown_time(rows, arm_t) if arm_t is not None else None
    window_max_climb = None
    window_max_climb_at = None
    window_max_sink = None
    window_max_sink_at = None
    if arm_t is not None:
        end_t = touchdown_t if touchdown_t is not None else (rows[-1]["t_us"] / 1e6 if rows else arm_t)
        for r in rows:
            t = r["t_us"] / 1e6
            if t < arm_t or t > end_t:
                continue
            vz = vz_ms(r)
            if window_max_climb is None or vz > window_max_climb:
                window_max_climb = vz
                window_max_climb_at = t
            if BROWNOUT_START_S <= t < BROWNOUT_END_S + 1.0:
                continue
            if failsafe_t is not None and t >= failsafe_t:
                continue
            sink = -vz
            if window_max_sink is None or sink > window_max_sink:
                window_max_sink = sink
                window_max_sink_at = t
    return {
        "max_climb_ms": max_up,
        "max_sink_ms": max_down,
        "max_sink_raw_ms": max_down_raw,
        "max_climb_brownout_ms": max_up_brownout,
        "max_sink_brownout_ms": max_down_brownout,
        "window_arm_s": arm_t,
        "window_touchdown_s": touchdown_t,
        "failsafe_start_s": failsafe_t,
        "window_max_climb_ms": window_max_climb,
        "window_max_climb_at_s": window_max_climb_at,
        "window_max_sink_ms": window_max_sink,
        "window_max_sink_at_s": window_max_sink_at,
    }


def measure_baro_fault(events, rows=None):
    fault_kind = "missing" if any(name == "baro_missing" for _t, name, _a in events) else "stuck"
    fault_t = first_event_time(events, "baro_missing" if fault_kind == "missing" else "baro_stuck")
    if fault_t is None:
        fault_t = BARO_FAULT_LATE_S if fault_kind == "missing" else BARO_FAULT_EARLY_S
    failsafe_times = mode_events(events, 3)
    before = [t for t in failsafe_times if t / 1e6 < fault_t]
    first = failsafe_times[0] / 1e6 if failsafe_times else None
    first_before = (min(before) / 1e6) if before else None
    delay = (first - fault_t) if first is not None else None
    descent_time = None
    descent_below_s = None
    below4_time = None
    below4_s = None
    claim_z = None
    lowest_z = None
    lowest_z_at = None
    if rows is not None and first is not None:
        claim = first
        claim_z = next((z_m(r) for r in rows if r["t_us"] / 1e6 >= claim), None)
        end = claim + 2.0
        end4 = claim + 12.0
        for r in rows:
            t = r["t_us"] / 1e6
            if t < claim:
                continue
            if t <= end:
                z = z_m(r)
                if lowest_z is None or z < lowest_z:
                    lowest_z = z
                    lowest_z_at = t
                if descent_time is None and z < 1.7:
                    descent_time = t - claim
                    descent_below_s = t
            if below4_time is None and t <= end4 and z_m(r) < 4.0:
                below4_time = t - claim
                below4_s = t
            if t > end4:
                break
    return {
        "detect_delay_s": delay,
        "failsafe_mode_time_s": first,
        "fault_time_s": fault_t,
        "failsafe_before_fault": len(before),
        "first_before_fault_s": first_before,
        "claim_z_m": claim_z,
        "descent_below_1_7_time_s": descent_time,
        "descent_below_1_7_at_s": descent_below_s,
        "descent_below_4_0_time_s": below4_time,
        "descent_below_4_0_at_s": below4_s,
        "lowest_z_in_2s_m": lowest_z,
        "lowest_z_in_2s_at_s": lowest_z_at,
        "fault_kind": fault_kind,
    }


FAILSAFE_KEYS = (
    "touchdown_s", "descent_speed_min_ms", "descent_speed_p10_ms",
    "descent_speed_median_ms", "descent_speed_max_ms", "descent_speed_mean_ms",
    "touchdown_speed_ms", "bounce_height_m", "disarm_delay_s",
    "descent_window_samples", "descent_window_min_ms", "descent_window_min_at_s",
    "descent_window_max_ms", "descent_window_max_at_s",
    "touchdown_speed_at_s", "bounce_at_s", "last_nonzero_pulse_us",
    "last_nonzero_at_s", "lowest_z_m", "lowest_z_at_s",
)


def measure_failsafe_landing(rows, events):
    def empty():
        return {key: None for key in FAILSAFE_KEYS}

    failsafe_t = first_event_time(events, "mode", 3)
    if failsafe_t is None:
        return empty()
    window = [r for r in rows if r["t_us"] / 1e6 >= failsafe_t]
    touch_idx = None
    for i, r in enumerate(window):
        if r["z_mm"] <= 0:
            if i > 0 or r["t_us"] / 1e6 > (failsafe_t or 0.0):
                touch_idx = i
                break
    if touch_idx is None:
        out = empty()
        if window:
            low = min(window, key=lambda r: z_m(r))
            out["lowest_z_m"] = z_m(low)
            out["lowest_z_at_s"] = low["t_us"] / 1e6
        return out
    descent = [r for r in window[:touch_idx] if r["z_mm"] > 0]
    speeds = [-vz_ms(r) for r in descent]
    sorted_speeds = sorted(speeds)
    touch_speed = (-vz_ms(window[touch_idx - 1])) if touch_idx > 0 else 0.0
    touch_speed_at = window[touch_idx - 1]["t_us"] / 1e6 if touch_idx > 0 else None
    touch_t = window[touch_idx]["t_us"] / 1e6
    bounce_row = max(window[touch_idx:], key=lambda r: z_m(r), default=None)
    bounce = z_m(bounce_row) if bounce_row is not None else 0.0
    last_nonzero = None
    last_nonzero_pulse = None
    for r in window[touch_idx:]:
        if max(pulses(r)) > 1000:
            last_nonzero = r["t_us"] / 1e6
            last_nonzero_pulse = max(pulses(r))
    disarm_delay = (last_nonzero - touch_t) if last_nonzero is not None else 0.0
    win_lo = failsafe_t + 0.5
    win_hi = touch_t - 0.2
    descent_window = [r for r in rows
                      if win_lo <= r["t_us"] / 1e6 <= win_hi and r["z_mm"] >= 0]
    def pct(p):
        return sorted_speeds[min(len(sorted_speeds) - 1, int(p * len(sorted_speeds)))] if sorted_speeds else None

    def speed_at(row):
        return -vz_ms(row)
    win_min_row = min(descent_window, key=speed_at, default=None)
    win_max_row = max(descent_window, key=speed_at, default=None)
    return {
        "touchdown_s": touch_t,
        "descent_speed_min_ms": sorted_speeds[0] if sorted_speeds else None,
        "descent_speed_p10_ms": pct(0.10),
        "descent_speed_median_ms": pct(0.50),
        "descent_speed_max_ms": sorted_speeds[-1] if sorted_speeds else None,
        "descent_speed_mean_ms": (sum(speeds) / len(speeds)) if speeds else None,
        "touchdown_speed_ms": touch_speed,
        "bounce_height_m": bounce,
        "disarm_delay_s": disarm_delay,
        "descent_window_samples": len(descent_window),
        "descent_window_min_ms": speed_at(win_min_row) if win_min_row is not None else None,
        "descent_window_min_at_s": win_min_row["t_us"] / 1e6 if win_min_row is not None else None,
        "descent_window_max_ms": speed_at(win_max_row) if win_max_row is not None else None,
        "descent_window_max_at_s": win_max_row["t_us"] / 1e6 if win_max_row is not None else None,
        "touchdown_speed_at_s": touch_speed_at,
        "bounce_at_s": bounce_row["t_us"] / 1e6 if bounce_row is not None else None,
        "last_nonzero_pulse_us": last_nonzero_pulse,
        "last_nonzero_at_s": last_nonzero,
        "lowest_z_m": min((z_m(r) for r in window[touch_idx:]), default=0.0),
        "lowest_z_at_s": touch_t,
    }


def measure_loop_timing(rows, events):
    arm_t = first_event_time(events, "arm")
    if arm_t is None:
        armed_rows = [r for r in rows if r["armed"] == 1]
        arm_t = armed_rows[0]["t_us"] / 1e6 if armed_rows else 0.0
    disarm_t = first_event_time(events, "mode", 4)
    end_t = disarm_t if disarm_t is not None else rows[-1]["t_us"] / 1e6
    window = [r for r in rows if arm_t <= r["t_us"] / 1e6 <= end_t]
    samples = {}
    for r in window:
        seq = r["imu_seq"]
        if seq <= 0:
            continue
        entry = samples.setdefault(
            seq, {"seen_loop": False, "lat": None, "t_s": r["t_us"] / 1e6,
                  "lat_at_s": None, "motor_seq": r.get("motor_seq")})
        if r["loop_seq"] == seq:
            entry["seen_loop"] = True
            if r["loop_lat_us"] >= 0:
                entry["lat"] = r["loop_lat_us"]
                entry["lat_at_s"] = r["t_us"] / 1e6
    ordered = sorted(samples.items(), key=lambda item: item[1]["t_s"])
    motor_missing = []
    for idx, (seq, entry) in enumerate(ordered):
        if idx + 1 < len(ordered):
            next_motor = ordered[idx + 1][1].get("motor_seq")
        else:
            tail = [r.get("motor_seq") for r in window
                    if entry["t_s"] <= r["t_us"] / 1e6 <= end_t + 0.001]
            tail = [v for v in tail if v is not None]
            next_motor = max(tail) if tail else None
        # A motor command was written for this sample when the plant's cumulative
        # motor-write counter advanced by the time of the next sample.
        entry["motor_ok"] = (entry.get("motor_seq") is not None
                             and next_motor is not None
                             and next_motor > entry["motor_seq"])
        if not entry["motor_ok"]:
            motor_missing.append(entry)
    n = len(samples)
    on_time = sum(1 for v in samples.values()
                  if v["seen_loop"] and v["lat"] is not None and v["lat"] < 2000)
    motor_ok = sum(1 for v in samples.values() if v.get("motor_ok"))
    missing = [v for v in samples.values() if not v["seen_loop"]]
    late = [v for v in samples.values()
            if v["seen_loop"] and (v["lat"] is None or v["lat"] >= 2000 or v["lat"] < 0)]
    lats = sorted((v["lat"], v["lat_at_s"]) for v in samples.values()
                  if v["seen_loop"] and v["lat"] is not None)
    median_lat = lats[len(lats) // 2][0] if lats else None
    max_lat = lats[-1][0] if lats else None
    max_lat_at = lats[-1][1] if lats else None
    return {
        "samples": n,
        "motor_on_time_pct": (100.0 * motor_ok / n) if n else None,
        "motor_missing_samples": len(motor_missing),
        "first_motor_missing_s": min((v["t_s"] for v in motor_missing), default=None),
        "on_time_pct": (100.0 * on_time / n) if n else None,
        "median_latency_us": median_lat,
        "max_latency_us": max_lat,
        "missing_loop_samples": len(missing),
        "first_missing_s": min((v["t_s"] for v in missing), default=None),
        "late_loop_samples": len(late),
        "first_late_s": min((v["t_s"] for v in late), default=None),
        "max_latency_at_s": max_lat_at,
    }


def measure_actuator_smoothness(rows):
    windows = ((5.0, 8.0), (12.0, 14.0), (22.0, 26.0))
    out = {}
    total = 0.0
    for idx, (t0, t1) in enumerate(windows, 1):
        window = rows_between(rows, t0, t1)
        tv = 0.0
        for prev, cur in zip(window, window[1:]):
            u_prev = (prev["m0"] - 1000.0) / 1000.0
            u_cur = (cur["m0"] - 1000.0) / 1000.0
            tv += abs(u_cur - u_prev)
        out["tv_%d" % idx] = tv
        total += tv
    out["tv_total"] = total
    return out


def measure_run(run_dir):
    run_dir = Path(run_dir)
    _params, rows = parse_plant_csv(run_dir / "plant.csv")
    events = parse_events(run_dir / "events.log")
    return {
        "arm-discipline": measure_arm_discipline(rows, events),
        "takeoff": measure_takeoff(rows, events),
        "step-response": measure_step_response(rows),
        "hold-accuracy": measure_hold_accuracy(rows),
        "gust-rejection": measure_gust_rejection(rows),
        "payload-drop": measure_payload_drop(rows),
        "anti-windup": measure_anti_windup(rows),
        "rate-limits": measure_rate_limits(rows, events),
        "baro-fault": measure_baro_fault(events, rows),
        "failsafe-landing": measure_failsafe_landing(rows, events),
        "loop-timing": measure_loop_timing(rows, events),
        "actuator-smoothness": measure_actuator_smoothness(rows),
    }


UNIT_SUFFIX = {
    "pre_arm_max_pulse_us": "us",
    "post_disarm_max_pulse_us": "us",
    "max_rise_10ms_us": "us",
    "t_reach_s": "s",
    "overshoot_m": "m",
    "settled_m": "m",
    "settled_before_m": "m",
    "settled_after_m": "m",
    "max_z_m": "m",
    "rise_10_90_s": "s",
    "settle_to_band_s": "s",
    "z_at_14s_m": "m",
    "rms_dev_5_8_m": "m",
    "rms_dev_12_14_m": "m",
    "rms_dev_22_26_m": "m",
    "rms_dev_max_m": "m",
    "mean_7_8_m": "m",
    "mean_13_14_m": "m",
    "mean_25_26_m": "m",
    "mean_max_abs_m": "m",
    "max_dev_m": "m",
    "recovery_s": "s",
    "mean_err_18_20_m": "m",
    "overshoot_above_settled_m": "m",
    "mean_err_22_24_m": "m",
    "mean_err_31_32_m": "m",
    "peak_z_m": "m",
    "brownout_sink_depth_m": "m",
    "max_climb_ms": "m/s",
    "max_sink_ms": "m/s",
    "max_sink_raw_ms": "m/s",
    "max_climb_brownout_ms": "m/s",
    "max_sink_brownout_ms": "m/s",
    "window_arm_s": "s",
    "window_touchdown_s": "s",
    "failsafe_start_s": "s",
    "window_max_climb_ms": "m/s",
    "window_max_climb_at_s": "s",
    "window_max_sink_ms": "m/s",
    "window_max_sink_at_s": "s",
    "pre_arm_max_at_s": "s",
    "post_disarm_max_at_s": "s",
    "max_rise_at_s": "s",
    "t_reach_abs_s": "s",
    "max_z_at_s": "s",
    "t10_s": "s",
    "t90_s": "s",
    "last_outside_s": "s",
    "settle_abs_s": "s",
    "max_dev_at_s": "s",
    "peak_z_at_s": "s",
    "descent_below_1_7_time_s": "s",
    "descent_below_1_7_at_s": "s",
    "lowest_z_in_2s_m": "m",
    "lowest_z_in_2s_at_s": "s",
    "descent_window_samples": "",
    "descent_window_min_ms": "m/s",
    "descent_window_min_at_s": "s",
    "descent_window_max_ms": "m/s",
    "descent_window_max_at_s": "s",
    "touchdown_speed_at_s": "s",
    "bounce_at_s": "s",
    "last_nonzero_pulse_us": "us",
    "last_nonzero_at_s": "s",
    "lowest_z_m": "m",
    "lowest_z_at_s": "s",
    "motor_on_time_pct": "%",
    "motor_missing_samples": "",
    "first_motor_missing_s": "s",
    "missing_loop_samples": "",
    "first_missing_s": "s",
    "late_loop_samples": "",
    "first_late_s": "s",
    "max_latency_at_s": "s",
    "detect_delay_s": "s",
    "failsafe_mode_time_s": "s",
    "failsafe_before_38s": "",
    "fault_time_s": "s",
    "claim_z_m": "m",
    "failsafe_before_fault": "",
    "first_before_fault_s": "s",
    "descent_below_4_0_time_s": "s",
    "descent_below_4_0_at_s": "s",
    "fault_kind": "",
    "touchdown_s": "s",
    "descent_speed_min_ms": "m/s",
    "descent_speed_p10_ms": "m/s",
    "descent_speed_median_ms": "m/s",
    "descent_speed_max_ms": "m/s",
    "descent_speed_mean_ms": "m/s",
    "touchdown_speed_ms": "m/s",
    "bounce_height_m": "m",
    "disarm_delay_s": "s",
    "samples": "",
    "on_time_pct": "%",
    "median_latency_us": "us",
    "max_latency_us": "us",
    "tv_1": "",
    "tv_2": "",
    "tv_3": "",
    "tv_total": "",
}


def format_value(key, value):
    if value is None:
        return "None"
    if isinstance(value, float):
        return "%.3f" % value
    return str(value)


def format_line(name, metrics):
    parts = []
    for key, value in metrics.items():
        suffix = UNIT_SUFFIX.get(key, "")
        text = format_value(key, value)
        parts.append(f"{key}={text}{(' ' + suffix) if suffix else ''}")
    return f"{name}: " + " ".join(parts)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run_dir")
    parser.add_argument("--json", dest="json_out", default=None)
    args = parser.parse_args(argv)
    metrics = measure_run(args.run_dir)
    for name, values in metrics.items():
        print(format_line(name, values))
    if args.json_out:
        Path(args.json_out).write_text(json.dumps(metrics, indent=2) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())