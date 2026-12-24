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
        ("t0", 0, "uncoded", "old"), ("t1", 0, "report", "new"), ("t1", 1, "uncoded", "new")]
    assert [p["minutes"] for p in points] == [5.0, 10.0, 0.0]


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
