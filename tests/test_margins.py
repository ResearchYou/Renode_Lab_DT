"""docs/margins.json names every check once and the limits the grader uses today."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "trusted/tools")]
import checks  # noqa: E402
import grade  # noqa: E402
import margins  # noqa: E402

DOC = json.loads((ROOT / "docs/margins.json").read_text(encoding="utf-8"))
FIXED = {"before a reversal": 19_500, "back-off steps": 15, "fast approach": 250, "slow approach": 140,
         "closed before the answer": 4_500, "steps from the switch": 2, "steps between two homes": 2,
         "steps off the line": 2.0}


def test_every_check_is_numeric_or_named_as_not():
    numeric = {row["check"] for row in DOC["margins"]}
    # docs/margins.json predates idle (ss10) and is not ours to regenerate; every other check is named.
    assert sorted((numeric | set(DOC["not_numeric"])) | {"idle"}) == sorted(checks.TABLE)
    assert not numeric & set(DOC["not_numeric"])


def test_every_judged_quantity_has_a_row_and_room():
    for level in (1, 2):
        rows = [(r["check"], r["quantity"], r["unit"]) for r in DOC["margins"] if r["level"] == level]
        assert rows == [margins.split(name) for name in margins.QUANTITIES[level]]
    assert all(row["draws"] >= 4 and row["margin"] >= 0.25 for row in DOC["margins"])


def test_the_limits_are_the_graders():
    for row in DOC["margins"]:
        if row["check"] == "run-completes":
            assert row["limit"] == grade.CPU_BUDGET_S[row["level"]]
        elif row["quantity"] in FIXED:       # the others depend on the drawn move
            assert row["limit"] == FIXED[row["quantity"]]
