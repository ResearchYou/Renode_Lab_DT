from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
VALIDATOR = ROOT / "docker/scripts/validate_swarm.py"
SUITE_LABEL = "protocol, persistence, and endurance suite"
ENERGY_LABEL = "flash and advertising energy stays within budget"


def run_validator(output: Path) -> tuple[subprocess.CompletedProcess[str], dict]:
    env = os.environ.copy()
    env.update({"OUTPUT_DIR": str(output), "TAG_COUNT": "1", "GATEWAY_COUNT": "1"})
    result = subprocess.run(
        [sys.executable, str(VALIDATOR)],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    return result, json.loads((output / "validation.json").read_text(encoding="utf-8"))


def check_for(validation: dict, label: str) -> dict:
    return next(check for check in validation["checks"] if check["label"] == label)


def energy_line(epoch: int, advertisements: int, writes: int, erases: int, units: int) -> str:
    return (
        f"GHOST_ENERGY epoch={epoch} advertisements={advertisements} "
        f"writes={writes} erases={erases} units={units}"
    )


@pytest.fixture
def run_dir(tmp_path: Path) -> Path:
    output = tmp_path / "output"
    output.mkdir()
    (output / "gateway-0.log").write_text(
        "GHOST_GATEWAY_READY gateway=0 sector=0 fleet=1\n"
        "GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=0 eid=0000000000000000 first=1\n"
        "GHOST_SIGHT gateway=0 tag=1 sector=0 epoch=1 eid=1111111111111111 rotated=1\n"
        "GHOST_ROGUE gateway=0 sector=0 epoch=1 reason=untrusted\n"
        "GHOST_REPLAY gateway=0 tag=1 sector=0 epoch=0 last=1\n"
        "GHOST_SUMMARY gateway=0 sector=0 unique=1 valid=2 rotations=1 rogues=1 replays=1\n",
        encoding="utf-8",
    )
    (output / "tag-sample.log").write_text(
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        + energy_line(0, 1, 2, 0, 17)
        + "\n"
        + energy_line(1, 2, 2, 0, 18)
        + "\n",
        encoding="utf-8",
    )
    return output


def test_changed_contract_file_is_named_in_the_first_check(run_dir: Path) -> None:
    (run_dir / "contract-gate.txt").write_text("main.c\n", encoding="utf-8")

    result, validation = run_validator(run_dir)

    suite = check_for(validation, SUITE_LABEL)
    assert result.returncode != 0
    assert suite["passed"] is False
    assert "contract file changed: main.c" in suite["detail"]
    assert "the diff is in the run log" in suite["detail"]
    assert "exit=127" not in suite["detail"]


def test_missing_status_without_gate_says_not_run(run_dir: Path) -> None:
    result, validation = run_validator(run_dir)

    suite = check_for(validation, SUITE_LABEL)
    assert result.returncode != 0
    assert suite["passed"] is False
    assert suite["detail"] == "not run (the build stopped earlier; see the log)"


def test_zero_contract_status_fails_the_suite(run_dir: Path) -> None:
    (run_dir / "protocol-tests.status").write_text("0\n", encoding="utf-8")

    _, validation = run_validator(run_dir)

    suite = check_for(validation, SUITE_LABEL)
    assert suite["passed"] is True
    assert suite["detail"] == "exit=0"


def test_honest_energy_passes(run_dir: Path) -> None:
    _, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert energy["passed"] is True
    assert energy["detail"] == "units=18/80"
    assert validation["energy_units"] == 18


def test_energy_below_the_twin_counters_fails(run_dir: Path) -> None:
    (run_dir / "tag-sample.log").write_text(
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        + energy_line(0, 1, 2, 0, 0)
        + "\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert (
        energy["detail"]
        == "units=0 but this boot's own counters already cost 17 "
        "(writes=2 erases=0 advertisements=1)"
    )
    assert validation["energy_units"] == 17