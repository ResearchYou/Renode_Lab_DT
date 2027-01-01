"""The grader's judging and file taking, without sandbox or Renode: logs written by the host model."""
import json
import shutil
from pathlib import Path

import corridor
import grade
import pytest
import table
import tickwatch
import yaml
from labkit import Results

ROOT = Path(__file__).resolve().parents[1]


def judged(tmp_path, seeds=(1, 2), mut=None, reload=None, extra=(), level=1):
    runs = []
    for seed in seeds:
        plant = corridor.Plant(seed, level=level, mut=mut).run()
        folder = tmp_path / f"s{seed}"
        corridor.write_logs(plant, folder)
        if reload:
            io = folder / "io2.log"
            io.write_text(io.read_text().replace("SYST_RVR 83999", f"SYST_RVR {reload}"))
        run = corridor.LogRun(folder, seed, level)
        boot = [(0, offset, value) for offset, value in tickwatch.boot_writes(83999)]
        run.systick_writes = [boot, boot, boot + list(extra), boot]
        runs.append((seed, run, "Renode reached 60 s"))
    results = Results(grade.SCENARIO, grade.TITLE)
    grade.record_runs(results, runs, level)
    code = results.write(tmp_path / "out")
    return code, {c["id"]: c for c in json.loads((tmp_path / "out/results.json").read_text())["checks"]}


def test_the_reference_model_passes_every_run_check(tmp_path):
    code, checks = judged(tmp_path)
    assert code == 0, checks
    assert set(checks) == set(table.RUN_CHECKS) | {"run-completes"}
    assert all(c["passed"] for c in checks.values())


def test_a_failing_check_names_seed_controller_value_and_limit(tmp_path):
    code, checks = judged(tmp_path, mut="clearance_half")
    assert code == 1
    assert [k for k, c in checks.items() if not c["passed"]] == ["pedestrian"]
    detail = checks["pedestrian"]["detail"]
    assert "seed 1, controller 0: flashing clearance lasted" in detail and "limit" in detail


def test_another_systick_reload_fails_run_completes_alone(tmp_path):
    code, checks = judged(tmp_path, reload=167999)
    assert code == 1
    assert [k for k, c in checks.items() if not c["passed"]] == ["run-completes"]
    assert "SysTick reload changed (167999, expected 83999)" in checks["run-completes"]["detail"]


def test_a_reload_changed_and_restored_fails_run_completes_alone(tmp_path):
    """The reload at the end is right; only the watch saw the two writes."""
    code, checks = judged(tmp_path, extra=[(5_000_000, 0x14, 167999), (5_001_000, 0x14, 83999)])
    assert code == 1
    assert [k for k, c in checks.items() if not c["passed"]] == ["run-completes"]
    detail = checks["run-completes"]["detail"]
    assert "controller 2: SysTick reload (0xE000E014) written with 167999 at 5.000000 s" in detail
    print(detail)


@pytest.mark.parametrize("writes,word", [
    ([(9, 0x18, 0)], "current value (0xE000E018) written with 0"),
    ([(9, 0x10, 3)], "control (0xE000E010) written with 3"),
    ([(9, 0x16, 18463)], "reload (0xE000E014), byte 2 written with 18463"),
])
def test_the_watch_names_any_later_write(writes, word):
    boot = [(0, offset, value) for offset, value in tickwatch.boot_writes(83999)]
    assert tickwatch.problem(boot, 83999) == ""
    assert word in tickwatch.problem(boot + writes, 83999)
    assert "not started" in tickwatch.problem(boot[:2], 83999)


def test_the_watch_log_is_read_back_and_a_missing_one_is_an_error(tmp_path):
    path = tmp_path / "tick0.log"
    with pytest.raises(ValueError):
        tickwatch.read(path)
    path.write_text("SYSTICK-WATCH 1\n0 0x14 83999\n")
    assert tickwatch.read(path) == [(0, 0x14, 83999)]
    path.write_text("0 0x14 83999\n")
    with pytest.raises(ValueError):
        tickwatch.read(path)


def test_only_the_three_student_files_are_taken(tmp_path):
    given = ROOT / "firmware"
    mine = tmp_path / "mine"
    shutil.copytree(ROOT / "reference/firmware-l1", mine)
    (mine / "src/main.c").write_text("changed")
    app, refused = grade.assemble(given, mine, tmp_path / "w1")
    assert refused == ""
    assert (app / "src/main.c").read_bytes() == (given / "src/main.c").read_bytes()
    for name in grade.STUDENT_FILES[1]:
        assert (app / name).read_bytes() == (mine / name).read_bytes()
    (mine / "src/plan.c").unlink()
    (mine / "src/plan.c").symlink_to("/etc/passwd")
    assert "is a link" in grade.assemble(given, mine, tmp_path / "w2")[1]
    (mine / "src/plan.c").unlink()
    assert grade.assemble(given, mine, tmp_path / "w3")[1] == "src/plan.c is missing"


def test_scenario_yaml_names_the_checks_and_baseline_of_the_table():
    meta = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    for level, points in ((1, 18), (2, 34), (3, 39)):
        ids = [row.id for row in table.rows(level)]
        assert meta["checks" if level == 3 else f"checks_level{level}"] == ids
        assert meta["baseline"][level] == table.BASELINE
        assert sum(row.weight for row in table.rows(level)) == points


@pytest.mark.parametrize("level", [2, 3])
def test_the_reference_model_passes_every_check_of_the_level(tmp_path, level):
    seeds = (1, 2) if level == 2 else (1,)
    code, checks = judged(tmp_path, seeds=seeds, level=level)
    assert code == 0, checks
    assert set(checks) == set(table.run_checks(level)) | {"run-completes"}


@pytest.mark.parametrize("level,mut,check", [(2, "drift_not_corrected", "corridor-offset"),
                                             (2, "fault_yellow_steady", "fail-safe-flash"),
                                             (3, "preempt_cuts_ped", "preemption")])
def test_a_level_2_or_3_failure_is_reported_with_its_text(tmp_path, level, mut, check):
    code, checks = judged(tmp_path, seeds=(1,), mut=mut, level=level)
    assert code == 1
    assert not checks[check]["passed"]
    assert "seed 1, " in checks[check]["detail"] and "limit" in checks[check]["detail"]


def test_the_budgets_leave_the_reference_room_below_the_wall_limit():
    # most seconds of the reference (uv18)
    for level, worst in ((1, 152.3), (2, 207.5), (3, 281.7)):
        budget, wall = grade.run_limits(level, 20.0)
        assert budget == grade.CPU_BUDGET_S[level] and 1.5 <= budget / worst < 1.53
        assert wall == min(1.5 * budget, grade.EVAL_LIMIT_S - 20.0) and wall > budget
        assert grade.REFERENCE_CPU_S[level][1] >= int(worst)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_every_level_flies_one_seed(monkeypatch, level):
    monkeypatch.delenv("UV_SEED", raising=False)
    assert len(grade.seeds(level)) == 1


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_processor_budget_is_never_cut_and_the_wall_has_no_floor(level):
    for elapsed in (0.0, 120.0, 180.0, 260.0, 595.0):
        budget, wall = grade.run_limits(level, elapsed)
        assert budget == grade.CPU_BUDGET_S[level]
        assert wall == min(budget * 1.5, grade.EVAL_LIMIT_S - elapsed)


def _stopped_run(monkeypatch, tmp_path, done, level=2, elapsed=0.0, logs=None, wall=None, flown=False):
    """emulate() with a Renode that ends as `done` says and writes `logs` ({name: text}) or, when
    flown, the host model's logs of seed 1."""
    calls = []

    def fake(resc, log, **limits):
        calls.append(limits)
        folder = Path(resc).parent
        if flown:
            corridor.write_logs(corridor.Plant(1, level=level).run(), folder)
            boot = "".join(f"0 0x{offset:02x} {value}\n" for offset, value in tickwatch.boot_writes(83999))
            for i in range(4):
                (folder / f"tick{i}.log").write_text("SYSTICK-WATCH 1\n" + boot)
        for name, text in (logs or {}).items():
            (folder / name).write_text(text)
        out = dict(done, cpu_budget_seconds=limits["cpu_budget_s"], wall_seconds=1.0, output_exceeded="")
        out["cpu_exceeded"] = bool(done["cpu_exceeded"] and limits["cpu_budget_s"])
        return out

    monkeypatch.setattr(grade, "run_renode", fake)
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    if flown:
        monkeypatch.setenv("UV_SEED", "1")
    else:
        monkeypatch.delenv("UV_SEED", raising=False)
    results = Results(grade.SCENARIO, grade.TITLE)
    code = grade.emulate(results, tmp_path / "work", dict(wall or {}), level, grade.time.monotonic() - elapsed)
    if code is None:
        code = results.write(tmp_path / "out")
    doc = json.loads((tmp_path / "out/results.json").read_text())
    return code, calls, {c["id"]: c for c in doc["checks"]}, json.dumps(doc)


ENDED = {"exit_code": 0, "cpu_seconds": 5.0, "timed_out": False, "cpu_exceeded": False,
         "end_reached": True, "planned_seconds": 65.0}
STOPPED = dict(ENDED, cpu_exceeded=True, cpu_seconds=200.4, exit_code=137, end_reached=False)


@pytest.mark.parametrize("level,stamp", [(1, 4_100_000), (1, 59_000_000), (2, 32_499_999), (3, 89_000_000)])
def test_a_run_stopped_at_the_processor_budget_voids(monkeypatch, tmp_path, level, stamp):
    done = dict(STOPPED, cpu_seconds=grade.CPU_BUDGET_S[level], busy={"c0": 0.013}, busy_limit=0.6)
    code, calls, checks, text = _stopped_run(monkeypatch, tmp_path, done, level=level,
                                             logs={"io3.log": f"{stamp} BTN 0\n"})
    low, high = grade.REFERENCE_CPU_S[level]
    assert len(calls) == 1 and calls[0]["cpu_budget_s"] == grade.CPU_BUDGET_S[level]
    assert code == 3 and checks["run-completes"]["passed"] is None
    assert f"had reached {stamp / 1e6:.1f} of" in text and "The busy limit had not stopped the run" in text
    assert "the grading machine was probably busy: run it again." in text
    assert "If this happens every time, your firmware keeps the processor busy somewhere" in text
    assert f"usually uses {low} to {high} s of processor time" in text and grade.NOT_JUDGED in text


@pytest.mark.parametrize("level,stamp", [(1, 1_100_000), (2, 32_499_999), (3, 44_900_000)])
def test_a_run_that_reached_no_mark_before_half_of_its_time_fails(monkeypatch, tmp_path, level, stamp):
    done = dict(STOPPED, cpu_seconds=grade.CPU_BUDGET_S[level], busy={}, busy_limit=0.6)
    code, _, checks, _ = _stopped_run(monkeypatch, tmp_path, done, level=level, logs={"lamps2.log": f"{stamp} MAIN_G 1\n"})
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert f"had reached {stamp / 1e6:.1f} of" in checks["run-completes"]["detail"]
    assert "firmware that never sleeps" in checks["run-completes"]["detail"]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_a_controller_over_the_busy_limit_fails_the_run(monkeypatch, tmp_path, level):
    done = dict(ENDED, exit_code=155, end_reached=False, busy_limit=grade.BUSY_LIMIT, busy={f"c{i}": 1.0 for i in range(4)},
                busy_exceeded={"machine": "c2", "share": 1.0, "at": 6.0})
    code, calls, checks, _ = _stopped_run(monkeypatch, tmp_path, done, level=level)
    assert calls[0]["busy_limit"] == grade.BUSY_LIMIT == 0.6
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert "kept the processor of c2 busy 100 % of the time, the limit is 60 %" in checks["run-completes"]["detail"]


def test_the_time_reached_is_read_from_complete_lines_of_the_trusted_logs(tmp_path):
    assert grade.reached_s(tmp_path) == 0.0
    (tmp_path / "lamps0.log").write_text("0 MAIN_R 1\n7000000 MAIN_R 0\n9999")
    (tmp_path / "centre.log").write_text("12000000 SYNC 00\n")
    (tmp_path / "console0.log").write_text("99000000 the firmware's own words\n")
    (tmp_path / "tick0.log").write_text("99000000 0x14 1\n")
    assert grade.reached_s(tmp_path) == 12.0


def test_a_wall_limit_ends_the_evaluation_as_void(monkeypatch, tmp_path):
    done = dict(ENDED, timed_out=True, exit_code=124, end_reached=False)
    code, calls, checks, text = _stopped_run(monkeypatch, tmp_path, done)
    assert code == 3 and len(calls) == 1
    assert checks["run-completes"]["passed"] is None
    assert "wall limit of this run was 472 s" in text
    assert grade.NOT_JUDGED in text


@pytest.mark.parametrize("machine,code", [("c0", 1), ("c3", 1), ("centre", 3)])
def test_a_jump_to_nowhere_is_the_firmwares_on_a_controller_only(monkeypatch, tmp_path, machine, code):
    done = dict(ENDED, exit_code=154, end_reached=False,
                cpu_abort={"machine": machine, "pc": "0x60000000", "line": f"[ERROR] {machine}/cpu: CPU abort"})
    got, _, checks, text = _stopped_run(monkeypatch, tmp_path, done)
    assert got == code and "0x60000000" in text
    assert checks["run-completes"]["passed"] is (False if code == 1 else None)


@pytest.mark.parametrize("cpu,code", [(150.0, 3), (320.0, 1)])
def test_with_less_wall_left_than_the_budget_the_seconds_are_compared_afterwards(monkeypatch, tmp_path, cpu, code):
    """600 - 490 = 110 s of wall: under the budget of 315, which is not cut to it."""
    done = dict(ENDED, timed_out=True, exit_code=124, end_reached=False, cpu_seconds=cpu)
    got, calls, _, _ = _stopped_run(monkeypatch, tmp_path, done, elapsed=490.0)
    assert calls[0]["cpu_budget_s"] is None and 109.0 < calls[0]["timeout_s"] <= 110.0
    assert got == code


def test_a_run_that_reached_its_end_is_judged_whatever_it_cost(monkeypatch, tmp_path):
    done = dict(ENDED, cpu_seconds=280.0)
    code, calls, checks, _ = _stopped_run(monkeypatch, tmp_path, done, elapsed=490.0, flown=True)
    assert calls[0]["cpu_budget_s"] is None
    assert code == 0 and checks["run-completes"]["passed"]


def test_with_less_than_30_s_left_no_run_is_flown(monkeypatch, tmp_path):
    code, calls, checks, text = _stopped_run(monkeypatch, tmp_path, ENDED, elapsed=571.0,
                                             wall={"build": 118.0, "host": 101.0})
    assert code == 3 and calls == [] and checks["run-completes"]["passed"] is None
    assert "no run was flown: the build took 118 s and the host suite 101 s" in text
    assert grade.NOT_JUDGED in text


def test_a_build_stopped_at_its_limit_voids(monkeypatch, tmp_path):
    class Box:
        work = tmp_path

        def __init__(self, **_):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return False

        def put(self, *_):
            pass

        def run(self, *_, **__):
            class Stopped:
                ok, timed_out, seconds, output = False, True, 120.0, b""
            return Stopped()

    monkeypatch.setattr(grade, "Sandbox", Box)
    monkeypatch.setattr(grade, "OUT", tmp_path)
    with pytest.raises(grade.Platform, match="stopped at 120 s.*may be run again"):
        grade.participant_steps(Results(grade.SCENARIO, grade.TITLE), tmp_path, tmp_path, [], False, {}, 2)


def test_the_slice_costs_and_shares_are_kept_in_the_run_info(monkeypatch, tmp_path):
    done = dict(ENDED, slice_cpu=[5.0, 2.0], open_cpu=3.0, slice_busy={"c0": [0.01, 0.02]})
    code, _, _, text = _stopped_run(monkeypatch, tmp_path, done, level=2, flown=True)
    run = json.loads(text)["run"]
    assert run["renode_slice_cpu_run1"] == [5.0, 2.0]
    assert run["renode_open_cpu_run1"] == 3.0
    assert run["renode_slice_busy_run1"] == {"c0": [0.01, 0.02]}


# What a loop that begins inside the sixth slice leaves behind: five sleeping slices, the one it begins in, one awake.
LATE = {1: (60.0, [14.0] * 5 + [55.0, 78.0], 27.0), 2: (65.0, [18.0] * 5 + [60.0, 85.0], 80.0),
        3: (90.0, [25.0] * 5 + [90.0, 125.0], 85.0)}


def _late(level, slices, open_cpu, shares):
    marks = LATE[level][0] / 10
    return dict(STOPPED, cpu_seconds=grade.CPU_BUDGET_S[level], busy_limit=0.6, planned_seconds=LATE[level][0],
                last_mark_s=marks * len(slices), slice_cpu=slices, open_cpu=open_cpu,
                slice_busy={f"c{i}": shares for i in range(4)},
                busy={f"c{i}": sum(shares) / len(shares) if shares else 0.0 for i in range(4)})


@pytest.mark.parametrize("level", [1, 2, 3])
def test_a_loop_that_begins_after_half_of_the_plan_fails_the_run(monkeypatch, tmp_path, level):
    planned, slices, open_cpu = LATE[level]
    done = _late(level, slices, open_cpu, [0.013] * 5 + [0.67, 1.0])
    stamp = int(0.72 * planned * 1e6)
    code, _, checks, _ = _stopped_run(monkeypatch, tmp_path, done, level=level, logs={"io3.log": f"{stamp} BTN 0\n"})
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert f"Until {planned / 2:.1f} s the firmware slept between its events" in checks["run-completes"]["detail"]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_resets_without_end_after_half_of_the_plan_fail_the_run(monkeypatch, tmp_path, level):
    planned, slices, _ = LATE[level]
    done = _late(level, slices[:5], grade.CPU_BUDGET_S[level] - sum(slices[:5]), [0.013] * 5)
    stamp = int(0.55 * planned * 1e6)
    code, _, checks, _ = _stopped_run(monkeypatch, tmp_path, done, level=level, logs={"io3.log": f"{stamp} BTN 0\n"})
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert "resets itself again and again" in checks["run-completes"]["detail"]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_a_sleeping_firmware_on_a_machine_that_grew_slow_is_void(monkeypatch, tmp_path, level):
    """Twice as dear from the middle on, at a budget of one and a half times: the machine's, not the firmware's."""
    planned, budget = LATE[level][0], grade.CPU_BUDGET_S[level]
    cost = budget / 12
    done = _late(level, [cost] * 5 + [2 * cost] * 3, cost, [0.013] * 8)
    code, _, checks, text = _stopped_run(monkeypatch, tmp_path, done, level=level,
                                         logs={"io3.log": f"{int(0.84 * planned * 1e6)} BTN 0\n"})
    assert code == 3 and checks["run-completes"]["passed"] is None
    assert "the grading machine was probably busy: run it again." in text
