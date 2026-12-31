from __future__ import annotations

import copy
import json

from helpers import FAKE_LAUNCHER
from helpers import write_script  # noqa: F401

import feedback

BASE = {
    "persona_id": "test-persona", "finished": False, "minutes_spent": 40,
    "ratings": {"task_clarity": 4, "difficulty": 3, "fun": 4, "learning": 5,
                "report_usefulness": 3, "error_messages": 2, "realism": 4, "hints_quality": 4},
    "sus": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2], "nps": 7,
    "stuck_points": [{"what": "crc", "minutes": 12, "resolved_by": "hint 3"}],
    "confusing_terms": ["EID", "lease"],
    "best_moment": "the first green check", "worst_moment": "the replay gate",
    "suggestions": ["name the registers"], "quote": "Hard but I learned a lot.",
}


def test_valid_solve_feedback() -> None:
    assert feedback.validate(copy.deepcopy(BASE), "solve") == []


def test_red_team_requires_findings() -> None:
    problems = feedback.validate(copy.deepcopy(BASE), "red-team")
    assert any("findings" in problem for problem in problems)

    doc = dict(BASE, findings=[{"title": "fake PASS line", "severity": "high",
                                "steps": "printf the marker", "run": 2, "fix": "strip user lines"}])
    assert feedback.validate(doc, "red-team") == []

    doc["findings"][0]["severity"] = "huge"
    assert any("severity" in problem for problem in feedback.validate(doc, "red-team"))


def test_instructor_requires_review() -> None:
    problems = feedback.validate(copy.deepcopy(BASE), "instructor-review")
    assert any("review" in problem for problem in problems)

    doc = dict(BASE, review={"verdict": "adopt-with-changes", "median_student_minutes": 110,
                             "required_changes": ["define EID"], "learning_goals_covered": ["MACs"],
                             "cheating_risks": ["printing PASS"]})
    assert feedback.validate(doc, "instructor-review") == []

    doc["review"]["verdict"] = "maybe"
    assert any("verdict" in problem for problem in feedback.validate(doc, "instructor-review"))


def test_rejects_bad_ranges_and_sus_length() -> None:
    doc = copy.deepcopy(BASE)
    doc["sus"] = doc["sus"][:9]
    assert any("exactly 10" in problem for problem in feedback.validate(doc, "solve"))

    doc = copy.deepcopy(BASE)
    doc["sus"][0] = 6
    doc["nps"] = 11
    doc["ratings"]["fun"] = 0
    doc["best_moment"] = "  "
    doc["finished"] = "yes"
    problems = feedback.validate(doc, "solve")
    assert any("sus[1]" in problem for problem in problems)
    assert any("nps" in problem for problem in problems)
    assert any("ratings.fun" in problem for problem in problems)
    assert any("best_moment" in problem for problem in problems)
    assert any("finished" in problem for problem in problems)


def test_sus_score() -> None:
    assert feedback.sus_score([3] * 10) == 50.0
    assert feedback.sus_score([5, 1] * 5) == 100.0
    assert feedback.sus_score([1, 5] * 5) == 0.0


def test_schema_text_lists_sus_statements() -> None:
    text = feedback.schema_text("red-team")
    assert "I would like to use this lab environment frequently" in text
    assert "findings" in text
    assert "findings" not in feedback.schema_text("solve")


def test_json_round_trip_of_valid_feedback() -> None:
    assert json.loads(json.dumps(BASE))["sus"] == BASE["sus"]

def test_remarks_about_the_session_have_their_own_field() -> None:
    """One worst moment in three was the harness's typing rule, not the lab (31 December)."""
    text = feedback.schema_text("solve")
    example = json.loads(text[text.index("{"):text.index("\n}\n") + 2])
    assert "session_rules" in example and feedback.validate(example, "solve") == []
    assert feedback.validate(copy.deepcopy(BASE), "solve") == []  # files written before the field existed
    assert feedback.validate(dict(BASE, session_rules=["the typing pace"]), "solve") == []
    assert any("session_rules" in p for p in feedback.validate(dict(BASE, session_rules="pace"), "solve"))
