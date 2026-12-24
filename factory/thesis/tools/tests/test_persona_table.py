"""Tests of the persona table: the counting rules, and that the committed table is current."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import persona_table as pt  # noqa: E402


def doc(session="im1--ana--20261224T100000Z", passed=True, runs=(), blocks=(), **extra):
    return {"session_id": session, "persona": {"id": session.split("--")[1], "mode": "solve"},
            "passed": passed, "runs": list(runs), "blocks": list(blocks), "hints": [], **extra}


def run(passed, block=1, **extra):
    return {"passed": passed, "block": block, **extra}


def test_sus_score():
    assert pt.sus_score([5, 1] * 5) == 100
    assert pt.sus_score([3] * 10) == 50
    assert pt.sus_score([4, 2, 5, 2, 4, 2, 4, 2, 4, 2]) == 77.5
    assert pt.sus_score([4] * 9) is None
    assert pt.sus_score([4] * 9 + [6]) is None


@pytest.mark.parametrize("flag", ["infra_error", "void", "final_auto"])
def test_run_that_is_not_the_participants_does_not_count_as_first(flag):
    row = pt.session_row("s", doc(runs=[run(False, **{flag: True}), run(True)]), {})
    assert row["first_run_pass"] and row["runs_counted"] == 1 and row["runs_not_counted"] == 1


def test_overrun_pass_is_not_in_budget():
    row = pt.session_row("s", doc(runs=[run(True)], passed_in_budget=False, minutes_at_pass=300), {})
    assert row["passed"] and not row["in_budget"] and row["overrun_pass"]
    assert row["minutes_at_pass"] == 300 and not row["minutes_estimated"]


def test_old_record_gives_an_upper_bound_through_the_passing_block():
    blocks = [{"n": 1, "minutes": 20}, {"n": 2, "minutes": 15}, {"n": 3, "minutes": 40}]
    row = pt.session_row("s", doc(runs=[run(False), run(True, 2)], blocks=blocks), {})
    assert row["minutes_at_pass"] == 35 and row["minutes_estimated"]
    assert row["in_budget"] and row["budget_inferred"]


def test_zero_charged_minutes_is_unknown_not_zero():
    row = pt.session_row("s", doc(runs=[run(True)], blocks=[{"n": 1, "minutes": 0}]), {})
    assert row["minutes_at_pass"] is None


def test_same_persona_again_starts_a_new_round():
    names = ["im1--ana--20261224T100000Z", "im1--bo--20261224T100500Z",
             "im1--ana--20261224T120000Z", "im2--ana--20261224T130000Z"]
    rows = pt.assign_rounds([pt.session_row("s", doc(n), {}) for n in names])
    assert [(r["image"], r["round"]) for r in rows] == [("im1", 1), ("im1", 1), ("im1", 2), ("im2", 1)]


def test_check_reports_a_stale_table(tmp_path):
    folder = tmp_path / "records" / "s" / "one"
    folder.mkdir(parents=True)
    (folder / "summary.json").write_text(json.dumps(doc(runs=[run(True)])))
    args = ["--records", str(tmp_path / "records"), "--out", str(tmp_path / "out")]
    assert pt.main([*args, "--check"]) == 1
    assert pt.main(args) == 0
    assert pt.main([*args, "--check"]) == 0


def test_every_record_is_in_exactly_one_round_and_the_committed_table_is_current():
    sessions = pt.load(pt.RECORDS)
    assert len(sessions) == len(list(pt.RECORDS.glob("*/*/summary.json")))
    assert sum(r["sessions"] for r in pt.round_rows(sessions)) == len(sessions)
    assert pt.main(["--check"]) == 0


def test_embed_replaces_only_the_text_between_the_markers():
    generated = "x\n# Persona rounds, computed from the session records\n\nTABLE\n\n## Per scenario\nno\n"
    chapter = f"before\n{pt.BEGIN}\nold\n{pt.END}\nafter\n"
    assert pt.embed(chapter, generated) == f"before\n{pt.BEGIN}\nTABLE\n{pt.END}\nafter\n"
    with pytest.raises(ValueError):
        pt.embed("no markers", generated)
