"""Every way the trusted side can fail makes the run void (exit 3, no check judged), never a fail
and never a pass: the firmware had no part in it."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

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
    from test_phase import load_gen_resc

    load_gen_resc()  # puts the host labkit tree on sys.path
    import lab_results

    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(dump), "--output", str(tmp_path / "out"), *extra])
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


@pytest.mark.parametrize("args, reason", [
    (["--renode-exit", "124"], "Renode exited with 124 (timeout)"),
    (["--renode-exit", "134"], "Renode exited with 134"),
])
def test_a_renode_failure_is_void(whole_run: Path, tmp_path: Path, monkeypatch, args, reason: str) -> None:
    code, doc = judge(tmp_path, monkeypatch, whole_run, *args)
    assert_void(code, doc, reason)
    assert all(c["passed"] is None for c in doc["checks"])


def test_a_failed_trusted_build_is_void(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / "dump").mkdir()
    code, doc = judge(tmp_path, monkeypatch, tmp_path / "dump", "--run-exit", "2")
    assert_void(code, doc, "run_bms.sh stopped with exit 2")
    assert all(c["passed"] is None for c in doc["checks"])


@pytest.mark.parametrize("unit", [1, 3, 5])
def test_a_missing_trusted_log_is_void(whole_run: Path, tmp_path: Path, monkeypatch, unit: int) -> None:
    dump = copy(whole_run, tmp_path / "dump", lambda name, text: None if name == f"n{unit}.log" else text)
    assert_void(*judge(tmp_path, monkeypatch, dump), f"no log for the trusted node(s) n{unit}")


def test_logs_that_stop_early_are_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    def half(_name: str, text: str) -> str:
        return text[:len(text) // 2].rsplit("\n", 1)[0] + "\n"

    dump = copy(whole_run, tmp_path / "dump", half)
    assert_void(*judge(tmp_path, monkeypatch, dump), "n5's physics stopped at")


def test_a_replay_with_nothing_to_compare_is_void(whole_run: Path, tmp_path: Path, monkeypatch) -> None:
    """Without TRUTH lines the replay has no mismatch, and it has verified nothing either."""
    def strip(name: str, text: str) -> str:
        return "\n".join(x for x in text.splitlines() if name != "n2.log" or not x.startswith("TRUTH")) + "\n"

    assert_void(*judge(tmp_path, monkeypatch, copy(whole_run, tmp_path / "dump", strip)), "n2 logged 0 TRUTH lines")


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
    assert listed == ids
    assert f"baseline: [{', '.join(lab_results.STARTER_BASELINE[2])}]" in text
