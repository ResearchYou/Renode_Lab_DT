"""The grader's judging and file taking, without sandbox or Renode: logs written by the host model."""
import json
import shutil
from pathlib import Path

import corridor
import grade
import table
import yaml
from labkit import Results

ROOT = Path(__file__).resolve().parents[1]


def judged(tmp_path, seeds=(1, 2), mut=None, reload=None):
    runs = []
    for seed in seeds:
        plant = corridor.Plant(seed, level=1, mut=mut).run()
        folder = tmp_path / f"s{seed}"
        corridor.write_logs(plant, folder)
        if reload:
            io = folder / "io2.log"
            io.write_text(io.read_text().replace("SYST_RVR 83999", f"SYST_RVR {reload}"))
        runs.append((seed, corridor.LogRun(folder, seed, 1), "Renode reached 60 s"))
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
