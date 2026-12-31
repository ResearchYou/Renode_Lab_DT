"""What a run that ends early becomes: nothing is judged from a log that is not whole."""

from __future__ import annotations

import json
from pathlib import Path

import labkit
import pytest
from labkit import completion
import token_script as ts
import token_script2 as ts2
import token_script4 as ts4
import twin

lab_results = pytest.importorskip("lab_results")
run_lab = pytest.importorskip("run_lab")

KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))

ROOT = Path(__file__).resolve().parents[1]
RAN = {"exit_code": 0, "wall_seconds": 70.0, "cpu_seconds": 20.0, "cpu_budget_seconds": 100, "timed_out": False,
       "cpu_exceeded": False, "end_reached": True}
SILENT_TOKEN = "int main(void)\n{\n    for (;;) { }\n}\n"


@pytest.fixture(scope="module", params=[2, 3, 4])
def whole(request, tmp_path_factory) -> tuple[int, str]:
    """(level, trusted log) of the starter's run, up to the end of the planned time."""
    level, tmp = request.param, tmp_path_factory.mktemp("whole")
    if level == 3:
        log = twin.session(twin.build(ROOT / "firmware", tmp / "b", arm=True), ts.build(1), tmp / "o")["renode_log"]
    elif level == 2:
        log = twin.session(twin.build(ROOT / "firmware-l2", tmp / "b", arm=True), ts2.build(1), tmp / "o",
                           power_ups=1)["renode_log"]
    else:
        log = twin.session4(twin.build(ROOT / "firmware-l4", tmp / "b", arm=True, host="twin_nor.c"), ts4.build(1),
                            tmp / "o")
    return level, log + twin.end_line(level, planned(level))


def planned(level: int) -> float:
    return lab_results.LEVELS[level].planned_s


def cut_log(level: int, log: str, share: float) -> str:
    """The trusted log cut at ``share`` of the planned time: its last END stamp lies there."""
    full_end = twin.end_line(level, planned(level))
    assert log.endswith(full_end)
    return log[:-len(full_end)] + twin.end_line(level, share * planned(level))


def stop(level: int, log: str | None, tmp_path: Path, **ran):
    """(exit code or None, results.json or None) for this trusted log and this end of Renode."""
    if log is not None:
        (tmp_path / lab_results.LEVELS[level].trusted[0]).write_text(log)
    results = lab_results.new_results(level)
    ending = lab_results.ending(level, tmp_path, {**RAN, "planned_seconds": planned(level), **ran})
    code = ending.stop(results, lab_results.LEVELS[level].rows(), tmp_path)
    return code, None if code is None else json.loads((tmp_path / "results.json").read_text())


def verdicts(doc: dict) -> set[tuple[str, bool]]:
    return {(c["id"], c["passed"]) for c in doc["checks"] if c["passed"] is not None}


def test_a_whole_log_is_judged(whole, tmp_path):
    assert stop(*whole, tmp_path) == (None, None)


def test_a_log_cut_at_90_percent_fails_or_voids_and_never_passes(whole, tmp_path):
    level, log = whole
    cut = log[:len(log) * 9 // 10]
    code, doc = stop(level, cut, tmp_path)                              # Renode did reach its end
    assert code == 1 and verdicts(doc) == {("run-completes", False)}
    code, doc = stop(level, cut, tmp_path, end_reached=False)           # it broke off
    assert (code, doc["verdict"], verdicts(doc)) == (3, "void", set())


def test_a_log_without_its_last_line_is_not_judged(whole, tmp_path):
    level, log = whole
    code, doc = stop(level, log[:-1], tmp_path)
    assert code == 1 and verdicts(doc) == {("run-completes", False)}


@pytest.mark.parametrize("keep", [None, "", "[INFO] cpu: something else\n"])
def test_a_host_that_never_started_is_void(whole, tmp_path, keep):
    code, doc = stop(whole[0], keep, tmp_path)
    assert (code, doc["verdict"], verdicts(doc)) == (3, "void", set())


def test_a_host_that_started_and_stopped_fails_the_run(whole, tmp_path):
    level, log = whole
    code, doc = stop(level, log[:log.index("OUT row=3 ")], tmp_path)
    assert code == 1 and verdicts(doc) == {("run-completes", False)}


def test_an_end_before_the_planned_time_fails_the_run(whole, tmp_path):
    level, log = whole
    early = log.replace(twin.end_line(level, planned(level)), twin.end_line(level, planned(level) - 0.02))
    assert early != log and stop(level, early, tmp_path)[0] == 1


@pytest.mark.parametrize("ran, cut, code", [(dict(cpu_exceeded=True, exit_code=125), 0.3, 1),
                                           (dict(timed_out=True, exit_code=124), None, 3),
                                           (dict(exit_code=-9), None, 3)])
def test_the_processor_budget_is_the_firmwares_and_the_rest_the_platforms(whole, tmp_path, ran, cut, code):
    level, log = whole
    if cut is not None:
        log = cut_log(level, log, cut)
    got, doc = stop(level, log, tmp_path, **ran)
    assert got == code and verdicts(doc) == ({("run-completes", False)} if code == 1 else set())
    if "cpu_exceeded" in ran:
        row = next(c for c in doc["checks"] if c["id"] == "run-completes")
        assert "the limit is 100 s" in row["detail"]


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_or_after_half_of_the_plan_is_void(whole, tmp_path):
    level, log = whole
    got, doc = stop(level, cut_log(level, log, 0.7), tmp_path, cpu_exceeded=True, exit_code=125)
    assert (got, doc["verdict"], verdicts(doc)) == (3, "void", set())


def test_a_processor_budget_stop_after_the_end_marker_is_a_complete_run(whole, tmp_path):
    # labkit 1.6.1 judges a run complete when its end marker and trusted END line are there and the
    # processor budget ran out after them.
    level, log = whole
    got, doc = stop(level, log, tmp_path, cpu_exceeded=True, exit_code=125)
    if KIT_VERSION >= (1, 6, 1):
        assert (got, doc) == (None, None)
    else:
        assert got == 1 and verdicts(doc) == {("run-completes", False)}


def test_a_token_that_never_answers_completes_and_is_told_which_requests_failed(tmp_path):
    """Its own ending must not hide the request checks: the host's end line does not wait for it."""
    tree = tmp_path / "firmware"
    tree.mkdir()
    for path in (ROOT / "firmware").iterdir():
        (tree / path.name).write_bytes(path.read_bytes())
    (tree / "main.c").write_text(SILENT_TOKEN)
    evidence = twin.session(twin.build(tree, tmp_path / "b", arm=True), ts.build(1), tmp_path / "o")
    assert stop(3, evidence["renode_log"] + twin.end_line(3, planned(3)), tmp_path) == (None, None)


@pytest.mark.parametrize("level, mute, reference", [(2, 31, 5.6), (3, 46.1, 20.1), (4, 156.2, 6.8)])
def test_the_budget_lets_a_token_that_never_answers_reach_the_end(level, mute, reference):
    """Processor seconds measured on yk17rc (docs/INSTRUCTOR.md, "Processor budget")."""
    budget = run_lab.cpu_budget_s(planned(level))
    assert 2 * mute <= budget < run_lab.RENODE_LIMIT_S / 2 and budget >= 3 * reference


ABORT = {"machine": "", "pc": "0x60000001",
         "line": "[ERROR] cpu: CPU abort [PC=0x60000001]: Trying to execute code outside RAM or ROM at 0x60000001."}


def test_a_jump_to_nowhere_fails_run_completes_and_names_the_address(whole, tmp_path):
    level, log = whole
    got, doc = stop(level, log, tmp_path, cpu_abort=ABORT, exit_code=154, end_reached=False)
    assert got == 1 and verdicts(doc) == {("run-completes", False)}
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "0x60000001" in row["detail"] and "neither RAM nor flash" in row["detail"]
    assert row["evidence"] == [ABORT["line"]]


@pytest.mark.parametrize("machine, participants, cause, code", [
    ("token", r"token", "firmware", 1),
    ("bench", r"token", "platform", 3),
])
def test_with_several_machines_a_jump_to_nowhere_is_the_firmwares_only_on_its_own(tmp_path, machine,
                                                                                   participants, cause, code):
    trusted = tmp_path / "bench.log"
    trusted.write_text(f"END t={round(planned(4) * 1e6)}\n")
    log = completion.TrustedLog("bench", trusted, stamp=r"END t=(\d+)$", within_s=0.01)
    run = {**RAN, "planned_seconds": planned(4), "exit_code": 154, "end_reached": False,
           "cpu_abort": {**ABORT, "machine": machine}}
    ending = completion.judge(run, [log], participants=participants)
    assert ending.cause == cause and "0x60000001" in ending.text
    results = lab_results.new_results(4)
    got = ending.stop(results, lab_results.LEVELS[4].rows(), tmp_path)
    assert got == code
    doc = json.loads((tmp_path / "results.json").read_text())
    assert doc["verdict"] == ("fail" if code == 1 else "void")
    if cause == "platform":
        assert machine in doc["infrastructure_error"]["text"]
