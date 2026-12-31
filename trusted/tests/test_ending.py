"""Who ended a run (labkit.completion with this grader's logs): void, or a failed run-completes."""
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
