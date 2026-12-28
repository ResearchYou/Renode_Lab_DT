"""The grader's rules without Renode or a sandbox: the pace rule, voids, links, the check table."""
import json
import types
from pathlib import Path

import pytest

from conftest import ROOT

import bus
import grade
import table
from labkit import Results


def done(**over):
    run = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "output_exceeded": "", "end_reached": True,
           "wall_seconds": 10.0, "cpu_seconds": 9.0, "cpu_budget_seconds": 40.0, "output_limit_mib": 64.0}
    run.update(over)
    return run


MIPS = 125


def with_load(lines, share):
    """The bench's LOAD line after each STAMP, as a processor busy `share` of the time gives it."""
    out = []
    for line in lines:
        out.append(line)
        if line.endswith(" STAMP"):
            t = int(line.split()[0])
            out.append(f"{t} LOAD {int(t * MIPS * share)} {MIPS}")
    return out


def model_log(level, name="reference", share=0.05):
    plan = bus.draw(level, 1)
    return with_load(bus.fly(level, plan, name), share)


def cut_at(lines, us):
    """The log as it stands when the run is stopped at `us` of virtual time."""
    return [x for x in lines if int(x.split(" ", 1)[0]) <= us]


@pytest.fixture
def fly(tmp_path, monkeypatch):
    """One evaluation's run with Renode replaced by the host model's log."""
    def go(level=1, *, log=None, ended=None, marker="BUS_PEER_FINISHED\n", elapsed=0.0):
        monkeypatch.setenv("TK_SEED", "1")
        out = tmp_path / "out"
        out.mkdir(exist_ok=True)
        monkeypatch.setattr(grade, "OUT", out)
        flown = []

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs):
            lines = model_log(level) if log is None else log
            (Path(resc).parent / "bus.log").write_text("".join(line + "\n" for line in lines))
            Path(renode_log).write_text(marker)
            flown.append(timeout_s)
            return done(cpu_budget_seconds=cpu_budget_s, **(ended or {}))
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic() - elapsed)
        written = results.write(out)
        doc = json.loads((out / "results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc, flown
    return go


@pytest.mark.parametrize("level", [1, 2])
def test_a_complete_run_of_the_reference_passes(fly, level):
    code, checks, _, _ = fly(level)
    assert code == 0
    assert {c for c, v in checks.items() if v["passed"]} == set(table.run_checks(level))


def stopped(us, level=1, share=0.2):
    return dict(log=cut_at(model_log(level, share=share), us), ended={"cpu_exceeded": True, "end_reached": False,
                                                          "exit_code": 152, "cpu_seconds": 50.0})


def test_stopped_by_the_budget_before_half_of_the_plan_fails(fly):
    code, checks, doc, _ = fly(1, **stopped(3_800_000))
    assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False
    assert "limit is 40 s" in checks["run-completes"]["detail"]
    assert "bus.log ends at the line '3800000 STAMP'" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is True
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


@pytest.mark.parametrize("us", [4_100_000, 7_000_000])
def test_stopped_by_the_budget_past_half_of_the_plan_is_void(fly, us):
    code, _, doc, _ = fly(1, **stopped(us))
    assert code == 3 and doc["void"]


def test_stopped_past_half_of_the_plan_with_a_busy_processor_fails_on_idle(fly):
    code, checks, doc, _ = fly(1, **stopped(7_000_000, share=1.0))
    assert code == 1 and not doc["void"] and checks["idle"]["passed"] is False
    assert checks["run-completes"]["passed"] is None and "stopped at its processor budget" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c != "idle")


def test_a_complete_run_with_a_busy_processor_fails_on_idle_alone(fly):
    code, checks, _, _ = fly(1, log=model_log(1, share=0.9))
    assert code == 1 and [c for c, v in checks.items() if v["passed"] is False] == ["idle"]
    detail = checks["idle"]["detail"]
    assert "the limit is half: wait in a blocking call or a sleep, not in a loop" in detail
    assert "of the 987500000 instructions" in detail and "7.9 s simulated" in detail


def test_stopped_early_with_a_busy_processor_fails_both(fly):
    code, checks, _, _ = fly(1, **stopped(3_000_000, share=1.0))
    assert code == 1 and checks["run-completes"]["passed"] is False and checks["idle"]["passed"] is False


def test_under_half_a_second_simulated_idle_is_not_run(fly):
    code, checks, _, _ = fly(1, **stopped(500_000, share=1.0))
    assert code == 1 and checks["run-completes"]["passed"] is False and checks["idle"]["passed"] is None


def test_a_complete_run_without_instruction_counts_voids(fly):
    code, _, doc, _ = fly(1, log=[x for x in model_log(1) if " LOAD " not in x])
    assert code == 3 and doc["void"]


def test_a_wall_limit_voids(fly):
    code, _, doc, _ = fly(1, ended={"timed_out": True, "end_reached": False, "exit_code": 124})
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("level", [1, 2])
def test_a_run_without_room_for_its_budget_is_not_started(fly, level):
    code, _, doc, flown = fly(level, elapsed=grade.EVAL_LIMIT_S - grade.CPU_BUDGET_S[level] + 1)
    assert code == 3 and doc["void"] and flown == []


def test_a_truncated_log_voids(fly):
    code, checks, doc, _ = fly(1, log=cut_at(model_log(1), 5_000_000))
    assert code == 3 and doc["void"] and not any(c["passed"] for c in checks.values())


def test_without_the_stations_finishing_line_void(fly):
    code, _, doc, _ = fly(1, marker="error CS0103\n")
    assert code == 3 and doc["void"]


def test_an_empty_log_voids(fly):
    code, _, doc, _ = fly(1, log=[])
    assert code == 3 and doc["void"]


def test_a_missing_clock_event_voids(fly):
    code, _, doc, _ = fly(2, log=[x for x in model_log(2) if " EV killall" not in x])
    assert code == 3 and doc["void"]


def test_a_failing_reason_names_the_time_to_look_for(fly):
    code, checks, _, _ = fly(2, log=model_log(2, "no_regen"))
    assert code == 1 and checks["lost-token"]["passed"] is False
    assert "Look at bus.log " in checks["lost-token"]["detail"]


def tree(path, files=grade.STUDENT_FILES):
    for name in files:
        (path / name).parent.mkdir(parents=True, exist_ok=True)
        (path / name).write_text("/* mine */\n")
    return path


def test_only_the_two_files_are_taken(tmp_path):
    mine = tree(tmp_path / "fw", (*grade.STUDENT_FILES, "src/main.c", "prj.conf"))
    app, why = grade.assemble(ROOT / "firmware", mine, tmp_path / "work")
    assert why == ""
    assert (app / "src/turnkeeper.c").read_text() == "/* mine */\n"
    assert (app / "src/main.c").read_bytes() == (ROOT / "firmware/src/main.c").read_bytes()
    assert (app / "prj.conf").read_bytes() == (ROOT / "firmware/prj.conf").read_bytes()


@pytest.mark.parametrize("what", ["file", "folder"])
def test_links_are_refused(tmp_path, what):
    real = tree(tmp_path / "real")
    mine = tmp_path / "fw"
    if what == "file":
        tree(mine)
        (mine / "src/turnkeeper.c").unlink()
        (mine / "src/turnkeeper.c").symlink_to(real / "src/turnkeeper.c")
    else:
        mine.mkdir()
        (mine / "src").symlink_to(real / "src")
    _, why = grade.assemble(ROOT / "firmware", mine, tmp_path / "work")
    assert "is a link" in why


def test_a_file_that_is_too_large_is_refused(tmp_path):
    mine = tree(tmp_path / "fw")
    (mine / "src/tk_frame.c").write_bytes(b" " * (grade.MAX_FILE_BYTES + 1))
    assert grade.assemble(ROOT / "firmware", mine, tmp_path / "work")[1]


@pytest.mark.parametrize("level", [1, 2])
def test_the_host_suite_is_given_the_level(tmp_path, monkeypatch, level):
    asked = []
    monkeypatch.setattr(grade, "level_of_image", lambda: level)
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.setattr(grade, "HARNESS_ROOT", tmp_path)
    monkeypatch.setattr(grade, "FIRMWARE", tmp_path / "none")

    def cases(rng, lv):
        asked.append(lv)
        return []
    monkeypatch.setattr(grade, "suite", types.SimpleNamespace(cases=cases))
    grade.main()
    assert asked == [level]


@pytest.mark.parametrize("level", [1, 2])
def test_the_table_is_the_models(level):
    checks = bus.CHECKS1 + (bus.CHECKS2 if level >= 2 else ())
    # bn07: the model's level 1 now has postponed and deferred; the grader table, the statements
    # and scenario.yaml get them in bn08 (D5 leaves ide/ to bn08).
    bn08 = {"postponed", "deferred"} if level == 1 else set()
    assert set(table.run_checks(level)) == (set(checks) | {"idle"}) - bn08
    assert bn08 <= set(checks) and all(table.BY_ID[c].level == 2 for c in bn08)
    assert sum(r.weight for r in table.rows(level)) == (32 if level == 1 else 55)
    for name in checks:
        assert table.BY_ID[name].weight == bus.WEIGHT[name]


@pytest.mark.parametrize("level", [1, 2])
def test_scenario_yaml_lists_the_tables_checks(level):
    import re
    text = (ROOT / "scenario.yaml").read_text()
    listed = re.findall(r"  - ([a-z-]+)", re.search(rf"checks_level{level}:\n((?:  - [a-z-]+\n)+)", text)[1])
    assert listed == [r.id for r in table.rows(level)]


@pytest.mark.parametrize("level", [1, 2])
def test_the_longer_reasons_moved_no_verdict_of_a_reference(level):
    for seed in range(1, 13):
        plan = bus.draw(level, seed)
        result, _, verdict = bus.evaluate(bus.fly(level, plan, "reference"), plan)
        assert verdict == "pass" and not any(result.values()), seed
