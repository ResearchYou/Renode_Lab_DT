"""The matrix never calls a run a match that did not judge anything."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import halo_check  # noqa: E402
import matrix_rows  # noqa: E402

ROWS = matrix_rows.parse_expected(
    "# comment\n"
    "reference L2 FAIL: none\n"
    "slow L2 FAIL: hk-deadline hk-latency sometimes: uplink (phase)\n"
    "same L2 SURVIVES: equivalent, with a (reason)\n"
)


def log(*failed: str, void: str = "") -> str:
    lines = [f"{i}: {'FAIL' if i in failed else 'PASS'} detail" for i in matrix_rows.CHECK_IDS]
    return "\n".join(["building", "== checks (clean log)", *lines] + ([f"VOID: {void}"] if void else []))


@pytest.mark.parametrize("name, failed, ok", [
    ("reference", (), True), ("reference", ("trace",), False),
    ("slow", ("hk-deadline", "hk-latency"), True),
    ("slow", ("hk-deadline", "hk-latency", "uplink"), True),
    ("slow", ("hk-deadline",), False),
    ("slow", ("hk-deadline", "hk-latency", "science"), False),
    ("same", (), True), ("same", ("hk-consistent",), False),
])
def test_compare(name: str, failed: tuple[str, ...], ok: bool) -> None:
    assert matrix_rows.compare(name, ROWS[name], log(*failed))[0] is ok


def test_a_run_without_a_verdict_is_a_mismatch() -> None:
    for text in ("", "west build failed", log().replace("trace: PASS detail", ""),
                 log(void="no end line")):
        ok, line = matrix_rows.compare("reference", ROWS["reference"], text)
        assert not ok and line.endswith("MISMATCH")


def test_a_run_the_firmware_ended_has_one_line() -> None:
    rows = matrix_rows.parse_expected("flood L2 FAIL: run-completes\nreference L2 FAIL: none\n")
    ended = "building\n== checks (clean log)\nrun-completes: FAIL the bus controller did not log its end"
    assert matrix_rows.compare("flood", rows["flood"], ended)[0]
    assert not matrix_rows.compare("reference", rows["reference"], ended)[0]
    assert not matrix_rows.compare("flood", rows["flood"], log())[0]


def test_the_real_file_parses_and_uses_the_validators_ids() -> None:
    rows = matrix_rows.parse_expected(matrix_rows.EXPECTED.read_text())
    assert "reference" in rows and "starter" in rows
    assert set(matrix_rows.CHECK_IDS) == {"run-completes"} | {c[0] for c in halo_check.CHECKS}


def test_bad_rows_are_refused() -> None:
    for text in ("a L2 FAIL: hk-deadlin", "a L1 FAIL: none", "a L2 FAIL: none\na L2 FAIL: none"):
        with pytest.raises(ValueError):
            matrix_rows.parse_expected(text)


def test_the_starter_baseline_is_what_the_starter_row_leaves() -> None:
    repo = Path(__file__).resolve().parents[3]
    failed = matrix_rows.parse_expected(matrix_rows.EXPECTED.read_text())["starter"].must
    passed = ["build", *(i for i in matrix_rows.CHECK_IDS if i not in failed)]
    scenario = (repo / "scenario.yaml").read_text().partition("\nbaseline:\n")[2]
    assert [line[4:] for line in scenario.splitlines() if line.startswith("  - ")] == passed
    harness = (repo / "trusted/harness/lab_results.py").read_text()
    declared = re.search(r"STARTER_BASELINE = \[(.*?)\]", harness, re.DOTALL)
    assert declared is not None and re.findall(r'"([a-z-]+)"', declared.group(1)) == passed
