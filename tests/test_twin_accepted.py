"""Level 1 gateways in the twin, and that the check of tests/twin_check.py can fail."""
from pathlib import Path

import pytest

import twin_check
import twin_run

ROOT = Path(__file__).resolve().parents[1]


def test_the_check_sees_a_gateway_that_forwards_broken_replies(tmp_path):
    binary = twin_run.build(ROOT / "trusted" / "smoke" / "gw", tmp_path / "build")
    assert twin_run.run(binary, 1, 1, tmp_path / "s1") == []
    wrong = twin_check.problems(tmp_path / "s1", 1)
    for kind in ("silent", "bad_crc", "truncated", "wrong_addr", "wrong_func"):
        assert any(f" {kind}:" in line for line in wrong), kind
