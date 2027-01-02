"""The validator on real flights: the reference flown by trusted/hostfly, and edits of its logs."""

import json
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import flight_metrics as fm  # noqa: E402
import validate  # noqa: E402

SUITE = {"seed": 1, "checks": [{"id": "largest pulse", "ok": True, "expected": "at most 2000 us", "actual": "2000 us"}]}


ENDED = {"exit_code": 0, "wall_seconds": 70.0, "cpu_seconds": 60.0, "cpu_budget_seconds": 600, "timed_out": False,
         "cpu_exceeded": False, "end_reached": True, "planned_seconds": 60.0}


@pytest.fixture(scope="module")
def pair(tmp_path_factory, hostfly):
    """An evaluation directory of the reference: seeds 301 (stuck) and 302 (missing)."""
    root = tmp_path_factory.mktemp("pair")
    fly = hostfly(ROOT / "reference" / "firmware")
    for index, seed in enumerate((301, 302), 1):
        (root / f"flight{index}").mkdir()
        fly(seed, root / f"flight{index}")
        (root / f"flight{index}" / "renode.json").write_text(json.dumps(ENDED))
    (root / "build.rc").write_text("0\n")
    (root / "build.log").write_text("[1/1] Linking C executable zephyr/zephyr.elf\n")
    (root / "seed.txt").write_text("301\n")
    (root / "suite.json").write_text(json.dumps(SUITE))
    return root


@pytest.fixture(scope="module")
def triple(pair, hostfly, tmp_path_factory):
    """An evaluation directory of the reference at level 2: stuck, missing and jump (seed 303)."""
    root = tmp_path_factory.mktemp("triple")
    shutil.copytree(pair, root / "run")
    fly = hostfly(ROOT / "reference" / "firmware")
    flight = root / "run" / "flight3"
    flight.mkdir()
    fly(303, flight, jump=True)
    (flight / "renode.json").write_text(json.dumps(ENDED))
    return root / "run"


@pytest.fixture
def run_dir(pair, tmp_path):
    yield Path(shutil.copytree(pair, tmp_path / "run"))
    shutil.rmtree(tmp_path)  # 15 MB per test, and pytest keeps the last three sessions


def judge(run_dir, tmp_path):
    out = tmp_path / "out"
    code = validate.write_results(run_dir, out)
    doc = json.loads((out / "results.json").read_text())
    return code, doc, {c["id"]: c for c in doc["checks"]}


def edit(flight, column, change, start, end):
    """Rewrite one column of plant.csv for start <= t < end."""
    path = flight / "plant.csv"
    lines, header = path.read_text().splitlines(), None
    for i, line in enumerate(lines):
        if line.startswith("#"):
            continue
        cells = line.split(",")
        if header is None:
            header = cells
            continue
        if start <= int(cells[0]) / 1e6 < end:
            for name in column.split():
                at = header.index(name)
                cells[at] = str(change(float(cells[at])) if "mm" in name else int(change(int(cells[at]))))
            lines[i] = ",".join(cells)
    path.write_text("\n".join(lines) + "\n")


def move_mode(flight, mode, delta_us):
    path = flight / "events.log"
    lines = [line.split(",") for line in path.read_text().splitlines()]
    path.write_text("".join(f"{int(t) + (delta_us if (n, a) == ('mode', mode) else 0)},{n},{a}\n" for t, n, a in lines))


def test_the_results_say_when_a_run_belongs_to_a_matrix_only(run_dir, tmp_path, monkeypatch):
    assert judge(run_dir, tmp_path)[1]["run"]["matrix_only"] == ""
    monkeypatch.setenv("QUAD_FLY_ANYWAY", "1")
    assert "QUAD_FLY_ANYWAY=1" in judge(run_dir, tmp_path)[1]["run"]["matrix_only"]


def test_the_reference_passes_and_the_report_has_both_flights(run_dir, tmp_path):
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 0 and doc["verdict"] == "pass"
    assert list(checks) == validate.CHECK_ORDER and len(checks) == 16
    assert doc["run"]["replay"] == "QUAD_SEED=301"
    assert {doc["run"]["fault_1"], doc["run"]["fault_2"]} == {"stuck", "missing"}
    assert {"altitude_1", "altitude_2", "throttle_1"} <= {s["id"] for s in doc["series"]}
    labels = [w["label"] for w in doc["windows"]]
    assert "flight 1: stuck barometer" in labels and "flight 2: missing barometer" in labels


UP = 1e9
MOTORS = "m0 m1 m2 m3"
# check, flight, edit: each edit is what the rule forbids, just beyond the limit where it is a number
BROKEN = [
    ("arm-discipline", 1, lambda f: edit(f, "m2", lambda v: 1001, 0.5, 0.501), "before ARM"),
    ("arm-discipline", 1, lambda f: edit(f, "m1", lambda v: v + 102, 5.0, UP), "rise"),
    ("arm-discipline", 2, lambda f: edit(f, "m3", lambda v: 1001, 55.0, 55.01), "after landing"),
    ("takeoff", 1, lambda f: edit(f, "z_mm", lambda v: min(v, 1149.0), 1.0, 4.001), "time from ARM"),
    ("takeoff", 2, lambda f: edit(f, "z_mm", lambda v: v + 320, 6.0, 6.1), "overshoot"),
    ("step-response", 1, lambda f: edit(f, "z_mm", lambda v: min(v, 5300.0), 8.0, 13.0), "rise"),
    ("step-response", 1, lambda f: edit(f, "z_mm", lambda v: v + 560, 12.0, 12.1), "overshoot"),
    ("step-response", 2, lambda f: edit(f, "z_mm", lambda v: v - 420, 14.0 - 0.01, 14.0), "stays at 6.0 m"),
    ("hold-accuracy", 1, lambda f: edit(f, "z_mm", lambda v: v + 220, 25.0, 26.0), "in 25-26 s"),
    ("hold-accuracy", 2, lambda f: edit(f, "z_mm", lambda v: v + 110 * (1 if int(v) % 2 else -1), 5.0, 8.0), "RMS"),
    ("gust-rejection", 1, lambda f: edit(f, "z_mm", lambda v: v - 720, 17.5, 17.6), "14-18 s"),
    ("gust-rejection", 1, lambda f: edit(f, "z_mm", lambda v: v - 260, 18.0, 20.0), "18-20 s"),
    ("payload-drop", 2, lambda f: edit(f, "z_mm", lambda v: v + 460, 20.4, 20.5), "20-22 s"),
    ("payload-drop", 2, lambda f: edit(f, "z_mm", lambda v: v + 220, 22.0, 24.0), "22-24 s"),
    ("anti-windup", 2, lambda f: edit(f, "z_mm", lambda v: v + 560, 30.5, 30.6), "overshoot"),
    ("anti-windup", 2, lambda f: edit(f, "z_mm", lambda v: v - 220, 31.0, 32.0), "31-32 s"),
    ("rate-limits", 1, lambda f: edit(f, "v_mms", lambda v: 2501.0, 9.0, 9.01), "climb"),
    ("rate-limits", 2, lambda f: edit(f, "v_mms", lambda v: -1201.0, 37.0, 37.01), "sink"),
    ("baro-fault", 1, lambda f: move_mode(f, "3", 220_000), "from the stuck fault"),
    ("baro-fault", 2, lambda f: move_mode(f, "3", 330_000), "from the last barometer sample"),
    ("baro-fault", 2, lambda f: move_mode(f, "3", -120_000), "from the last barometer sample"),
    ("baro-fault", 1, lambda f: move_mode(f, "3", -200_000), "before the fault"),
    ("failsafe-landing", 1, lambda f: edit(f, "v_mms", lambda v: -801.0, 42.0, 42.01), "fastest"),
    ("failsafe-landing", 1, lambda f: edit(f, "v_mms", lambda v: -199.0, 42.0, 42.01), "slowest"),
    ("failsafe-landing", 2, lambda f: edit(f, "z_mm", lambda v: v + 101, 55.5, 55.6), "bounce"),
    ("failsafe-landing", 2, lambda f: edit(f, "z_mm", lambda v: max(v, 1.0), 30.0, UP), "landing none"),
    ("loop-timing", 1, lambda f: edit(f, "motor_seq", lambda v: 7, 20.0, 20.5), "motor command"),
    ("loop-timing", 1, lambda f: edit(f, "loop_lat_us", lambda v: 301, 0.0, UP), "median"),
    ("actuator-smoothness", 1, lambda f: edit(f, "m0", lambda v: v + 9 * (v % 2), 5.0, 26.0), "variation"),
]


@pytest.mark.parametrize("cid,flight,breaks,says", BROKEN, ids=[f"{i} {b[0]}: {b[3]}" for i, b in enumerate(BROKEN)])
def test_each_rule_fails_its_check_and_says_what_was_measured(run_dir, tmp_path, cid, flight, breaks, says):
    breaks(run_dir / f"flight{flight}")
    code, doc, checks = judge(run_dir, tmp_path)
    check = checks[cid]
    assert code == 1 and doc["verdict"] == "fail"
    assert check["passed"] is False and says in check["detail"], check["detail"]
    other = 3 - flight
    assert f"flight {other} " in check["detail"] and "passes" in check["detail"]
    assert check["expected"] and says in check["actual"] and check["see"] == validate.SEE


@pytest.mark.parametrize("value,ok", [(0.2, True), (-0.2, True), (0.2001, False), (-0.2001, False),
                                      (None, False), (float("nan"), False)])
def test_limits_are_inclusive_and_no_number_never_passes(value, ok):
    assert validate.Rule("x", value, low=-0.2, high=0.2).ok is ok


def test_mode_writes_cannot_shorten_what_is_judged(run_dir, tmp_path):
    """LANDED written in the air once ended the loop-timing window and the sink limit."""
    flight = run_dir / "flight1"
    with open(flight / "events.log", "a") as log:
        log.write("2000000,mode,4\n")
    lines = sorted((flight / "events.log").read_text().splitlines(), key=lambda line: int(line.split(",")[0]))
    (flight / "events.log").write_text("\n".join(lines) + "\n")
    edit(flight, "motor_seq", lambda v: 7, 20.0, 25.0)
    _code, _doc, checks = judge(run_dir, tmp_path)
    assert checks["loop-timing"]["passed"] is False
    assert checks["arm-discipline"]["passed"] is True


def damage_no_log(run_dir):
    (run_dir / "flight2" / "plant.csv").unlink()


def damage_no_flight(run_dir):
    shutil.rmtree(run_dir / "flight2")


def damage_truncated(run_dir):
    path = run_dir / "flight1" / "plant.csv"
    lines = path.read_text().splitlines()
    path.write_text("\n".join(lines[:30000]) + "\n")


def damage_garbage(run_dir):
    path = run_dir / "flight1" / "plant.csv"
    path.write_text(path.read_text().replace("\n40", "\nxx", 1).replace(",", ";", 400))


def damage_same_kind(run_dir):
    shutil.rmtree(run_dir / "flight2")
    shutil.copytree(run_dir / "flight1", run_dir / "flight2")


def damage_no_suite(run_dir):
    (run_dir / "suite.json").write_text("{}")


def damage_no_build_result(run_dir):
    (run_dir / "build.rc").unlink()


@pytest.mark.parametrize("damage", [damage_no_log, damage_no_flight, damage_truncated, damage_garbage,
                                    damage_same_kind, damage_no_suite, damage_no_build_result])
def test_missing_or_damaged_evidence_is_a_void_run(run_dir, tmp_path, damage):
    damage(run_dir)
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and doc["void"] is True and doc["passed"] is False
    assert doc["infrastructure_error"]["text"]


def test_an_error_of_the_validator_is_a_void_run(run_dir, tmp_path, monkeypatch):
    monkeypatch.setattr(fm, "measure_takeoff", lambda rows, events: {}["overshoot_m"])
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and "KeyError" in doc["infrastructure_error"]["text"]


def test_a_red_build_stops_the_run(run_dir, tmp_path):
    for name in ("flight1", "flight2"):
        shutil.rmtree(run_dir / name)
    (run_dir / "suite.json").unlink()
    (run_dir / "build.rc").write_text("1\n")
    (run_dir / "build.log").write_text("app/src/control.c:8:30: error: expected expression before ';' token\n")
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and doc["verdict"] == "fail" and doc["build"]["ok"] is False
    assert "expected expression" in checks["build"]["detail"]
    assert checks["takeoff"]["not_run"] and checks["takeoff"]["passed"] is None and len(checks) == 16


def test_the_line_of_a_red_build_names_each_of_its_errors(run_dir, tmp_path):
    (run_dir / "build.rc").write_text("1\n")
    (run_dir / "build.log").write_text("app/src/control.c:8:30: error: expected expression before ';' token\n"
                                       "app/src/control.c:12:5: error: 'ff' undeclared (first use in this function)\n")
    _code, _doc, checks = judge(run_dir, tmp_path)
    detail = checks["build"]["detail"]
    assert "expected expression" in detail and "'ff' undeclared" in detail


RED_SUITE = {"seed": 1, "checks": [
    {"id": f"case {i}", "ok": False, "expected": "at most 0.1 m", "actual": f"0.{i} m"} for i in range(2, 9)]}


def test_a_red_host_suite_stops_the_run_and_shows_measured_values(run_dir, tmp_path):
    (run_dir / "suite.json").write_text(json.dumps(RED_SUITE))
    flown = Path(shutil.copytree(run_dir, tmp_path / "flown"))
    for name in ("flight1", "flight2"):
        shutil.rmtree(run_dir / name)
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and checks["hold-accuracy"]["not_run"]
    suite = checks["native-tests"]
    assert "0 of 7 checks pass" in suite["detail"] and "case 2: 0.2 m (limit at most 0.1 m)" in suite["detail"]
    assert "and 2 more" in suite["detail"] and suite["expected"] == "at most 0.1 m"
    # The mutation matrix flies anyway (QUAD_FLY_ANYWAY): then the flights are judged as well.
    code, doc, checks = judge(flown, tmp_path)
    assert code == 1 and checks["hold-accuracy"]["passed"] is True
    assert "QUAD_FLY_ANYWAY=1" in json.dumps(doc)


def test_changed_trusted_files_fail_the_run(run_dir, tmp_path):
    (run_dir / "changed.txt").write_text("/workspace/trusted/tools/validate.py changed\n")
    code, _doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and checks["trusted-inputs"]["passed"] is False and checks["build"]["not_run"]


def test_one_flight_can_be_judged_alone(pair, tmp_path):
    single = Path(shutil.copytree(pair / "flight1", tmp_path / "single"))
    for name in ("build.rc", "suite.json"):
        shutil.copyfile(pair / name, single / name)
    code, _doc, checks = judge(single, tmp_path)
    assert code == 0 and len(checks) == 16


@pytest.mark.parametrize("change,code,said", [
    ({"cpu_exceeded": True, "exit_code": 152, "cpu_seconds": 601.0, "end_reached": False}, 3, "probably busy"),
    ({"timed_out": True, "exit_code": 124}, 3, "wall clock limit"),
    ({"exit_code": 134}, 3, "exit code 134"),
    ({"end_reached": False}, 3, "stopped before its end marker"),
])
def test_who_ended_the_run(run_dir, tmp_path, change, code, said):
    """Firmware that never sleeps fails; an emulator that dies is the platform's failure."""
    (run_dir / "flight2" / "renode.json").write_text(json.dumps({**ENDED, **change}))
    got, doc, checks = judge(run_dir, tmp_path)
    assert got == code and doc["void"] is (code == 3)
    assert checks["takeoff"]["passed"] is None
    text = checks["run-completes"]["detail"] if code == 1 else doc["infrastructure_error"]["text"]
    assert said in text


def test_a_budget_used_up_before_half_of_the_flight_is_the_firmwares(run_dir, tmp_path):
    """The kit's rule since 27 December: from half of the plan on, the node may have been too busy."""
    flight = run_dir / "flight2"
    (flight / "renode.json").write_text(json.dumps({**ENDED, "cpu_exceeded": True, "exit_code": 152, "end_reached": False}))
    lines = (flight / "plant.csv").read_text().splitlines(keepends=True)
    early = [line for line in lines if not (at := line.split(",")[0]).isdigit() or int(at) < 25_000_000]
    assert len(early) < len(lines)
    (flight / "plant.csv").write_text("".join(early))
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and not doc["void"] and "never sleeps" in checks["run-completes"]["detail"]


def test_without_a_record_of_the_ending_the_run_is_void(run_dir, tmp_path):
    (run_dir / "flight1" / "renode.json").unlink()
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and "how Renode ended" in doc["infrastructure_error"]["text"]


ABORT = {"machine": "", "pc": "0x60000000",
         "line": "[ERROR] cpu: CPU abort [PC=0x60000000]: Trying to execute code outside RAM or ROM at 0x60000000."}


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(run_dir, tmp_path):
    (run_dir / "flight1" / "renode.json").write_text(json.dumps(
        {**ENDED, "exit_code": 154, "end_reached": False, "cpu_abort": ABORT}))
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and doc["verdict"] == "fail" and not doc["void"]
    done = checks["run-completes"]
    assert done["passed"] is False and "0x60000000" in done["detail"] and "neither RAM nor flash" in done["detail"]
    assert checks["takeoff"]["passed"] is None and checks["takeoff"]["not_run"]


def test_a_jump_on_a_trusted_machine_is_void(run_dir, tmp_path):
    trusted = {"machine": "plant", "pc": "0x60000000", "line": "[ERROR] plant/cpu: CPU abort [PC=0x60000000]"}
    (run_dir / "flight1" / "renode.json").write_text(json.dumps(
        {**ENDED, "exit_code": 154, "end_reached": False, "cpu_abort": trusted}))
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and doc["void"] and "plant" in doc["infrastructure_error"]["text"]


def fabricated(tmp_path, *, last_s=None, over=False, plant=True):
    """A complete-looking record with no flight: build and suite green, two flights in renode.json."""
    run_dir = tmp_path / "fabricated"
    (run_dir / "flight1").mkdir(parents=True)
    (run_dir / "flight2").mkdir()
    (run_dir / "build.rc").write_text("0\n")
    (run_dir / "build.log").write_text("[1/1] Linking C executable zephyr/zephyr.elf\n")
    (run_dir / "suite.json").write_text(json.dumps(SUITE))
    for index in (1, 2):
        flight = run_dir / f"flight{index}"
        ending = {**ENDED, "busy": {"quad": 0.02}, "busy_last": {"quad": 0.02}, "busy_limit": None,
                  "reached_seconds": 60.0 if not over else max(0.0, (last_s or 0.0) - 6.0)}
        if over:
            ending.update({"cpu_exceeded": True, "exit_code": 152, "end_reached": False,
                           "cpu_seconds": 300.0, "cpu_budget_seconds": 300})
        (flight / "renode.json").write_text(json.dumps(ending))
        if plant:
            lines = ["# seed=1", "t_us,z_mm"]
            if last_s is not None:
                lines.append(f"{int(last_s * 1e6)},0")
            (flight / "plant.csv").write_text("\n".join(lines) + "\n")
    return run_dir


def test_a_budget_stop_at_20_s_of_the_flight_is_a_failure(tmp_path):
    """The half rule reads the plant's own stamps (20 s of 60 s), not the pace marks (18 s)."""
    code, doc, checks = judge(fabricated(tmp_path, last_s=20.0, over=True), tmp_path)
    assert code == 1 and not doc["void"] and doc["verdict"] == "fail"
    done = checks["run-completes"]
    assert done["passed"] is False and "about 20.0 s of 60 s" in done["detail"]
    assert "never sleeps" in done["detail"]


def test_a_budget_stop_at_40_s_of_the_flight_is_void(tmp_path):
    """From half of the plant's plan on the grading machine was probably busy: void, as before."""
    code, doc, _checks = judge(fabricated(tmp_path, last_s=40.0, over=True), tmp_path)
    assert code == 3 and doc["void"] is True and doc["passed"] is False
    text = doc["infrastructure_error"]["text"]
    assert "about 40.0 s of 60 s" in text and "probably busy" in text


def test_a_budget_stop_at_40_s_with_a_busy_share_fails(tmp_path):
    """labkit 1.10.0: a processor busy above half the time used the budget itself."""
    run_dir = fabricated(tmp_path, last_s=40.0, over=True)
    for index in (1, 2):
        path = run_dir / f"flight{index}" / "renode.json"
        record = json.loads(path.read_text())
        record.update({"busy": {"quad": 0.91}, "busy_last": {"quad": 0.91}})
        path.write_text(json.dumps(record))
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and not doc["void"] and doc["verdict"] == "fail"
    done = checks["run-completes"]
    assert done["passed"] is False and "91" in done["detail"] and "awake" in done["detail"]


def test_no_plant_log_at_all_is_void(tmp_path):
    """Without the plant's stamped log the run cannot be judged, even when the marks reached 60 s."""
    code, doc, _checks = judge(fabricated(tmp_path, plant=False), tmp_path)
    assert code == 3 and doc["void"] is True
    assert "the plant of flight1 logged nothing" in doc["infrastructure_error"]["text"]


def test_the_run_record_carries_the_busy_shares(run_dir, tmp_path):
    for index, share in ((1, 0.012), (2, 0.013)):
        path = run_dir / f"flight{index}" / "renode.json"
        record = json.loads(path.read_text())
        record.update({"busy": {"quad": share}, "busy_last": {"quad": share}, "busy_limit": None,
                       "reached_seconds": 60.0})
        path.write_text(json.dumps(record))
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 0 and doc["verdict"] == "pass"
    assert doc["run"]["busy_1"] == {"quad": 0.012} and doc["run"]["busy_2"] == {"quad": 0.013}
    assert doc["run"]["busy_last_1"] == {"quad": 0.012} and doc["run"]["reached_seconds_1"] == 60.0


def test_the_first_flights_jump_ends_the_ending_check(run_dir, tmp_path):
    """Both flights fly before the validator runs; the ending stops at the first incomplete flight."""
    (run_dir / "flight1" / "renode.json").write_text(json.dumps(
        {**ENDED, "exit_code": 154, "end_reached": False, "cpu_abort": ABORT}))
    (run_dir / "flight2" / "renode.json").unlink()
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and not doc["void"] and "0x60000000" in checks["run-completes"]["detail"]


def test_the_output_limit_is_the_firmwares_doing(run_dir, tmp_path):
    (run_dir / "flight1" / "renode.json").write_text(json.dumps(
        {**ENDED, "exit_code": 153, "end_reached": False, "output_exceeded": "renode.log",
         "output_limit_mib": 64.0, "output_mib": 64.4}))
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and not doc["void"]
    assert "wrote more than 64 MiB" in checks["run-completes"]["detail"]
    assert "renode.log" in checks["run-completes"]["detail"]


@pytest.mark.parametrize("last_us,code", [(29_999_000, 1), (30_000_000, 3)])
def test_the_half_plan_rule_is_30_s_of_the_60_s_flight(run_dir, tmp_path, last_us, code):
    flight = run_dir / "flight2"
    (flight / "renode.json").write_text(json.dumps(
        {**ENDED, "cpu_exceeded": True, "exit_code": 152, "end_reached": False, "cpu_seconds": 301.0}))
    lines = (flight / "plant.csv").read_text().splitlines(keepends=True)
    kept = [line for line in lines if not (line[:1].isdigit() and int(line.split(",", 1)[0]) > last_us)]
    (flight / "plant.csv").write_text("".join(kept))
    got, doc, checks = judge(run_dir, tmp_path)
    assert got == code and doc["void"] is (code == 3)
    text = checks["run-completes"]["detail"] if code == 1 else doc["infrastructure_error"]["text"]
    assert ("never sleeps" if code == 1 else "50%") in text


def move_mode3(flight, delta_s=None, remove=False):
    path = flight / "events.log"
    lines = path.read_text().splitlines()
    jump = next(int(line.split(",")[0]) for line in lines if line.split(",")[1] == "baro_jump")
    out = []
    for line in lines:
        parts = line.split(",")
        if parts[1] == "mode" and parts[2] == "3":
            if remove:
                continue
            parts[0] = str(jump + int(round(delta_s * 1e6)))
        out.append(",".join(parts))
    path.write_text("\n".join(out) + "\n")
    validate._read_flight.cache_clear()


@pytest.mark.parametrize("delta,passed,said", [
    (0.499, True, ""),
    (0.501, False, "at most 0.5"),
    (-0.05, False, "before the fault"),
])
def test_jump_failsafe_time_boundary(triple, tmp_path, delta, passed, said):
    flight = Path(shutil.copytree(triple / "flight3", tmp_path / "flight3"))
    move_mode3(flight, delta)
    outcome = validate.judge_flight(flight)["baro-fault"]
    assert outcome.passed is passed, outcome.detail
    if said:
        assert said in outcome.detail


def test_a_jump_that_is_not_flagged_fails_baro_fault_and_failsafe_landing(triple, tmp_path):
    flight = Path(shutil.copytree(triple / "flight3", tmp_path / "flight3"))
    move_mode3(flight, remove=True)
    outcomes = validate.judge_flight(flight)
    assert not outcomes["baro-fault"].passed and "never written" in outcomes["baro-fault"].detail
    assert not outcomes["failsafe-landing"].passed and "no FAILSAFE_LAND" in outcomes["failsafe-landing"].detail


def test_the_reference_passes_three_flights_at_level_2(triple, tmp_path, monkeypatch):
    monkeypatch.setenv("QUAD_LEVEL", "2")
    code, doc, checks = judge(triple, tmp_path)
    assert code == 0 and doc["verdict"] == "pass", doc.get("infrastructure_error")
    assert doc["run"]["fault_3"] == "jump" and len(checks) == 16
    assert {"altitude_3", "throttle_3"} <= {s["id"] for s in doc["series"]}
    assert any(w["label"].startswith("flight 3: jump") for w in doc["windows"])


def test_two_flights_at_level_2_are_void(run_dir, tmp_path, monkeypatch):
    monkeypatch.setenv("QUAD_LEVEL", "2")
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and doc["void"] is True and "jump" in doc["infrastructure_error"]["text"]


def test_three_flights_at_level_1_are_void(triple, tmp_path, monkeypatch):
    monkeypatch.setenv("QUAD_LEVEL", "1")
    run_dir = Path(shutil.copytree(triple, tmp_path / "run"))
    code, doc, _checks = judge(run_dir, tmp_path)
    assert code == 3 and doc["void"] is True and "not missing and stuck" in doc["infrastructure_error"]["text"]


def test_a_passed_check_says_when_it_came_close_to_a_limit():
    """3.464 of at most 3.5 looked like a clean pass (round ud20-l1)."""
    rule = validate.Rule
    assert validate._close_call([rule("total variation", 3.464, "", high=3.5)]) == \
        "close to a limit, total variation has 1 % of it left; "
    assert validate._close_call([rule("total variation", 1.18, "", high=3.5)]) == ""
    assert validate._close_call([rule("mean altitude error", -0.19, "m", low=-0.2, high=0.2),
                                 rule("RMS deviation", 0.092, "m", high=0.1)]).startswith("close to a limit, mean altitude error has 5 %")
    # exact values are right at their limit by design, and 99.996 % of at least 99 % is not close
    assert validate._close_call([rule("largest pulse before ARM", 1000, "us", high=1000), rule("writes before the fault", 0, "", high=0),
                                 rule("samples with a command", 99.996, "%", low=99), rule("sink speed", 0.33, "m/s", low=0.2)]) == ""


def test_the_reference_has_no_close_call(triple, tmp_path):
    run_dir = Path(shutil.copytree(triple, tmp_path / "run"))
    for flight in validate.flight_dirs(run_dir):
        for cid, outcome in validate.judge_flight(flight).items():
            assert not outcome.detail.startswith("close to a limit"), (flight.name, cid, outcome.detail)


def ground(flight):
    """A drone that never left the platform: no pulse above 1000 us and no altitude, from first line to last."""
    edit(flight, MOTORS, lambda v: 1000, 0.0, UP)
    edit(flight, "z_mm v_mms", lambda v: 0, 0.0, UP)


def test_checks_about_running_motors_are_not_shown_when_the_motors_never_ran(run_dir, tmp_path):
    for flight in (1, 2):
        ground(run_dir / f"flight{flight}")
    code, doc, checks = judge(run_dir, tmp_path)
    assert code == 1 and doc["verdict"] == "fail"
    assert checks["takeoff"]["passed"] is False
    for cid in validate.NEEDS_MOTORS:
        assert checks[cid]["passed"] is None and checks[cid]["not_run"], cid
        assert validate.NO_MOTORS in checks[cid]["detail"]


def test_one_flight_with_running_motors_is_enough_to_show_them(run_dir, tmp_path):
    ground(run_dir / "flight1")
    _code, _doc, checks = judge(run_dir, tmp_path)
    for cid in validate.NEEDS_MOTORS:
        assert checks[cid]["passed"] is True, cid
