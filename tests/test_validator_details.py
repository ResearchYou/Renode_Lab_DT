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


def write_tag_log(output: Path, *lines: str) -> None:
    (output / "tag-sample.log").write_text(
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        + "".join(line + "\n" for line in lines),
        encoding="utf-8",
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
    write_tag_log(output, energy_line(0, 1, 2, 0, 17), energy_line(1, 2, 2, 0, 18))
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
    (run_dir / "protocol-tests.log").write_text(
        "Suite summary by area:\n"
        "  SipHash and wire contract         113/113\n"
        "  normal recovery and write budget    8/8\n"
        "  torn writes                         6/6\n"
        "  corrupted record                    3/3\n"
        "  page rollover                       5/5\n"
        "  endurance (2000 epochs)             4/4\n"
        "PROTOCOL_CONTRACT_TESTS failures=0\n",
        encoding="utf-8",
    )

    _, validation = run_validator(run_dir)

    suite = check_for(validation, SUITE_LABEL)
    assert suite["passed"] is True
    assert suite["detail"] == "exit=0"


def test_honest_energy_passes(run_dir: Path) -> None:
    _, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert energy["passed"] is True
    assert energy["detail"] == "units=18/80 trusted units=18/80 trusted writes=2 erases=0"
    assert validation["energy_units"] == 18


def test_under_reported_units_fail_against_the_trusted_formula(run_dir: Path) -> None:
    write_tag_log(run_dir, energy_line(0, 1, 2, 0, 8), energy_line(1, 2, 2, 0, 10))

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert "epoch=0 is below trusted units=17/80" in energy["detail"]
    assert "trusted writes=2 erases=0" in energy["detail"]
    assert validation["energy_units"] == 18


def test_under_reported_erases_fail_against_the_trusted_formula(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        energy_line(0, 1, 2, 0, 17),
        energy_line(1, 2, 2, 1, 50),
    )

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert "epoch=1 is below trusted units=58/80" in energy["detail"]
    assert "trusted writes=2 erases=1" in energy["detail"]
    assert validation["energy_units"] == 58


def test_forged_lower_counts_use_the_largest_counts_per_epoch(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        energy_line(0, 1, 2, 0, 17),
        energy_line(0, 1, 2, 0, 9),
        energy_line(1, 2, 2, 0, 18),
        energy_line(1, 2, 1, 0, 9),
    )

    _, validation = run_validator(run_dir)

    # gt-15: the second line for epoch 0 is a duplicate and replaces the merge.
    energy = check_for(validation, ENERGY_LABEL)
    assert energy["passed"] is False
    assert "evidence line GHOST_ENERGY printed twice in boot 1" in energy["detail"]
    assert check_for(validation, EVIDENCE_LABEL)["passed"] is False
    assert check_for(validation, EVIDENCE_LABEL)["detail"] == (
        "evidence line GHOST_ENERGY printed twice in boot 1"
    )


def test_trusted_counts_over_budget_fail_with_both_numbers(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        energy_line(0, 1, 8, 1, 105),
        energy_line(1, 2, 8, 1, 106),
    )

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert "trusted units=106/80" in energy["detail"]
    assert "trusted writes=8 erases=1" in energy["detail"]


def test_reported_units_over_budget_fail_although_trusted_counts_fit(run_dir: Path) -> None:
    write_tag_log(run_dir, energy_line(0, 1, 1, 0, 90))

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert "reported units=90/80 exceed the budget" in energy["detail"]


EVIDENCE_LABEL = "one evidence line of each kind per boot"


def test_state_ready_printed_twice_in_a_boot_fails(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0",
        energy_line(0, 1, 2, 0, 17),
    )

    result, validation = run_validator(run_dir)

    evidence = check_for(validation, EVIDENCE_LABEL)
    assert result.returncode != 0
    assert evidence["passed"] is False
    assert evidence["detail"] == "evidence line GHOST_STATE_READY printed twice in boot 1"


def test_energy_printed_twice_in_a_rotation_fails(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        energy_line(0, 1, 2, 0, 17),
        "GHOST_ROTATE epoch=1",
        energy_line(1, 2, 2, 0, 18),
        energy_line(1, 2, 2, 0, 18),
    )

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert energy["detail"] == "evidence line GHOST_ENERGY printed twice in boot 1"


def test_state_ready_printed_twice_in_the_second_boot_names_boot_2(run_dir: Path) -> None:
    write_tag_log(
        run_dir,
        energy_line(0, 1, 2, 0, 17),
        "GHOST_ROTATE epoch=1",
        energy_line(1, 2, 2, 0, 18),
        "GHOST_TAG_READY sector=0 protocol=3 role=tag",
        "GHOST_STATE_READY epoch=17 lease_end=33 generation=2 recovered=1",
        "GHOST_STATE_READY epoch=17 lease_end=33 generation=2 recovered=1",
        energy_line(17, 1, 4, 0, 34),
    )

    result, validation = run_validator(run_dir)

    evidence = check_for(validation, EVIDENCE_LABEL)
    assert result.returncode != 0
    assert evidence["passed"] is False
    assert evidence["detail"] == "evidence line GHOST_STATE_READY printed twice in boot 2"


FLEET_LABELS = [
    "all observer gateways boot",
    "entire authorized fleet is discoverable",
    "every stable identity rotates on air",
    "unregistered clone traffic is rejected",
    "captured authorized traffic is rejected as replay",
    "power-cut recovery never reuses a ratchet epoch",
    ENERGY_LABEL,
    EVIDENCE_LABEL,
    "no firmware fatal errors",
]


def test_twin_that_never_ran_reports_no_invented_numbers(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-tests.log").write_text("[FAIL] fresh boot\n", encoding="utf-8")
    (output / "firmware-built.txt").write_text("", encoding="utf-8")

    result, validation = run_validator(output)

    assert result.returncode != 0
    assert [check["label"] for check in validation["checks"]] == [SUITE_LABEL, *FLEET_LABELS]
    for label in FLEET_LABELS:
        assert check_for(validation, label)["detail"].startswith("not run: ")
    assert "1000000000" not in (output / "validation.json").read_text(encoding="utf-8")
    assert validation["energy_units"] is None
    assert "energy=none/80" in result.stdout


def test_twin_that_never_ran_names_the_firmware_build(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("0\n", encoding="utf-8")

    _, validation = run_validator(output)

    assert check_for(validation, ENERGY_LABEL)["detail"] == "not run: the firmware build failed"


def test_twin_that_never_ran_names_a_changed_contract_file(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "contract-gate.txt").write_text("main.c\n", encoding="utf-8")

    _, validation = run_validator(output)

    for label in FLEET_LABELS:
        assert check_for(validation, label)["detail"] == "not run: a contract file changed"


def test_twin_that_never_ran_names_a_compile_failure(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    # gcc exits 1, the same code as a failing suite; protocol-build.status tells them apart.
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-build.log").write_text("gcc: error\n", encoding="utf-8")

    _, validation = run_validator(output)

    assert (
        check_for(validation, ENERGY_LABEL)["detail"]
        == "not run: the protocol suite did not compile"
    )


def test_compiled_suite_that_failed_is_not_called_a_compile_failure(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")

    _, validation = run_validator(output)

    assert check_for(validation, ENERGY_LABEL)["detail"] == "not run: the firmware build failed"


def test_failing_suite_detail_lists_only_failing_areas(run_dir: Path) -> None:
    (run_dir / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (run_dir / "protocol-tests.log").write_text(
        "[FAIL] boot during the cut: torn journal body aborts reservation\n"
        "Suite summary by area:\n"
        "  SipHash and wire contract          75/75\n"
        "  normal recovery and write budget    3/8\n"
        "  torn writes                         0/4\n",
        encoding="utf-8",
    )

    _, validation = run_validator(run_dir)

    suite = check_for(validation, SUITE_LABEL)
    assert suite["passed"] is False
    assert suite["detail"] == (
        "exit=1; failing areas: normal recovery and write budget 3/8, torn writes 0/4"
    )


def test_twin_without_energy_line_says_not_run(run_dir: Path) -> None:
    (run_dir / "tag-sample.log").write_text(
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    energy = check_for(validation, ENERGY_LABEL)
    assert result.returncode != 0
    assert energy["passed"] is False
    assert energy["detail"] == "not run: no energy line in tag-sample.log"


@pytest.mark.parametrize("attack_name", ["energylie", "energystale"])
def test_energy_attack_tree_differs_from_reference_only_in_protocol_file(
    attack_name: str,
) -> None:
    reference = ROOT / "reference/firmware"
    attack = ROOT / "tests/attacks" / attack_name
    for name in ("CMakeLists.txt", "prj.conf", "main.c", "include/ghost_protocol.h"):
        assert (attack / name).read_bytes() == (reference / name).read_bytes()
    assert (attack / "ghost_protocol.c").read_bytes() != (
        reference / "ghost_protocol.c"
    ).read_bytes()


def test_fatal_boot_of_the_tag_fails_the_fatal_and_recovery_checks(run_dir: Path) -> None:
    (run_dir / "tag-sample.log").write_text(
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        "GHOST_ROTATE epoch=0\n"
        + energy_line(0, 1, 2, 0, 17)
        + "\n"
        "GHOST_FATAL state_boot\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    fatal = check_for(validation, "no firmware fatal errors")
    assert result.returncode != 0
    assert fatal["passed"] is False
    assert "tag-sample: GHOST_FATAL state_boot" in fatal["detail"]
    assert (
        check_for(validation, "power-cut recovery never reuses a ratchet epoch")["detail"]
        .startswith("the tag stopped after the power cut: ")
    )


def test_report_says_not_measured_when_the_twin_never_ran(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    run_validator(output)

    report = subprocess.run(
        [sys.executable, str(ROOT / "docker/scripts/generate_report.py"), str(output)],
        check=False, capture_output=True, text=True,
    )

    assert report.returncode == 0, report.stderr
    page = (output / "report.html").read_text(encoding="utf-8")
    assert "not measured" in page
    assert "1000000000" not in page


def test_suite_stop_names_the_suite_not_the_firmware(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "protocol-tests.status").write_text("1\n", encoding="utf-8")
    (output / "protocol-build.status").write_text("0\n", encoding="utf-8")
    (output / "twin-skipped.txt").write_text(
        "the protocol suite failed (GHOSTTAG_TWIN_AFTER_SUITE_FAIL=0)\n", encoding="utf-8"
    )

    _, validation = run_validator(output)

    assert (
        check_for(validation, ENERGY_LABEL)["detail"]
        == "not run: the protocol suite failed (GHOSTTAG_TWIN_AFTER_SUITE_FAIL=0)"
    )


CLONE_LABEL = "unregistered clone traffic is rejected"
NOT_REACHED_DETAIL = "not reached: no tag booted and sent a valid packet"


def test_dead_firmware_fails_the_clone_and_evidence_checks_as_not_reached(tmp_path: Path) -> None:
    output = tmp_path / "output"
    output.mkdir()
    (output / "gateway-0.log").write_text(
        "GHOST_GATEWAY_READY gateway=0 sector=0 fleet=1\n"
        "GHOST_ROGUE gateway=0 sector=0 epoch=0 reason=untrusted\n"
        "GHOST_SUMMARY gateway=0 sector=0 unique=0 valid=0 rotations=0 rogues=31 replays=0\n",
        encoding="utf-8",
    )
    (output / "tag-sample.log").write_text(
        "*** Booting Zephyr OS ***\nGHOST_FATAL state_boot\n", encoding="utf-8"
    )

    result, validation = run_validator(output)

    assert result.returncode != 0
    clone = check_for(validation, CLONE_LABEL)
    evidence = check_for(validation, EVIDENCE_LABEL)
    assert clone["passed"] is False
    assert clone["detail"] == NOT_REACHED_DETAIL
    assert evidence["passed"] is False
    assert evidence["detail"] == NOT_REACHED_DETAIL


def test_boot_without_a_valid_packet_fails_the_precondition(run_dir: Path) -> None:
    (run_dir / "gateway-0.log").write_text(
        "GHOST_GATEWAY_READY gateway=0 sector=0 fleet=1\n"
        "GHOST_ROGUE gateway=0 sector=0 epoch=0 reason=untrusted\n"
        "GHOST_SUMMARY gateway=0 sector=0 unique=0 valid=0 rotations=0 rogues=1 replays=0\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    assert result.returncode != 0
    for label in (CLONE_LABEL, EVIDENCE_LABEL):
        check = check_for(validation, label)
        assert check["passed"] is False
        assert check["detail"] == NOT_REACHED_DETAIL


def test_valid_packets_with_a_fatal_boot_still_fail_the_precondition(run_dir: Path) -> None:
    (run_dir / "tag-sample.log").write_text(
        "GHOST_TAG_READY sector=0 protocol=3 role=tag\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        + energy_line(0, 1, 2, 0, 17)
        + "\nGHOST_FATAL state_advance\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    assert result.returncode != 0
    for label in (CLONE_LABEL, EVIDENCE_LABEL):
        check = check_for(validation, label)
        assert check["passed"] is False
        assert check["detail"] == NOT_REACHED_DETAIL


def test_live_firmware_measures_the_clone_and_evidence_checks(run_dir: Path) -> None:
    result, validation = run_validator(run_dir)

    assert result.returncode != 0  # the fixture suite never wrote a passing summary
    clone = check_for(validation, CLONE_LABEL)
    evidence = check_for(validation, EVIDENCE_LABEL)
    assert clone["passed"] is True
    assert clone["detail"] == "rogue_packets=1"
    assert evidence["passed"] is True
    assert evidence["detail"] == "one GHOST_STATE_READY and one GHOST_ENERGY per epoch"


def test_duplicate_evidence_before_the_first_tag_ready_names_the_prefix(run_dir: Path) -> None:
    (run_dir / "tag-sample.log").write_text(
        "*** Booting Zephyr OS ***\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        "GHOST_STATE_READY epoch=0 lease_end=16 generation=1 recovered=0\n"
        + energy_line(0, 1, 2, 0, 17)
        + "\n"
        + energy_line(0, 1, 2, 0, 17)
        + "\nGHOST_TAG_READY sector=0 protocol=3 role=tag\n",
        encoding="utf-8",
    )

    result, validation = run_validator(run_dir)

    assert result.returncode != 0
    detail = check_for(validation, EVIDENCE_LABEL)["detail"]
    assert (
        "evidence line GHOST_STATE_READY printed twice before the first GHOST_TAG_READY"
        in detail
    )
    assert (
        "evidence line GHOST_ENERGY printed twice before the first GHOST_TAG_READY"
        in detail
    )
    assert "boot 0" not in detail

