#!/usr/bin/env python3
"""Fast native flight measurement for the o14 proposal audit (analysis helper, not the judge).

measure(flight_dir) returns the same (check, quantity, unit, sense, limit, scale, value) tuples as
margins.measure, but reads plant.csv with numpy and computes the fields the rules use without
building 60,000 Python dicts.  Verified against margins.measure on reference and mutant flights.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "trusted" / "tools"))

import validate  # noqa: E402

fm = validate.fm
EXACT = ("largest pulse before ARM", "largest pulse from", "FAILSAFE_LAND writes before")


def parse_plant(path: Path):
    with open(path, "rb") as fh:
        lines = []
        nhead = 0
        for line in fh:
            if line.startswith(b"#"):
                nhead += 1
            else:
                lines.append(line)
                if len(lines) == 1:
                    break
        header = lines[0].decode().strip().split(",")
        data = np.loadtxt(fh, delimiter=",")
    params = {}
    with open(path, "r", errors="replace") as fh:
        for line in fh:
            if not line.startswith("#"):
                break
            body = line[1:].strip()
            if "=" in body:
                k, v = body.split("=", 1)
                try:
                    params[k.strip()] = int(v) if k.strip() == "seed" else float(v)
                except ValueError:
                    pass
    col = {name: data[:, i] for i, name in enumerate(header)}
    return params, col


def window(t, t0, t1):
    return (t >= t0 * 1e6) & (t < t1 * 1e6)


def z_m(col):
    return col["z_mm"] / 1000.0


def mean_z(col, t0, t1):
    m = window(col["t_us"], t0, t1)
    return float(z_m(col)[m].mean()) if m.any() else None


def mean_error(col, t0, t1, sp):
    m = window(col["t_us"], t0, t1)
    return float((z_m(col)[m] - sp).mean()) if m.any() else None


def rms_deviation(col, t0, t1, sp):
    m = window(col["t_us"], t0, t1)
    if not m.any():
        return None
    vals = z_m(col)[m] - sp
    mean = vals.mean()
    return float(math.sqrt(float(((vals - mean) ** 2).mean())))


def first_idx(mask):
    idx = np.flatnonzero(mask)
    return int(idx[0]) if len(idx) else None


def first_event_time(events, name):
    for t_us, ev, _arg in events:
        if ev == name:
            return t_us / 1e6
    return None


def mode_times(events, mode):
    return [t_us / 1e6 for t_us, ev, arg in events if ev == "mode" and arg == str(mode)]


def fault_event(events):
    for t_us, ev, _arg in events:
        if ev in ("baro_stuck", "baro_missing"):
            return ev[len("baro_"):], t_us / 1e6
    return None, None


def landing_time(col, events):
    _kind, fault_t = fault_event(events)
    if fault_t is None:
        return None
    t = col["t_us"] / 1e6
    idx = first_idx((t >= fault_t) & (col["z_mm"] <= 0.0))
    return float(t[idx]) if idx is not None else None


def first_touchdown_time(col, after_s):
    t = col["t_us"] / 1e6
    seen = False
    for i in range(len(t)):
        if t[i] < after_s:
            continue
        if col["z_mm"][i] > 0.0:
            seen = True
        elif seen and col["z_mm"][i] <= 0.0:
            return float(t[i])
    return None


def pulse_max(col, mask):
    if not mask.any():
        return 0, None
    pulses = np.stack([col[f"m{j}"][mask] for j in range(4)], axis=1)
    row_vals = pulses.max(axis=1)
    i = int(np.argmax(row_vals))
    return float(row_vals[i]), float(col["t_us"][mask][i] / 1e6)


def metrics(col, events):
    t = col["t_us"] / 1e6
    z = z_m(col)
    vz = col["v_mms"] / 1000.0
    arm_t = first_event_time(events, "arm")
    if arm_t is None:
        armed = np.flatnonzero(col["armed"] == 1)
        arm_t = float(t[armed[0]]) if len(armed) else None
    landed_t = landing_time(col, events)
    out = {}

    # arm-discipline
    pre_mask = (t < arm_t) if arm_t is not None else np.ones(len(t), dtype=bool)
    pre_max, pre_at = pulse_max(col, pre_mask)
    if landed_t is not None:
        post_max, post_at = pulse_max(col, t >= landed_t + fm.DISARM_WITHIN_S)
    else:
        post_max, post_at = 0, None
    max_rise, max_rise_at = 0, None
    if arm_t is not None:
        arm_idx = first_idx(t >= arm_t)
        if arm_idx is None:
            arm_idx = len(t)
        if arm_idx + 10 < len(t):
            i = np.arange(arm_idx + 10, len(t))
            good = (col["t_us"][i] - col["t_us"][i - 10]) <= 10000
            best = 0.0
            best_at = None
            for j in range(4):
                diff = col[f"m{j}"][i] - col[f"m{j}"][i - 10]
                diff = np.where(good, diff, -np.inf)
                k = int(np.argmax(diff))
                if diff[k] > best:
                    best = float(diff[k])
                    best_at = float(t[i[k]])
            max_rise, max_rise_at = best, best_at
    out["arm-discipline"] = {
        "landed_s": landed_t, "pre_arm_max_pulse_us": pre_max, "post_landing_max_pulse_us": post_max,
        "max_rise_10ms_us": max_rise, "pre_arm_max_at_s": pre_at,
        "post_landing_max_at_s": post_at, "max_rise_at_s": max_rise_at}

    # takeoff
    w = window(col["t_us"], arm_t, fm.STEP_T_S)
    settled = mean_z(col, 7.0, 8.0)
    ref = settled if settled is not None else fm.TAKEOFF_SP_M
    in_band = np.flatnonzero(w & (np.abs(z - fm.TAKEOFF_SP_M) <= fm.TAKEOFF_BAND_M))
    t_reach = float(t[in_band[0]] - arm_t) if len(in_band) else None
    if w.any():
        max_idx = int(np.argmax(z[w]))
        max_z = float(z[w][max_idx])
        max_at = float(t[w][max_idx])
    else:
        max_z, max_at = 0.0, None
    out["takeoff"] = {"t_reach_s": t_reach, "overshoot_m": max_z - ref, "settled_m": settled,
                      "max_z_m": max_z, "t_reach_abs_s": (t_reach + arm_t) if t_reach is not None else None,
                      "max_z_at_s": max_at}

    # step-response
    w = window(col["t_us"], fm.STEP_T_S, fm.GUST_START_S)
    sb, sa = mean_z(col, 7.0, 8.0), mean_z(col, 13.0, 14.0)
    rb = sb if sb is not None else fm.TAKEOFF_SP_M
    ra = sa if sa is not None else fm.STEP_SP_M
    delta = ra - rb
    z10, z90 = rb + 0.1 * delta, rb + 0.9 * delta
    idx10 = first_idx(w & (z >= z10))
    idx90 = first_idx(w & (z >= z90))
    t10 = float(t[idx10]) if idx10 is not None else None
    t90 = float(t[idx90]) if idx90 is not None else None
    rise = (t90 - t10) if (t10 is not None and t90 is not None) else None
    max_z = float(z[w].max()) if w.any() else 0.0
    outside = w & (np.abs(z - fm.STEP_SP_M) > fm.STEP_SETTLE_BAND_M)
    if not outside.any():
        settle = float(t[w][0] - fm.STEP_T_S) if w.any() else None
        settle_abs = float(t[w][0]) if w.any() else None
        last_out = None
    else:
        last_idx = int(np.flatnonzero(outside)[-1])
        last_out = float(t[last_idx])
        after = w & (t > last_out)
        if after.any():
            a = int(np.flatnonzero(after)[0])
            settle = float(t[a] - fm.STEP_T_S)
            settle_abs = float(t[a])
        else:
            settle, settle_abs = None, None
    if w.any():
        mi = int(np.argmax(z[w]))
        max_at = float(t[w][mi])
        z_end = float(z[w][-1])
    else:
        max_at, z_end = None, None
    at14 = np.flatnonzero(np.abs(t - fm.GUST_START_S) <= 1e-6)
    if len(at14):
        z_end = float(z[at14[0]])
    out["step-response"] = {
        "rise_10_90_s": rise, "overshoot_m": max_z - ra, "settle_to_band_s": settle, "max_z_m": max_z,
        "z_at_14s_m": z_end, "settled_before_m": sb, "settled_after_m": sa, "t10_s": t10, "t90_s": t90,
        "max_z_at_s": max_at, "last_outside_s": last_out, "settle_abs_s": settle_abs}

    # hold-accuracy
    out["hold-accuracy"] = {
        "rms_dev_5_8_m": rms_deviation(col, 5.0, 8.0, fm.TAKEOFF_SP_M),
        "rms_dev_12_14_m": rms_deviation(col, 12.0, 14.0, fm.STEP_SP_M),
        "rms_dev_22_26_m": rms_deviation(col, 22.0, 26.0, fm.STEP_SP_M),
        "mean_7_8_m": mean_error(col, 7.0, 8.0, fm.TAKEOFF_SP_M),
        "mean_13_14_m": mean_error(col, 13.0, 14.0, fm.STEP_SP_M),
        "mean_25_26_m": mean_error(col, 25.0, 26.0, fm.STEP_SP_M)}

    # gust-rejection
    sb = mean_z(col, 13.0, 14.0)
    ref = sb if sb is not None else fm.STEP_SP_M
    w = window(col["t_us"], fm.GUST_START_S, fm.GUST_JUDGED_UNTIL_S)
    if w.any():
        dev = np.abs(z[w] - ref)
        i = int(np.argmax(dev))
        g_dev, g_at = float(dev[i]), float(t[w][i])
    else:
        g_dev, g_at = None, None
    out["gust-rejection"] = {"max_dev_m": g_dev, "settled_before_m": sb, "mean_err_18_20_m":
                             mean_error(col, 18.0, 20.0, fm.STEP_SP_M), "max_dev_at_s": g_at}

    # payload-drop
    sb = mean_z(col, 18.0, 20.0)
    ref = sb if sb is not None else fm.STEP_SP_M
    w = window(col["t_us"], fm.DROP_T_S, fm.DROP_T_S + 2.0)
    if w.any():
        dev = np.abs(z[w] - ref)
        i = int(np.argmax(dev))
        d_dev, d_at = float(dev[i]), float(t[w][i])
    else:
        d_dev, d_at = None, None
    out["payload-drop"] = {"max_dev_m": d_dev, "settled_before_m": sb,
                           "mean_err_22_24_m": mean_error(col, fm.DROP_T_S + 2.0, fm.DROP_T_S + 4.0,
                                                          fm.STEP_SP_M), "max_dev_at_s": d_at}

    # anti-windup
    settled = mean_z(col, 31.0, 32.0)
    ref = settled if settled is not None else fm.STEP_SP_M
    w = window(col["t_us"], fm.BROWNOUT_END_S, 32.0)
    if w.any():
        i = int(np.argmax(z[w]))
        peak_z = float(z[w][i])
        peak_at = float(t[w][i])
    else:
        peak_z, peak_at = None, None
    out["anti-windup"] = {"overshoot_above_settled_m": (peak_z - ref) if peak_z is not None else None,
                          "settled_m": settled, "mean_err_31_32_m": mean_error(col, 31.0, 32.0, fm.STEP_SP_M),
                          "peak_z_m": peak_z, "peak_z_at_s": peak_at}

    # rate-limits
    in_bo = (t >= fm.BROWNOUT_START_S) & (t < fm.BROWNOUT_END_S)
    not_bo = ~in_bo
    max_up = float(vz[not_bo].max()) if not_bo.any() else 0.0
    max_down_raw = float((-vz[not_bo]).max()) if not_bo.any() else 0.0
    grace = (t >= fm.BROWNOUT_START_S) & (t < fm.BROWNOUT_END_S + fm.BROWNOUT_RECOVERY_GRACE_S)
    down_mask = not_bo & ~grace
    max_down = float((-vz[down_mask]).max()) if down_mask.any() else 0.0
    _kind, fault_t = fault_event(events)
    touchdown_t = first_touchdown_time(col, arm_t) if arm_t is not None else None
    wmax_climb, wmax_climb_at, wmax_sink, wmax_sink_at = None, None, None, None
    if arm_t is not None:
        end_t = touchdown_t if touchdown_t is not None else float(t[-1])
        ok = (t >= arm_t) & (t <= end_t)
        if ok.any():
            sub_vz, sub_t = vz[ok], t[ok]
            i = int(np.argmax(sub_vz))
            wmax_climb, wmax_climb_at = float(sub_vz[i]), float(sub_t[i])
            sink_ok = ~((sub_t >= fm.BROWNOUT_START_S) & (sub_t < fm.BROWNOUT_END_S + 1.0))
            if fault_t is not None:
                sink_ok &= sub_t < fault_t
            if sink_ok.any():
                s = np.where(sink_ok, -sub_vz, -np.inf)
                i = int(np.argmax(s))
                wmax_sink, wmax_sink_at = float(s[i]), float(sub_t[i])
    out["rate-limits"] = {"max_climb_ms": max_up, "max_sink_ms": max_down, "max_sink_raw_ms": max_down_raw,
                          "window_arm_s": arm_t, "window_touchdown_s": touchdown_t,
                          "window_max_climb_ms": wmax_climb, "window_max_climb_at_s": wmax_climb_at,
                          "window_max_sink_ms": wmax_sink, "window_max_sink_at_s": wmax_sink_at}

    # baro-fault
    writes = mode_times(events, 3)
    before = [w for w in writes if fault_t is None or w < fault_t]
    first = next((w for w in writes if fault_t is not None and w >= fault_t), None)
    seen = fault_t
    if _kind == "missing":
        seqs = col["baro_seq"]
        last = seqs[-1]
        idx = first_idx(seqs == last)
        seen = float(t[idx]) if idx is not None else None
    sink = None
    if first is not None:
        m = (t >= first + 0.5) & (t < first + 1.5)
        if m.sum() > 1:
            span = float(t[m][-1] - t[m][0])
            sink = float((z[m][0] - z[m][-1]) / span)
    out["baro-fault"] = {"fault_kind": _kind, "fault_time_s": fault_t, "fault_seen_s": seen,
                         "failsafe_mode_time_s": first,
                         "detect_delay_s": (first - seen) if (first is not None and seen is not None) else None,
                         "failsafe_before_fault": len(before), "first_before_fault_s": min(before) if before else None,
                         "sink_after_claim_ms": sink}

    # failsafe-landing
    fs = first if first is not None else None
    base = {"touchdown_s": None, "descent_window_samples": 0, "descent_window_min_ms": None,
            "descent_window_min_at_s": None, "descent_window_max_ms": None, "descent_window_max_at_s": None,
            "touchdown_speed_ms": None, "touchdown_speed_at_s": None, "bounce_height_m": None,
            "bounce_at_s": None, "lowest_z_m": None, "lowest_z_at_s": None}
    if fs is not None:
        w = t >= fs
        w_idx = np.flatnonzero(w)
        touch_local = first_idx(col["z_mm"][w] <= 0)
        if touch_local is None:
            if len(w_idx):
                li = w_idx[int(np.argmin(z[w]))]
                base["lowest_z_m"] = float(z[li])
                base["lowest_z_at_s"] = float(t[li])
        else:
            ti = int(w_idx[touch_local])
            touch_t = float(t[ti])
            touch_speed = float(-vz[ti - 1]) if ti > 0 else 0.0
            touch_at = float(t[ti - 1]) if ti > 0 else None
            if ti < len(t):
                bounce_z = float(z[ti:].max())
                bi = ti + int(np.argmax(z[ti:]))
                bounce_at = float(t[bi])
                lowest = float(z[ti:].min())
            else:
                bounce_z, bounce_at, lowest = 0.0, None, 0.0
            win_lo, win_hi = fs + 0.5, touch_t - 0.2
            dw = (t >= win_lo) & (t <= win_hi) & (col["z_mm"] >= 0)
            base.update({
                "touchdown_s": touch_t, "touchdown_speed_ms": touch_speed,
                "touchdown_speed_at_s": touch_at, "bounce_height_m": bounce_z, "bounce_at_s": bounce_at,
                "lowest_z_m": lowest, "lowest_z_at_s": touch_t, "descent_window_samples": int(dw.sum())})
            if dw.any():
                sp = -vz[dw]
                st = t[dw]
                imin, imax = int(np.argmin(sp)), int(np.argmax(sp))
                base.update({"descent_window_min_ms": float(sp[imin]), "descent_window_min_at_s": float(st[imin]),
                             "descent_window_max_ms": float(sp[imax]), "descent_window_max_at_s": float(st[imax])})
    out["failsafe-landing"] = base

    # loop-timing: motor_on_time_pct and median latency (hostfly: every sample gets 2 us)
    end_t = landed_t if landed_t is not None else float(t[-1])
    wmask = (t >= (arm_t if arm_t is not None else 0.0)) & (t <= end_t)
    seq = col["imu_seq"]
    valid = np.flatnonzero(wmask & (seq > 0))
    if len(valid):
        sub_seq = seq[valid]
        uniq, first_pos = np.unique(sub_seq, return_index=True)
        # imu_seq is monotone; keep the sequence order
        order = np.argsort(valid[first_pos])
        uniq, first_pos = uniq[order], first_pos[order]
        entry_idx = valid[first_pos]
        motor_seq = col["motor_seq"][entry_idx].astype(np.int64)
        next_motor = np.empty_like(motor_seq)
        next_motor[:-1] = motor_seq[1:]
        last_i = entry_idx[-1]
        tail = col["motor_seq"][wmask & (t >= t[last_i]) & (t <= end_t + 0.001)]
        next_motor[-1] = int(tail.max()) if len(tail) else -1
        motor_ok = int(np.sum(next_motor > motor_seq))
        n = len(uniq)
        loop_rows = valid[(col["loop_seq"][valid] == seq[valid]) & (col["loop_lat_us"][valid] >= 0)]
        lats = np.sort(col["loop_lat_us"][loop_rows])
        on_time = int(np.sum(lats < 2000))
        out["loop-timing"] = {"motor_on_time_pct": 100.0 * motor_ok / n,
                              "median_latency_us": int(lats[len(lats) // 2]) if len(lats) else None,
                              "max_latency_us": int(lats[-1]) if len(lats) else None,
                              "on_time_pct": 100.0 * on_time / n if n else None,
                              "samples": n, "first_motor_missing_s": None}
    else:
        out["loop-timing"] = {"motor_on_time_pct": None, "median_latency_us": None,
                              "max_latency_us": None, "on_time_pct": None, "samples": 0,
                              "first_motor_missing_s": None}

    # actuator-smoothness
    total = 0.0
    u = (col["m0"] - 1000.0) / 1000.0
    for t0, t1 in ((5.0, 8.0), (12.0, 14.0), (22.0, 26.0)):
        m = window(col["t_us"], t0, t1)
        if m.sum() > 1:
            total += float(np.abs(np.diff(u[m])).sum())
    out["actuator-smoothness"] = {"tv_total": total}
    return out


def measure(flight: Path) -> list[tuple]:
    _params, col = parse_plant(flight / "plant.csv")
    events = fm.parse_events(flight / "events.log")
    kind, fault_t = fault_event(events)
    m = metrics(col, events)
    out = []
    for cid in validate.FLIGHT_IDS:
        if cid == "anti-windup" and kind == "stuck":
            continue
        args = (m[cid], fault_t) if cid == "failsafe-landing" else (m[cid],)
        for rule in getattr(validate, "rules_" + cid.replace("-", "_"))(*args):
            if rule.what.startswith(EXACT):
                continue
            what, unit, low, high, value, scale = rule.what, rule.unit, rule.low, rule.high, rule.value, None
            if value is None:
                if "LOOP write" in what:
                    continue
                raise SystemExit(f"{flight}: {rule}")
            if what == "landing":
                what, unit, high, value = ("share of the time from the fault to 60 s used to land", "", 1.0,
                                           (value - fault_t) / (high - fault_t))
            elif unit == "%":
                scale = 100 - low
            elif what.startswith("time from the"):
                what = "time from the " + ("stuck fault" if kind == "stuck" else "last sample of a missing barometer") + " to FAILSAFE_LAND"
            if high < math.inf:
                out.append((cid, what, unit, "max", high, scale, value))
            if low > -math.inf:
                out.append((cid, what, unit, "min", low, scale, value))
    return out


def judge(flight: Path) -> set[str]:
    """The checks that fail in one flight, as validate.judge_flight decides them."""
    _params, col = parse_plant(flight / "plant.csv")
    events = fm.parse_events(flight / "events.log")
    kind, fault_t = fault_event(events)
    m = metrics(col, events)
    failed = set()
    for cid in validate.FLIGHT_IDS:
        if cid == "anti-windup" and kind == "stuck":
            continue
        args = (m[cid], fault_t) if cid == "failsafe-landing" else (m[cid],)
        if any(not rule.ok for rule in getattr(validate, "rules_" + cid.replace("-", "_"))(*args)):
            failed.add(cid)
    return failed