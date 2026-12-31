"""margins.py on shifts of the host twin: rows that follow from their own numbers, and no margins from a failed run."""
import json

import margins
import pytest


def run_of(logs, passed=True):
    (logs.parent / "results.json").write_text(json.dumps(
        {"passed": passed, "run": {"seed": 11, "renode_cpu_s": 90.0}}))
    if logs.name != "logs":
        (logs.parent / "logs").symlink_to(logs)
    return logs.parent


def test_rows_of_the_reference(shift):
    rows = {(row["check"], row["quantity"]): row for row in margins.margins([(3, run_of(shift))] * 2)}
    assert {check for check, _ in rows} == {"run-completes", "cluster-period", "door-routing", "no-flood", "uds-timing", "uds-read",
                                         "timeout"}
    for row in rows.values():
        assert row["margin"] == pytest.approx((row["limit"] - row["worst"]) / row["limit"], abs=1e-3)
        assert row["draws"] == 2
    assert rows["run-completes", "processor time of the simulation"]["margin"] == 0.625
    assert min(row["margin"] for row in rows.values()) >= 0.25


def test_a_failed_run_gives_no_margins(shift):
    with pytest.raises(SystemExit, match="did not pass"):
        margins.margins([(3, run_of(shift, passed=False))])
