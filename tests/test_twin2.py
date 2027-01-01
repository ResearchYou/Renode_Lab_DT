"""Level 2 (2.1 of the course) on the native twin: reference, starter, mutants."""

from __future__ import annotations

import subprocess
from pathlib import Path

import lab_results
import pytest
import token_script as ts
import token_script2 as ts2
import twin
from labkit import matrix

ROOT = Path(__file__).resolve().parents[1]
MUTATIONS = ROOT / "tests/mutations"
SEEDS = (1, 4294967295)
TABLE = matrix.parse_expected((MUTATIONS / "EXPECTED_L2").read_text()).mutants
# The twin has no processor budget: it cannot judge a firmware that fails run-completes.
CLOCK = {"l2_waits_13ms", "l2_waits_10ms", "l2_never_answers"}     # nor a clock
ON_TWIN = sorted(n for n, e in TABLE.items() if e.always != {"run-completes"} and n not in CLOCK)


def failed(firmware: Path, seed: int, *, arm: bool = True) -> list[str]:
    return twin.failed(twin.verdicts2(firmware, seed, arm=arm))


def test_the_script_asks_what_the_rules_say():
    """The expected answers follow from a model of the rules, not from the table."""
    for seed in range(20):
        ring: list[tuple[int, bytes]] = []
        for request in ts2.build(seed):
            pair = (request.nonce, request.challenge)
            full = len(ring) == ts.RING_SIZE
            if request.fault in ("bad_crc", "bad_guard"):
                right = "ERR_CRC"
            elif request.command not in (ts.CMD_AUTH, ts.CMD_GET_INFO):
                right = "ERR_CMD"
            elif not request.is_auth:
                right = "OK"
            elif not request.touch:
                right = "ERR_TOUCH"
            elif pair in ring or (full and request.nonce < min(n for n, _ in ring)):
                right = "ERR_REPLAY"
            else:
                right = "OK"
                if request.label == "LOW_NONCE_SEVEN_PAIRS":
                    assert len(ring) == 7 and request.nonce < min(n for n, _ in ring)
                ring = (ring + [pair])[-ts.RING_SIZE:]
            assert request.expected == right, request.label
            assert not request.cut_after


@pytest.mark.parametrize("seed", SEEDS)
def test_reference_and_starter(seed):
    assert failed(ROOT / "reference/firmware-l2", seed) == []
    assert failed(ROOT / "firmware-l2", seed) == sorted(n.lower() for n in lab_results.LEVELS[2].starter_fails)


def test_every_mutant_has_a_line_and_every_check_a_mutant():
    assert set(TABLE) == {"l2_waits_10ms"} | {p.stem for p in MUTATIONS.glob("l2_*.patch")}
    assert {i for e in TABLE.values() for i in e.always} == {row["id"] for row in lab_results.LEVELS[2].rows()}


@pytest.mark.parametrize("name", ON_TWIN)
def test_mutant(name, tmp_path):
    subprocess.run([str(MUTATIONS / "apply.sh"), name, str(tmp_path)], check=True)
    for seed in SEEDS:
        found = set(failed(tmp_path / "reference/firmware-l2", seed))
        assert TABLE[name].always <= found <= TABLE[name].always | TABLE[name].sometimes


def test_the_arm_only_mutant_looks_right_on_the_host(tmp_path):
    subprocess.run([str(MUTATIONS / "apply.sh"), "l2_arm_no_ring", str(tmp_path)], check=True)
    assert failed(tmp_path / "reference/firmware-l2", 1, arm=False) == []


def test_the_drawn_check_names_the_first_one_that_was_not_refused(tmp_path):
    subprocess.run([str(MUTATIONS / "apply.sh"), "l2_plays_the_table", str(tmp_path)], check=True)
    verdicts = twin.verdicts2(tmp_path / "reference/firmware-l2", 1, arm=True)
    drawn = next(v for v in verdicts if v.name == "DRAWN_REPLAYS")
    assert not drawn.passed
    assert drawn.detail.startswith("a drawn replay after request ")
    assert "expected ERR_REPLAY counter" in drawn.detail
