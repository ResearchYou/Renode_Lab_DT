"""The part of a run with the least room counts, and the CSV keeps what the table says."""
import csv
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import persona_budget  # noqa: E402


def test_the_part_with_the_least_room_counts():
    text = ("renode: {'cpu_seconds': 10.0, 'cpu_budget_seconds': 60.0}\n"
            "renode: {'cpu_seconds': 30.0, 'cpu_budget_seconds': 60.0}\n")
    assert persona_budget.nearest(text) == (30.0, 60.0)
    assert persona_budget.nearest("no record") is None


def test_no_passed_run_used_more_than_its_budget():
    rows = list(csv.DictReader((persona_budget.DATA / "persona_budget.csv").open()))
    assert len(rows) > 400 and all(float(row["cpu_s"]) < float(row["budget_s"]) for row in rows)
    assert persona_budget.table().count("\n| ") == len({row["scenario"] for row in rows})
