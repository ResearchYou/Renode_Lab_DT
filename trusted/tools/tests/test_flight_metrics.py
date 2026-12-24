import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import flight_metrics as fm  # noqa: E402

HEADER = ("t_us,z_mm,v_mms,wind_mms,mass_g,thrust_mN,m0,m1,m2,m3,mode,armed,"
          "acc_z,baro_p,baro_seq,range_mm,imu_seq,loop_seq,loop_lat_us,range_seq,motor_seq")


def make_row(t_s, z_m=0.0, vz=0.0, m=1000, mode=0, armed=0,
             imu_seq=0, loop_seq=0, loop_lat_us=-1, motor_seq=None):
    if motor_seq is None:
        motor_seq = imu_seq * 4
    return (f"{int(round(t_s * 1e6))},{z_m * 1000:.3f},{vz * 1000:.3f},0.000,1400.000,"
            f"0.000,{m},{m},{m},{m},{mode},{armed},9810,1641338,0,4294967295,"
            f"{imu_seq},{loop_seq},{loop_lat_us},0,{motor_seq}")


def write_run(tmp_path, rows, events):
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / "plant.csv").write_text(
        "# seed=1234\n" + HEADER + "\n" + "\n".join(rows) + "\n")
    (run_dir / "events.log").write_text(
        "\n".join(f"{t},{name},{arg}" for t, name, arg in events) + "\n")
    return run_dir


def test_arm_discipline_measures_before_arm_after_landing_and_rise(tmp_path):
    rows = []
    # 1 ms rows from 0 to 30 ms: arm at 10 ms, ramp after, disarm at 25 ms.
    pulse = 1000
    for i in range(31):
        t = i / 1000.0
        if t < 0.010:
            pulse = 1000
        elif t < 0.025:
            pulse = 1000 + int((i - 10) * 20)  # 20 us per ms = 200 us / 10 ms
        else:
            pulse = 1000
        rows.append(make_row(t, m=pulse, armed=1 if 0.010 <= t < 0.025 else 0))
    # Landed (z = 0) at the fault; one pulse 1.1 s later, whatever MODE says.
    rows += [make_row(1.0, armed=1), make_row(1.130, m=1200, armed=1), make_row(1.131, armed=1)]
    events = [(10000, "arm", "1500"), (15000, "mode", "4"), (26000, "baro_stuck", "0")]
    run_dir = write_run(tmp_path, rows, events)
    m = fm.measure_arm_discipline(fm.parse_plant_csv(run_dir / "plant.csv")[1],
                                  fm.parse_events(run_dir / "events.log"))
    assert m["pre_arm_max_pulse_us"] == 1000
    assert abs(m["landed_s"] - 0.026) < 1e-9
    assert m["post_landing_max_pulse_us"] == 1200
    assert m["max_rise_10ms_us"] == 200


def test_takeoff_and_step_response_numbers(tmp_path):
    rows = []
    events = [(1_000_000, "arm", "1500"), (8_000_000, "setpoint", "6000")]
    # Takeoff: reaches 1.5 m at 2.0 s absolute (1.0 s after arm), peaks at 1.6 m.
    for i in range(0, 80):
        t = 1.0 + i * 0.1
        if t < 2.0:
            z = 1.5 * (t - 1.0)
        elif t < 6.0:
            z = 1.6 - 0.1 * ((t - 2.0) / 4.0)
        else:
            z = 1.5
        rows.append(make_row(t, z_m=z, armed=1, mode=1))
    # Step at 8 s: 10% at 8.5 s, 90% at 10.5 s (2 s rise), peak 6.3 at 11.5 s,
    # within band from 12.5 s (4.5 s after the step).
    step_points = [
        (8.0, 1.5), (8.5, 1.95), (10.5, 5.55), (11.5, 6.3),
        (12.0, 6.25), (12.5, 6.14), (13.0, 6.0), (13.5, 5.98), (14.0, 6.01),
    ]
    for t, z in step_points:
        rows.append(make_row(t, z_m=z, armed=1, mode=2))
    rows.sort(key=lambda line: int(line.split(",")[0]))
    run_dir = write_run(tmp_path, rows, events)
    _p, parsed = fm.parse_plant_csv(run_dir / "plant.csv")
    ev = fm.parse_events(run_dir / "events.log")
    takeoff = fm.measure_takeoff(parsed, ev)
    assert abs(takeoff["t_reach_s"] - 0.8) < 1e-6
    assert abs(takeoff["overshoot_m"] - 0.1) < 1e-6
    assert abs(takeoff["settled_m"] - 1.5) < 1e-6
    step = fm.measure_step_response(parsed)
    assert abs(step["settled_before_m"] - 1.5) < 1e-6
    assert abs(step["settled_after_m"] - 5.99) < 1e-6
    assert abs(step["rise_10_90_s"] - 2.0) < 0.1
    assert abs(step["overshoot_m"] - (6.3 - step["settled_after_m"])) < 1e-6
    assert 3.4 <= step["settle_to_band_s"] <= 4.1
    assert abs(step["z_at_14s_m"] - 6.01) < 1e-6


def test_hold_gust_drop_and_antiwindup(tmp_path):
    rows = []
    # 100 ms samples from 0 to 33 s with piecewise constant altitude errors.
    def z_at(t):
        if 5.0 <= t < 8.0:
            return 1.5 + (0.02 if int(round(t * 10)) % 2 else -0.02)
        if 12.0 <= t < 14.0:
            return 6.0 + (0.03 if int(round(t * 10)) % 2 else -0.03)
        if 14.0 <= t < 17.0:
            return 6.4 - 0.4 * (t - 14.0) / 3.0  # 0.4 m deviation at 14 s
        if 17.0 <= t < 20.0:
            return 6.0
        if 20.0 <= t < 22.0:
            return 6.25 - 0.25 * (t - 20.0) / 2.0  # 0.25 m drop deviation
        if 22.0 <= t < 26.0:
            return 6.0 + (0.04 if int(round(t * 10)) % 2 else -0.04)
        if 26.0 <= t < 27.5:
            return 6.0 - 1.0 * (t - 26.0) / 1.5
        if 27.5 <= t < 28.5:
            return 6.2
        if 28.5 <= t <= 33.0:
            return 6.0
        return 1.5 if t < 8 else 6.0

    for i in range(0, 331):
        t = i * 0.1
        rows.append(make_row(t, z_m=z_at(t), armed=1 if t >= 1.0 else 0,
                             mode=2 if t >= 5.0 else 1))
    run_dir = write_run(tmp_path, rows, [(1_000_000, "arm", "1500")])
    _p, parsed = fm.parse_plant_csv(run_dir / "plant.csv")
    hold = fm.measure_hold_accuracy(parsed)
    assert abs(hold["rms_dev_5_8_m"] - 0.02) < 1e-3
    assert abs(hold["rms_dev_12_14_m"] - 0.03) < 1e-3
    assert abs(hold["rms_dev_22_26_m"] - 0.04) < 1e-3
    assert abs(hold["mean_7_8_m"]) < 0.01
    assert abs(hold["mean_13_14_m"]) < 0.01
    assert abs(hold["mean_25_26_m"]) < 0.01
    assert hold["mean_max_abs_m"] < 0.01
    gust = fm.measure_gust_rejection(parsed)
    assert abs(gust["settled_before_m"] - 6.0) < 1e-3
    assert abs(gust["max_dev_m"] - 0.4) < 1e-3
    assert abs(gust["mean_err_18_20_m"]) < 1e-6
    assert gust["recovery_s"] == 0.0  # already inside the recovery band at 17.0 s
    drop = fm.measure_payload_drop(parsed)
    assert abs(drop["mean_err_22_24_m"]) < 0.01
    assert abs(drop["max_dev_m"] - 0.25) < 1e-3
    assert abs(drop["recovery_s"] - 0.8) < 0.11
    windup = fm.measure_anti_windup(parsed)
    assert abs(windup["overshoot_above_settled_m"] - 0.2) < 1e-3
    assert windup["settle_to_band_s"] is not None
    assert abs(windup["mean_err_31_32_m"]) < 1e-6
    assert abs(windup["brownout_sink_depth_m"] - 0.933) < 0.01


def test_hold_accuracy_measures_last_second_mean_error(tmp_path):
    rows = []
    for i in range(0, 261):
        t = i * 0.1
        z = 1.5 if t < 8.0 else 6.0
        if 25.0 <= t < 26.0:
            z += 0.30
        rows.append(make_row(t, z_m=z, armed=1 if t >= 1.0 else 0,
                             mode=2 if t >= 5.0 else 1))
    run_dir = write_run(tmp_path, rows, [(1_000_000, "arm", "1500")])
    _p, parsed = fm.parse_plant_csv(run_dir / "plant.csv")
    hold = fm.measure_hold_accuracy(parsed)
    assert abs(hold["mean_25_26_m"] - 0.30) < 0.01
    assert abs(hold["mean_max_abs_m"] - 0.30) < 0.01


def test_rate_limits_baro_fault_and_failsafe_landing(tmp_path):
    rows = []
    # 0..37 s quiet, brownout sink 26..27.5, failsafe descent at 0.4 m/s from 38.0 s,
    # touchdown at 43.0 s, bounce to 0.05 m, motors stay at 1500 for 0.2 s then 1000.
    for i in range(0, 4501):
        t = i * 0.01
        if i < 100:
            z = 0.0
            vz = 0.0
            mode = 0
        elif i < 3800:
            z = 2.0
            vz = 0.0
            mode = 2
            if 2600 <= i < 2750:
                vz = -1.4
                z = 2.0 - 0.7 * (t - 26.0)
            elif 2750 <= i < 2800:
                vz = -0.9
                z = 0.95
            elif 2800 <= i < 2850:
                vz = 2.0
                z = 2.5
            elif i >= 2850:
                z = 2.0
        elif i < 4300:
            mode = 3
            z = max(2.0 - 0.4 * (t - 38.0), 0.0)
            vz = -0.4
        elif i == 4300:
            mode = 4
            z = 0.0
            vz = 0.0
        elif i < 4350:
            mode = 4
            z = 0.05
            vz = 0.0
        else:
            mode = 4
            z = 0.0
            vz = 0.0
        pulse = 1500 if (3800 <= i < 4320) else 1000
        rows.append(make_row(t, z_m=z, vz=vz, m=pulse,
                             mode=mode, armed=1 if i >= 100 else 0))
    events = [(38_000_000, "baro_stuck", "0"), (38_060_000, "mode", "3"),
              (43_020_000, "mode", "4"), (1_000_000, "arm", "1500")]
    run_dir = write_run(tmp_path, rows, events)
    _p, parsed = fm.parse_plant_csv(run_dir / "plant.csv")
    ev = fm.parse_events(run_dir / "events.log")
    rates = fm.measure_rate_limits(parsed)
    assert abs(rates["max_climb_ms"] - 2.0) < 1e-6
    assert abs(rates["max_sink_brownout_ms"] - 1.4) < 1e-6
    assert abs(rates["max_sink_raw_ms"] - 0.9) < 1e-6
    assert abs(rates["max_sink_ms"] - 0.4) < 1e-6
    fault = fm.measure_baro_fault(ev, parsed)
    assert abs(fault["sink_after_claim_ms"] - 0.4) < 1e-6
    assert abs(fault["detect_delay_s"] - 0.06) < 1e-6
    assert fault["failsafe_before_fault"] == 0
    assert abs(fault["fault_time_s"] - 38.0) < 1e-6
    land = fm.measure_failsafe_landing(parsed, ev)
    assert abs(land["descent_speed_p10_ms"] - 0.4) < 1e-6
    assert abs(land["touchdown_speed_ms"] - 0.4) < 1e-6
    assert abs(land["bounce_height_m"] - 0.05) < 1e-6
    assert abs(fm.landing_time(parsed, ev) - 43.0) < 1e-6


def test_loop_timing_and_actuator_smoothness(tmp_path):
    rows = []
    # 4 IMU samples at 2 ms spacing; sample 2 has no matching LOOP write.
    for i in range(1, 5):
        t = 1.0 + i * 0.002
        loop_seq = i if i != 2 else 1
        rows.append(make_row(t, z_m=1.5, vz=0.0, m=1000 + 20 * i,
                             mode=2, armed=1, imu_seq=i, loop_seq=loop_seq,
                             loop_lat_us=100 + 10 * i if i != 2 else -1))
    rows.append(make_row(1.009, z_m=1.5, vz=0.0, m=1500, mode=2, armed=1,
                         imu_seq=4, loop_seq=4, loop_lat_us=140, motor_seq=20))
    events = [(1_000_000, "arm", "1500"), (1_020_000, "baro_stuck", "0")]
    rows.append(make_row(1.021))  # on the ground: the window ends here, not at a MODE write
    for i in range(1, 51):
        rows.append(make_row(5.0 + i * 0.1, z_m=1.5, m=1500, mode=2, armed=1))
    rows.sort(key=lambda line: int(line.split(",")[0]))
    run_dir = write_run(tmp_path, rows, events)
    _p, parsed = fm.parse_plant_csv(run_dir / "plant.csv")
    ev = fm.parse_events(run_dir / "events.log")
    loop = fm.measure_loop_timing(parsed, ev)
    assert loop["samples"] == 4
    assert abs(loop["on_time_pct"] - 75.0) < 1e-6
    assert loop["motor_on_time_pct"] == 100.0
    assert loop["median_latency_us"] == 130
    # Flat throttle in the quiet windows gives zero total variation.
    smooth = fm.measure_actuator_smoothness(parsed)
    assert smooth["tv_total"] == 0.0


def test_cli_prints_every_check_and_writes_json(tmp_path, capsys):
    rows = [make_row(i * 0.1, z_m=0.0, armed=0) for i in range(0, 501)]
    events = [(1_000_000, "arm", "1500")]
    run_dir = write_run(tmp_path, rows, events)
    json_path = tmp_path / "metrics.json"
    rc = fm.main([str(run_dir), "--json", str(json_path)])
    assert rc == 0
    lines = [line for line in capsys.readouterr().out.splitlines() if line.strip()]
    names = [line.split(":", 1)[0] for line in lines]
    assert names == [
        "arm-discipline", "takeoff", "step-response", "hold-accuracy",
        "gust-rejection", "payload-drop", "anti-windup", "rate-limits",
        "baro-fault", "failsafe-landing", "loop-timing", "actuator-smoothness",
    ]
    data = json.loads(json_path.read_text())
    assert set(data.keys()) == set(names)
    assert data["takeoff"]["t_reach_s"] is None
    assert data["takeoff"]["settled_m"] == 0.0
    assert data["hold-accuracy"]["rms_dev_max_m"] is not None