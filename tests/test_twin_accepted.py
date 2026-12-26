"""The two accepted level 1 gateways in the twin, and that the check of tests/twin_check.py can fail."""
from pathlib import Path

import pytest

import twin_check
import twin_run

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("gateway", ["poll_200", "threads_450"])
def test_an_accepted_gateway_answers_every_request_of_level_1(gateway, tmp_path):
    binary = twin_run.build(ROOT / "accepted" / gateway, tmp_path / "build")
    for seed in (1, 2, 3, 17, 113):
        out = tmp_path / f"s{seed}"
        assert twin_run.run(binary, seed, 1, out) == []
        assert twin_check.problems(out, seed) == []


def test_the_check_sees_a_gateway_that_forwards_broken_replies(tmp_path):
    binary = twin_run.build(ROOT / "trusted" / "smoke" / "gw", tmp_path / "build")
    assert twin_run.run(binary, 1, 1, tmp_path / "s1") == []
    wrong = twin_check.problems(tmp_path / "s1", 1)
    for kind in ("silent", "bad_crc", "truncated", "wrong_addr", "wrong_func"):
        assert any(f" {kind}:" in line for line in wrong), kind


@pytest.mark.parametrize("gateway", ["poll_200", "threads_450"])
def test_an_accepted_tree_has_no_branch_for_the_twin(gateway):
    for path in sorted((ROOT / "accepted" / gateway / "src").glob("*.[ch]")):
        conditionals = [line for line in path.read_text().splitlines() if line.startswith(("#if", "#el"))]
        assert all(line.startswith("#ifndef RTU_RX_H") for line in conditionals), path.name
