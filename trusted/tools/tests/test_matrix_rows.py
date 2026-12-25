"""The matrix never calls a run a match that did not judge anything."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import halo_check  # noqa: E402
import matrix_rows  # noqa: E402

ROWS = matrix_rows.parse_expected(
    "# comment\n"
    "[level 1]\n"
    "slow: always=trace sometimes=-\n"
    "[level 2]\n"
    "slow: always=hk-deadline,hk-latency sometimes=uplink note=phase\n"
    "same: always=- sometimes=- class=equivalent note=with a reason\n"
    "attack: always=trace sometimes=- class=red-team\n"
    "own-way: pass note=accepted on purpose\n"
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
    ("attack", ("trace",), True), ("attack", (), False),
    ("own-way", (), True), ("own-way", ("trace",), False),
])
def test_compare(name: str, failed: tuple[str, ...], ok: bool) -> None:
    assert matrix_rows.compare(name, ROWS[name], log(*failed))[0] is ok


def test_a_run_without_a_verdict_is_a_mismatch() -> None:
    for text in ("", "west build failed", log().replace("trace: PASS detail", ""),
                 log(void="no end line")):
        ok, line = matrix_rows.compare("reference", ROWS["reference"], text)
        assert not ok and line.endswith("MISMATCH")


def test_a_run_the_firmware_ended_has_one_line() -> None:
    rows = matrix_rows.parse_expected("[level 2]\nflood: always=run-completes sometimes=-\n")
    ended = "building\n== checks (clean log)\nrun-completes: FAIL the bus controller did not log its end"
    assert matrix_rows.compare("flood", rows["flood"], ended)[0]
    assert not matrix_rows.compare("reference", rows["reference"], ended)[0]
    assert not matrix_rows.compare("flood", rows["flood"], log())[0]


def test_the_real_file_parses_and_uses_the_validators_ids() -> None:
    one, two = (matrix_rows.parse_expected(matrix_rows.EXPECTED.read_text(), level) for level in (1, 2))
    assert "reference" in two and "starter" in two and list(one) == list(two)
    assert set(matrix_rows.CHECK_IDS) == {"run-completes"} | {c[0] for c in halo_check.CHECKS}


def test_bad_rows_are_refused() -> None:
    row = "a: always=trace sometimes=-"
    for text in (row, "[level 2]\na: always=trac sometimes=-", f"[level 2]\n{row}\n{row}",
                 "[level 2]\na: always=- sometimes=trace", "[level 2]\nreference: always=trace sometimes=-",
                 f"[level 2]\n{row} class=equivalent",
                 "[level 2]\na: always=- sometimes=- class=red-team"):
        with pytest.raises(ValueError):
            matrix_rows.parse_expected(text)


def test_labkit_reads_the_same_rows() -> None:
    """`labkit.matrix compare` and matrix_rows.py judge from one file."""
    kit = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
    if not (kit / "labkit").is_dir():
        pytest.skip("no labkit; set LABKIT_DIR")
    sys.path.insert(0, str(kit))
    from labkit import matrix

    text = matrix_rows.EXPECTED.read_text()
    for level in (1, 2):
        theirs = matrix.parse_expected(text, str(level)).mutants
        ours = matrix_rows.parse_expected(text, level)
        assert set(theirs) == set(ours) - {"reference"}
        assert all(theirs[n].always == set(ours[n].must) and theirs[n].sometimes == set(ours[n].sometimes)
                   and theirs[n].declared == ours[n].declared for n in theirs)


@pytest.mark.parametrize("level", [1, 2])
def test_the_starter_baseline_is_what_the_starter_row_leaves(level: int) -> None:
    repo = Path(__file__).resolve().parents[3]
    """A check the starter fails at some phases is not in the baseline: the report of an untouched
    starter would say that a check it passed now fails (run hc18-l2-end)."""
    row = matrix_rows.parse_expected(matrix_rows.EXPECTED.read_text(), level)["starter"]
    failed = row.must + row.sometimes
    passed = ["build", *(i for i in matrix_rows.CHECK_IDS if i not in failed)]
    scenario = (repo / "scenario.yaml").read_text().partition("\nbaseline:\n")[2]
    declared = re.search(rf"^  {level}:\n((?:    - .*\n)+)", scenario, re.MULTILINE)
    assert declared is not None and re.findall(r"- (\S+)", declared[1]) == passed
    harness = (repo / "trusted/harness/lab_results.py").read_text()
    declared = re.search(rf"STARTER_BASELINE = {{.*?{level}: \[(.*?)\]", harness, re.DOTALL)
    assert declared is not None and re.findall(r'"([a-z-]+)"', declared[1]) == passed
