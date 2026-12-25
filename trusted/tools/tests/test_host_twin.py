"""The host twin end to end: the reference passes, the starter fails, and one patch per kind of
rule fails exactly the checks it breaks (the full matrix is trusted/mutations/run_twin.sh)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
TWIN = REPO / "trusted/tools/host_twin/twin.sh"

pytestmark = pytest.mark.skipif(shutil.which("cc") is None or shutil.which("patch") is None,
                                reason="needs a native C compiler and patch")


def failed(tree: str, out: Path, phase: int = 0, patch: str = "", **env: str) -> set[str]:
    full = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", **env)
    if patch:
        full["TWIN_PATCH"] = str(REPO / patch)
    done = subprocess.run(["sh", TWIN, REPO / tree, str(phase), out], env=full, capture_output=True, text=True)
    assert done.returncode in (0, 1), done.stdout + done.stderr
    return set(re.findall(r"^([a-z-]+): FAIL", done.stdout, re.M))


@pytest.mark.parametrize("phase", [0, 50_000])
def test_the_reference_passes_and_localises_the_break(tmp_path: Path, phase: int) -> None:
    assert failed("reference/firmware", tmp_path, phase) == set()
    # F4 breaks n2-n3: PING finds modules 1 and 2, not 3 and 4
    assert "C PING unreachable=0x0c" in (tmp_path / "n0.log").read_text()


def test_the_starter_passes_only_its_baseline(tmp_path: Path) -> None:
    text = (REPO / "scenario.yaml").read_text()
    baseline = set(re.search(r"^baseline: \[(.*)\]", text, re.M).group(1).split(", "))
    checks = set(re.findall(r"^  - ([a-z-]+)$", text.split("\nchecks:\n")[1], re.M))
    assert failed("firmware", tmp_path) == checks - baseline - {"run-completes"}


@pytest.mark.parametrize("name, wanted", [
    ("measure_slow", {"measure-rate"}),
    ("balance_always", {"balancing"}),
    ("stale_record_used", {"bad-record"}),
])
def test_a_mutant_fails_only_its_check(tmp_path: Path, name: str, wanted: set[str]) -> None:
    assert failed("reference/firmware", tmp_path, patch=f"trusted/mutations/{name}.patch") == wanted


def test_a_snapshot_across_the_start_of_the_drive_does_not_spoil_the_soc(tmp_path: Path) -> None:
    """At this phase module 1 samples before the first tick of the drive and modules 2..4 after it."""
    assert failed("reference/firmware", tmp_path, 98_700) == set()
    sys.path[:0] = [str(REPO / "trusted/tools"), str(REPO / "trusted/common")]
    import check_bms

    logs = check_bms.load(tmp_path)
    truth = check_bms.truth_state(logs)
    errors = [abs(row[1] / 10 - check_bms.true_at(truth, row[0])["soc"] * 100)
              for row in check_bms.status_samples(logs[5]) if row[0] >= 17_000_000]
    assert max(errors) < 1.3  # was 1.57 of the 2 points allowed
