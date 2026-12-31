"""docs/margins.json and the Margins table of docs/INSTRUCTOR.md agree and cover every check."""
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
import margins  # noqa: E402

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
        assert row["draws"] >= 200, row


def test_the_table_is_the_file():
    page = (ROOT / "docs" / "INSTRUCTOR.md").read_text(encoding="utf-8")
    assert page.split("<!-- margins -->\n")[1].split("\n<!-- /margins -->")[0].splitlines() == margins.table(DOC["margins"])


def test_a_value_past_its_limit_has_a_negative_margin():
    late = (1, "x", {"restart after a fault": (30_000, 126_000)})
    row, = (r for r in margins.rows([late] + [(n, "y", dict.fromkeys(margins.LIMITS, (50_000, 50_001))) for n in (1, 2)], "")
            if r["check"] == "restart")
    assert row["worst"] == 126_000 and row["worst_draw"] == "x" and row["margin"] == pytest.approx(-0.2)
