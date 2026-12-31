"""The grader's rules without Renode or a sandbox: the pace rule, voids, app.conf, links, quotes."""
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(ROOT / "trusted/model")]
import grade  # noqa: E402
import suite  # noqa: E402
import table  # noqa: E402
from labkit import Results  # noqa: E402

meter = suite.meter
STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}


def done(**over):
    run = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "output_exceeded": "", "end_reached": True,
           "wall_seconds": 10.0, "cpu_seconds": 9.0, "cpu_budget_seconds": 30.0, "planned_seconds": 30.01,
           "output_limit_mib": 64.0}
    run.update(over)
    return run


def model_log(level, seed=1, design=None):
    plan = meter.draw(seed, level)
    lines = meter.simulate(plan, design or meter.reference(level))
    return [f"{int(float(t))} {rest}" for t, rest in (x.split(" ", 1) for x in lines)]  # the peer writes whole us


@pytest.fixture
def fly(tmp_path, monkeypatch):
    """One evaluation's run with Renode replaced by the host model's log."""
    def go(level=1, *, log=None, ended=None):
        monkeypatch.setenv("QT_SEED", "1")
        monkeypatch.setattr(grade, "OUT", tmp_path / "out")
        (tmp_path / "out").mkdir(exist_ok=True)

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs):
            lines = model_log(level) if log is None else log
            (Path(resc).parent / "peer.log").write_text("".join(line + "\n" for line in lines))
            Path(renode_log).write_text("")
            return done(cpu_budget_seconds=cpu_budget_s, **(ended or {}))
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic())
        written = results.write(tmp_path / "out")
        doc = json.loads((tmp_path / "out/results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc
    return go


@pytest.mark.parametrize("level", [1, 2])
def test_a_good_run_passes_every_run_check(fly, level):
    code, checks, doc = fly(level)
    assert code == 0
    assert {c for c, v in checks.items() if v["passed"]} == set(table.run_checks(level))
    assert "renode_busy" in doc["run"]


def cut_at(lines, us):
    """The log as it stands when the run is stopped at `us` of virtual time."""
    return [x for x in lines if int(x.split(" ", 1)[0]) <= us]


@pytest.mark.parametrize("reached,fails", [(14_900_000, True), (15_000_000, False), (29_000_000, False)])
def test_a_run_stopped_at_its_budget_fails_below_half_of_the_plan_and_is_void_above(fly, reached, fails):
    code, checks, doc = fly(1, log=cut_at(model_log(1), reached),
                            ended={"cpu_exceeded": True, "end_reached": False, "exit_code": 152, "cpu_seconds": 50.0})
    if fails:
        assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False
        assert "limit is 50 s" in checks["run-completes"]["detail"]
        assert checks["answers"]["passed"] is None
    else:
        assert code == 3 and doc["void"]


@pytest.mark.parametrize("ended", [{"timed_out": True, "end_reached": False, "exit_code": 124},
                                   {"exit_code": 139, "end_reached": False},
                                   {"end_reached": False}])
def test_a_wall_limit_or_a_crash_voids(fly, ended):
    code, _, doc = fly(1, ended=ended)
    assert code == 3 and doc["void"] and grade.AGAIN in doc["infrastructure_error"]["text"]


@pytest.mark.parametrize("cut", ["no_end", "half", "no_model", "empty"])
def test_a_truncated_log_voids(fly, cut):
    lines = model_log(1)
    lines = {"no_end": lines[:-1], "half": lines[: len(lines) // 2], "no_model": lines[1:], "empty": []}[cut]
    code, _, doc = fly(1, log=lines)
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("left,flown", [(30.0, True), (29.9, False), (-5.0, False)])
def test_with_less_than_30_s_left_the_run_is_not_started(fly, monkeypatch, left, flown):
    monkeypatch.setattr(grade, "run_limits", lambda level, elapsed: (grade.CPU_BUDGET_S[level], left))
    code, _, doc = fly(1)
    assert (code == 0 and not doc["void"]) if flown else (code == 3 and "the node was slow" in
                                                          doc["infrastructure_error"]["text"])


def test_the_budgets_are_constants():
    for level, budget in grade.CPU_BUDGET_S.items():
        for elapsed in (0, 100, 250, 400):
            assert grade.run_limits(level, elapsed) == (budget, grade.EVAL_LIMIT_S - elapsed)


def test_a_failing_check_names_its_number_value_limit_and_time(fly):
    design = next(d for d in meter.mutants(1) if d.name == "count_once_per_interrupt")
    code, checks, _ = fly(1, log=model_log(1, design=design))
    detail = checks["pulse-count"]["detail"]
    assert code == 1 and "request " in detail and "count " in detail and "peer.log " in detail


def test_a_cut_line_is_quoted_by_idle_cost(fly):
    lines = model_log(1)
    at = next(i for i, x in enumerate(lines) if " SAMPLE " in x)
    lines.insert(at, "100000 CUT instr=10000000 cap=2000000 reason=busy:10000000_instructions_in_100000_us")
    _, checks, _ = fly(1, log=lines)
    assert "busy:10000000_instructions_in_100000_us" in checks["idle-cost"]["detail"]


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(fly):
    code, checks, doc = fly(1, ended={"cpu_abort": {"machine": "", "pc": "0x60000001", "line": "meter/cpu: CPU abort [PC=0x60000001]"},
                                        "end_reached": False, "exit_code": 154})
    assert code == 1 and not doc["void"]
    assert checks["run-completes"]["passed"] is False and "0x60000001" in checks["run-completes"]["detail"]
    assert "neither RAM nor flash" in checks["run-completes"]["detail"]
    assert checks["idle-cost"]["passed"] is None


@pytest.mark.parametrize("data,taken", [
    (b"", b""), (b"# a comment\n\n  CONFIG_TICKLESS_KERNEL=y\n", b"CONFIG_TICKLESS_KERNEL=y\n"),
    (b"CONFIG_TICKLESS_KERNEL=n\r\n", b"CONFIG_TICKLESS_KERNEL=n\n")])
def test_app_conf_lines_taken(data, taken):
    assert grade.clean_conf(data) == (taken, "")


@pytest.mark.parametrize("data,line", [
    (b"CONFIG_SYS_CLOCK_TICKS_PER_SEC=100\n", 1), (b"#x\nCONFIG_TICKLESS_KERNEL=m\n", 2),
    (b"# CONFIG_PRINTK is not set\n", 1), (b"# x\rCONFIG_ASSERT=y\n", 2), (b"CONFIG_TICKLESS_KERNEL=y # ok\n", 1)])
def test_app_conf_lines_refused_and_named(data, line):
    kept, why = grade.clean_conf(data)
    assert kept == b"" and why.startswith(f"app.conf line {line} is not taken")


def participant(tmp_path, level):
    import shutil
    tree = tmp_path / "firmware"
    shutil.copytree(STARTERS[level], tree)
    return tree


@pytest.mark.parametrize("level,name", [(1, "src/app.c"), (2, "app.conf"), (2, "src")])
def test_links_are_refused(tmp_path, level, name):
    tree = participant(tmp_path, level)
    target = tree / name
    moved = tmp_path / "moved"
    target.rename(moved)
    target.symlink_to(moved)
    _, why = grade.assemble(STARTERS[level], tree, tmp_path / "work", level)
    assert "link" in why


def test_level_1_does_not_take_a_submitted_app_conf(tmp_path):
    tree = participant(tmp_path, 1)
    (tree / "app.conf").write_text("CONFIG_TICKLESS_KERNEL=y\n")
    app, why = grade.assemble(STARTERS[1], tree, tmp_path / "work", 1)
    assert why == "" and (app / "app.conf").read_bytes() == (STARTERS[1] / "app.conf").read_bytes()


def test_only_the_students_files_are_taken_and_a_big_one_is_refused(tmp_path):
    tree = participant(tmp_path, 2)
    (tree / "src/meter_io.c").write_text("broken")
    app, why = grade.assemble(STARTERS[2], tree, tmp_path / "work", 2)
    assert why == "" and (app / "src/meter_io.c").read_text() != "broken"
    (tree / "src/app.c").write_bytes(b"x" * (grade.MAX_FILE_BYTES + 1))
    assert "1 MiB" in grade.assemble(STARTERS[2], tree, tmp_path / "work2", 2)[1]


@pytest.mark.parametrize("level", [1, 2])
def test_the_host_suite_gets_the_level(level):
    calls = {c.call for c in suite.cases(random.Random(1), level)}
    assert ("grid_change" in calls) == (level == 2)


@pytest.mark.parametrize("level", [1, 2])
def test_the_references_pass_the_host_suite_and_the_starters_do_not(tmp_path, level):
    todo = suite.cases(random.Random(5), level)
    good = suite.run_local(suite.build(ROOT / f"reference/firmware-l{level}", tmp_path, level), todo)
    assert all(good.values()), sorted(k for k, v in good.items() if not v)
    bad = suite.run_local(suite.build(STARTERS[level], tmp_path, level), todo)
    assert not all(bad.values())
    if level == 2:  # level 2's starter is level 1's solution plus the new stubs: only level 2's own functions are red
        assert {k.split()[0] for k, v in bad.items() if not v} == {
            "parse_request", "grid_change", "defer_insert", "defer_take"}


@pytest.mark.parametrize("level", [1, 2])
def test_reasons_did_not_move_a_verdict_of_the_references(level):
    for seed in range(1, 13):
        plan = meter.draw(seed, level)
        reasons: dict = {}
        verdicts, _ = meter.evaluate(meter.simulate(plan, meter.reference(level)), plan, reasons)
        assert {v for v, _ in verdicts.values()} == {"pass"} and not any(reasons.values()), (seed, verdicts)


@pytest.mark.parametrize("level", [1, 2])
def test_the_check_table_is_scenario_yaml(level):
    import re
    text = (ROOT / "scenario.yaml").read_text()
    block = re.search(rf"checks_level{level}:\n((?:  - [a-z-]+\n)+)", text)[1]
    assert re.findall(r"  - ([a-z-]+)", block) == [r.id for r in table.rows(level)]
    assert re.search(rf"  {level}: \[([a-z, -]+)\]", text)[1].split(", ") == table.BASELINE[level]
