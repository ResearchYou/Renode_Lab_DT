#!/usr/bin/env python3
"""Compare one plant run directory with the SPEC.md checks.

Usage: check_plant.py RUN_DIR
Prints one line per item (equivalence, rates, events, baro-stuck, rest, noise), each
starting with OK or FAIL, and exits 0 only if every item is OK.
"""

import math
import sys
from pathlib import Path

from plant_ref import baro_jump_draw, run_reference, read_plant_csv

GRAVITY_MMS2 = 9810.0
ACC_NOISE_MMS2 = 150.0
BARO_NOISE_PA = 4.0
RANGE_NOISE_MM = 10.0
TOLERANCE = 0.15
INVALID_RANGE = 0xFFFFFFFF


def stdev_around(residuals):
    if not residuals:
        return 0.0
    return math.sqrt(sum(r * r for r in residuals) / len(residuals))


def check_equivalence(params, rows):
    reference = run_reference(params, rows)
    max_dz = 0.0
    max_dv = 0.0
    max_dz_t = 0
    max_dv_t = 0
    for row, (z_ref, v_ref) in zip(rows, reference):
        dz = abs(row["z_mm"] - z_ref * 1000.0)
        dv = abs(row["v_mms"] - v_ref * 1000.0)
        if dz > max_dz:
            max_dz = dz
            max_dz_t = row["t_us"]
        if dv > max_dv:
            max_dv = dv
            max_dv_t = row["t_us"]
    ok = max_dz < 2.0 and max_dv < 5.0
    return ok, (f"equivalence: {'OK' if ok else 'FAIL'} max|z_csv-z_ref|={max_dz:.4f} mm "
                f"at t_us={max_dz_t} (limit 2), max|v_csv-v_ref|={max_dv:.4f} mm/s "
                f"at t_us={max_dv_t} (limit 5)")


# Events whose time is drawn: first and last possible time (s).
DRAWN_EVENTS = {"baro_hold": (10.5, 11.5), "baro_gap": (22.5, 23.5),
                "baro_stuck": (30.5, 52.0), "baro_missing": (32.0, 52.0),
                "baro_jump": (30.5, 52.0)}
GAP_S = 0.44  # 22 samples of the 50 Hz barometer do not come
SLOW_S = 30.0  # from here to the fault: bursts of repeated values with gaps between them


def check_rates(rows, events_path=None):
    duration = rows[-1]["t_us"] / 1e6
    events = parse_events(events_path) if events_path is not None else []
    gap_s = GAP_S if any(name == "baro_gap" for _t, name, _a in events) else 0.0
    baro_expected_s = min(duration, SLOW_S) - gap_s
    baro_seq = [row["baro_seq"] for row in rows if row["t_us"] <= SLOW_S * 1e6][-1]
    specs = (("imu", 500.0, rows[-1]["imu_seq"], duration),
             ("baro", 50.0, baro_seq, baro_expected_s),
             ("range", 25.0, rows[-1]["range_seq"], duration))
    ok = True
    parts = []
    for name, rate, count, span in specs:
        expected = rate * span
        good = abs(count - expected) <= 1.0
        ok = ok and good
        parts.append(f"{name}={count} expected={expected:.1f} ({'OK' if good else 'FAIL'})")
    return ok, f"rates: {'OK' if ok else 'FAIL'} duration={duration:.3f} s " + ", ".join(parts)


def parse_events(path):
    events = []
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
        arg = parts[2] if len(parts) > 2 else None
        events.append((t_us, parts[1], arg))
    return events


def check_events(events_path, duration):
    events = parse_events(events_path)
    expected = [
        (1.0, ("arm",), "1500"),
        (8.0, ("setpoint",), "6000"),
        (14.0, ("gust_start",), None),
        (17.0, ("gust_end",), None),
        (20.0, ("drop",), None),
        (26.0, ("brownout",), None),
        (27.5, ("brownout_end",), None),
        (36.0, ("setpoint",), "2000"),
    ]
    expected = [e for e in expected if e[0] <= duration + 0.0005]
    drawn = []
    for name, (first, last) in DRAWN_EVENTS.items():
        for t_us, ev_name, _arg in events:
            if ev_name == name and not first <= t_us / 1e6 <= last:
                drawn.append(f"{name}@{t_us / 1e6:.3f} outside {first}..{last}")
    if not events:
        return False, "events: FAIL events.log missing or empty"
    max_dev = 0.0
    missing = []
    for t_sec, names, arg in expected:
        candidates = []
        for t_us, ev_name, ev_arg in events:
            if ev_name not in names:
                continue
            if arg is not None and ev_arg != arg:
                continue
            candidates.append(t_us)
        if not candidates:
            missing.append(f"{'/'.join(names)}@{t_sec}")
            continue
        dev = min(abs(t_us / 1e6 - t_sec) for t_us in candidates)
        max_dev = max(max_dev, dev)
    ok = not missing and not drawn and max_dev <= 0.001 + 1e-9
    detail = f"checked={len(expected)} max_dev={max_dev * 1000.0:.1f} us (limit 1 ms)"
    if missing:
        detail += " missing=" + ",".join(missing)
    if drawn:
        detail += " " + ", ".join(drawn)
    return ok, f"events: {'OK' if ok else 'FAIL'} {detail}"


def check_baro_stuck(rows, events_path, duration, params=None):
    events = parse_events(events_path)
    jump = next(((t, a) for t, name, a in events if name == "baro_jump"), None)
    if jump is not None:
        fault_us, arg = jump
        fault_s = fault_us / 1e6
        after = [row for row in rows if row["t_us"] >= fault_us + 20000]
        values = {row["baro_p"] for row in after}
        start_seq = next((row["baro_seq"] for row in rows if row["t_us"] >= fault_us), 0)
        end_seq = rows[-1]["baro_seq"]
        steps = end_seq - start_seq
        expected = 50.0 * (duration - fault_s)
        ok = len(values) > 1 and abs(steps - expected) <= 2.0
        detail = (f"kind=jump arg={arg} distinct_baro_p_after={len(values)} "
                  f"baro_seq_steps_after_fault={steps} expected~={expected:.0f}")
        if params is not None and "seed" in params:
            want_tick, want_m = baro_jump_draw(params["seed"])
            tries = [line.split(",") for line in events_path.read_text().splitlines()
                     if line.split(",")[1:2] == ["baro_jump"]]
            want_arg = f"{want_m:.3f}"
            good = fault_us == want_tick * 1000 and tries and tries[0][2] == want_arg
            ok = ok and good
            detail += f" tick={fault_us // 1000}ms drawn_tick={want_tick}ms drawn_arg={want_arg} ({'OK' if good else 'FAIL'})"
        return ok, f"baro-fault: {'OK' if ok else 'FAIL'} {detail}"
    kind = "missing" if any(name == "baro_missing" for _t, name, _a in events) else "stuck"
    fault_s = next((t / 1e6 for t, name, _a in events if name == f"baro_{kind}"), None)
    if fault_s is None:
        ok = duration < DRAWN_EVENTS["baro_missing"][1]
        return ok, f"baro-fault: {'OK' if ok else 'FAIL'} no fault event in {duration:.3f} s"
    fault_us = int(round(fault_s * 1e6))
    # The next sample comes up to 20 ms after the fault.
    after = [row for row in rows if row["t_us"] >= fault_us + 20000]
    if not after:
        return False, f"baro-fault: FAIL kind={kind} no rows at or after {fault_s} s"
    values = {row["baro_p"] for row in after}
    start_seq = next((row["baro_seq"] for row in rows if row["t_us"] >= fault_us), 0)
    end_seq = rows[-1]["baro_seq"]
    steps = end_seq - start_seq
    expected = 50.0 * (duration - fault_s)
    if kind == "missing":
        ok = len(values) == 1 and steps == 0
        return ok, (f"baro-fault: {'OK' if ok else 'FAIL'} kind=missing "
                    f"distinct_baro_p={len(values)} baro_seq_steps_after_fault={steps} "
                    f"expected=0")
    ok = len(values) == 1 and steps >= expected - 2.0 and steps > 0
    return ok, (f"baro-fault: {'OK' if ok else 'FAIL'} kind=stuck "
                f"distinct_baro_p={len(values)} "
                f"value={next(iter(values)) if len(values) == 1 else 'varies'} "
                f"baro_seq_steps_after_fault={steps} expected~={expected:.0f}")


def is_rest_mode(rows):
    return all(row["m0"] == 1000 and row["m1"] == 1000 and row["m2"] == 1000
               and row["m3"] == 1000 for row in rows)


def check_rest(rows, params):
    if not is_rest_mode(rows):
        return True, "rest: OK not mode 0 (motor registers changed)"
    bias_mms2 = params.get("bias_ms2", 0.0) * 1000.0
    expected_acc = GRAVITY_MMS2 + bias_mms2
    max_abs_z = max(abs(row["z_mm"]) for row in rows)
    samples = []
    previous = 0
    for row in rows:
        if row["imu_seq"] != previous:
            previous = row["imu_seq"]
            samples.append(row["acc_z"])
    mean_acc = sum(samples) / len(samples)
    ok = max_abs_z <= 0.001 and abs(mean_acc - expected_acc) <= 20.0
    return ok, (f"rest: {'OK' if ok else 'FAIL'} max|z|={max_abs_z:.3f} mm "
                f"mean_acc_z={mean_acc:.2f} mm/s^2 expected={expected_acc:.2f} "
                f"diff={abs(mean_acc - expected_acc):.2f} (limit 20)")


def check_noise(rows, params, events_path=None):
    bias_mms2 = params.get("bias_ms2", 0.0) * 1000.0
    p0 = params.get("p0_pa", 0.0)
    rest_mode = is_rest_mode(rows)
    events = parse_events(events_path) if events_path is not None else []
    baro_fault_us = int(SLOW_S * 1e6)

    acc_res = []
    baro_res = []
    range_res = []
    z_values = [row["z_mm"] for row in rows]
    prev_imu = 0
    prev_baro = 0
    prev_range = 0

    for i, row in enumerate(rows):
        if row["imu_seq"] != prev_imu:
            prev_imu = row["imu_seq"]
            if row["armed"] == 1:
                if rest_mode:
                    acc_res.append(row["acc_z"] - (GRAVITY_MMS2 + bias_mms2))
                elif row["z_mm"] > 50.0:
                    rel = (row["v_mms"] - row["wind_mms"]) / 1000.0
                    drag_n = -0.25 * rel * abs(rel)
                    reference = ((row["thrust_mN"] + drag_n * 1000.0) / row["mass_g"]) * 1000.0
                    reference += bias_mms2
                    acc_res.append(row["acc_z"] - reference)
        if row["baro_seq"] != prev_baro:
            prev_baro = row["baro_seq"]
            if row["t_us"] < baro_fault_us:
                delayed_m = z_values[i - 20] / 1000.0 if i >= 20 else 0.0
                reference_pa = p0 - 11.9 * delayed_m
                baro_res.append(row["baro_p"] / 16.0 - reference_pa)
        if row["range_seq"] != prev_range:
            prev_range = row["range_seq"]
            if row["range_mm"] != INVALID_RANGE:
                range_res.append(row["range_mm"] - row["z_mm"])

    ok = True
    details = []
    stats = [("acc_z", acc_res, ACC_NOISE_MMS2, "mm/s^2"),
             ("baro_p", baro_res, BARO_NOISE_PA, "Pa"),
             ("range_mm", range_res, RANGE_NOISE_MM, "mm")]
    for name, residuals, target, unit in stats:
        if not residuals and name == "range_mm" and rest_mode:
            details.append(f"{name}: n=0 (no valid range sample at rest, below 50 mm blind zone)")
            continue
        if len(residuals) < 10:
            ok = False
            details.append(f"{name}: FAIL n={len(residuals)} too few samples")
            continue
        sigma = stdev_around(residuals)
        rel = abs(sigma - target) / target
        good = rel <= TOLERANCE
        ok = ok and good
        details.append(f"{name}: sigma={sigma:.3f} target={target:.3f} {unit} "
                       f"n={len(residuals)} rel_err={rel * 100.0:.1f}% ({'OK' if good else 'FAIL'})")
    return ok, f"noise: {'OK' if ok else 'FAIL'} " + "; ".join(details)


def main(argv):
    if len(argv) != 2:
        raise SystemExit("usage: check_plant.py RUN_DIR")
    run_dir = Path(argv[1])
    plant_csv = run_dir / "plant.csv"
    if not plant_csv.exists():
        print(f"equivalence: FAIL missing {plant_csv}")
        return 1
    params, _header, rows = read_plant_csv(plant_csv)
    if not rows:
        print("equivalence: FAIL plant.csv has no rows")
        return 1
    duration = rows[-1]["t_us"] / 1e6

    results = [
        check_equivalence(params, rows),
        check_rates(rows, run_dir / "events.log"),
        check_events(run_dir / "events.log", duration),
        check_baro_stuck(rows, run_dir / "events.log", duration, params),
        check_rest(rows, params),
        check_noise(rows, params, run_dir / "events.log"),
    ]
    all_ok = True
    for ok, line in results:
        print(line)
        all_ok = all_ok and ok
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
