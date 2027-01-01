"""Who ended a run (labkit.completion with this grader's logs): void, or a failed run-completes."""
import json
from pathlib import Path
from typing import Any

import grade
import pytest
from labkit import Results

DONE = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "end_reached": True, "wall_seconds": 100.0, "cpu_seconds": 90.0,
        "cpu_budget_seconds": 700.0, "planned_seconds": 135.0}
END_S = 101


def logs(run: Path, gateway: int = END_S, raider: int = END_S, end: bool = True, boot: bool = True) -> Path:
    run.mkdir(exist_ok=True)
    (run / "n3.log").write_text(("GW_BOOT\n" if boot else "") + "".join(f"GW_ALIVE t={s}000000\n" for s in range(1, gateway) if boot))
    (run / "n4.log").write_text("RAID t=0 BOOT\n" + "".join(f"RAID_ALIVE t={s}000000\n" for s in range(1, raider)))
    (run / "driver.log").write_text("DRV t=5 BOOT st=1\n" + (f"DRV t={END_S}000000 END reason=evidence\n" if end else ""))
    return run


def code(run: dict[str, Any], run_dir: Path) -> tuple[int | None, Results]:
    results = Results("skypatch", "t")
    return grade.ending(run, run_dir).stop(results, grade.TABLE, run_dir / "out"), results


def test_whole_logs_let_the_judge_go_on(tmp_path: Path) -> None:
    assert code(DONE, logs(tmp_path))[0] is None


@pytest.mark.parametrize("change", [{"gateway": 90}, {"raider": 90}, {"end": False}], ids=str)
def test_a_log_cut_at_90_percent_is_never_judged(tmp_path: Path, change: dict[str, Any]) -> None:
    assert code(DONE, logs(tmp_path, **change))[0] in (1, 3)


def test_a_witness_without_its_end_is_void(tmp_path: Path) -> None:
    assert code(DONE, logs(tmp_path, end=False))[0] == 3


def test_a_gateway_that_never_booted_is_void(tmp_path: Path) -> None:
    assert code(DONE, logs(tmp_path, boot=False))[0] == 3


def test_a_gateway_that_stopped_after_booting_fails_run_completes(tmp_path: Path) -> None:
    assert code(DONE, logs(tmp_path, gateway=50))[0] == 1


@pytest.mark.parametrize("reached,verdict", [(60, 1), (END_S, 3)])
def test_a_used_up_processor_budget_is_the_firmwares_before_half_of_the_plan(tmp_path: Path, reached: int, verdict: int) -> None:
    """The kit's rule since 27 December: from half of the 135 s on, the node may have been too busy, so the run is void."""
    run = {**DONE, "exit_code": 125, "cpu_exceeded": True, "end_reached": False}
    assert code(run, logs(tmp_path, gateway=reached, raider=reached, end=False))[0] == verdict


def test_the_wall_clock_limit_is_void(tmp_path: Path) -> None:
    run = {**DONE, "exit_code": 124, "timed_out": True, "end_reached": False}
    assert code(run, logs(tmp_path, end=False))[0] == 3


def abort(machine: str) -> dict[str, Any]:
    pc = "0x60000000"
    return {**DONE, "exit_code": 154, "end_reached": False,
            "cpu_abort": {"machine": machine, "pc": pc,
                          "line": f"[ERROR] {machine}/cpu: CPU abort [PC={pc}]: Trying to execute code outside RAM or ROM at {pc}."}}


@pytest.mark.parametrize("machine", ["n0", "n1", "n2"])
def test_a_jump_to_nowhere_in_a_station_fails_run_completes_with_the_address(tmp_path: Path, machine: str) -> None:
    verdict, _ = code(abort(machine), logs(tmp_path, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 1 and doc["verdict"] == "fail"
    assert row["passed"] is False and "0x60000000" in row["detail"]


@pytest.mark.parametrize("machine", ["n3", "n4"])
def test_a_jump_to_nowhere_in_a_trusted_machine_is_void(tmp_path: Path, machine: str) -> None:
    verdict, _ = code(abort(machine), logs(tmp_path, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 3 and doc["verdict"] == "void"
    assert row["passed"] is None and machine in row["detail"] and "0x60000000" in row["detail"]


def test_a_station_over_the_busy_limit_fails_run_completes_with_its_share(tmp_path: Path) -> None:
    run = {**DONE, "exit_code": 155, "end_reached": False, "busy_limit": 0.6, "busy": {"n0": 1.0},
           "busy_exceeded": {"machine": "n1", "share": 1.0, "at": 13.5}}
    verdict, _ = code(run, logs(tmp_path, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 1 and doc["verdict"] == "fail" and row["passed"] is False
    assert "stopped at 13.5 s of 135" in row["detail"] and "processor of n1 busy 100 % of the time, the limit is 60 %" in row["detail"]


def test_a_trusted_machine_over_the_busy_limit_is_void(tmp_path: Path) -> None:
    run = {**DONE, "exit_code": 155, "end_reached": False, "busy_limit": 0.6, "busy": {"n3": 1.0},
           "busy_exceeded": {"machine": "n3", "share": 1.0, "at": 13.5}}
    verdict, _ = code(run, logs(tmp_path, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 3 and doc["verdict"] == "void" and row["passed"] is None
    assert "trusted machine n3 kept its processor busy 100 % of the time" in row["detail"]


def test_a_budget_stop_before_half_with_no_busy_mark_fails(tmp_path: Path) -> None:
    run = {**DONE, "exit_code": 125, "cpu_exceeded": True, "cpu_seconds": 1030.0, "cpu_budget_seconds": 1030.0,
           "end_reached": False, "busy_limit": 0.6, "busy": {}, "busy_last": {}}
    verdict, _ = code(run, logs(tmp_path, gateway=2, raider=2, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 1 and doc["verdict"] == "fail" and row["passed"] is False
    assert "used 1030 s of processor time, the limit is 1030 s" in row["detail"]
    assert "Firmware that never sleeps makes a simulation this slow." in row["detail"]


def test_a_budget_stop_with_every_share_at_or_under_the_limit_voids(tmp_path: Path) -> None:
    run = {**DONE, "exit_code": 125, "cpu_exceeded": True, "cpu_seconds": 1030.0, "cpu_budget_seconds": 1030.0,
           "end_reached": False, "busy_limit": 0.6, "busy": {"n0": 0.03}, "busy_last": {"n0": 0.02}}
    verdict, _ = code(run, logs(tmp_path, gateway=2, raider=2, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 3 and doc["verdict"] == "void" and row["passed"] is None
    assert "Every share of the processor at the pace marks was at or under 60 %" in row["detail"]


@pytest.mark.parametrize("reached,verdict", [(10, 1), (100, 3)])
def test_a_budget_stop_with_no_busy_share_follows_the_half_rule(tmp_path: Path, reached: int, verdict: int) -> None:
    run = {**DONE, "exit_code": 125, "cpu_exceeded": True, "cpu_seconds": 1030.0, "cpu_budget_seconds": 1030.0,
           "end_reached": False, "busy_limit": 0.6, "busy": {}, "busy_last": {}}
    got, _ = code(run, logs(tmp_path, gateway=reached, raider=reached, end=False))
    assert got == verdict


def test_a_budget_stop_with_an_awake_station_fails_run_completes(tmp_path: Path) -> None:
    """labkit 1.10.0: a participant machine busy above 50 % at the last mark used the budget itself."""
    run = {**DONE, "exit_code": 125, "cpu_exceeded": True, "cpu_seconds": 1030.0, "cpu_budget_seconds": 1030.0,
           "end_reached": False, "busy_limit": 0.6, "busy": {"n0": 0.99}, "busy_last": {"n0": 0.99}}
    verdict, _ = code(run, logs(tmp_path, gateway=100, raider=100, end=False))
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert verdict == 1 and doc["verdict"] == "fail" and row["passed"] is False
    assert "busy 99 %" in row["detail"] or "awake" in row["detail"]
