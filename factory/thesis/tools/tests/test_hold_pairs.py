"""The pair of rows differs in the hold alone, and the comparison sees a file, a verdict and a check that differ."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import hold_pairs  # noqa: E402


def test_the_two_rows_differ_in_the_hold_alone():
    lines = ["reference-graded\treference\t\n", "reference@s4\tbase=base overlay=reference\tCL_SEED=4 X=1\n", "other@s1\tother\tCL_SEED=1\n"]
    lifted, held = (row.split("\t") for row in hold_pairs.pair(lines))
    assert lifted == ["lifted@s4", "base=base overlay=reference", "CL_SEED=4 X=1"]
    assert held == ["held@s4", lifted[1], lifted[2] + " LAB_HOLD=1"]
    assert hold_pairs.pair(["reference-graded\treference\t\n"]) == ["lifted@1\treference", "held@1\treference\tLAB_HOLD=1"]


def flown(folder, label, uart, passed=True, log="HELD 1 1 \n"):
    row = folder / "runs/output/batch" / label
    row.mkdir(parents=True)
    (row / "uart.log").write_text(uart)
    (row / "log.txt").write_text(log)
    (row / "results.json").write_text(json.dumps({"verdict": "pass" if passed else "fail", "checks": [{"id": "a", "passed": passed}],
                                                  "run": {"renode_wall_seconds": 3.0}}))


def test_a_difference_is_seen(tmp_path):
    flown(tmp_path / "same", "lifted@s1", "x", log="HELD \n")
    flown(tmp_path / "same", "held@s1", "x")
    found = hold_pairs.compare(tmp_path / "same")
    assert found["same_verdict"] and not found["differ"] and found["files"] == 1 and found["lifts"] == 2
    flown(tmp_path / "other", "lifted@s1", "x")
    flown(tmp_path / "other", "held@s1", "y", passed=False)
    found = hold_pairs.compare(tmp_path / "other")
    assert not found["same_verdict"] and found["differ"] == ["uart.log"]
