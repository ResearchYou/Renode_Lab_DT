"""docs/margins.json names every check once and the limits the grader uses today."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests"), str(ROOT / "trusted/tools")]
import checks  # noqa: E402
import margins  # noqa: E402

DOC = json.loads((ROOT / "docs/margins.json").read_text(encoding="utf-8"))


def test_every_check_is_numeric_or_named_as_not():
    numeric = {row["check"] for row in DOC["margins"]}
    assert numeric == margins.NUMERIC
    assert sorted(numeric | set(DOC["not_numeric"])) == sorted(checks.TABLE)
    assert not numeric & set(DOC["not_numeric"])


def test_the_limits_are_the_graders_and_the_reference_is_far_from_them():
    for level in (1, 2):
        written = [(r["check"], r["quantity"], r["limit"]) for r in DOC["margins"] if r["level"] == level]
        assert written == [(check, quantity, limit) for check, quantity, _, limit, _ in margins.limits(level)]
    assert all(row["draws"] >= 4 and row["margin"] >= 0.25 for row in DOC["margins"])
