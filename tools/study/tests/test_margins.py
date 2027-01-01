"""docs/margins.json: complete, consistent with its own numbers, and a quarter of every limit.

Both kinds of rows live in the file: the native 600-draw statistics and the flights on the
images, told apart by the drawn field (native... / Renode, ...). Native rows need at least 300
draws, image rows at least 9 (3 for the delay after a jump, which only level 2's third flight has,
and which has a native row of its own), and the image's worst value of a quantity must lie inside what the
native draws saw.
"""

import json
from pathlib import Path

import margins
import pytest
import validate

DOC = json.loads((Path(__file__).resolve().parents[3] / "docs" / "margins.json").read_text())
NATIVE = [row for row in DOC["margins"] if str(row.get("drawn", "")).startswith("native")]
IMAGE = [row for row in DOC["margins"] if str(row.get("drawn", "")).startswith("Renode")]
# The rule of item (h) of factory/SCENARIO_CONTRACT.md, class noise. The gate has the same numbers;
# they are stated once here because the study tools import nothing from the hub.
MIN_SIGMA = 4.5
MIN_SIGMA_ACCEPTED = 4.0
MIN_NOISE_DRAWS = 2000
MAX_KURTOSIS = 0.5


def test_every_check_is_accounted_for():
    assert {row["check"] for row in DOC["margins"]} == set(validate.FLIGHT_IDS)
    assert set(DOC["not_numeric"]) == set(validate.CHECKS) - set(validate.FLIGHT_IDS)


def test_both_kinds_are_kept_and_every_row_says_where_it_was_measured():
    assert len(NATIVE) + len(IMAGE) == len(DOC["margins"])
    assert NATIVE and IMAGE
    assert isinstance(DOC["image"], list) and DOC["image"]
    assert DOC["commit"] == DOC["image_commit"] and DOC["native_commit"]
    assert "underdeck:" in " ".join(DOC["image"])
    assert all(tag.split(":", 1)[1] for tag in DOC["image"])


@pytest.mark.parametrize("row", DOC["margins"],
                         ids=lambda row: f"{row['check']}-{row['quantity'][:30]}-{row['sense']}-"
                                         f"{'native' if str(row.get('drawn', '')).startswith('native') else 'image'}-"
                                         f"{row.get('solution', 'reference')}")
def test_the_margin_follows_from_its_numbers_and_is_a_quarter_or_a_noise_rule(row):
    gap = row["limit"] - row["worst"] if row["sense"] == "max" else row["worst"] - row["limit"]
    assert row["margin"] == pytest.approx(gap / abs(row.get("scale", row["limit"])), abs=0.001)
    if row.get("class") == "noise":
        assert row["sd"] > 0
        sigma = {"max": 1, "min": -1}[row["sense"]] * (row["limit"] - row["mean"]) / row["sd"]
        assert row["sigma"] == pytest.approx(sigma, abs=0.05)
        need = MIN_SIGMA_ACCEPTED if row.get("solution") not in (None, "reference") else MIN_SIGMA
        assert sigma >= need, row
        assert row["draws"] >= MIN_NOISE_DRAWS, row["draws"]
        assert row["failures"] == 0
        assert abs(row["kurtosis"]) <= MAX_KURTOSIS
        assert str(row["noise_evidence"]).strip()
        assert row["worst_draw"]
    else:
        assert row["margin"] >= 0.25
    native = str(row["drawn"]).startswith("native")
    assert row["draws"] >= (300 if native else 3 if margins.of_the_jump(row) else 9), row["drawn"]


def test_the_delay_after_a_jump_has_native_draws():
    assert len([row for row in NATIVE if margins.of_the_jump(row)]) == 1


def test_the_image_worst_lies_inside_the_native_range_where_both_have_it():
    key = lambda row: (row["check"], row["quantity"], row["sense"], row["unit"], row["limit"])  # noqa: E731
    native = {key(row): row for row in NATIVE if row.get("solution") in (None, "reference")}
    image = {key(row): row for row in IMAGE}
    outside = []
    for k in sorted(set(native) & set(image)):
        n, i = native[k], image[k]
        inside = i["worst"] <= n["worst"] + 1e-9 if n["sense"] == "max" else i["worst"] >= n["worst"] - 1e-9
        if not inside:
            outside.append(f"{k[0]} {k[1]} ({k[2]}): image {i['worst']:g} outside native worst {n['worst']:g}")
    assert not outside, "image worst outside the native draws: " + "; ".join(outside)


def test_the_accepted_solutions_noise_rows_are_its_own_and_marked():
    accepted = [row for row in DOC["margins"] if row.get("solution") == "accepted_slow_but_right"]
    assert accepted and all(row.get("class") == "noise" for row in accepted)
    assert all(row["sigma"] >= MIN_SIGMA_ACCEPTED for row in accepted)


def test_a_noise_row_needs_the_zero_noise_flights_within_a_tenth_of_the_limit():
    key = ("hold-accuracy", "mean altitude error in 25-26 s", "m")
    row = {"check": key[0], "quantity": key[1], "unit": "m", "sense": "max", "limit": 0.2}
    values = [0.01, -0.01, 0.02, -0.02] * 600
    zero = [(1, [(*key, "max", 0.2, None, 0.01)])]
    marked = margins.add_noise(row, values, [v[-1] for _, vals in zero for v in vals])
    assert marked["class"] == "noise" and marked["failures"] == 0 and marked["draws"] == 2400
    marked = margins.add_noise(row, values, [0.05] * 2400)
    assert "class" not in marked


def test_the_worst_draw_is_kept_on_either_side():
    key = ("c", "q", "m")
    rows = margins.table([(1, [(*key, "max", 1.0, None, 0.2), (*key, "min", -1.0, None, 0.2)]),
                          (2, [(*key, "max", 1.0, None, 0.5), (*key, "min", -1.0, None, 0.5)]),
                          (3, [(*key, "max", 1.0, None, -0.4), (*key, "min", -1.0, None, -0.4)])])
    assert [(row["worst"], row["worst_draw"], row["margin"], row["draws"]) for row in rows] == [
        (0.5, "seed 2", 0.5, 3), (-0.4, "seed 3", 0.6, 3)]


def test_adding_a_set_keeps_the_worst_the_draws_and_every_first():
    key = ("c", "q", "m")
    first = margins.table([(1, [(*key, "max", 1.0, None, 0.2), (*key, "min", -1.0, None, 0.2)])])
    first = [row | {"drawn": "native 600 random evaluations of two flights (trusted/hostfly, FIRST 11)"}
             for row in first]
    second = margins.table([(2, [(*key, "max", 1.0, None, 0.5), (*key, "min", -1.0, None, 0.1)])])
    merged = margins.merge_set(first, second, 93000, 600)
    assert [(row["worst"], row["worst_draw"], row["draws"], row["margin"]) for row in merged] == [
        (0.5, "seed 2", 2, 0.5), (0.1, "seed 2", 2, 1.1)]
    assert all(row["drawn"] == margins.drawn_of(600, [11, 93000]) for row in merged)
    assert margins.firsts_of(merged[0]) == [11, 93000]
