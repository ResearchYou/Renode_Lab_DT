"""docs/margins.json: complete, consistent with its own numbers, and a quarter of every limit."""

import json
from pathlib import Path

import margins
import pytest
import validate

DOC = json.loads((Path(__file__).resolve().parents[3] / "docs" / "margins.json").read_text())


def test_every_check_is_accounted_for():
    assert {row["check"] for row in DOC["margins"]} == set(validate.FLIGHT_IDS)
    assert set(DOC["not_numeric"]) == set(validate.CHECKS) - set(validate.FLIGHT_IDS)


@pytest.mark.parametrize("row", DOC["margins"], ids=lambda row: f"{row['check']}-{row['quantity'][:30]}-{row['sense']}")
def test_the_margin_follows_from_its_numbers_and_is_a_quarter(row):
    gap = row["limit"] - row["worst"] if row["sense"] == "max" else row["worst"] - row["limit"]
    assert row["margin"] == pytest.approx(gap / abs(row.get("scale", row["limit"])), abs=0.001)
    # The o12 rows are the three reference rows (two flights: one stuck, one missing) at each of
    # three levels: 18 flights for most rows and 9 for the rows judged on one fault kind only.
    assert row["margin"] >= 0.25 and row["draws"] >= 9


def test_the_worst_draw_is_kept_on_either_side():
    key = ("c", "q", "m")
    rows = margins.table([(1, [(*key, "max", 1.0, None, 0.2), (*key, "min", -1.0, None, 0.2)]),
                          (2, [(*key, "max", 1.0, None, 0.5), (*key, "min", -1.0, None, 0.5)]),
                          (3, [(*key, "max", 1.0, None, -0.4), (*key, "min", -1.0, None, -0.4)])])
    assert [(row["worst"], row["worst_draw"], row["margin"], row["draws"]) for row in rows] == [
        (0.5, "seed 2", 0.5, 3), (-0.4, "seed 3", 0.6, 3)]
