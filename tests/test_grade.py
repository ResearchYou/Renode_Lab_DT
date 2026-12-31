"""The grader's busy limit, the participants pattern and the rule that judges a budget stop."""

import json

import pytest
from labkit import completion
from labkit.results import Results

import grade


def _trusted(tmp_path):
    logs = []
    for node in ("pmu1", "pmu2", "pmu3"):
        for name in ("truth.csv", "events.log"):
            path = tmp_path / f"{node}-{name}"
            path.write_text("0 END 1\n")
            logs.append(completion.TrustedLog(f"{node} {name}", path, end=r"END \d+$"))
    return logs


def _run(**fields):
    base = {"exit_code": 0, "cpu_seconds": 10.0, "cpu_budget_seconds": grade.CPU_BUDGET_S[1],
            "wall_seconds": 12.0, "planned_seconds": 40.02, "end_reached": True}
    base.update(fields)
    return base


def test_the_busy_limit_is_sixty_percent_and_the_budgets_fit_below_the_wall():
    assert grade.BUSY_LIMIT == 0.6
    for level in (1, 2):
        assert grade.WALL_LIMIT_S[level] > grade.CPU_BUDGET_S[level]


def test_a_participant_over_the_busy_limit_fails_the_run(tmp_path):
    run = _run(exit_code=155, end_reached=False, busy_limit=grade.BUSY_LIMIT,
               busy={"pmu1": 1.0, "pmu2": 1.0, "pmu3": 1.0}, busy_last={},
               busy_exceeded={"machine": "pmu2", "share": 1.0, "at": 4.002})
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "firmware"
    assert "processor of pmu2 busy 100 % of the time, the limit is 60 %" in ending.text


def test_a_busy_machine_that_is_not_a_participant_voids_the_run(tmp_path):
    run = _run(exit_code=155, end_reached=False, busy_limit=grade.BUSY_LIMIT,
               busy={"clock": 1.0}, busy_last={},
               busy_exceeded={"machine": "clock", "share": 1.0, "at": 4.002})
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "platform"
    assert "trusted machine clock kept its processor busy 100 % of the time" in ending.text


def test_a_jump_to_nowhere_on_a_participant_machine_fails_with_the_address(tmp_path):
    run = _run(exit_code=154, end_reached=False,
               cpu_abort={"machine": "pmu2", "pc": "0x60000001", "line": "pmu2/cpu: CPU abort [PC=0x60000001]"})
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "firmware" and "jumped to 0x60000001" in ending.text


def test_a_jump_to_nowhere_on_another_machine_voids_the_run(tmp_path):
    run = _run(exit_code=154, end_reached=False,
               cpu_abort={"machine": "clock", "pc": "0x60000001", "line": "clock/cpu: CPU abort [PC=0x60000001]"})
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "platform" and "trusted machine clock stopped" in ending.text


def test_a_budget_stop_with_no_mark_before_half_of_the_plan_fails(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    run = _run(exit_code=152, end_reached=False, cpu_exceeded=True,
               cpu_seconds=grade.CPU_BUDGET_S[1], busy_limit=grade.BUSY_LIMIT,
               busy={}, busy_last={}, reached_seconds=0.0)
    results = Results("gridsync", "GridSync", variant="level-1")
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "firmware"
    assert ending.stop(results, grade.checks.table(1), out) == 1
    doc = json.loads((out / "results.json").read_text())
    check = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert check["passed"] is False and "Firmware that never sleeps" in check["detail"]


def test_a_budget_stop_with_all_shares_under_the_limit_voids_the_run(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    run = _run(exit_code=152, end_reached=False, cpu_exceeded=True,
               cpu_seconds=grade.CPU_BUDGET_S[1], busy_limit=grade.BUSY_LIMIT,
               busy={"pmu1": 0.02, "pmu2": 0.02, "pmu3": 0.02},
               busy_last={"pmu1": 0.02, "pmu2": 0.02, "pmu3": 0.02},
               reached_seconds=20.0)
    results = Results("gridsync", "GridSync", variant="level-1")
    ending = completion.judge(run, _trusted(tmp_path), participants=grade.PARTICIPANTS)
    assert ending.cause == "platform"
    assert "Every share of the processor at the pace marks was at or under 60 %" in ending.text
    assert ending.stop(results, grade.checks.table(1), out) == 3
    assert json.loads((out / "results.json").read_text())["void"] is True


def test_emulate_passes_the_participants_busy_limit_budget_and_wall(monkeypatch, tmp_path):
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir()
    out.mkdir()
    monkeypatch.setattr(grade, "WORK", work)
    monkeypatch.setattr(grade, "OUT", out)
    seen = {}

    def fake_write_run(*args, **kwargs):
        return work / "run.resc"

    def fake_run_renode(script, log, **kwargs):
        seen["run_renode"] = kwargs
        log.write_text("renode\n")
        return _run(exit_code=1, end_reached=False)

    class FakeCompletion:
        def stop(self, results, table, output):
            return 1

    def fake_judge(run, trusted, **kwargs):
        seen["judge"] = kwargs
        return FakeCompletion()

    monkeypatch.setattr(grade.gen_resc, "write_run", fake_write_run)
    monkeypatch.setattr(grade, "run_renode", fake_run_renode)
    monkeypatch.setattr(grade.completion, "judge", fake_judge)
    assert grade.emulate(Results("gridsync", "GridSync", variant="level-1"), 1, 11) == 1
    assert seen["run_renode"]["busy_limit"] == grade.BUSY_LIMIT
    assert seen["run_renode"]["cpu_budget_s"] == grade.CPU_BUDGET_S[1]
    assert seen["run_renode"]["timeout_s"] == grade.WALL_LIMIT_S[1]
    assert seen["judge"]["participants"] == grade.PARTICIPANTS == r"pmu[123]"