"""The feedback tables: every point is coded, codes stay with their point, counts add up."""

import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import mine_feedback as mf  # noqa: E402


def session(root: Path, scenario: str, name: str, points: list, suggestions: list[str]) -> None:
    folder = root / scenario / name
    folder.mkdir(parents=True)
    (folder / "feedback.json").write_text(json.dumps({
        "stuck_points": points, "suggestions": suggestions, "best_moment": "all green",
        "ratings": {"fun": 4}}))
    (folder / "summary.json").write_text(json.dumps(
        {"persona": {"mode": "solve"}, "end_reason": "passed", "sus": 70}))


@pytest.fixture
def root(tmp_path: Path) -> Path:
    session(tmp_path, "tank", "t1--ana--20261224T010203Z",
            [{"what": "a", "minutes": 10, "resolved_by": "log"}, {"what": "b", "minutes": None}],
            ["Show expected vs actual value", "Make the twin faster"])
    session(tmp_path, "tank", "t0--ana--20261214T010203Z", [{"what": "c", "minutes": 5}], [])
    return tmp_path


def codes_file(tmp_path: Path, *rows: str) -> Path:
    path = tmp_path / "codes.csv"
    path.write_text("scenario,session,index,code\n" + "".join(r + "\n" for r in rows))
    return path


def test_every_committed_point_has_a_code():
    points = mf.stuck_points(mf.load_sessions(mf.PERSONAS), mf.load_codes(mf.CODES_FILE))
    assert points
    assert [p for p in points if p["code"] == mf.UNCODED] == []


def test_codes_stay_with_their_session_and_missing_ones_show(root, tmp_path):
    codes = mf.load_codes(codes_file(tmp_path, "tank,t1--ana--20261224T010203Z,0,report"))
    points = mf.stuck_points(mf.load_sessions(root), codes)
    assert [(p["session"][:2], p["index"], p["code"], p["period"]) for p in points] == [
        ("t0", 0, "uncoded", "to_16_dec"), ("t1", 0, "report", "23_24_dec"),
        ("t1", 1, "uncoded", "23_24_dec")]
    assert [p["minutes"] for p in points] == [5.0, 10.0, 0.0]


def test_periods_are_three_and_split_at_16_and_25_december():
    assert mf.period_of("20261216") == "to_16_dec"
    assert mf.period_of("20261223") == "23_24_dec"
    assert mf.period_of("20261224") == "23_24_dec"
    assert mf.period_of("20261225") == "from_25_dec"
    assert [code for code, _, _ in mf.PERIODS] == ["to_16_dec", "23_24_dec", "from_25_dec"]


def test_latest_round_choice_takes_the_tag_of_the_last_session_of_each_level(root):
    # t1-l1 is older than t2-l1; t2-l2 is a different level and stands on its own.
    session(root, "tank", "t1-l1--ana--20261224T010203Z", [{"what": "old", "minutes": 1}], [])
    session(root, "tank", "t2-l1--ana--20261226T010203Z", [{"what": "new", "minutes": 2}], [])
    session(root, "tank", "t2-l2--ana--20261225T010203Z", [{"what": "two", "minutes": 3}], [])
    selected = mf.latest_round_sessions(mf.load_sessions(root))
    assert sorted(s["session"].split("--", 1)[0] for s in selected) == ["t2-l1", "t2-l2"]
    assert all(s["tag"] in {"t2-l1", "t2-l2"} for s in selected)


def test_point_without_minutes_is_zero_in_latest_table(tmp_path, root):
    session(root, "tank", "t2-l1--ana--20261230T010203Z", [{"what": "no minutes", "minutes": None}], [])
    codes = mf.load_codes(codes_file(tmp_path, "tank,t2-l1--ana--20261230T010203Z,0,clock"))
    points = mf.stuck_points(mf.load_sessions(root), codes)
    assert [p["minutes"] for p in points if p["session"].startswith("t2-l1")] == [0.0]
    text = mf.render(mf.load_sessions(root), codes)
    assert "| tank | 1 | `t2-l1` | 1 | 1 |" in text
    assert "| tank | 1 | `t2-l1` | 1 | 0 |" in text


def test_an_unknown_code_is_refused(tmp_path):
    with pytest.raises(ValueError, match="unknown code 'typo'"):
        mf.load_codes(codes_file(tmp_path, "tank,s,0,typo"))


def test_render_counts(root, tmp_path):
    codes = mf.load_codes(codes_file(tmp_path, "tank,t1--ana--20261224T010203Z,0,clock"))
    text = mf.render(mf.load_sessions(root), codes)
    assert "Sessions read: **2**. Stuck points: **3**, **15 minutes**. Suggestions: **2**." in text
    assert "- harness: 1 points, 10 minutes" in text
    assert "| Expected and actual value in the failing line | 1 | 1 | tank 1 |" in text
    assert "0 of 2 suggestions match no theme." in text


def test_uncoded_lists_only_missing(root, tmp_path, capsys):
    path = codes_file(tmp_path, "tank,t1--ana--20261224T010203Z,0,clock", "tank,t0--ana--20261214T010203Z,0,wording")
    assert mf.main(["--personas", str(root), "--codes", str(path), "--uncoded"]) == 0
    assert capsys.readouterr().out == "tank,t1--ana--20261224T010203Z,1\t0 min\tb\n"


def test_a_control_round_is_no_open_level(root):
    session(root, "drift", "ps10--ana--20261228T010203Z", [{"what": "z", "minutes": 9}], [])
    assert "drift" not in {s["scenario"] for s in mf.latest_round_sessions(mf.load_sessions(root))}
