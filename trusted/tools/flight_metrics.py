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
BARO_FAULT_S = 38.0
BAND_M = 0.15  # measurement band used for settle/recovery times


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
    pre_max = max((max(pulses(r)) for r in pre), default=0)
    if disarm_t is not None:
        post = [r for r in rows if r["t_us"] / 1e6 >= disarm_t]
        post_max = max((max(pulses(r)) for r in post), default=0)
    else:
        post_max = 0

    max_rise = 0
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
    return {
        "pre_arm_max_pulse_us": pre_max,
        "post_disarm_max_pulse_us": post_max,
        "max_rise_10ms_us": max_rise,
    }


def measure_takeoff(rows, events):
    arm_t = first_event_time(events, "arm")
    if arm_t is None:
        armed_rows = [r for r in rows if r["armed"] == 1]
        arm_t = armed_rows[0]["t_us"] / 1e6 if armed_rows else ARM_S
    window = [r for r in rows if arm_t <= r["t_us"] / 1e6 < STEP_T_S]
    t_reach = None
    for r in window:
        if abs(z_m(r) - TAKEOFF_SP_M) <= BAND_M:
            t_reach = r["t_us"] / 1e6 - arm_t
            break
    max_z = max((z_m(r) for r in window), default=0.0)
    return {
        "t_reach_s": t_reach,
        "overshoot_m": max_z - TAKEOFF_SP_M,
        "max_z_m": max_z,
    }


def measure_step_response(rows):
    window = [r for r in rows if STEP_T_S <= r["t_us"] / 1e6 < GUST_START_S]
    z10 = TAKEOFF_SP_M + 0.1 * (STEP_SP_M - TAKEOFF_SP_M)
    z90 = TAKEOFF_SP_M + 0.9 * (STEP_SP_M - TAKEOFF_SP_M)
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
    # Settle time: first time from which the altitude stays in the +-0.15 m band.
    settle = None
    last_outside = None
    for r in window:
        if abs(z_m(r) - STEP_SP_M) > BAND_M:
            last_outside = r["t_us"] / 1e6
    if last_outside is None:
        settle = window[0]["t_us"] / 1e6 - STEP_T_S if window else None
    else:
        after = [r for r in window if r["t_us"] / 1e6 > last_outside]
        if after:
            settle = after[0]["t_us"] / 1e6 - STEP_T_S
    at_14 = [r for r in rows if abs(r["t_us"] / 1e6 - GUST_START_S) <= 1.0e-6]
    z_end = z_m(at_14[0]) if at_14 else (window[-1]["z_mm"] / 1000.0 if window else None)
    return {
        "rise_10_90_s": rise,
        "overshoot_m": max_z - STEP_SP_M,
        "settle_to_band_s": settle,
        "max_z_m": max_z,
        "z_at_14s_m": z_end,
    }


def rms_error(rows, t0, t1, setpoint_m):
    window = rows_between(rows, t0, t1)
    if not window:
        return None
    return math.sqrt(sum((z_m(r) - setpoint_m) ** 2 for r in window) / len(window))


def measure_hold_accuracy(rows):
    w1 = rms_error(rows, 5.0, 8.0, TAKEOFF_SP_M)
    w2 = rms_error(rows, 12.0, 14.0, STEP_SP_M)
    w3 = rms_error(rows, 22.0, 26.0, STEP_SP_M)
    vals = [v for v in (w1, w2, w3) if v is not None]
    return {
        "rms_5_8_m": w1,
        "rms_12_14_m": w2,
        "rms_22_26_m": w3,
        "rms_max_m": max(vals) if vals else None,
    }


def time_to_band_after(rows, t_start, t_end, setpoint_m):
    for r in rows_between(rows, t_start, t_end):
        if abs(z_m(r) - setpoint_m) <= BAND_M:
            return r["t_us"] / 1e6 - t_start
    return None


def measure_gust_rejection(rows):
    gust = rows_between(rows, GUST_START_S, GUST_END_S)
    max_dev = max((abs(z_m(r) - STEP_SP_M) for r in gust), default=None)
    recovery = time_to_band_after(rows, GUST_END_S, DROP_T_S, STEP_SP_M)
    at_19 = rows_between(rows, 19.0, 19.0 + 0.001)
    err_19 = (z_m(at_19[0]) - STEP_SP_M) if at_19 else None
    return {
        "max_dev_m": max_dev,
        "recovery_s": recovery,
        "err_at_19s_m": err_19,
    }


def measure_payload_drop(rows):
    window = rows_between(rows, DROP_T_S, DROP_T_S + 2.0)
    max_dev = max((abs(z_m(r) - STEP_SP_M) for r in window), default=None)
    recovery = time_to_band_after(rows, DROP_T_S, BROWNOUT_START_S, STEP_SP_M)
    at_22 = rows_between(rows, DROP_T_S + 2.0, DROP_T_S + 2.001)
    err_22 = (z_m(at_22[0]) - STEP_SP_M) if at_22 else None
    return {
        "max_dev_m": max_dev,
        "recovery_s": recovery,
        "err_at_22s_m": err_22,
    }


def measure_anti_windup(rows):
    window = rows_between(rows, BROWNOUT_END_S, SETPOINT_LOW_T_S)
    max_z = max((z_m(r) for r in window), default=None)
    overshoot = (max_z - STEP_SP_M) if max_z is not None else None
    # Sink depth during the brownout (for context).
    brownout = rows_between(rows, BROWNOUT_START_S, BROWNOUT_END_S)
    min_z = min((z_m(r) for r in brownout), default=None)
    settle = time_to_band_after(rows, BROWNOUT_END_S, SETPOINT_LOW_T_S, STEP_SP_M)
    return {
        "overshoot_above_6m_m": overshoot,
        "settle_to_band_s": settle,
        "peak_z_m": max_z,
        "brownout_sink_depth_m": (STEP_SP_M - min_z) if min_z is not None else None,
    }


def measure_rate_limits(rows):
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
    return {
        "max_climb_ms": max_up,
        "max_sink_ms": max_down,
        "max_sink_raw_ms": max_down_raw,
        "max_climb_brownout_ms": max_up_brownout,
        "max_sink_brownout_ms": max_down_brownout,
    }


def measure_baro_fault(events):
    failsafe_times = mode_events(events, 3)
    before = [t for t in failsafe_times if t / 1e6 < BARO_FAULT_S]
    first = failsafe_times[0] / 1e6 if failsafe_times else None
    delay = (first - BARO_FAULT_S) if first is not None else None
    return {
        "detect_delay_s": delay,
        "failsafe_mode_time_s": first,
        "failsafe_before_38s": len(before),
    }


def measure_failsafe_landing(rows, events):
    failsafe_t = first_event_time(events, "mode", 3)
    if failsafe_t is None:
        return {
            "touchdown_s": None,
            "descent_speed_min_ms": None,
            "descent_speed_p10_ms": None,
            "descent_speed_median_ms": None,
            "descent_speed_max_ms": None,
            "descent_speed_mean_ms": None,
            "touchdown_speed_ms": None,
            "bounce_height_m": None,
            "disarm_delay_s": None,
        }
    window = [r for r in rows if r["t_us"] / 1e6 >= failsafe_t]
    touch_idx = None
    for i, r in enumerate(window):
        if r["z_mm"] <= 0:
            if i > 0 or r["t_us"] / 1e6 > (failsafe_t or 0.0):
                touch_idx = i
                break
    if touch_idx is None:
        return {
            "touchdown_s": None,
            "descent_speed_min_ms": None,
            "descent_speed_max_ms": None,
            "descent_speed_mean_ms": None,
            "touchdown_speed_ms": None,
            "bounce_height_m": None,
            "disarm_delay_s": None,
        }
    descent = [r for r in window[:touch_idx] if r["z_mm"] > 0]
    speeds = [-vz_ms(r) for r in descent]
    sorted_speeds = sorted(speeds)
    touch_speed = (-vz_ms(window[touch_idx - 1])) if touch_idx > 0 else 0.0
    touch_t = window[touch_idx]["t_us"] / 1e6
    bounce = max((z_m(r) for r in window[touch_idx:]), default=0.0)
    last_nonzero = None
    for r in window[touch_idx:]:
        if max(pulses(r)) > 1000:
            last_nonzero = r["t_us"] / 1e6
    disarm_delay = (last_nonzero - touch_t) if last_nonzero is not None else 0.0
    def pct(p):
        return sorted_speeds[min(len(sorted_speeds) - 1, int(p * len(sorted_speeds)))] if sorted_speeds else None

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
        entry = samples.setdefault(seq, {"matched": False, "lat": None})
        if r["loop_seq"] == seq:
            entry["matched"] = True
            if r["loop_lat_us"] >= 0:
                entry["lat"] = r["loop_lat_us"]
    n = len(samples)
    matched = sum(1 for v in samples.values() if v["matched"])
    lats = sorted(v["lat"] for v in samples.values() if v["matched"] and v["lat"] is not None)
    median_lat = lats[len(lats) // 2] if lats else None
    max_lat = lats[-1] if lats else None
    return {
        "samples": n,
        "on_time_pct": (100.0 * matched / n) if n else None,
        "median_latency_us": median_lat,
        "max_latency_us": max_lat,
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
        "rate-limits": measure_rate_limits(rows),
        "baro-fault": measure_baro_fault(events),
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
    "max_z_m": "m",
    "rise_10_90_s": "s",
    "settle_to_band_s": "s",
    "z_at_14s_m": "m",
    "rms_5_8_m": "m",
    "rms_12_14_m": "m",
    "rms_22_26_m": "m",
    "rms_max_m": "m",
    "max_dev_m": "m",
    "recovery_s": "s",
    "err_at_19s_m": "m",
    "overshoot_above_6m_m": "m",
    "err_at_22s_m": "m",
    "peak_z_m": "m",
    "brownout_sink_depth_m": "m",
    "max_climb_ms": "m/s",
    "max_sink_ms": "m/s",
    "max_sink_raw_ms": "m/s",
    "max_climb_brownout_ms": "m/s",
    "max_sink_brownout_ms": "m/s",
    "detect_delay_s": "s",
    "failsafe_mode_time_s": "s",
    "failsafe_before_38s": "",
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