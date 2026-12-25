"""What a failing check tells the participant beside its message: expected, actual, when, and the
fault windows, on runs of the host twin."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from test_phase import load_gen_resc, renode_run

REPO = Path(__file__).resolve().parents[3]


def report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, patch: str | None) -> dict:
    if shutil.which("cc") is None:
        pytest.skip("no C compiler on this host")
    load_gen_resc()
    import lab_results

    env = {**os.environ, **({"TWIN_PATCH": str(REPO / f"trusted/mutations/{patch}.patch")} if patch else {})}
    subprocess.run(["sh", REPO / "trusted/tools/host_twin/twin.sh", REPO / "reference/firmware", "50000", tmp_path / "logs"],
                   env=env, capture_output=True, check=False)
    monkeypatch.setattr(sys, "argv", ["lab_results.py", "--dump", str(tmp_path / "logs"), "--output",
                                      str(tmp_path / "out"), "--phase-us", "50000",
                                      "--renode-run", renode_run(tmp_path, planned_seconds=41.05)])
    lab_results.main()
    return json.loads((tmp_path / "out/results.json").read_text())


@pytest.mark.parametrize("patch, check, expected, actual", [
    ("near_measure_111ms", "measure-rate", "median gap 100 ms +-10 ms", "111.0 ms"),
    ("near_limits_160ms", "limits-rate", "at most 150 ms between LIMITS frames", "160 ms"),
    ("near_f6_gap_230", "precharge", "the retry 180 to 220 ms after all contactors opened", None),
    ("near_taper_4181", "limits-table", "60.0/2.0 A (discharge/charge)", "60.0/6.0 A"),
    ("only_status_soc", "status-report", None, "0..0 mV, 0.0 degC, flags 0x00"),
    ("arm_never_opens", "contactor-under-load", "mains open within 500 ms after 120 ms within 50 A", "never opened"),
    ("near_status_700ms", "soc-accuracy", "at most 650 ms between two STATUS", "700 ms"),
])
def test_a_failing_check_names_the_pair(tmp_path, monkeypatch, patch, check, expected, actual) -> None:
    doc = report(tmp_path, monkeypatch, patch)
    row = next(c for c in doc["checks"] if c["id"] == check)
    assert row["passed"] is False and row["at"] and row["see"] == "The checks and scoring", row
    assert expected is None or row["expected"] == expected, row
    assert actual is None or row["actual"] == actual, row
    assert (REPO / "ide/problem/problem.md").read_text().count("## " + row["see"]) == 1


def test_the_fault_windows_of_a_passing_run(tmp_path, monkeypatch) -> None:
    doc = report(tmp_path, monkeypatch, None)
    assert doc["passed"] and doc["score"] == {"earned": 34, "possible": 34, "percent": 100.0}
    windows = {w["label"]: (round(w["start"]), round(w["end"])) for w in doc["windows"]}
    assert list(windows) == ["F5", "F8", "F9", "F4", "F10 4179 mV", "F10 4180 mV", "F10 3050 mV", "F10 2950 mV", "F7"]
    assert windows["F4"] == (22, 23) and windows["F7"] == (33, 35)
