"""docs/margins.json and the Margins table of docs/INSTRUCTOR.md agree and cover every check."""
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
DOC = json.loads((ROOT / "docs" / "margins.json").read_text(encoding="ascii"))


def test_every_check_is_accounted_for_once():
    checks = set(yaml.safe_load((ROOT / "scenario.yaml").read_text(encoding="utf-8"))["checks"])
    named = {row["check"] for row in DOC["margins"]}
    assert named | set(DOC["not_numeric"]) == checks
    assert not named & set(DOC["not_numeric"])


def test_rows_follow_from_their_own_numbers():
    for row in DOC["margins"]:
        distance = row["limit"] - row["worst"] if row["sense"] == "max" else row["worst"] - row["limit"]
        assert row["margin"] == pytest.approx(distance / row["limit"], abs=1e-3), row
        assert row["margin"] >= 0.25 and row["draws"] >= 200, row


def test_the_table_is_the_file():
    page = (ROOT / "docs" / "INSTRUCTOR.md").read_text(encoding="utf-8")
    table = page.split("<!-- margins -->\n")[1].split("<!-- /margins -->")[0].splitlines()[2:]
    assert len(table) == len(DOC["margins"])
    for line, row in zip(table, DOC["margins"]):
        assert line.startswith(f"| {row['level']} | `{row['check']}` | {row['quantity']} |")
        assert line.endswith(f"| {row['draws']} | {100 * row['margin']:.1f} % |")


def test_the_added_measure_changes_no_verdict():
    import margins
    plan = margins.panel.draw(2, 7)
    result, meas, verdict = margins.panel.evaluate(margins.panel.fly(plan, "reference"), plan)
    assert verdict == "pass" and 0 <= meas["buzzer"] < 25
    result, _, _ = margins.panel.evaluate(margins.panel.fly(plan, "buzzer_same_period"), plan)
    assert result["buzzer"]
