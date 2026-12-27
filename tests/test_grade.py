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


def judged(tmp_path, seeds=(1, 2), mut=None, reload=None, extra=()):
    runs = []
    for seed in seeds:
        plant = corridor.Plant(seed, level=1, mut=mut).run()
        folder = tmp_path / f"s{seed}"
        corridor.write_logs(plant, folder)
        if reload:
            io = folder / "io2.log"
            io.write_text(io.read_text().replace("SYST_RVR 83999", f"SYST_RVR {reload}"))
        run = corridor.LogRun(folder, seed, 1)
        boot = [(0, offset, value) for offset, value in tickwatch.boot_writes(83999)]
        run.systick_writes = [boot, boot, boot + list(extra), boot]
        runs.append((seed, run, "Renode reached 60 s"))
    results = Results(grade.SCENARIO, grade.TITLE)
    grade.record_runs(results, runs)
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
    for name in grade.STUDENT_FILES:
        assert (app / name).read_bytes() == (mine / name).read_bytes()
    (mine / "src/plan.c").unlink()
    (mine / "src/plan.c").symlink_to("/etc/passwd")
    assert "is a link" in grade.assemble(given, mine, tmp_path / "w2")[1]
    (mine / "src/plan.c").unlink()
    assert grade.assemble(given, mine, tmp_path / "w3")[1] == "src/plan.c is missing"


def test_scenario_yaml_names_the_checks_and_baseline_of_the_table():
    meta = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    assert meta["checks"] == [row.id for row in table.ROWS]
    assert meta["baseline"][1] == table.BASELINE
    assert sum(row.weight for row in table.ROWS) == 18
