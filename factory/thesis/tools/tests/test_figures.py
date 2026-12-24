"""Tests of the figure data: outcomes add up, and only rounds with a known size are joined."""

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import figures  # noqa: E402

DATA = Path(__file__).resolve().parents[2] / "data"


def row(**kw):
    return {"scenario": "s", "image": "i", "sessions": "6", "in_budget": "3", "overrun": "1",
            "first_run_pass": "2", "median_minutes": "", **kw}


def test_outcomes_add_up_to_the_sessions():
    assert figures.outcome(row()) == (2, 1, 1, 2)
    for r in figures.read(DATA / "persona_rounds.csv"):
        assert sum(figures.outcome(r)) == int(r["sessions"])
        assert min(figures.outcome(r)) >= 0


def test_first_run_pass_in_overrun_is_refused():
    with pytest.raises(ValueError):
        figures.outcome(row(in_budget="1"))


def test_join_needs_a_round():
    sizes = [{"scenario": "s", "image": "i", "task_lines": "10", "planned_minutes": "5"},
             {"scenario": "s", "image": "", "task_lines": "20", "planned_minutes": ""}]
    assert [(p["lines_per_minute"], p["share"]) for p in figures.join(sizes, [row()])] == [(2.0, 0.5)]


def test_figures_are_well_formed():
    rounds = figures.read(DATA / "persona_rounds.csv")
    points = figures.join(figures.read(DATA / "task_size.csv"), rounds)
    ET.fromstring(figures.fig_rounds(rounds))
    ET.fromstring(figures.fig_size(points))
