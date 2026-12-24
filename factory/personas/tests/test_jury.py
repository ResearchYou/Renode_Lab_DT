from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

import jury
import jury_extract

HERE = Path(__file__).resolve().parent
SURFACE = HERE / "jury" / "surface"
EXAMPLE = HERE / "jury" / "JURY-boiler.md"
FAKE_JUROR = HERE / "fake_juror.py"
RESULTS = HERE.parents[1] / "results" / "jury"
STATEMENT, HEADER = "problem/problem.md", "firmware/src/guard.h"
IDS = jury.DEFAULT_JURORS.split(",")

QUESTIONS: list[dict[str, Any]] = [
    {"id": "bg-01", "template": "deadline", "text": "How long after the pressure limit may the valve stay open?",
     "unit": "ms", "refs": [{"where": f"{STATEMENT}:7", "quote": "within 200 ms after the pressure goes above"}],
     "tests": "control"},
    {"id": "bg-02", "template": "term", "text": "From when do the 5 s before a new start count?",
     "options": {"A": "From the trip", "B": "From the RESET press"},
     "refs": [{"where": f"{STATEMENT}:9", "quote": "the burner may start again after 5 s"},
              {"where": f"{HEADER}:3", "quote": "The hold time runs from the trip"}],
     "tests": "two places give two starting points", "cannot_tell": "Statement and header differ."},
    {"id": "bg-03", "template": "boundary", "text": "The flame is lost for exactly 40 ms. Does the valve close?",
     "options": {"A": "Yes", "B": "No"},
     "refs": [{"where": f"{STATEMENT}:13", "quote": "longer than 40 ms"}], "tests": "the edge"},
]
ANSWERS = {
    "default": {"bg-01": ["200 ms", 5, "The valve must close within 200 ms after the pressure goes above 3.5 bar."],
                "bg-02": ["From the RESET press", 4, "the burner may start again after 5 s"],
                "bg-03": ["No", 5, "longer than 40 ms closes the valve"]},
    "ana-georgescu": {"bg-02": ["From the trip", 5, "The hold time runs from the trip"]},
    "ioana-popescu": {"bg-02": ["From the trip", 3, "The hold time runs from the trip"]},
    "darius-stan": {"bg-02": ["unclear", 2, "a sentence nobody wrote"]},
}


@pytest.fixture
def documents() -> list[jury_extract.Document]:
    return jury_extract.load_surface(SURFACE)


@pytest.fixture
def cli(tmp_path: Path, base_config: Path):
    """Run jury.py as a user does, with the fake juror as launcher."""
    def run(command: str, *extra: str, plan: dict | None = None) -> subprocess.CompletedProcess:
        (tmp_path / "plan.json").write_text(json.dumps(plan or ANSWERS))
        arguments = [sys.executable, str(HERE.parent / "jury.py"), command, "--surface", str(SURFACE)]
        if command != "extract":
            arguments += ["--questions", str(tmp_path / "questions.json")]
        if command in ("ask", "draft"):
            arguments += ["--launcher", str(FAKE_JUROR), "--runs-dir", str(tmp_path / "launcher-runs"),
                          "--base-config", str(base_config)]
        if command in ("ask", "tally", "draft"):
            arguments += ["--out", str(tmp_path / "run")]
        return subprocess.run([*arguments, *extra], capture_output=True, text=True, timeout=120,
                              env={**os.environ, "FAKE_JURY": str(tmp_path / "plan.json")})
    return run


@pytest.fixture
def questions(tmp_path: Path, cli) -> Path:
    """An extracted question file with the three questions above."""
    path = tmp_path / "questions.json"
    assert cli("extract", "--scenario", "boiler", "--out", str(path)).returncode == 0
    doc = json.loads(path.read_text())
    path.write_text(json.dumps({**doc, "questions": QUESTIONS}))
    return path


def result(tmp_path: Path) -> dict[str, Any]:
    return json.loads((tmp_path / "run" / "jury.json").read_text())


# ---- extraction --------------------------------------------------------------------------


def test_numbers_carry_unit_and_every_place(documents) -> None:
    numbers = {(n["value"], n["unit"]): n["where"] for n in jury_extract.extract_numbers(documents)}
    assert numbers[("200", "ms")] == [f"{STATEMENT}:7"]
    assert numbers[("10", "ms")] == [f"{STATEMENT}:3", f"{HEADER}:14"]
    assert numbers[("39", "ms")] == [f"{STATEMENT}:13"]
    assert numbers[("5000", "ms")] == [f"{HEADER}:11 BG_HOLD_MS"]
    assert not any(value == "7" for value, _ in numbers)  # BG_MAGIC has no unit


@pytest.mark.parametrize(("text", "expected"), [
    ("holds 14-18 ms or 28-30 ms", [("14-18", "ms"), ("28-30", "ms")]),
    ("at 250 mm/s then +-5000 mm/s^2", [("250", "mm/s"), ("5000", "mm/s^2")]),
    ("dose 0..400 mL/h, 85 % of 1,500 bytes", [("0..400", "mL/h"), ("85", "%"), ("1,500", "bytes")]),
    ("v1.2 ms, S5 and 3 of them", []),
])
def test_number_forms(text: str, expected: list[tuple[str, str]]) -> None:
    found = jury_extract.extract_numbers([jury_extract.Document("a.md", text)])
    assert [(n["value"], n["unit"]) for n in found] == expected


def test_rules_are_whole_sentences_at_their_first_line(documents) -> None:
    rules = {rule["where"]: rule for rule in jury_extract.extract_rules(documents)}
    assert rules[f"{STATEMENT}:7"]["text"] == \
        "- The valve must close within 200 ms after the pressure goes above 3.5 bar."
    assert rules[f"{STATEMENT}:7"]["words"] == ["must", "within", "above"]
    assert rules[f"{STATEMENT}:8"]["text"] == "It never reopens by itself."
    assert rules[f"{STATEMENT}:13"]["text"] == "longer than 40 ms closes the valve;"
    assert rules[f"{HEADER}:3"]["text"].endswith("until it is over.")
    assert f"{HEADER}:14" in rules
    assert f"{STATEMENT}:16" not in rules  # a code fence is not a sentence


def test_identifiers_say_which_side_names_them(documents) -> None:
    names = {entry["name"]: entry for entry in jury_extract.extract_identifiers(documents)}
    assert names["BG_HOLD_MS"] == {"name": "BG_HOLD_MS", "statement": [f"{STATEMENT}:9"], "headers": [f"{HEADER}:11"]}
    assert names["RESET"]["headers"] == []
    assert names["guard_step"]["statement"] == []
    assert "unsigned" not in names and "Boiler" not in names  # a C word, a comment word


def test_locate_ignores_wrapping_and_markup(documents) -> None:
    assert jury_extract.locate(documents, "*within 200 ms* after the pressure goes above 3.5 bar.") == f"{STATEMENT}:7"
    assert jury_extract.locate(documents, "must stay closed until it is over") == f"{HEADER}:3"
    assert jury_extract.locate(documents, "within 300 ms") is None
    assert jury_extract.locate(documents, "") is None


# ---- question files ----------------------------------------------------------------------


@pytest.mark.parametrize(("change", "message"), [
    ({"id": "bg1"}, "must look like"),
    ({"template": "riddle"}, "template must be one of"),
    ({"options": {"A": "Yes", "B": "yes "}, "unit": None}, "two options say the same"),
    ({"options": {"A": "Yes"}, "unit": None}, "two to six"),
    ({"options": {"A": "1", "B": "2"}}, "either options"),
    ({"refs": []}, "refs must list"),
    ({"refs": [{"where": f"{STATEMENT}:7", "quote": "within 300 ms"}]}, "does not contain"),
    ({"refs": [{"where": f"{STATEMENT}:6", "quote": "within 200 ms"}]}, "does not contain"),
    ({"refs": [{"where": f"{STATEMENT}:99", "quote": "x"}]}, "not a line"),
    ({"cannot_tell": ""}, "cannot_tell must say why"),
])
def test_bad_question_is_named(documents, change: dict, message: str) -> None:
    question = {key: value for key, value in {**QUESTIONS[0], **change}.items() if value is not None}
    problems = jury.question_problems(question, documents)
    assert len(problems) == 1 and message in problems[0]


def test_extract_keeps_questions_and_check_sees_a_changed_surface(tmp_path: Path, cli, questions: Path) -> None:
    again = cli("extract", "--scenario", "boiler", "--out", str(questions))
    assert again.returncode == 0 and "3 questions kept" in again.stdout
    assert json.loads(questions.read_text())["questions"] == QUESTIONS
    checked = cli("check")
    assert checked.returncode == 0 and "1 the author could not answer (bg-02)" in checked.stdout
    doc = json.loads(questions.read_text())
    doc["source"][0]["sha256"] = "0" * 64
    questions.write_text(json.dumps(doc))
    assert cli("check").returncode == 2


@pytest.mark.parametrize("name", ["pressguard", "quakenet", "aqualine"])
def test_committed_question_files_are_well_formed(name: str) -> None:
    doc = jury.load_json(RESULTS / name / "questions.json", jury.SCHEMA_QUESTIONS)
    jury.check_questions(doc)
    assert len(doc["questions"]) >= 15
    assert all(doc["extraction"][kind] for kind in ("numbers", "rules", "identifiers"))


# ---- what a juror sees -------------------------------------------------------------------


def test_prompt_has_the_surface_and_the_questions_but_not_the_notes(cli, questions: Path) -> None:
    shown = cli("prompt", "--persona", "darius-stan").stdout
    assert "Darius Stan" in shown and "gives_up_when" not in shown and "lines_per_block" not in shown
    assert "7| - The valve must close within 200 ms after the pressure" in shown
    assert "11| #define BG_HOLD_MS 5000u" in shown
    for question in QUESTIONS:
        assert question["text"] in shown
        assert question["tests"] not in shown.split("# Questions")[1]
    assert "Statement and header differ." not in shown


def test_option_order_differs_between_jurors_and_maps_back(documents) -> None:
    question = QUESTIONS[1]
    orders = {persona: jury.presented(question, persona) for persona in IDS}
    assert len({tuple(order) for order in orders.values()}) == 2
    for persona, order in orders.items():
        letter = {real: shown for shown, real in order}["B"]
        reply = json.dumps({"answers": [{"id": "bg-02", "answer": letter, "confidence": 3, "quote": ""}]})
        answers, _ = jury.read_answers(reply, [question], persona, documents)
        assert answers["bg-02"]["answer"] == "B"


def test_juror_config_denies_every_tool_and_keeps_the_key_reference(tmp_path: Path, base_config: Path) -> None:
    config = jury.reader_config(base_config, tmp_path / "brief.md", "high")
    assert set(config["permission"].values()) == {"deny"}
    assert {"*", "read", "edit", "shell", "bash", "webfetch", "task"} <= set(config["permission"])
    assert config["instructions"] == [str(tmp_path / "brief.md")]
    assert config["provider"]["fep"]["options"]["apiKey"] == "{env:FEP_OWNER_TOKEN}"


# ---- answers -----------------------------------------------------------------------------


@pytest.mark.parametrize(("value", "expected"), [
    ("200", "200"), (200, "200"), (200.0, "200"), ("200 ms", "200"), ("1,200", "1200"), ("0.20", "0.2"),
    ("Unclear", "unclear"), ("200 s", None), ("about 200", None), ("", None), (None, None), (True, None),
])
def test_number_answers(value: Any, expected: str | None) -> None:
    assert jury.normalise(QUESTIONS[0], value) == expected


def test_a_bad_answer_is_dropped_and_the_rest_counts(documents) -> None:
    reply = 'Sure {really}. {"answers": [' + ", ".join(json.dumps(entry) for entry in [
        {"id": "bg-01", "answer": "soon", "confidence": 5, "quote": ""},
        {"id": "bg-02", "answer": "A", "confidence": 9, "quote": ""},
        {"id": "bg-03", "answer": "unclear", "confidence": 1, "quote": "longer than 40 ms"},
        {"id": "bg-03", "answer": "A", "confidence": 1, "quote": ""},
        {"id": "zz-01", "answer": "A", "confidence": 1, "quote": ""},
    ]) + "]} Bye."
    answers, problems = jury.read_answers(reply, QUESTIONS, "ana-georgescu", documents)
    assert answers == {"bg-03": {"answer": "unclear", "confidence": 1, "quote": "longer than 40 ms",
                                 "where": f"{STATEMENT}:13"}}
    assert len(problems) == 4


def juror(name: str, answer: str, confidence: int = 3) -> dict[str, Any]:
    return {"id": name, "answers": {"bg-02": {"answer": answer, "confidence": confidence, "quote": "", "where": None}}}


@pytest.mark.parametrize(("votes", "status", "agreement", "modal"), [
    ("AAAAAA", "agreed", 1.0, ["A"]),
    ("AAAAAB", "one dissent", 0.833, ["A"]),
    ("AAABBB", "split", 0.5, ["A", "B"]),
    ("uuuuuu", "split", 0.0, []),  # nobody can tell: no agreement, a finding
    ("AAA", "not judged", 1.0, ["A"]),
])
def test_verdict(votes: str, status: str, agreement: float, modal: list[str]) -> None:
    jurors = [juror(f"j{n}", jury.UNCLEAR if vote == "u" else vote) for n, vote in enumerate(votes)]
    verdict = jury.judge(QUESTIONS[1], jurors, None, 4)
    assert (verdict["status"], verdict["agreement"], verdict["modal"]) == (status, agreement, modal)


def test_agreement_on_a_wrong_answer_is_reported() -> None:
    jurors = [juror(f"j{n}", "B") for n in range(6)]
    assert jury.judge(QUESTIONS[1], jurors, "A", 4)["misleads"] is True
    assert jury.judge(QUESTIONS[1], jurors, "B", 4)["misleads"] is False


def test_rank_puts_the_confident_split_first_and_the_unjudged_last() -> None:
    def verdict(name: str, votes: str, confidence: int) -> dict[str, Any]:
        jurors = [juror(f"j{n}", vote, confidence) for n, vote in enumerate(votes)]
        return {**jury.judge(QUESTIONS[1], jurors, None, 4), "id": name}
    verdicts = [verdict("few", "AB", 5), verdict("agreed", "AAAA", 5), verdict("unsure", "AABB", 2),
                verdict("sure", "AABB", 5)]
    assert [v["id"] for v in sorted(verdicts, key=jury.rank)] == ["sure", "unsure", "agreed", "few"]


# ---- whole runs with the fake launcher ---------------------------------------------------


def test_ask_ranks_the_ambiguous_question_first(tmp_path: Path, cli, questions: Path) -> None:
    done = cli("ask")
    assert done.returncode == 0, done.stderr
    doc = result(tmp_path)
    assert [verdict["id"] for verdict in doc["verdicts"]] == ["bg-02", "bg-01", "bg-03"]
    top = doc["verdicts"][0]
    assert (top["status"], top["agreement"], top["unclear"]) == ("split", 0.5, 1)
    assert {answer["text"]: answer["count"] for answer in top["answers"]} == {
        "From the RESET press": 3, "From the trip": 2, "the text does not decide it": 1}
    assert top["answers"][1]["jurors"][0]["where"] == f"{HEADER}:3"
    assert [j["quotes_not_found"] for j in doc["jurors"] if j["id"] == "darius-stan"] == [1]
    assert len(list((tmp_path / "launcher-runs").glob("*.jsonl"))) == 6  # one call per juror
    # The committed example is this run's report; regenerate it when the format changes.
    assert (tmp_path / "run" / "JURY-boiler.md").read_text() == EXAMPLE.read_text()


def test_tally_with_a_key_asks_nobody(tmp_path: Path, cli, questions: Path) -> None:
    assert cli("ask").returncode == 0
    key = tmp_path / "jury-key.json"
    key.write_text(json.dumps({"schema": jury.SCHEMA_KEY, "scenario": "boiler",
                               "answers": {"bg-01": "200 ms", "bg-02": "A", "bg-03": "A"}}))
    assert cli("tally", "--key", str(key)).returncode == 0
    verdicts = {verdict["id"]: verdict for verdict in result(tmp_path)["verdicts"]}
    assert verdicts["bg-01"]["key_agreement"] == 1.0
    assert verdicts["bg-02"]["key_agreement"] == 0.333
    assert verdicts["bg-03"]["misleads"] is True
    assert "## Read against the key" in (tmp_path / "run" / "JURY-boiler.md").read_text()
    key.write_text(json.dumps({"schema": jury.SCHEMA_KEY, "scenario": "boiler", "answers": {"bg-02": "C"}}))
    assert cli("tally", "--key", str(key)).returncode == 2


def test_too_few_jurors_is_void_and_a_second_ask_calls_only_them(tmp_path: Path, cli, questions: Path) -> None:
    plan = {**ANSWERS, "mode": {IDS[0]: "fail", IDS[1]: "prose", IDS[2]: "edit"}}
    first = cli("ask", plan=plan)
    assert first.returncode == 3 and "3 of 6 jurors" in first.stderr
    doc = result(tmp_path)
    assert doc["void"] is True and doc["verdicts"] == []
    assert "says nothing about the statement" in (tmp_path / "run" / "JURY-boiler.md").read_text()
    problems = {j["id"]: j["problems"] for j in doc["jurors"]}
    assert problems[IDS[0]] == ["launcher exit 1"]
    assert problems[IDS[1]] == ["no JSON object with answers in the reply"]
    assert problems[IDS[2]] == ["wrote into the workspace: notes.md"]
    kept = (tmp_path / "run" / "jurors" / IDS[3] / "juror.json").stat().st_mtime_ns
    assert cli("ask").returncode == 0
    assert (tmp_path / "run" / "jurors" / IDS[3] / "juror.json").stat().st_mtime_ns == kept
    assert len(list((tmp_path / "run" / "void").iterdir())) == 3


def test_answers_to_other_questions_are_not_counted(tmp_path: Path, cli, questions: Path) -> None:
    assert cli("ask").returncode == 0
    doc = json.loads(questions.read_text())
    doc["questions"][0]["text"] = "Another question?"
    questions.write_text(json.dumps(doc))
    refused = cli("tally")
    assert refused.returncode == 2 and "another question set" in refused.stderr


def test_run_directory_inside_a_repository_is_refused(tmp_path: Path, cli, questions: Path) -> None:
    (tmp_path / ".git").mkdir()
    refused = cli("ask")
    assert refused.returncode == 2 and "inside the git repository" in refused.stderr
    assert not (tmp_path / "launcher-runs").exists()


def test_prompt_too_long_for_the_launcher_is_refused(tmp_path: Path, cli, questions: Path) -> None:
    doc = json.loads(questions.read_text())
    doc["questions"][0]["text"] = "x" * jury.MAX_MESSAGE_BYTES
    questions.write_text(json.dumps(doc))
    refused = cli("ask")
    assert refused.returncode == 2 and "the launcher takes at most" in refused.stderr


def test_draft_keeps_only_well_formed_questions(tmp_path: Path, cli, questions: Path) -> None:
    bad = {**QUESTIONS[2], "refs": [{"where": f"{STATEMENT}:13", "quote": "an invented sentence"}]}
    reply = json.dumps({"questions": [QUESTIONS[0], bad]})
    done = cli("draft", plan={"default": {}, "reply": reply})
    assert done.returncode == 0 and "1 questions to review, 1 refused" in done.stdout
    assert "does not contain" in done.stderr
    assert json.loads((tmp_path / "run" / "questions-draft.json").read_text())["questions"] == [QUESTIONS[0]]
    assert cli("draft", plan={"default": {}, "reply": "no"}).returncode == 3


# ---- a second model provider ---------------------------------------------------------------


PROVIDER = {"id": "second", "model": "family/model-b", "endpoint": "https://models.example/v1", "key_env": "SECOND_KEY"}


def providers_file(tmp_path: Path, **change: Any) -> Path:
    path = tmp_path / "providers.json"
    entry = {key: value for key, value in {**PROVIDER, **change}.items() if value is not None}
    path.write_text(json.dumps({"schema": jury.SCHEMA_PROVIDERS, "providers": [entry]}))
    return path


@pytest.mark.parametrize(("change", "message"), [
    ({"api_key": "sk-1"}, "unknown fields api_key"),
    ({"key_env": "sk-abc123"}, "NAME of an environment variable"),
    ({"endpoint": "https://user:pw@models.example/v1"}, "without credentials"),
    ({"endpoint": "https://models.example/v1?key=x"}, "without credentials"),
    ({"model": None}, "needs a model"),
    ({"id": "Second Family"}, "lowercase word"),
])
def test_a_provider_file_holds_no_key(tmp_path: Path, change: dict, message: str) -> None:
    with pytest.raises(jury.JuryError, match=message):
        jury.load_providers(providers_file(tmp_path, **change))


def test_a_second_provider_replaces_the_first_in_its_jurors_config(tmp_path: Path, base_config: Path) -> None:
    provider = jury.load_providers(providers_file(tmp_path))["second"]
    config = jury.reader_config(base_config, tmp_path / "brief.md", "high", provider)
    assert list(config["provider"]) == ["second"] and "providers" not in config
    assert config["model"] == config["small_model"] == "second/family/model-b"
    assert config["provider"]["second"]["options"] == {"baseURL": "https://models.example/v1",
                                                       "apiKey": "{env:SECOND_KEY}"}
    assert set(config["permission"].values()) == {"deny"}
    assert "FEP" not in json.dumps(config)


def test_a_mixed_jury_names_its_models_and_stores_no_key(tmp_path: Path, cli, questions: Path, monkeypatch) -> None:
    monkeypatch.setenv("SECOND_KEY", "secret-value")
    jurors = "ana-georgescu,andrei-ionescu,ana-georgescu@second,cristian-neagu@second"
    done = cli("ask", "--jurors", jurors, "--providers", str(providers_file(tmp_path)))
    assert done.returncode == 0, done.stderr
    models = {juror["id"]: juror["model"] for juror in result(tmp_path)["jurors"]}
    assert models["ana-georgescu@second"] == models["cristian-neagu@second"] == "second/family/model-b"
    assert models["ana-georgescu"] == models["andrei-ionescu"] != "second/family/model-b"
    report = (tmp_path / "run" / "JURY-boiler.md").read_text()
    assert "second/family/model-b: ana-georgescu@second, cristian-neagu@second" in report
    for path in (tmp_path / "run").rglob("*"):
        assert not path.is_file() or "secret-value" not in path.read_text()


def test_a_missing_key_or_provider_stops_before_any_call(tmp_path: Path, cli, questions: Path, monkeypatch) -> None:
    monkeypatch.delenv("SECOND_KEY", raising=False)
    jurors = ",".join(f"{name}@second" for name in IDS)
    refused = cli("ask", "--jurors", jurors, "--providers", str(providers_file(tmp_path)))
    assert refused.returncode == 2 and "SECOND_KEY is not set" in refused.stderr
    unknown = cli("ask", "--jurors", jurors)
    assert unknown.returncode == 2 and "no provider 'second'" in unknown.stderr
    assert not (tmp_path / "launcher-runs").exists()
