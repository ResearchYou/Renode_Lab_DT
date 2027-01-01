"""The grader's rules without Renode or a sandbox: the busy limit, the half rule, voids, links, the table."""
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

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs, busy_limit=None):
            lines = model_log(level) if log is None else log
            (Path(resc).parent / "bus.log").write_text("".join(line + "\n" for line in lines))
            Path(renode_log).write_text(marker)
            flown.append((timeout_s, busy_limit))
            more = dict(ended or {})
            more.setdefault("busy_limit", busy_limit)
            return done(cpu_budget_seconds=cpu_budget_s, **more)
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic() - elapsed)
        written = results.write(out)
        doc = json.loads((out / "results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc, flown
    return go


@pytest.mark.parametrize("level", [1, 2])
def test_a_complete_run_of_the_reference_passes(fly, level):
    code, checks, _, flown = fly(level)
    assert code == 0
    assert {c for c, v in checks.items() if v["passed"]} == set(table.run_checks(level))
    assert flown[0][1] == grade.BUSY_LIMIT == 0.9


def stopped(us, level=1, share=0.2):
    return dict(log=cut_at(model_log(level, share=share), us), ended={"cpu_exceeded": True, "end_reached": False,
                                                          "exit_code": 152, "cpu_seconds": 50.0})


def test_stopped_by_the_budget_before_half_of_the_plan_fails(fly):
    code, checks, doc, _ = fly(1, **stopped(3_800_000))
    assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False
    assert f"limit is {grade.CPU_BUDGET_S[1]:.0f} s" in checks["run-completes"]["detail"]
    assert "bus.log ends at the line '3800000 STAMP'" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is True
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


@pytest.mark.parametrize("us", [4_100_000, 7_000_000])
def test_stopped_by_the_budget_past_half_of_the_plan_is_void(fly, us):
    code, _, doc, _ = fly(1, **stopped(us))
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("us", [3_000_000, 7_000_000])
def test_stopped_by_the_budget_awake_for_more_than_half_fails_both(fly, us):
    """60 % is over half, so the kit says the firmware was awake and used the budget itself."""
    run = stopped(us, share=0.6)
    run["ended"].update(busy={"n0": 0.6}, busy_last={"n0": 0.6})
    code, checks, doc, _ = fly(1, **run)
    assert code == 1 and not doc["void"] and checks["idle"]["passed"] is False
    assert checks["run-completes"]["passed"] is False
    assert "was awake and used the budget itself" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


def test_a_budget_stop_the_kit_blames_on_the_machine_fails_idle_when_load_is_over_half(fly):
    """Every busy share read is under half, so the kit voids; the measured load is over the idle limit."""
    code, checks, doc, _ = fly(1, **stopped(7_000_000, share=0.6))
    assert code == 1 and not doc["void"] and checks["idle"]["passed"] is False
    assert checks["run-completes"]["passed"] is None and "stopped at its processor budget" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c != "idle")


def test_a_budget_stop_with_a_dear_open_last_slice_is_the_firmwares(fly):
    """The open slice took at least half the budget and over five times the dearest finished one."""
    run = stopped(7_000_000, share=0.05)
    run["ended"].update(slice_cpu=[1.0] * 7, open_cpu=43.0, last_mark_s=4.9,
                        busy={"n0": 0.05}, busy_last={"n0": 0.05})
    code, checks, doc, _ = fly(1, **run)
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "resets itself again and again" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is True


def stopped_at_budget_with_shares(us, level=1, shares=0.0, busy=None):
    run = stopped(us, level=level, share=shares)
    run["ended"].update(busy_limit=grade.BUSY_LIMIT,
                        busy={} if busy is None else busy,
                        busy_last={} if busy is None else busy)
    return run


def test_a_budget_stop_with_shares_at_or_under_the_limit_voids_at_any_time(fly):
    code, checks, doc, _ = fly(1, **stopped_at_budget_with_shares(3_000_000, shares=0.02, busy={"n0": 0.02}))
    assert code == 3 and doc["void"]
    assert "Every share of the processor at the pace marks was at or under 90 %" in doc["infrastructure_error"]["text"]


def test_a_budget_stop_with_no_mark_before_half_of_the_plan_fails(fly):
    code, checks, doc, _ = fly(1, log=cut_at(model_log(1, share=1.0), 1_100_000),
                              ended={"cpu_exceeded": True, "end_reached": False, "exit_code": 152,
                                     "cpu_seconds": 40.0, "busy_limit": grade.BUSY_LIMIT, "busy": {}, "busy_last": {}})
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "Firmware that never sleeps makes a simulation this slow" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is False


@pytest.mark.parametrize("level", [1, 2])
def test_a_busy_limit_stop_fails_run_completes_and_idle_with_its_share(fly, level):
    ended = {"exit_code": 155, "end_reached": False,
             "busy": {"n0": 1.0}, "busy_last": {},
             "busy_exceeded": {"machine": "n0", "share": 1.0, "at": 1.602}}
    code, checks, doc, _ = fly(level, ended=ended)
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "the limit is 90 %." in checks["run-completes"]["detail"]
    assert "kept the processor of n0 busy 100 % of the time" in checks["run-completes"]["detail"]
    assert checks["idle"]["passed"] is False
    assert "busy 100 % of the first 1.6 s" in checks["idle"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(level)
               if c not in ("run-completes", "idle"))


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(fly):
    ended = {"exit_code": 154, "end_reached": False,
             "cpu_abort": {"machine": "", "pc": "0x60000001", "line": "n0/cpu: CPU abort [PC=0x60000001]"}}
    code, checks, doc, _ = fly(1, ended=ended)
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False
    assert "0x60000001" in checks["run-completes"]["detail"]
    assert "neither RAM nor flash" in checks["run-completes"]["detail"]
    assert all(checks[c]["passed"] is None for c in table.run_checks(1) if c not in ("run-completes", "idle"))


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
    assert set(table.run_checks(level)) == set(checks) | {"idle"}
    assert sum(r.weight for r in table.rows(level)) == (38 if level == 1 else 55)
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


def test_a_loop_of_resets_that_begins_inside_a_slice_is_the_firmwares(fly):
    """What bn11rev-l1 measured at seed 1, void on labkit 1.10.0: the loop's cost lies in two slices."""
    run = stopped(6_100_000, share=0.02)
    run["ended"].update(slice_cpu=[5.1, 0.6, 0.6, 0.6, 0.6, 0.6, 16.0], open_cpu=26.0, last_mark_s=5.6,
                        busy={"n0": 0.014}, busy_last={"n0": 0.0})
    code, checks, doc, _ = fly(1, **run)
    assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False
    assert "42 s for the next" in checks["run-completes"]["detail"]
