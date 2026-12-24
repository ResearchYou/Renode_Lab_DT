"""The mutation set: every patch applies and has its prediction, and the comparison notices a difference."""

import json
import re
from pathlib import Path

import mutants
import pytest
import validate

ROOT = Path(__file__).resolve().parents[3]


def test_every_patch_has_one_expected_row_and_the_other_way_round():
    assert sorted(mutants.expected()) == mutants.names()


@pytest.mark.parametrize("name", mutants.names())
def test_the_patch_applies_and_says_what_it_is(name, tmp_path):
    info = mutants.header(name)
    assert info["Level"] in "123" and info["Base"] in ("reference", "starter") and info["Why"]
    tree = mutants.make(name, tmp_path / "tree")
    changed = [path.stem for path in (tree / "src").glob("*.c")
               if path.read_bytes() != (ROOT / "reference/firmware/src" / path.name).read_bytes()]
    # only the module that its level's participant writes
    assert changed == [{"1": "control", "2": "health", "3": "fusion"}[info["Level"]]]


def test_expected_uses_real_checks_and_explains_every_survivor():
    for name, row in mutants.expected().items():
        assert row["always"] | row["sometimes"] <= set(validate.CHECKS), name
        if not row["always"] - mutants.NOT_FLOWN:
            assert row.get("class") in ("equivalent", "not_required"), name
        if row.get("class") == "equivalent":
            assert row["always"] == {"native-tests"}, f"{name}: asked for, and checked by nothing"


def test_every_flight_check_has_a_mutant_that_only_it_catches():
    alone = {next(iter(flown)) for row in mutants.expected().values()
             if not row["sometimes"] and len(flown := row["always"] - mutants.NOT_FLOWN) == 1}
    assert alone == set(validate.FLIGHT_IDS)


def test_the_readme_names_only_existing_mutants():
    text = (mutants.PATCHES / "README.md").read_text()
    named = {word for word in re.findall(r"`([a-z]+(?:_[a-z0-9]+)+)`", text)}
    assert named - {"not_required"} <= set(mutants.names())
    assert f"{len(mutants.names())} small wrong changes" in text


def _results(folder, name, failed, void=False):
    for seed in mutants.SEEDS:
        run = folder / f"{name}-s{seed}"
        run.mkdir(parents=True)
        (run / "results.json").write_text(json.dumps(
            {"void": void, "checks": [{"id": cid, "passed": cid not in failed} for cid in validate.CHECKS]}))


def test_compare_reports_a_difference_a_void_run_and_a_missing_one(tmp_path, monkeypatch, capsys):
    rows = {name: {"always": {"rate-limits"}, "sometimes": set()} for name in ("same", "other", "void", "absent")}
    monkeypatch.setattr(mutants, "expected", lambda: rows)
    _results(tmp_path, "same", {"rate-limits"})
    assert mutants.compare(tmp_path) == 1
    _results(tmp_path, "other", {"takeoff"})
    _results(tmp_path, "void", set(), void=True)
    capsys.readouterr()
    assert mutants.compare(tmp_path) == 1
    out = capsys.readouterr().out
    assert "MATCH same" in out and "DIFF  other" in out and "MISSING void" in out and "MISSING absent" in out
    assert "1 of 4 as expected" in out


def test_prepare_lays_out_everything_a_matrix_run_needs(tmp_path):
    mutants.prepare(tmp_path / "sw", (301,))
    jobs = [line.split() for line in (tmp_path / "sw" / "jobs.txt").read_text().splitlines()]
    trees = [job[2] for job in jobs]
    assert set(mutants.names()) < set(trees) and {"reference", "starter_l1", "starter_l2", "starter_l3"} < set(trees)
    assert {"redteam_clock_pilot", "redteam_evidence_cutter"} < set(trees)
    assert all((tmp_path / "sw" / tree / "src" / "control.c").is_file() for tree in trees)
