import json
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import validate  # noqa: E402

HEADER = ("t_us,z_mm,v_mms,wind_mms,mass_g,thrust_mN,m0,m1,m2,m3,mode,armed,"
          "acc_z,baro_p,baro_seq,range_mm,imu_seq,loop_seq,loop_lat_us,range_seq,motor_seq")
STEP = 0.05


def base_profile(t):
    """Piecewise altitude/vertical speed for a run that passes every check."""
    z = 0.0
    vz = 0.0
    mode = 0
    if t < 1.0:
        z, vz, mode = 0.0, 0.0, 0
    elif t < 2.0:
        z, vz, mode = 1.5 * (t - 1.0), 1.5, 1
    elif t < 8.0:
        z, vz, mode = 1.5, 0.0, 2
    elif t < 10.0:
        z, vz, mode = 1.5 + 4.5 * (t - 8.0) / 2.0, 2.25, 2
    elif t < 14.0:
        z, vz, mode = 6.0, 0.0, 2
    elif t < 17.0:
        z = 6.0 - 0.3 * math.sin(math.pi * (t - 14.0) / 3.0)
        vz = -0.3 * (math.pi / 3.0) * math.cos(math.pi * (t - 14.0) / 3.0)
        mode = 2
    elif t < 20.0:
        z, vz, mode = 6.0, 0.0, 2
    elif t < 22.0:
        z = 6.0 - 0.25 * math.sin(math.pi * (t - 20.0) / 2.0)
        vz = -0.25 * (math.pi / 2.0) * math.cos(math.pi * (t - 20.0) / 2.0)
        mode = 2
    elif t < 26.0:
        z, vz, mode = 6.0, 0.0, 2
    elif t < 27.5:
        z, vz, mode = 6.0 - 0.7 * (t - 26.0), -0.7, 2
    elif t < 28.5:
        z, vz, mode = 4.95 - 0.95 * (t - 27.5), -0.95, 2
    elif t < 30.0:
        z, vz, mode = 4.0 + (2.0 / 1.5) * (t - 28.5), 2.0 / 1.5, 2
    elif t < 32.0:
        z, vz, mode = 6.0, 0.0, 2
    elif t < 36.0:
        z, vz, mode = 6.0 - 1.0 * (t - 32.0), -1.0, 2
    elif t < 38.06:
        z, vz, mode = 2.0, 0.0, 2
    elif t < 43.10:
        z = max(0.0, 2.0 - 0.4 * (t - 38.06))
        vz = -0.4 if z > 0.0 else 0.0
        mode = 3
    else:
        z, vz, mode = 0.0, 0.0, 4
    return z, vz, mode


def base_rows():
    rows = []
    n = int(round(50.0 / STEP))
    for i in range(n + 1):
        t = i * STEP
        z, vz, mode = base_profile(t)
        armed = 1 if t >= 1.0 else 0
        if t < 1.0:
            pulse = 1000
        elif t < 43.10:
            pulse = 1100
        else:
            pulse = 1000
        imu_seq = int(round(t * 500.0))
        rows.append({
            "t_us": int(round(t * 1e6)),
            "z_mm": z * 1000.0,
            "v_mms": vz * 1000.0,
            "wind_mms": 0.0,
            "mass_g": 1400.0,
            "thrust_mN": 0.0,
            "m0": pulse, "m1": pulse, "m2": pulse, "m3": pulse,
            "mode": mode,
            "armed": armed,
            "acc_z": 9810,
            "baro_p": 1641338,
            "baro_seq": int(t * 50),
            "range_mm": 4294967295,
            "imu_seq": imu_seq,
            "loop_seq": imu_seq,
            "loop_lat_us": 2,
            "motor_seq": imu_seq,
            "range_seq": int(t * 25),
        })
    return rows


def base_events():
    return [
        (1_000_000, "arm", "1500"),
        (8_000_000, "setpoint", "6000"),
        (14_000_000, "gust_start", "0.0"),
        (17_000_000, "gust_end", "0.0"),
        (20_000_000, "drop", "1150.0"),
        (26_000_000, "brownout", "0"),
        (27_500_000, "brownout_end", "0"),
        (32_000_000, "setpoint", "2000"),
        (38_000_000, "baro_stuck", "0"),
        (38_060_000, "mode", "3"),
        (43_100_000, "mode", "4"),
    ]


def write_run(tmp_path, rows, events, *, build_ok=True, native=None):
    run_dir = tmp_path / "run"
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "plant.csv").write_text(
        "# seed=1234\n" + HEADER + "\n" + "\n".join(
            ",".join(f"{row[key]:.3f}" if isinstance(row[key], float) else str(row[key])
                     for key in HEADER.split(","))
            for row in rows) + "\n")
    (run_dir / "events.log").write_text(
        "\n".join(f"{t},{name},{arg}" for t, name, arg in events) + "\n")
    (run_dir / "build.rc").write_text("0\n" if build_ok else "1\n")
    (run_dir / "build.log").write_text(
        "west build ok\n" if build_ok
        else "src/control.c:142:1: error: expected ')' before 'if'\n")
    if native is None:
        native = "NATIVE_SUITE passed=31 failed=0 rc=0\n"
    (run_dir / "native_suite.log").write_text(native)
    return run_dir


def make_valid_run(tmp_path):
    return write_run(tmp_path, base_rows(), base_events())


def mutate_build(rows, events, meta):
    meta["build_ok"] = False


def mutate_native(rows, events, meta):
    meta["native"] = ("NATIVE_SUITE passed=0 failed=0 rc=1\n"
                      "NATIVE_ERROR no SUMMARY line with the right nonce\n")


def mutate_arm(rows, events, meta):
    for r in rows:
        if r["t_us"] == 500_000:
            r["m0"] = 1200


def mutate_takeoff(rows, events, meta):
    for r in rows:
        if 1_000_000 <= r["t_us"] < 4_200_000:
            r["z_mm"] = 500.0


def mutate_step(rows, events, meta):
    for r in rows:
        if 8_000_000 <= r["t_us"] < 14_000_000:
            r["z_mm"] = 6000.0
        if r["t_us"] == 9_000_000:
            r["z_mm"] = 7000.0


def mutate_hold(rows, events, meta):
    for r in rows:
        if 5_000_000 <= r["t_us"] < 8_000_000:
            r["z_mm"] = 1800.0


def mutate_gust(rows, events, meta):
    for r in rows:
        t = r["t_us"] / 1e6
        if 14.0 <= t < 17.0:
            r["z_mm"] = (6.0 - 0.8 * math.sin(math.pi * (t - 14.0) / 3.0)) * 1000.0


def mutate_drop(rows, events, meta):
    for r in rows:
        t = r["t_us"] / 1e6
        if 20.0 <= t < 22.0:
            r["z_mm"] = (6.0 - 0.5 * math.sin(math.pi * (t - 20.0) / 2.0)) * 1000.0


def mutate_windup(rows, events, meta):
    for r in rows:
        if r["t_us"] == 28_600_000:
            r["z_mm"] = 6600.0


def mutate_rate(rows, events, meta):
    for r in rows:
        if r["t_us"] == 12_000_000:
            r["v_mms"] = 3000.0


def mutate_baro(rows, events, meta):
    events[:] = [(38500000 if (t == 38060000 and name == "mode") else t, name, arg)
                 for t, name, arg in events]


def mutate_failsafe(rows, events, meta):
    for r in rows:
        if 38_060_000 <= r["t_us"] < 43_100_000:
            r["v_mms"] = -1000.0


def mutate_loop(rows, events, meta):
    for i, r in enumerate(rows):
        if 1_000_000 <= r["t_us"] <= 43_100_000 and i % 5 == 0:
            r["loop_seq"] = 0
            r["loop_lat_us"] = -1
            if i > 0:
                r["motor_seq"] = rows[i - 1]["motor_seq"]


def mutate_actuator(rows, events, meta):
    for i, r in enumerate(rows):
        t = r["t_us"] / 1e6
        if 22.0 <= t < 26.0:
            pulse = 1100 if i % 2 == 0 else 1500
            for k in ("m0", "m1", "m2", "m3"):
                r[k] = pulse


MUTATORS = {
    "build": mutate_build,
    "native-tests": mutate_native,
    "arm-discipline": mutate_arm,
    "takeoff": mutate_takeoff,
    "step-response": mutate_step,
    "hold-accuracy": mutate_hold,
    "gust-rejection": mutate_gust,
    "payload-drop": mutate_drop,
    "anti-windup": mutate_windup,
    "rate-limits": mutate_rate,
    "baro-fault": mutate_baro,
    "failsafe-landing": mutate_failsafe,
    "loop-timing": mutate_loop,
    "actuator-smoothness": mutate_actuator,
}


def build_case(tmp_path, mutator=None):
    rows = base_rows()
    events = base_events()
    meta = {"build_ok": True, "native": None}
    if mutator is not None:
        mutator(rows, events, meta)
    run_dir = write_run(tmp_path, rows, events, build_ok=meta["build_ok"],
                        native=meta["native"])
    return run_dir


def test_fixture_covers_every_check():
    assert list(MUTATORS.keys()) == validate.CHECK_ORDER
    assert len(validate.CHECK_ORDER) == 14


@pytest.mark.parametrize("check_id", validate.CHECK_ORDER)
def test_check_passes_on_valid_run(tmp_path, check_id):
    run_dir = build_case(tmp_path)
    result = validate.evaluate(run_dir)
    passed, detail, _evidence = result[check_id]
    assert passed, detail
    assert detail


@pytest.mark.parametrize("check_id", validate.CHECK_ORDER)
def test_check_fails_on_broken_run(tmp_path, check_id):
    run_dir = build_case(tmp_path, MUTATORS[check_id])
    result = validate.evaluate(run_dir)
    passed, detail, _evidence = result[check_id]
    assert not passed, detail
    assert detail


def test_mutant_details_name_number_limit_and_time(tmp_path):
    run_dir = build_case(tmp_path, mutate_windup)
    detail = validate.evaluate(run_dir)["anti-windup"][1]
    assert "0.600" in detail and "0.40" in detail and "28.600 s" in detail
    run_dir2 = build_case(tmp_path / "second", mutate_rate)
    detail2 = validate.evaluate(run_dir2)["rate-limits"][1]
    assert "3.000" in detail2 and "2.50" in detail2 and "12.000 s" in detail2


def test_hold_accuracy_mean_fails_without_rms(tmp_path):
    rows = base_rows()
    for r in rows:
        if 22_000_000 <= r["t_us"] < 26_000_000:
            r["z_mm"] = 6300.0
    run_dir = write_run(tmp_path, rows, base_events())
    result = validate.evaluate(run_dir)
    passed, detail, _ = result["hold-accuracy"]
    assert not passed
    assert "mean altitude error +0.300 m in 25.000-26.000 s, limit +-0.20 m" in detail
    assert "RMS" not in detail


def test_missing_failsafe_fails_with_sentence(tmp_path):
    rows = base_rows()
    events = [(t, name, arg) for t, name, arg in base_events()
              if not (name == "mode" and arg == "3")]
    run_dir = write_run(tmp_path, rows, events)
    passed, detail, _ = validate.evaluate(run_dir)["failsafe-landing"]
    assert not passed
    assert "the failsafe never starts" in detail


def test_baro_fault_needs_descent(tmp_path):
    rows = base_rows()
    for r in rows:
        if r["t_us"] >= 38_060_000:
            r["z_mm"] = 2000.0
    run_dir = write_run(tmp_path, rows, base_events())
    passed, detail, _ = validate.evaluate(run_dir)["baro-fault"]
    assert not passed
    assert "did not fall below 1.700 m" in detail and "2.0 s" in detail


def test_loop_timing_detail_counts_missing_writes(tmp_path):
    run_dir = build_case(tmp_path, mutate_loop)
    detail = validate.evaluate(run_dir)["loop-timing"][1]
    assert "samples had no LOOP write" in detail


def test_build_failure_writes_error_in_results_and_report(tmp_path):
    run_dir = build_case(tmp_path, mutate_build)
    out = tmp_path / "out"
    rc = validate.write_results(run_dir, out)
    assert rc == 1
    doc = json.loads((out / "results.json").read_text())
    assert doc["build"]["ok"] is False
    assert any("error:" in line for line in doc["build"]["errors"])
    assert "error:" in (out / "report.html").read_text()



def test_baro_fault_missing_kind_allows_timeout(tmp_path):
    rows = base_rows()
    events = [(38520000 if (name == "baro_stuck") else t, name, arg)
              for t, name, arg in base_events()]
    events = [(t, "baro_missing" if name == "baro_stuck" else name, arg)
              for t, name, arg in events]
    events = [(38520000 if (name == "mode" and arg == "3") else t, name, arg)
              for t, name, arg in events]
    run_dir = write_run(tmp_path, rows, events)
    passed, detail, _ = validate.evaluate(run_dir)["baro-fault"]
    assert passed, detail
    assert "missing fault" in detail and "0.800" in detail and "0.000" in detail


def test_native_failure_detail_has_first_three_values(tmp_path):
    native = ("NATIVE_SUITE passed=27 failed=4 rc=1\n"
              "NATIVE_FAIL barometer-only altitude RMS below 10 cm: measured 0.190806, limit < 0.1\n"
              "NATIVE_FAIL takeoff overshoot < 0.30 m: measured 0.45, limit < 0.3\n"
              "NATIVE_FAIL step 10-90% rise below 4 s: measured 5.2, limit < 4\n"
              "NATIVE_FAIL fourth line: measured 9, limit < 1\n")
    run_dir = write_run(tmp_path, base_rows(), base_events(), native=native)
    passed, detail, _ = validate.evaluate(run_dir)["native-tests"]
    assert not passed
    assert "measured 0.190806, limit < 0.1" in detail
    assert "measured 0.45, limit < 0.3" in detail
    assert "measured 5.2, limit < 4" in detail
    assert "fourth line" not in detail


def test_report_header_shows_seed_and_replay_line(tmp_path):
    run_dir = make_valid_run(tmp_path)
    (run_dir / "seed.txt").write_text("1234\n")
    out = tmp_path / "out"
    rc = validate.write_results(run_dir, out)
    assert rc == 0
    html = (out / "report.html").read_text()
    assert "replay this flight with QUAD_SEED=1234" in html
    assert "seed: 1234" in html

def test_write_results_passes_all_fourteen_on_valid_run(tmp_path, capsys):
    run_dir = build_case(tmp_path)
    out = tmp_path / "out"
    rc = validate.write_results(run_dir, out)
    assert rc == 0
    doc = json.loads((out / "results.json").read_text())
    assert doc["passed"] is True
    assert len(doc["checks"]) == 14
    assert all(c["passed"] for c in doc["checks"])
    assert doc["task"]["baseline_ids"] == validate.LEVEL_BASELINE[2]
    assert doc["task"]["baseline_ids"] == [
        "build", "arm-discipline", "rate-limits", "actuator-smoothness"]
    assert "LAB_RESULT" in capsys.readouterr().out


def _two_flight_root(tmp_path, mutate_second=None):
    root = tmp_path / "eval"
    (root / "flight1").mkdir(parents=True)
    (root / "flight2").mkdir()
    (root / "build.rc").write_text("0\n")
    (root / "build.log").write_text("west build ok\n")
    (root / "native_suite.log").write_text("NATIVE_SUITE passed=31 failed=0 rc=0\n")
    for idx, seed, mutator in ((1, 301, None), (2, 302, mutate_second)):
        rows = base_rows()
        events = base_events()
        if idx == 2:
            events = [(t, "baro_missing" if name == "baro_stuck" else name, arg)
                      for t, name, arg in events]
        meta = {"build_ok": True, "native": None}
        if mutator is not None:
            mutator(rows, events, meta)
        run_dir = write_run(tmp_path / f"f{idx}", rows, events)
        (root / f"flight{idx}" / "plant.csv").write_text(
            (run_dir / "plant.csv").read_text())
        (root / f"flight{idx}" / "events.log").write_text(
            (run_dir / "events.log").read_text())
        (root / f"flight{idx}" / "seed.txt").write_text(f"{seed}\n")
    return root


def test_two_flight_evaluation_passes_and_shows_both_flights(tmp_path):
    root = _two_flight_root(tmp_path)
    result = validate.evaluate(root)
    passed, detail, evidence = result["hold-accuracy"]
    assert passed, detail
    assert "flight 1 (seed 301, stuck)" in detail
    assert "flight 2 (seed 302, missing)" in detail
    assert any("flight 2 (seed 302, missing): hold-accuracy:" in line for line in evidence)
    out = tmp_path / "out"
    assert validate.write_results(root, out) == 0
    html = (out / "report.html").read_text()
    assert "replay this evaluation with QUAD_SEED=301" in html
    assert "flight 2 seed 302 (missing)" in html
    doc = json.loads((out / "results.json").read_text())
    assert doc["run"]["flights"] == 2
    assert "altitude_1" in [s["id"] for s in doc["series"]]
    assert "altitude_2" in [s["id"] for s in doc["series"]]


def test_two_flight_evaluation_fails_if_one_flight_fails(tmp_path):
    root = _two_flight_root(tmp_path, mutate_second=mutate_gust)
    passed, detail, _ = validate.evaluate(root)["gust-rejection"]
    assert not passed
    assert "flight 1 (seed 301, stuck)" in detail
    assert "flight 2 (seed 302, missing)" in detail
