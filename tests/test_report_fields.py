"""A failing check names the first pair that disagrees, and the report shows the faults' times."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from host_twin import LABKIT, REFERENCE, ROOT, SCRIPTS, run_twin

sys.path.insert(0, str(ROOT / "tests/mutations"))

import matrix  # noqa: E402

CASES = {
    "arch_stops_after_three": ("every_stable_identity_rotates_on_air", "epochs heard"),
    "arch_double_reserve": ("flash_and_advertising_energy_stays_within_budget", "at most 80 units"),
    "arch_clone_silent": ("unregistered_clone_traffic_is_rejected", "at least 1 refused packet"),
}


@pytest.mark.skipif(not (LABKIT / "labkit").is_dir(), reason="labkit is not on this host")
@pytest.mark.parametrize("name", CASES)
def test_failing_check_carries_expected_and_actual(name: str, tmp_path: Path) -> None:
    check_id, expected = CASES[name]
    tree = matrix.write_tree(ROOT, name, tmp_path / "tree")
    run_twin(tree, tmp_path / "run", suite=False)
    output = tmp_path / "run/output"
    (output / "firmware-built.txt").touch()
    script = tmp_path / "lab_results.py"
    script.write_text((ROOT / "harness/lab_results.py").read_text()
                      .replace("/opt/labkit", str(LABKIT)).replace("/workspace/scripts", str(SCRIPTS)))
    done = subprocess.run([sys.executable, "-B", str(script), "--output", str(output)],
                          check=False, capture_output=True, text=True, env=dict(os.environ))
    assert done.returncode == 1, done.stdout + done.stderr
    results = json.loads((output / "results.json").read_text())
    check = next(check for check in results["checks"] if check["id"] == check_id)
    assert expected in check["expected"] and check["actual"], check
    assert [window["label"] for window in results["windows"]] == [
        "power cut and reboot of tag 1", "replayed epoch-0 packets"]
    ids = {check["id"] for check in results["checks"]}
    assert all(set(window["checks"]) <= ids for window in results["windows"])
    assert not any("expected" in check for check in results["checks"] if check["passed"])


def test_reference_run_has_no_failure_fields(tmp_path: Path) -> None:
    validation = run_twin(REFERENCE, tmp_path, suite=False)
    assert not any("expected" in check for check in validation["checks"] if check["passed"])
