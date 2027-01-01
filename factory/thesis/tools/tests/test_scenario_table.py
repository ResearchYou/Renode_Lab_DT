"""Tests of the scenario tables: what a row counts, and that the committed tables are what the registry gives."""
import csv
import io
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scenario_table as st  # noqa: E402

ABOUT = {"title": "Demo: a small lab", "difficulty": 3, "hardware": ["2x STM32F4 (Cortex-M4F)", "one bench"]}


def entry(**changes):
    found = {
        "title": "Demo", "commit": "abc", "images": {"1": "im2-l1", "2": "im2-l2"}, "carried": [],
        "manifest": {"checks": ["build", "a", "b"], "check_variants": {"checks_level1": ["build", "a"]}, "baseline": {"1": ["build"], "2": ["build", "a"]}},
        "size": [{"level": 1, "typed": 40}, {"level": 2, "typed": 60}],
        "mutants": {"counts": {"all": {"killed": 3, "harness": 1}, "1": {"host_only": 1, "red_team": 2}, "2": {"survives": 1, "not_applicable": 1}}},
        "margins": {"doc": {"margins": [{"check": "a", "level": 1, "margin": 0.31}, {"check": "b", "level": None, "margin": 0.5},
                                        {"check": "b", "level": None, "margin": 0.1, "class": "noise"}, {"check": "b", "level": 2, "margin": None}]}},
        "on_disk": [{"tag": tag, "built_from": "0123456789", "reference": {"passed": 4}, "repeats": {"same": [1], "differ": []},
                     "matrix": {"expected": 4, "judged": 4, "red_team": {"judged": 2}, "solutions": {"passed": ["x"]}}} for tag in ("im2-l1", "im2-l2")],
        "rounds": [{"tag": tag, "level": level, "sessions": 6, "passed_in_budget": passed, "first_run_passes": 3, "median_minutes_at_pass": 41.0, "mean_sus": 70.0}
                   for tag, level, passed in (("im1-l1", "1", 6), ("im1-l2", "2", 5))]}
    return found | changes


def test_a_level_counts_its_own_rows_and_those_of_all_levels():
    one, two = st.rows_of(entry(), ABOUT)
    assert (one["wrong"], one["by_run"], one["by_host"], one["excused"]) == (4, 3, 1, 0)
    assert (two["wrong"], two["by_run"], two["by_host"], two["excused"]) == (4, 3, 0, 1)
    assert (one["checks"], two["checks"], one["starter_passes"], two["starter_passes"]) == (2, 3, 1, 2)
    assert (one["subject"], one["typed_lines"], one["commit"]) == ("a small lab", 40, "01234567")


def test_the_margin_is_the_smallest_of_the_level_without_the_noise_rows():
    one, two = st.rows_of(entry(), ABOUT)
    assert (one["margin"], one["margin_check"]) == (31, "a")
    assert (two["margin"], two["margin_check"]) == (50, "b")


def test_a_matrix_that_flew_other_rows_than_the_file_names_stops_the_table():
    with pytest.raises(SystemExit, match="Demo level 1"):
        st.rows_of(entry(mutants={"counts": {"all": {"killed": 9}}}), ABOUT)


def test_a_round_on_an_earlier_image_counts_only_when_it_was_carried():
    assert [row["round"] for row in st.rows_of(entry(), ABOUT)] == ["", ""]
    carried = [{"from": "im1-l2", "to": "im2-l2", "carried": True, "facts": {"first_run_passes": 5}},
               {"from": "im1-l1", "to": "im2-l1", "carried": False}]
    one, two = st.rows_of(entry(carried=carried), ABOUT)
    assert one["round"] == "" and (two["round"], two["passed"], two["first_run"]) == ("im1-l2", 5, 5)


@pytest.mark.parametrize("hardware, chips, count", [
    (["1x STM32F4 (Cortex-M4F)"], "STM32F4", 1),
    (["STM32F4 Discovery, Zephyr"], "STM32F4", 1),
    (["5x STM32 (3x STM32F746G-Discovery on Ethernet, 2x STM32F4-Discovery)", "a switch"], "STM32F746, STM32F4", 5),
    (["6x nRF52840 tags", "3x nRF52840 gateways", "1x clone and 1x attacker (nRF52840)"], "nRF52840", 11),
    ([{"2x STM32F4 (Cortex-M4F)": "n0 yours and n1 trusted"}], "STM32F4", 2)])
def test_machines_are_counted_once(hardware, chips, count):
    assert st.boards(hardware) == (chips, count)


def test_the_tables_name_what_is_open_and_what_is_short():
    rows = st.rows_of(entry(), ABOUT)
    rows[0]["wrong_judged"] = 3
    text = st.tables(st.to_csv(rows))
    assert "1 scenarios with 2 levels" in text and "3 / 1 / 0 (3 judged)" in text and "| open | - | - |" in text
    assert len(list(csv.DictReader(io.StringIO(st.to_csv(rows))))) == 2


def test_the_committed_tables_are_current():
    registry = st.RESULTS / "registry.json"
    import json

    commit = json.loads(registry.read_text(encoding="utf-8"))["scenarios"][0]["commit"]
    if subprocess.run(["git", "cat-file", "-e", f"{commit}^{{commit}}"], cwd=st.HERE, capture_output=True).returncode:
        pytest.skip("the scenario branches are not in this clone")
    assert st.main(["--check"]) == 0, "run factory/thesis/tools/scenario_table.py (factory/bin/reggate does)"
