"""SCENARIO.md and INSTRUCTOR.md say what the table and the levels say."""
from __future__ import annotations

import re

import table
import yaml

from test_statement import ROOT


def test_scenario_page_has_every_check_with_its_weight_and_is_one_page():
    text = (ROOT / "docs" / "SCENARIO.md").read_text()
    rows = dict(re.findall(r"^\| `([a-z-]+)` \| [12/]+ \| \w+ \| (\d) \|", text, re.M))
    assert {k: int(v) for k, v in rows.items()} == {
        r.id: max(r.weights) for r in table.ROWS}
    assert len(text.splitlines()) <= 60


def test_instructor_says_what_each_level_teaches_and_how_long_it_takes():
    text = (ROOT / "docs" / "INSTRUCTOR.md").read_text()
    for phrase in ("## What each level teaches", "## Typical wrong drivers", "An evaluation takes about",
                   "**Level 1**", "**Level 2**"):
        assert phrase in text
    assert "not written yet" not in text


def test_estimated_minutes_has_the_three_readers():
    doc = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    assert set(doc["estimated_minutes"]) == {"novice", "intermediate", "expert"}
