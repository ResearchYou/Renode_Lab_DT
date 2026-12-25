"""docs/margins.json, and the tool that writes it."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

import margins
from host_twin import REFERENCE, ROOT


@pytest.fixture(scope="module")
def written() -> dict:
    return json.loads(margins.MARGINS.read_text())


def test_every_check_is_accounted_for(written: dict) -> None:
    named = {row["check"] for row in written["margins"] + written["counted"]}
    assert named | set(written["not_numeric"]) == set(
        yaml.safe_load((ROOT / "scenario.yaml").read_text())["checks"])
    assert not named & set(written["not_numeric"])


def test_rows_follow_from_their_own_numbers(written: dict) -> None:
    for row in written["margins"] + written["counted"]:
        distance = row["limit"] - row["worst"] if row["sense"] == "max" else row["worst"] - row["limit"]
        assert row["margin"] == pytest.approx(distance / abs(row["limit"]), abs=1e-3), row
        assert row["margin"] >= (0.25 if row in written["margins"] else 0), row


def test_counted_limits_carry_reason_and_five_solutions(written: dict) -> None:
    for row in written["counted"]:
        assert "problem.md" in row["reason"]
        assert len(set(row["solutions"])) >= 5


def test_the_reference_meets_the_counted_limits_and_a_spendthrift_does_not(tmp_path: Path) -> None:
    good = margins.solutions([REFERENCE], [0], tmp_path / "good")[0]
    assert margins.meets(good)
    assert (good["units"], good["writes"], good["erases"], good["epochs"], good["tag1_epochs"]) == (75, 250, 1, 4, 5)

    tree = shutil.copytree(REFERENCE, tmp_path / "short")
    header = tree / "include/ghost_protocol.h"
    text = header.read_text()
    assert "GHOST_RATCHET_LEASE_EPOCHS 16u" in text
    header.write_text(text.replace("GHOST_RATCHET_LEASE_EPOCHS 16u", "GHOST_RATCHET_LEASE_EPOCHS 15u"))
    counts = margins.endurance_counts(tree, tmp_path / "short-suite")
    assert counts["writes"] > 252 and counts["suite"] != 0
