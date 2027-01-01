"""Every way the trusted side can fail makes the run void (exit 3, no check judged), never a fail
and never a pass: the firmware had no part in it."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from test_phase import load_gen_resc, renode_run
from test_physics_checks import Sim

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))

import check_bms  # noqa: E402


@pytest.fixture(scope="module")
def whole_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    directory = tmp_path_factory.mktemp("whole")
    Sim("good").write(directory)
    return directory


def judge(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, dump: Path, *extra: str) -> tuple[int, dict]:
    load_gen_resc()  # puts the host labkit tree on sys.path
    import lab_results

    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(dump), "--output", str(tmp_path / "out"),
                                      *(extra or ("--renode-run", renode_run(tmp_path)))])
    code = lab_results.main()
    return code, json.loads((tmp_path / "out/results.json").read_text())


def copy(run: Path, to: Path, edit) -> Path:
    to.mkdir()
    for path in run.glob("n*.log"):
        text = edit(path.name, path.read_text())
        if text is not None:
            (to / path.name).write_text(text)
    return to


def assert_void(code: int, doc: dict, reason: str) -> None:
    assert code == 3 and doc["void"] is True and doc["verdict"] == "void" and doc["passed"] is False
    assert reason in doc["infrastructure_error"]["text"], doc["infrastructure_error"]


def test_a_whole_run_is_judged(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    code, doc = judge(tmp_path, monkeypatch, whole_run)
    assert code == 1 and doc["void"] is False  # this Sim drives only the physics checks
    assert {c["id"] for c in doc["checks"] if c["passed"]} >= {"charge-taper", "undervoltage", "thermal", "balancing"}


def test_a_replay_mismatch_is_void_and_judges_no_physics(whole_run: Path, tmp_path: Path, monkeypatch, capsys) -> None:
    def corrupt(name: str, text: str) -> str:
        if name != "n1.log":
            return text
        lines = text.splitlines()
        at = next(i for i, line in enumerate(lines) if line.startswith("TRUTH tick=1000 "))
        lines[at] = "TRUTH tick=1000 mv=1234 1234 1234 1234 dc=250 250"
        return "\n".join(lines) + "\n"

    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", corrupt))
    assert_void(code, doc, "replay differs from the logged TRUTH")
    assert doc["infrastructure_error"]["t"] == 10.0
    assert len(doc["infrastructure_error"]["events"]) == 3
    physics = {name for name, _fn in check_bms.PHYSICS_CHECKS}
    assert all(c["passed"] is None for c in doc["checks"] if c["id"] in physics)
    assert "could not judge this run" in doc["summary"]
    assert "not judged" in (tmp_path / "out/report.html").read_text()
    out = capsys.readouterr().out
    assert "INFRASTRUCTURE ERROR:" in out and "thermal: NOT JUDGED infrastructure error:" in out


@pytest.mark.parametrize("change, reason", [
    ({"exit_code": 124, "timed_out": True, "end_reached": False}, "stopped by the wall clock limit"),
    ({"exit_code": 134, "end_reached": False}, "Renode ended with exit code 134"),
    ({"end_reached": False}, "the script stopped before its end marker"),
])
def test_a_renode_failure_is_void(whole_run: Path, tmp_path: Path, monkeypatch, change, reason: str) -> None:
    code, doc = judge(tmp_path, monkeypatch, whole_run, "--renode-run", renode_run(tmp_path, **change))
    assert_void(code, doc, reason)
    assert len(doc["checks"]) == 18 and all(c["passed"] is None for c in doc["checks"])


def test_no_record_of_renode_is_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    code, doc = judge(tmp_path, monkeypatch, whole_run, "--run-exit", "0")
    assert_void(code, doc, "no record of how Renode ended")


def test_a_failed_trusted_build_is_void(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "dump").mkdir()
    code, doc = judge(tmp_path, monkeypatch, tmp_path / "dump", "--run-exit", "2")
    assert_void(code, doc, "run_bms.sh stopped with exit 2")
    assert all(c["passed"] is None for c in doc["checks"])


@pytest.mark.parametrize("unit", [1, 3, 5])
def test_a_missing_trusted_log_is_void(whole_run: Path, tmp_path: Path, monkeypatch, unit: int) -> None:
    dump = copy(whole_run, tmp_path / "dump", lambda name, text: None if name == f"n{unit}.log" else text)
    assert_void(*judge(tmp_path, monkeypatch, dump), f"n{unit} logged nothing")


def cut(share: float, *names: str):
    def edit(name: str, text: str) -> str:
        return text[:int(len(text) * share)] if not names or name in names else text
    return edit


def test_a_run_cut_at_nine_tenths_is_void_when_renode_did_not_finish(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    run = renode_run(tmp_path, exit_code=137, end_reached=False)
    dump = copy(whole_run, tmp_path / "dump", cut(0.9))
    assert_void(*judge(tmp_path, monkeypatch, dump, "--renode-run", run), "Renode ended with exit code 137 at about 3")


@pytest.mark.parametrize("names", [(), ("n5.log",), ("n2.log",)])
def test_a_node_that_went_silent_in_a_whole_run_fails_the_firmware(whole_run: Path, tmp_path: Path, monkeypatch, names) -> None:
    """Every trusted node logs by the physics tick; with other firmware it does so to the end."""
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.9, *names)))
    failed = {c["id"]: c for c in doc["checks"] if c["passed"] is False}
    assert code == 1 and doc["void"] is False and list(failed) == ["run-completes"]
    assert "went silent at 3" in failed["run-completes"]["detail"]
    assert sum(c.get("not_run", False) for c in doc["checks"]) == 17  # nothing was judged on the part that ran


STOPPED = {"exit_code": 152, "cpu_exceeded": True, "cpu_seconds": 860.4, "cpu_budget_seconds": 860.0,
           "end_reached": False, "planned_seconds": 41.0, "last_mark_s": 36.9, "busy_limit": 0.6}


def test_a_late_loop_fails_the_firmware_even_past_half_of_the_plan(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    """turned_dear: slices after 28.7 s cost 260 s each against 22 s before; labkit.completion blames us."""
    run = renode_run(tmp_path, **STOPPED,
                     slice_cpu=[20.0, 22.0, 22.0, 22.0, 22.0, 22.0, 30.0, 260.0, 260.0], open_cpu=180.0,
                     busy={"n0": 0.2}, busy_last={"n0": 1.0}, slice_busy={"n0": [0.02] * 6 + [0.1] + [1.0, 1.0]})
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.8)), "--renode-run", run)
    assert code == 1 and [c["id"] for c in doc["checks"] if c["passed"] is False] == ["run-completes"]
    detail = next(c for c in doc["checks"] if c["id"] == "run-completes")["detail"]
    assert "until 28.7 s" in detail and "k_yield()" in detail and "resets itself" in detail


def test_resets_that_begin_late_fail_the_firmware(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    """A reset loop costs little instruction share; turned_dear still blames the firmware."""
    run = renode_run(tmp_path, **STOPPED,
                     slice_cpu=[20.0, 22.0, 22.0, 22.0, 22.0, 22.0, 30.0, 180.0, 180.0], open_cpu=250.0,
                     busy={"n0": 0.1}, busy_last={"n0": 0.3}, slice_busy={"n0": [0.02] * 6 + [0.1, 0.3, 0.3]})
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.8)), "--renode-run", run)
    assert code == 1 and [c["id"] for c in doc["checks"] if c["passed"] is False] == ["run-completes"]
    detail = next(c for c in doc["checks"] if c["id"] == "run-completes")["detail"]
    assert "resets itself again and again" in detail and "28.7 s" in detail


def test_a_grading_machine_that_grew_slow_voids_the_run(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    """Every slice and share is under the limit and no late step: the budget stop is the machine's."""
    run = renode_run(tmp_path, **STOPPED,
                     slice_cpu=[80.0] * 9, open_cpu=80.0, busy={"n0": 0.02}, busy_last={"n0": 0.02},
                     slice_busy={"n0": [0.02] * 9})
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.8)), "--renode-run", run)
    assert_void(code, doc, "used 860 s of processor time")
    assert "Every share of the processor at the pace marks was at or under 60 %" in doc["infrastructure_error"]["text"]


def test_a_firmware_above_the_busy_limit_fails_run_completes(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    run = renode_run(tmp_path, exit_code=155, end_reached=False, busy_limit=0.6, busy={"n0": 0.96},
                     busy_last={"n0": 0.96}, busy_exceeded={"machine": "n0", "share": 0.96, "at": 4.1})
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.1)), "--renode-run", run)
    assert code == 1 and doc["void"] is False
    detail = next(c for c in doc["checks"] if c["id"] == "run-completes")["detail"]
    assert "busy 96 % of the time, the limit is 60 %" in detail and "at 4.1 s of 41" in detail


def test_a_trusted_machine_above_the_busy_limit_voids_the_run(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    run = renode_run(tmp_path, exit_code=155, end_reached=False, busy_limit=0.6, busy={"n5": 0.96},
                     busy_last={"n5": 0.96}, busy_exceeded={"machine": "n5", "share": 0.96, "at": 4.1})
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.1)), "--renode-run", run)
    assert_void(code, doc, "trusted machine n5 kept its processor busy 96 % of the time, the limit is 60 %")


def test_a_simulation_the_firmware_slows_down_fails_the_firmware(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    run = renode_run(tmp_path, exit_code=152, cpu_exceeded=True, cpu_seconds=860.4, end_reached=False)
    code, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(0.45)), "--renode-run", run)
    assert code == 1 and [c["id"] for c in doc["checks"] if c["passed"] is False] == ["run-completes"]


@pytest.mark.parametrize("share, code", [(0.45, 1), (0.55, 3)])
def test_a_budget_stop_is_blamed_only_before_half_of_the_plan(whole_run: Path, tmp_path: Path, monkeypatch,
                                                               share: float, code: int) -> None:
    """The call passes planned_s=RUN_SECONDS, also when the record carries no planned time."""
    run = renode_run(tmp_path, exit_code=152, cpu_exceeded=True, cpu_seconds=860.4, end_reached=False,
                     planned_seconds=None)
    got, doc = judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", cut(share)), "--renode-run", run)
    assert got == code
    if code == 1:
        assert [c["id"] for c in doc["checks"] if c["passed"] is False] == ["run-completes"]
    else:
        assert_void(got, doc, "used 860 s of processor time")


@pytest.mark.parametrize("machine, code, text", [
    ("n0", 1, "0x60000000"),
    ("n1", 3, "the trusted machine n1 stopped"),
])
def test_a_jump_to_nowhere_is_the_firmwares_only_on_n0(whole_run: Path, tmp_path: Path, monkeypatch,
                                                        machine: str, code: int, text: str) -> None:
    run = renode_run(tmp_path, exit_code=154, end_reached=False,
                     cpu_abort={"machine": machine, "pc": "0x60000000",
                                "line": f"{machine}/cpu: CPU abort [PC=0x60000000]"})
    got, doc = judge(tmp_path, monkeypatch, whole_run, "--renode-run", run)
    assert got == code
    if code == 1:
        failed = [c for c in doc["checks"] if c["passed"] is False]
        assert [c["id"] for c in failed] == ["run-completes"]
        assert text in failed[0]["detail"] and "neither RAM nor flash" in failed[0]["detail"]
        assert failed[0]["evidence"] == [f"{machine}/cpu: CPU abort [PC=0x60000000]"]
        assert sum(c.get("not_run", False) for c in doc["checks"]) == 17
    else:
        assert_void(got, doc, text)
        assert "0x60000000" in doc["infrastructure_error"]["text"] and machine in doc["infrastructure_error"]["text"]


@pytest.mark.parametrize("unit", [1, 5])
def test_a_trusted_node_that_never_booted_is_void(whole_run: Path, tmp_path: Path, monkeypatch, unit: int) -> None:
    dump = copy(whole_run, tmp_path / "dump", lambda name, text: "garbage\n" if name == f"n{unit}.log" else text)
    assert_void(*judge(tmp_path, monkeypatch, dump), f"n{unit} logged no time of its own")


def test_a_replay_with_nothing_to_compare_is_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    """A replay finds no mismatch in lines that are not there: with few TRUTH lines it verified little."""
    def strip(name: str, text: str) -> str:
        lines = text.splitlines()
        return "\n".join(x for x in lines if name != "n2.log" or not x.startswith("TRUTH") or x is lines[-1]
                         or x.startswith("TRUTH tick=4100 ")) + "\n"

    assert_void(*judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", strip)), "n2 logged 1 TRUTH lines")


def test_a_check_that_raises_is_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    def broken(_logs):
        raise KeyError("boom")

    monkeypatch.setattr(check_bms, "CHECKS", (("chain-crc", broken), *check_bms.CHECKS[1:]))
    code, doc = judge(tmp_path, monkeypatch, whole_run)
    assert_void(code, doc, "the validator raised KeyError")
    assert next(c for c in doc["checks"] if c["id"] == "chain-crc")["passed"] is None


def test_a_replay_that_raises_is_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    def broken(_logs):
        raise ValueError("no pack")

    monkeypatch.setattr(check_bms.truth, "replay", broken)
    assert_void(*judge(tmp_path, monkeypatch, whole_run), "the replay raised ValueError")


def test_the_command_line_validator_says_the_same(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(sys, "argv", ["check_bms.py", str(tmp_path)])
    assert check_bms.main() == 3
    assert "INFRASTRUCTURE ERROR" in capsys.readouterr().out


def test_every_check_has_a_label_and_a_line_in_scenario_yaml() -> None:
    import lab_results

    ids = [name for name, _fn in (*check_bms.CHECKS, *check_bms.PHYSICS_CHECKS)]
    assert set(ids) == set(lab_results.CHECKS)
    text = (TOOLS.parent.parent / "scenario.yaml").read_text()
    listed = [line[4:] for line in text.split("\nchecks:\n")[1].splitlines() if line.startswith("  - ")]
    assert listed == ["run-completes", *ids]
    for level, ids in lab_results.STARTER_BASELINE.items():
        assert f"  {level}: [{', '.join(ids)}]" in text
