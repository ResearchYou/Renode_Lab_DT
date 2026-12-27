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


def test_the_budgets_are_the_references_time_and_a_third_more():
    import math
    for level, worst in ((2, 118.95), (3, 160.01)):
        assert grade.CPU_BUDGET_S[level] == math.ceil(worst * 1.3 / 10) * 10
    for level in (1, 2, 3):
        assert grade.run_limits(level, 20.0) == (grade.CPU_BUDGET_S[level], grade.CPU_BUDGET_S[level] + 60.0)


def test_level_1s_two_runs_can_use_their_budgets_up_inside_the_evaluation():
    wall_per_cpu, outside, budget = 0.9649, 18.075, grade.CPU_BUDGET_S[1]
    assert budget % 5 == 0 and budget >= 1.15 * 108.567
    assert 2 * budget * wall_per_cpu + outside <= 285.0 < 2 * (budget + 5) * wall_per_cpu + outside
    assert grade.RUNS_PER_EVALUATION == {1: 2, 2: 1, 3: 1}


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_processor_budget_is_never_cut(level):
    for elapsed in (0.0, 120.0, 180.0, 285.0, 400.0):
        budget, wall = grade.run_limits(level, elapsed)
        assert budget == grade.CPU_BUDGET_S[level]
        assert wall <= grade.CPU_BUDGET_S[level] + 60.0
        assert wall == 20.0 or elapsed + wall <= grade.EVAL_LIMIT_S


def _stopped_run(monkeypatch, tmp_path, done, level=2, elapsed=0.0):
    """emulate() with a Renode that ends as `done` says and writes no log."""
    calls = []

    def fake(resc, log, **limits):
        calls.append(limits)
        out = dict(done, cpu_budget_seconds=limits["cpu_budget_s"], wall_seconds=1.0)
        out["cpu_exceeded"] = bool(done["cpu_exceeded"] and limits["cpu_budget_s"])
        return out

    monkeypatch.setattr(grade, "run_renode", fake)
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.delenv("UV_SEED", raising=False)
    results = Results(grade.SCENARIO, grade.TITLE)
    wall = {}
    code = grade.emulate(results, tmp_path / "work", wall, level, grade.time.monotonic() - elapsed)
    checks = {c["id"]: c for c in json.loads((tmp_path / "out/results.json").read_text())["checks"]}
    return code, calls, checks


ENDED = {"exit_code": 0, "cpu_seconds": 5.0, "timed_out": False, "cpu_exceeded": False,
         "output_exceeded": "", "end_reached": True, "planned_seconds": 65.0}


def test_a_run_over_its_budget_ends_the_evaluation(monkeypatch, tmp_path):
    done = dict(ENDED, cpu_exceeded=True, cpu_seconds=161.0, exit_code=137, end_reached=False)
    code, calls, checks = _stopped_run(monkeypatch, tmp_path, done, level=1)
    assert code == 1 and len(calls) == 1
    assert calls[0]["cpu_budget_s"] == 135.0 and calls[0]["timeout_s"] == 195.0
    assert "processor time, the limit is 135 s" in checks["run-completes"]["detail"]
    assert "the other seed is not flown" in checks["run-completes"]["detail"]
    code, calls, checks = _stopped_run(monkeypatch, tmp_path, done)
    assert code == 1 and len(calls) == 1
    assert calls[0]["cpu_budget_s"] == 160.0 and calls[0]["timeout_s"] == 220.0
    detail = checks["run-completes"]["detail"]
    assert "processor time, the limit is 160 s" in detail and "other seed" not in detail
    assert not checks["green-wave"]["passed"]
    print(detail)


def test_a_wall_limit_ends_the_evaluation_as_void(monkeypatch, tmp_path):
    done = dict(ENDED, timed_out=True, exit_code=124, end_reached=False)
    code, calls, checks = _stopped_run(monkeypatch, tmp_path, done)
    assert code == 3 and len(calls) == 1
    assert checks["run-completes"]["passed"] is None
    text = json.loads((tmp_path / "out/results.json").read_text())
    assert "wall limit of this run was 220 s" in json.dumps(text)
    assert grade.NOT_JUDGED in json.dumps(text)


def test_a_level_2_evaluation_flies_one_seed(monkeypatch, tmp_path):
    done = dict(ENDED, timed_out=True, exit_code=124, end_reached=False)
    assert len(grade.seeds(2)) == 1 and len(grade.seeds(3)) == 1 and len(grade.seeds(1)) == 2
    _, calls, _ = _stopped_run(monkeypatch, tmp_path, done)
    assert len(calls) == 1


@pytest.mark.parametrize("cpu,code", [(150.0, 3), (161.0, 1)])
def test_with_less_wall_left_than_the_budget_the_seconds_are_compared_afterwards(monkeypatch, tmp_path, cpu, code):
    """290 - 180 = 110 s of wall: under the budget of 160, which is not cut to it."""
    done = dict(ENDED, timed_out=True, exit_code=124, end_reached=False, cpu_seconds=cpu)
    got, calls, _ = _stopped_run(monkeypatch, tmp_path, done, elapsed=180.0)
    assert calls[0]["cpu_budget_s"] is None and 109.0 < calls[0]["timeout_s"] <= 110.0
    assert got == code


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
