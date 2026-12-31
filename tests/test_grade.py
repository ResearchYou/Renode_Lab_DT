"""The grader's rules without Renode or a sandbox: limits, voids, refusals, quotes."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(ROOT / "trusted/model"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]
import cage  # noqa: E402
import grade  # noqa: E402
import table  # noqa: E402
from labkit import Results  # noqa: E402

STARTERS = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware", 3: ROOT / "levels/3/firmware"}


def done(**over):
    run = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "output_exceeded": "", "end_reached": True,
           "wall_seconds": 12.0, "cpu_seconds": 11.0, "cpu_budget_seconds": 20.0, "planned_seconds": 20.01,
           "output_limit_mib": 64.0}
    run.update(over)
    return run


@pytest.fixture
def fly(tmp_path, monkeypatch):
    """One evaluation's runs with Renode replaced: `log(seed)` gives the model's lines."""
    def go(level=2, *, log=None, ended=None, console="", seeds="1"):
        monkeypatch.setenv("TC_SEED", seeds)
        monkeypatch.setattr(grade, "OUT", tmp_path / "out")
        (tmp_path / "out").mkdir(exist_ok=True)

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs, **kwargs):
            folder = Path(resc).parent
            lines = log(int(seeds)) if log else model_log(int(seeds), level)
            (folder / "oven.log").write_text("".join(line + "\n" for line in lines))
            (folder / "console.log").write_text(console)
            Path(renode_log).write_text("")
            return done(cpu_budget_seconds=cpu_budget_s, **(ended or {}))
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic())
        written = results.write(tmp_path / "out")
        doc = json.loads((tmp_path / "out/results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc
    return go


def model_log(seed, level, pol=cage.Policy()):
    plan = cage.draw(seed, level)
    return cage.write_log(cage.simulate(plan, pol))


def test_the_budgets_are_constants_and_never_cut_by_what_was_used():
    for level, budget in grade.CPU_BUDGET_S.items():
        for elapsed in (0, 100, 200, 250, 289, 400):
            assert grade.run_limits(level, elapsed)[0] == budget


def test_a_budget_is_three_times_the_references_worst_and_two_runs_fit_the_evaluation():
    worst = {1: 18.7, 2: 15.7, 3: 29.3}
    for level, budget in grade.CPU_BUDGET_S.items():
        assert budget == 10 * -(-3 * worst[level] // 10) or (
            level == 3 and budget == 80 and grade.BUILD_LIMIT_S + 2 * budget <= grade.EVAL_LIMIT_S)
        assert grade.BUILD_LIMIT_S + 2 * budget <= grade.EVAL_LIMIT_S


def test_the_wall_limit_is_what_is_left_of_the_evaluation():
    for elapsed in (0, 180, 230, 289):          # no floor: the budget does not lift it
        assert grade.run_limits(3, elapsed)[1] == grade.EVAL_LIMIT_S - elapsed


@pytest.mark.parametrize("left,flown", [(30.0, True), (29.9, False), (-5.0, False)])
def test_with_less_than_30_s_left_a_run_is_not_started_and_the_evaluation_is_void(fly, monkeypatch, left, flown):
    monkeypatch.setattr(grade, "run_limits", lambda level, elapsed: (grade.CPU_BUDGET_S[level], left))
    code, _, doc = fly(1)
    if flown:
        assert code == 0 and not doc["void"]
    else:
        text = doc["infrastructure_error"]["text"]
        assert code == 3 and doc["void"] and "the node was slow" in text and "evaluate again" in text


def test_a_good_run_passes_every_run_check(fly):
    code, checks, _ = fly(2)
    assert code == 0
    assert {c for c, v in checks.items() if v["passed"]} == set(table.run_checks(2))


def test_a_run_over_its_processor_budget_fails_run_completes(fly):
    code, checks, _ = fly(1, ended={"cpu_exceeded": True, "cpu_seconds": 20.0, "exit_code": 152,
                                    "end_reached": False})
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert f"processor time, the limit is {grade.CPU_BUDGET_S[1]:g} s" in checks["run-completes"]["detail"]
    assert checks["deadline"]["passed"] is None


@pytest.mark.parametrize("ended", [{"timed_out": True, "end_reached": False, "exit_code": 124},
                                   {"exit_code": 139, "end_reached": False},
                                   {"end_reached": False}])
def test_a_wall_limit_or_a_crash_voids(fly, ended):
    code, _, doc = fly(1, ended=ended)
    assert code == 3 and doc["void"] and grade.AGAIN in doc["infrastructure_error"]["text"]


def test_a_truncated_log_voids(fly):
    code, _, doc = fly(1, log=lambda seed: model_log(seed, 1)[:-500])
    assert code == 3 and doc["void"]


def test_a_log_without_the_models_first_line_voids(fly):
    code, _, doc = fly(1, log=lambda seed: model_log(seed, 1)[1:])
    assert code == 3 and doc["void"]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_a_flood_fails_and_does_not_void_although_the_commands_are_missing(fly, level):
    lines = model_log(1, level)
    cut = [x for x in lines[:200]] + ["111307 FLOOD", lines[-1]]
    code, checks, doc = fly(level, log=lambda seed: cut)
    assert code == 1 and not doc["void"] and checks["run-completes"]["passed"] is False


def test_the_console_line_is_quoted_by_the_first_failing_check(fly):
    line = "TIMECAGE: thread runtime statistics read from an interrupt. Stopped."
    code, checks, _ = fly(3, log=lambda s: model_log(s, 3, cage.DEAD), console=f"boot\n{line}\n")
    assert code == 1
    quoting = [c["id"] for c in checks.values() if line in c.get("detail", "")]
    assert quoting == ["analysis"]


def test_a_failure_of_one_seed_of_two_fails_the_check(monkeypatch, tmp_path):
    results = Results("t", "t")
    good = dict.fromkeys(table.run_checks(1), "pass")
    bad = dict(good, deadline="fail")
    grade.record_runs(results, [(1, (good, {}, "")), (2, (bad, {"deadline": ["job 0 release 1: late (at 1.000 s)"]},
                                                          ""))], 1)
    results.write(tmp_path)
    checks = {c["id"]: c for c in json.loads((tmp_path / "results.json").read_text())["checks"]}
    assert checks["deadline"]["passed"] is False and "seed 2, job 0 release 1" in checks["deadline"]["detail"]
    assert checks["priority"]["passed"] is True


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_host_suite_gets_the_level(level, monkeypatch, tmp_path):
    seen = {}

    def cases(rng, lvl=1):
        seen["level"] = lvl
        raise RuntimeError("stop here")
    monkeypatch.setattr(grade.suite, "cases", cases)
    monkeypatch.setattr(grade, "level_of_image", lambda: level)
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    assert grade.main() == 3 and seen["level"] == level


def test_links_and_missing_files_are_refused(tmp_path):
    given = STARTERS[1]
    mine = tmp_path / "fw/src"
    mine.mkdir(parents=True)
    (mine / "sched.c").symlink_to(ROOT / "reference/firmware-l1/src/sched.c")
    (mine / "sched_pure.c").write_text("x\n")
    assert "link" in grade.assemble(given, tmp_path / "fw", tmp_path / "a")[1]
    (mine / "sched.c").unlink()
    assert "missing" in grade.assemble(given, tmp_path / "fw", tmp_path / "b")[1]
    (mine / "sched.c").write_bytes(b"x" * (grade.MAX_FILE_BYTES + 1))
    assert "at most" in grade.assemble(given, tmp_path / "fw", tmp_path / "c")[1]


def test_only_the_two_student_files_are_taken(tmp_path):
    (tmp_path / "fw/src").mkdir(parents=True)
    for name in ("sched.c", "sched_pure.c", "cage.c", "main.c"):
        (tmp_path / "fw/src" / name).write_text("mine\n")
    app, why = grade.assemble(STARTERS[1], tmp_path / "fw", tmp_path / "a")
    assert not why and (app / "src/sched.c").read_text() == "mine\n"
    assert (app / "src/cage.c").read_text() != "mine\n"


def test_weights_add_up_per_level():
    assert [sum(r.weight for r in table.rows(level)) for level in (1, 2, 3)] == [18, 34, 38]
