from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

import feedback
import session

FEEDBACK = {
    "persona_id": "test-persona", "finished": True, "minutes_spent": 25,
    "ratings": {"task_clarity": 4, "difficulty": 3, "fun": 4, "learning": 5,
                "report_usefulness": 3, "error_messages": 2, "realism": 4, "hints_quality": 4},
    "sus": [4, 2, 4, 2, 4, 2, 4, 2, 4, 2], "nps": 7,
    "stuck_points": [{"what": "crc", "minutes": 8, "resolved_by": "hint 1"}],
    "confusing_terms": ["epoch"], "best_moment": "first pass", "worst_moment": "replay gate",
    "suggestions": ["more examples"], "quote": "Tough but fair.",
}

PASSING = [{"twin": True}]


def write_feedback(tmp_path: Path, doc: dict | None = None, name: str = "agent-feedback.json") -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(doc or FEEDBACK))
    return path


def test_config_allows_only_the_twin_commands_and_sets_effort(agent) -> None:
    result = agent([], "--dry-run")

    assert result.returncode == 0, result.stderr
    out = Path(result.stdout.splitlines()[0])
    config = json.loads((out / "private" / "config" / "opencode" / "opencode.json").read_text())
    commands = {"*": "deny"}
    for name in ("run-twin", "hint", "check", "typing-left"):
        for form in (name, f"{name} *", f"./{name}", f"./{name} *"):
            commands[form] = "allow"
    assert config["permission"]["shell"] == commands  # opencode 2.x
    assert config["permission"]["bash"] == commands   # opencode 1.x
    for name in ("task", "subagent", "external_directory", "webfetch", "websearch", "execute", "codemode",
                 "automation", "automation_*", "opencode_*", "opencode_session_move", "opencode_worktree_create",
                 "browser", "skill"):
        assert config["permission"][name] == "deny"
    assert config["permission"]["edit"] == {"*": "allow", "/*": "deny", "../*": "deny", "~*": "deny"}
    for section in ("provider", "providers"):
        model = config[section]["fep"]["models"]["model-a"]
        assert model["options"]["reasoningEffort"] == "low"
    assert config["provider"]["fep"]["options"]["apiKey"] == "{env:FEP_OWNER_TOKEN}"
    assert config["instructions"][0].endswith("PERSONA_MO.md") and Path(config["instructions"][0]).is_file()
    assert config["instructions"][1].endswith("private/brief.md")


def test_config_refuses_literal_api_key(agent, tmp_path: Path) -> None:
    literal = tmp_path / "literal.json"
    literal.write_text(json.dumps({"provider": {"fep": {"options": {"apiKey": "sk-live-secret"}}}}))
    sessions = tmp_path / "sessions"

    config_path = tmp_path / "opencode.json"
    config = json.loads(config_path.read_text())
    assert config["provider"]["fep"]["options"]["apiKey"].startswith("{env:")
    config["provider"]["fep"]["options"]["apiKey"] = "sk-live-secret"
    config_path.write_text(json.dumps(config))
    result = agent([], "--dry-run")

    assert result.returncode != 0
    assert "apiKey" in result.stderr
    assert not sessions.exists() or not any(sessions.iterdir())


def test_brief_contains_character_and_rules(agent) -> None:
    result = agent([], "--dry-run")

    assert result.returncode == 0, result.stderr
    brief = Path(result.stdout.splitlines()[1]).read_text()
    assert "The planned session is 120 minutes; the lab can be continued past that, up to 240 minutes" in brief
    assert brief.startswith("# Your character")
    assert "Test Persona" in brief
    assert "**c**: a little" in brief
    assert "- Renode" in brief
    assert "600000 ms timeout" in brief and "`run-twin --last`" in brief
    assert "about 10 typed lines (new or rewritten; deleting and moving code is free) per 20-minute block" in brief
    assert "type 20 lines costs 40 minutes" in brief
    assert "hard allowance is 20 typed lines per block" in brief
    assert "`typing-left` shows your typed lines so far" in brief
    assert "at its end is rejected" in brief
    assert "there is no `./run-twin` file" in brief
    assert "`Permission denied: shell`" in brief and "it is not broken" in brief
    assert "End every block with `BLOCK DONE`" in brief
    assert "`I GIVE UP`" in brief
    assert "6 runs of the twin in total" in brief
    assert "- `logs/`: the whole log of every run" in brief


def test_changed_lines_counts_non_blank_diff(tmp_path: Path) -> None:
    start_dir = tmp_path / "start"
    end_dir = tmp_path / "end"
    start_dir.mkdir()
    end_dir.mkdir()
    (start_dir / "main.c").write_text("old one\n\nkeep\n")
    (start_dir / "gone.c").write_text("removed line\n")
    (end_dir / "main.c").write_text("new one\n\nkeep\nadded\n   \n")
    (end_dir / "extra.c").write_text("fresh\n")

    assert session.count_changed_lines(start_dir, end_dir) == 3


def test_session_stops_when_passed(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)

    result = agent([{"twin": True}, {"twin": True, "pass": True}, {"feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed"
    assert summary["passed"] is True
    assert [block["n"] for block in summary["blocks"]] == [1, 2]
    assert [run["passed"] for run in summary["runs"]] == [False, True]
    assert summary["first_pass_run"] == 2
    assert summary["feedback_problems"] == []
    assert summary["sus"] == 75.0


def test_session_stops_on_give_up(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)

    result = agent([{"journal": "not worth it", "text": "I GIVE UP, too hard", "feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "gave_up"
    assert summary["passed"] is False
    assert len(summary["blocks"]) == 1


def test_give_up_in_journal_also_stops(agent, tmp_path: Path) -> None:
    result = agent([{"journal": "I GIVE UP", "feedback": str(write_feedback(tmp_path))}])

    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert result.returncode == 0
    assert summary["end_reason"] == "gave_up"


def test_session_stops_after_two_launcher_errors(agent, tmp_path: Path) -> None:
    result = agent([{"fail": True}, {"fail": True}, {"twin": True}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "launcher_error"
    assert len(summary["blocks"]) == 2


def test_feedback_retry_lists_problems(agent, tmp_path: Path) -> None:
    bad = write_feedback(tmp_path, {"persona_id": "test-persona", "sus": [1, 2, 3]}, "bad.json")
    good = write_feedback(tmp_path, name="good.json")

    result = agent([{"text": "I GIVE UP", "feedback": str(bad)}, {"feedback": str(bad)}, {"feedback": str(good)}])

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    retry = (out / "private" / "blocks" / "feedback2" / "message.md").read_text()
    assert retry.startswith("feedback.json still has problems")
    assert "- sus must list exactly 10" in retry
    summary = json.loads((out / "private" / "summary.json").read_text())
    assert summary["feedback_problems"] == []
    assert summary["sus"] == 75.0


def test_feedback_problems_recorded_after_retry(agent, tmp_path: Path) -> None:
    bad = write_feedback(tmp_path, {"persona_id": "test-persona", "sus": [1, 2, 3]})

    result = agent([{"text": "I GIVE UP", "feedback": str(bad)}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["feedback"] is None
    assert summary["sus"] is None
    assert summary["feedback_problems"]


def test_summary_and_results_copied(agent, tmp_path: Path) -> None:
    result = agent([{"twin": True, "pass": True}, {"feedback": str(write_feedback(tmp_path))}])

    assert result.returncode == 0, result.stderr
    name = next((tmp_path / "sessions").iterdir()).name
    assert name.startswith("scenario--test-persona--")
    copied = tmp_path / "results" / name
    assert sorted(path.name for path in copied.iterdir()) == [
        "feedback.json", "journal.md", "r01.txt", "summary.json"]
    summary = json.loads((copied / "summary.json").read_text())
    assert summary["schema"] == "persona.summary/1"
    assert summary["persona"] == {"id": "test-persona", "name": "Test Persona", "mode": "solve",
                                  "reasoning_effort": "low"}
    assert summary["tokens_total"] == {"input": 100, "output": 20, "reasoning": 5}
    assert (copied / "journal.md").read_text().startswith("# Journal of Test Persona")


def test_dry_run_launches_nothing(agent, tmp_path: Path) -> None:
    result = agent([], "--dry-run")

    assert result.returncode == 0, result.stderr
    out = Path(result.stdout.splitlines()[0])
    assert (out / "workspace" / "journal.md").read_text() == "# Journal of Test Persona\n\n"
    assert (out / "private" / "bin" / "run-twin").stat().st_mode & 0o111
    assert not (out / "workspace" / "run-twin").exists()
    assert (out / "workspace" / "problem" / "problem.md").is_file()
    assert not (out / "private" / "runs" / "r01").exists()


def test_session_out_of_time(agent, tmp_path: Path) -> None:
    steps = [{"twin": True} for _ in range(2)]

    result = agent(steps, "--max-blocks", "2")

    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert result.returncode == 0
    assert summary["end_reason"] == "out_of_time"
    assert len(summary["blocks"]) == 2


def test_block_message_reports_the_clock_and_slow_typing() -> None:
    persona = {"name": "Test Persona", "pace": {"lines_per_block": 10}}
    state = {"minutes_used": 0.0, "minutes_budget": 120, "runs_left": 6, "hints_left": 3, "block_minutes": 20}
    message = session.block_message(1, state, persona, None)
    assert message.startswith("Block 1 starts at minute 0 of 120. Runs left 6, hints left 3.")
    assert "You have just sat down; start the way Test Persona would." in message
    state["minutes_used"] = 82.0
    message = session.block_message(2, state, persona, {"lines_changed": 41, "minutes": 82.0})
    assert message.startswith("Block 2 starts at minute 82 of 120.")
    assert "Typing 41 typed lines took you 82 minutes last block." in message
    assert "Typing" not in session.block_message(3, state, persona, {"lines_changed": 9, "minutes": 20.0})


def test_feedback_text_mentions_every_sus_statement() -> None:
    assert "lab environment" in feedback.schema_text("solve")


def test_launcher_gets_env_config_resume_and_block_minutes(agent, tmp_path: Path) -> None:
    result = agent([{"twin": True}, {"twin": True}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    events = tmp_path / "events"
    name = next((tmp_path / "sessions").iterdir()).name
    first = json.loads((events / f"{name}-b01.argv").read_text())
    second = json.loads((events / f"{name}-b02.argv").read_text())
    assert "--session" not in first
    assert second[-2:] == ["--session", "ses_test"]
    assert (events / f"{name}-b01.apikey").read_text() == "{env:FEP_OWNER_TOKEN}"
    assert (events / f"{name}-b02.message").read_text().startswith("Block 2 starts at minute 20 of 120.")
    summary = json.loads((tmp_path / "sessions" / name / "private" / "summary.json").read_text())
    assert [run["n"] for run in summary["runs"]] == [1, 2]
    assert summary["blocks"][0]["runs"] == 1 and summary["blocks"][2]["runs"] == 0
    assert summary["end_reason"] == "gave_up"


def test_typing_over_the_pace_costs_minutes_and_keeps_the_code(agent, tmp_path: Path) -> None:
    # 14 lines in the file replace the 1 starter line (deleting it is free): 14 typed lines,
    # inside the 20-line allowance (pace 10) but over the pace, so the block costs 28 minutes
    # and keeps the code.
    result = agent([{"edit": 14}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    first = summary["blocks"][0]
    assert first["lines_changed"] == 14 and first["minutes"] == 28.0
    assert first["allowance"] == 20 and first["rejected"] is False
    main_c = (out / "workspace" / "firmware" / "main.c").read_text().splitlines()
    assert len(main_c) == 14 and all(line.startswith("/* changed */") for line in main_c)
    message = (tmp_path / "events" / f"{out.name}-b02.message").read_text()
    assert message.startswith("Block 2 starts at minute 28 of 120.")
    assert "Typing 14 typed lines took you 28 minutes last block." in message


def test_session_runs_out_of_time_from_typing(agent, tmp_path: Path) -> None:
    # 14 typed lines cost 28 minutes, then 14 more each cost 28: 28+28*4 = 140 >= 2*60.
    steps = [{"edit": 14}, {"edit": 28}, {"edit": 42}, {"edit": 56}, {"edit": 70}, {}]
    result = agent(steps, "--max-blocks", "0", "--session-minutes", "60")

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun" and len(summary["blocks"]) == 5
    assert all(not block["rejected"] for block in summary["blocks"])


def test_run_twin_allowed_while_the_typing_fits_the_session(agent, tmp_path: Path) -> None:
    result = agent([{"edit": 14, "twin": True}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    state = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "state.json").read_text())
    assert len(state["runs"]) == 1 and state["time_refusals"] == 0


def test_run_twin_refused_when_the_typing_used_up_the_session(agent, tmp_path: Path) -> None:
    # 14 typed lines take 28 minutes, more than the 20-minute session left at factor 1.0;
    # the block is inside the allowance, so the code stays.
    feedback = write_feedback(tmp_path)
    result = agent([{"edit": 14, "twin": True}, {"feedback": str(feedback)}],
                   "--max-blocks", "0", "--session-minutes", "20", "--overrun-factor", "1.0")

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    state = json.loads((out / "private" / "state.json").read_text())
    assert state["time_refusals"] == 1
    assert not any(run.get("passed") for run in state["runs"])
    assert (out / "workspace" / "firmware" / "main.c").read_text().count("/* changed */") == 14


def test_run_twin_allowed_past_budget_but_refused_past_overrun(agent, tmp_path: Path) -> None:
    # budget 60, hard limit 120. Blocks 1-3 cost 28+28+28=84; block 4 types 14 more (28
    # minutes) and runs at minute 112 (past the budget, inside the limit). Block 5's 28
    # minutes would pass 120, so its run is refused.
    steps = [{"edit": 14}, {"edit": 28}, {"edit": 42}, {"edit": 56, "twin": True},
             {"edit": 70, "twin": True}, {}]
    result = agent(steps, "--max-blocks", "0", "--session-minutes", "60")

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    state = json.loads((out / "private" / "state.json").read_text())
    persona_runs = [run for run in state["runs"] if not run.get("final_auto")]
    assert state["time_refusals"] == 1 and len(persona_runs) == 1
    assert persona_runs[0]["minute"] == 112.0
    assert (out / "workspace" / "firmware" / "main.c").read_text().count("/* changed */") == 70


def dry_run_state(agent, tmp_path: Path, *extra: str) -> tuple[dict, str]:
    result = agent([], "--dry-run", *extra)
    assert result.returncode == 0, result.stderr
    out = Path(result.stdout.splitlines()[0])
    state = json.loads((out / "private" / "state.json").read_text())
    return state, (out / "private" / "brief.md").read_text()


def test_session_minutes_and_block_length_scale_the_pace(agent, tmp_path: Path) -> None:
    state, brief = dry_run_state(agent, tmp_path, "--max-blocks", "0", "--session-minutes", "480",
                                 "--block-minutes", "40")
    assert state["minutes_budget"] == 480
    assert state["pace_lines"] == 20  # 10 lines per 20 minutes -> 20 per 40-minute block
    assert "- 480 minutes of the character's time; a block normally takes 40 minutes." in brief
    assert "about 20 typed lines (new or rewritten; deleting and moving code is free) per 40-minute block" in brief


def test_brief_offers_check_only_when_the_lab_defines_it(agent, tmp_path: Path) -> None:
    state, brief = dry_run_state(agent, tmp_path)
    assert "`check`" not in brief and state["check_cmd"] is None
    state, brief = dry_run_state(agent, tmp_path, "--check-cmd", "make test", "--max-block-checks", "3",
                                 "--sessions-root", str(tmp_path / "sessions-2"))
    assert "- `check`: what you would type in the IDE terminal" in brief
    assert "you can use it 3 times per block" in brief
    assert state["check_cmd"] == "make test" and state["max_block_checks"] == 3


def test_hint_titles_parsed_and_listed() -> None:
    text = "# Hints\n\n## Hint 1: where to start\nread\n\n## Hint 2\nsecond\n\n## Hint 3 - SipHash\nthird\n"
    assert session.parse_hints(text) == ["read", "second", "third"]
    assert session.parse_hint_titles(text) == ["where to start", "", "SipHash"]
    brief = session.render_brief({"id": "x", "name": "X"}, minutes=60, runs=3, hints=2, max_block_runs=2,
                                 block_minutes=20, hint_titles=session.parse_hint_titles(text))
    assert "- Hint topics: 1. where to start; 3. SipHash." in brief
    assert "`hint N` for hint N" in brief


def test_block_message_states_the_pace() -> None:
    persona = {"name": "Test Persona"}
    state = {"minutes_used": 40.0, "minutes_budget": 480, "runs_left": 6, "hints_left": 3,
             "block_minutes": 40, "pace_lines": 20}
    message = session.block_message(2, state, persona, None)
    assert ("At your pace about 20 typed lines (new or rewritten; deleting and moving code is free) "
            "fit in this 40-minute block.") in message
    assert "The hard allowance is 40 typed lines." in message


def test_block_message_after_a_rejected_block_says_what_happened() -> None:
    persona = {"name": "Test Persona", "pace": {"lines_per_block": 10}}
    state = {"minutes_used": 20.0, "minutes_budget": 120, "runs_left": 6, "hints_left": 3,
             "block_minutes": 20, "pace_lines": 10, "overrun_factor": 2.0}
    previous = {"lines_changed": 31, "minutes": 20.0, "allowance": 20, "rejected": True}
    message = session.block_message(2, state, persona, previous)
    assert "Last block was rejected" in message
    assert "you typed 31 lines, over the allowance of 20" in message
    assert "restored to how it was at the start of that block" in message
    assert "a copy of what you wrote was kept" in message
    assert "charged its planned 20 minutes" in message
    assert "your journal was kept" in message
    assert "This block's allowance is 20 typed lines." in message


def test_rejected_block_restores_firmware_keeps_copy_and_journal(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # 30 lines replace the 1 starter line (deleting it is free): 30 typed lines, 10 over the
    # 20-line allowance (pace 10). The run is refused inside the block and rejected at its end.
    steps = [{"edit": 30, "twin": True, "journal": "my whole solution"},
             {"journal": "I GIVE UP"}, {"feedback": str(feedback)}]
    result = agent(steps)

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    first = summary["blocks"][0]
    assert first["rejected"] is True
    assert first["lines_changed"] == 30 and first["allowance"] == 20 and first["minutes"] == 20.0
    assert first["runs"] == 0
    assert summary["blocks_rejected"] == 1
    assert summary["runs"] == []
    # Firmware restored to the block-start snapshot; rejected tree kept privately; journal kept.
    assert (out / "workspace" / "firmware" / "main.c").read_text() == "int main(void) { return 0; }\n"
    rejected = out / "private" / "blocks" / "b01" / "rejected" / "main.c"
    assert rejected.read_text().count("/* changed */") == 30
    assert "my whole solution" in (out / "workspace" / "journal.md").read_text()
    # The next block's opening message says what happened and states the allowance.
    message = (tmp_path / "events" / f"{out.name}-b02.message").read_text()
    assert "Last block was rejected: you typed 30 lines, over the allowance of 20." in message
    assert "This block's allowance is 20 typed lines." in message
    copied = json.loads((tmp_path / "results" / out.name / "summary.json").read_text())
    assert copied["blocks_rejected"] == 1


def test_rejected_block_does_not_change_a_no_pace_session(agent, tmp_path: Path) -> None:
    persona = tmp_path / "persona.yaml"
    doc = persona.read_text(encoding="utf-8").replace("pace:\n  lines_per_block: 10\n", "")
    persona.write_text(doc, encoding="utf-8")
    result = agent([{"edit": 40}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    first = summary["blocks"][0]
    assert first["lines_changed"] == 40 and first["minutes"] == 20.0
    assert "rejected" not in first and "allowance" not in first
    assert summary["blocks_rejected"] == 0
    assert (out / "workspace" / "firmware" / "main.c").read_text().count("/* changed */") == 40


def test_run_allowed_with_less_than_a_block_left_when_nothing_was_typed(agent, tmp_path: Path) -> None:
    # budget 60, limit 120. Blocks 1-4 cost 30+28+28+28=114 (6 minutes left); block 5 types
    # nothing and runs at once.
    steps = [{"edit": 14}, {"edit": 28}, {"edit": 42}, {"edit": 56}, {"twin": True}, {}]
    result = agent(steps, "--max-blocks", "0", "--session-minutes", "60")

    assert result.returncode == 0, result.stderr
    state = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "state.json").read_text())
    assert len(state["runs"]) == 1 and state["time_refusals"] == 0


def test_passes_inside_budget_records_new_fields(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)

    result = agent([{"twin": True}, {"twin": True, "pass": True}, {"feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["passed"] is True and summary["end_reason"] == "passed"
    assert summary["minutes_budget"] == 120
    assert summary["minutes_at_pass"] == 20.0
    assert summary["passed_in_budget"] is True
    assert summary["overrun_minutes"] == 0.0
    assert [run["minute"] for run in summary["runs"]] == [0.0, 20.0]
    assert [run["checks_passed"] for run in summary["runs"]] == [1, 1]


def test_passes_at_1_4_times_the_budget_is_not_in_budget(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)

    # 14 + 17 + 17 + 17 + 18 = 83 typed lines at 10 per 20 minutes: 166 minutes = 1.38 *
    # 120, every block inside the 20-line allowance.
    steps = [{"edit": 14}, {"edit": 31}, {"edit": 48}, {"edit": 65},
             {"edit": 83, "twin": True, "pass": True}, {"feedback": str(feedback)}]
    result = agent(steps)

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["passed"] is True and summary["end_reason"] == "passed"
    assert summary["passed_in_budget"] is False
    assert summary["minutes_at_pass"] == 166.0
    assert summary["minutes_budget"] == 120
    assert summary["overrun_minutes"] == 46.0
    assert summary["runs"][0]["minute"] == 166.0


def test_overrun_factor_one_keeps_todays_stop_at_the_budget(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    result = agent([{"twin": True, "pass": True}, {"feedback": str(feedback)}], "--overrun-factor", "1.0")

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    # Old keys keep today's meanings and values.
    assert summary["schema"] == "persona.summary/1"
    assert summary["end_reason"] == "passed"
    assert summary["passed"] is True
    assert summary["first_pass_run"] == 1
    assert summary["tokens_total"] == {"input": 100, "output": 20, "reasoning": 5}
    assert summary["feedback_problems"] == [] and summary["sus"] == 75.0
    assert summary["blocks"][0]["lines_changed"] == 0 and summary["blocks"][0]["minutes"] == 20.0
    [run] = summary["runs"]
    assert {k: run[k] for k in ("n", "block", "exit_code", "passed", "infra_error", "checks_passed",
                                "checks_total", "node", "cmd_seconds", "memory_peak_bytes")} == {
        "n": 1, "block": 1, "exit_code": 0, "passed": True, "infra_error": False,
        "checks_passed": 1, "checks_total": 2, "node": "worker-3", "cmd_seconds": 1.5,
        "memory_peak_bytes": 2048}
    # And a session that reaches the budget still ends as out_of_time at factor 1.0.
    other = tmp_path / "other"
    other.mkdir()
    (tmp_path / "events" / "calls").unlink()
    result = agent([{} for _ in range(7)], "--overrun-factor", "1.0", "--sessions-root", str(other))
    assert result.returncode == 0, result.stderr
    old = json.loads((next(other.iterdir()) / "private" / "summary.json").read_text())
    assert old["end_reason"] == "out_of_time" and len(old["blocks"]) == 6 and old["runs"] == []


def test_block_message_tells_the_truth_past_the_budget() -> None:
    persona = {"name": "Test Persona", "pace": {"lines_per_block": 10}}
    state = {"minutes_used": 275.0, "minutes_budget": 240, "runs_left": 6, "hints_left": 3,
             "block_minutes": 30, "overrun_factor": 2.0}
    message = session.block_message(2, state, persona, None)
    assert "The planned session is 240 minutes; the lab can be continued past it, up to 480 minutes" in message
    assert "You are 35 minutes past the planned 240." in message
    state["runs"] = [{"block": 1, "queue_seconds": 660.0}]
    state["minutes_used"] = 240.0
    message = session.block_message(2, state, persona, None)
    assert "The twin was busy for 11 minutes; that wait is not counted." in message


def test_overrun_limit_with_changed_code_runs_once_automatically(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # 14 typed lines cost 28 minutes, then 14 more per block cost 28: after 8 blocks
    # 28 + 7*28 = 224, block 9 adds 28 -> 252 > 2 * 120, no twin run at all.
    steps = [{"edit": 14 + 14 * i} for i in range(9)] + [{"feedback": str(feedback)}]
    result = agent(steps, "--max-blocks", "0", "--session-minutes", "120")

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun"
    assert summary["passed"] is False and summary["minutes_at_pass"] is None
    assert summary["overrun_minutes"] == 132.0
    [run] = summary["runs"]
    assert run["final_auto"] is True and run["minute"] == 252.0 and run["passed"] is False
    state = json.loads((out / "private" / "state.json").read_text())
    assert state["runs_left"] == 6 and state["block_runs"] == 0  # not counted against the persona
    assert len(state["runs"]) == 1


def test_auto_final_run_is_skipped_when_firmware_is_unchanged(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # Block 1 types 14 lines (28 minutes) and runs it; blocks 2-12 add 20 minutes each
    # to 248 >= 240 without another edit, so the last run already has the final code.
    steps = [{"edit": 14, "twin": True}] + [{} for _ in range(11)] + [{"feedback": str(feedback)}]
    result = agent(steps, "--max-blocks", "0", "--session-minutes", "120")

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun"
    assert len(summary["blocks"]) == 12
    assert len(summary["runs"]) == 1 and "final_auto" not in summary["runs"][0]


def test_queue_wait_is_recorded_and_not_charged_to_minutes(agent, tmp_path: Path) -> None:
    result = agent([{"twin": True}, {"journal": "I GIVE UP"}, {}],
                   env={"FAKE_SLEEP": "0.5", "FAKE_CMD_SECONDS": "0.1"})

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    [run] = summary["runs"]
    assert run["queue_seconds"] >= 0.3
    assert summary["blocks"][0]["wall_seconds"] >= 0.4
    assert summary["blocks"][0]["minutes"] == 20.0  # the wait is the platform's, not the persona's
    assert summary["queue_seconds_total"] == run["queue_seconds"]


def test_resume_past_the_budget_keeps_the_new_fields(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # 14 (+28), 17 (+34), 19 (+38), 20 (+40) typed lines = 140 minutes, all inside the
    # 20-line allowance; block 4 is cut off and charged on resume, then block 5 passes.
    steps = [{"edit": 14}, {"edit": 31}, {"edit": 50}, {"edit": 70, "kill_driver": True},
             {"twin": True, "pass": True}, {"feedback": str(feedback)}]

    killed = agent(steps)
    session_dir = next((tmp_path / "sessions").iterdir())
    assert killed.returncode == -9

    resumed = agent.resume(session_dir)
    assert resumed.returncode == 0, resumed.stderr
    summary = json.loads((session_dir / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed" and summary["passed"] is True
    assert summary["minutes_budget"] == 120 and summary["passed_in_budget"] is False
    assert summary["minutes_at_pass"] == 140.0
    assert summary["overrun_minutes"] == 40.0
    assert summary["runs"][0]["minute"] == 140.0
    message = (tmp_path / "events" / f"{session_dir.name}-b05.message").read_text()
    assert "You are 20 minutes past the planned 120." in message


def test_dry_run_records_overrun_factor_and_block_ceiling(agent, tmp_path: Path) -> None:
    result = agent([], "--dry-run", "--max-blocks", "0", "--session-minutes", "60", "--block-minutes", "30",
                   "--overrun-factor", "2.0")
    assert result.returncode == 0, result.stderr
    out = Path(result.stdout.splitlines()[0])
    state = json.loads((out / "private" / "state.json").read_text())
    plan = json.loads((out / "private" / "plan.json").read_text()) if (out / "private" / "plan.json").exists() else None
    assert state["minutes_budget"] == 60 and state["overrun_factor"] == 2.0
    assert state["minutes_at_pass"] is None and state["passed_in_budget"] is False
    brief = (out / "private" / "brief.md").read_text()
    assert "The planned session is 60 minutes; the lab can be continued past that, up to 120 minutes" in brief
    assert plan is None  # plan.json is written by start, not dry-run


EXTRACT_LAB = '''#!/usr/bin/env python3
import sys
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("--out") + 1])
with open(Path(__file__).with_name("extract-ids.txt"), "a") as ids:
    ids.write(args[args.index("--id") + 1] + "\\n")
for part in ("firmware_seed", "problem_seed", "renode"):
    (out / "output" / part).mkdir(parents=True, exist_ok=True)
(out / "output" / "firmware_seed" / "main.c").write_text("int main(void) { return 0; }\\n")
'''


def test_extract_run_id_names_the_image_and_time(tmp_path: Path) -> None:
    """Two images with the same tag must not share a lab run directory (and its old files)."""
    lab = tmp_path / "extract-lab"
    lab.write_text(EXTRACT_LAB, encoding="utf-8")
    lab.chmod(0o755)
    for image in ("renode-lab/yubikey:r1", "renode-lab/aqualine:r1"):
        args = argparse.Namespace(image=image, out=str(tmp_path / "surf"), lab=str(lab))
        assert session.cmd_extract(args) == 0
    ids = (tmp_path / "extract-ids.txt").read_text().split()
    assert ids[0].startswith("extract-yubikey-r1-") and ids[1].startswith("extract-aqualine-r1-")
    assert ids[0] != ids[1]
    assert (tmp_path / "surf" / "firmware" / "main.c").exists()


def test_extract_of_an_image_without_renode_notes_leaves_the_part_out(tmp_path: Path) -> None:
    """An image with a closed harness has no /workspace/renode: no empty folder is invented for it."""
    lab = tmp_path / "extract-lab"
    lab.write_text(EXTRACT_LAB.replace('"problem_seed", "renode")', '"problem_seed")'), encoding="utf-8")
    lab.chmod(0o755)
    stale = tmp_path / "surf" / "renode"
    stale.mkdir(parents=True)
    args = argparse.Namespace(image="renode-lab/yubikey:yk17", out=str(tmp_path / "surf"), lab=str(lab))
    assert session.cmd_extract(args) == 0
    assert (tmp_path / "surf" / "firmware" / "main.c").exists() and (tmp_path / "surf" / "problem").is_dir()
    assert not stale.exists()
    lab.write_text(EXTRACT_LAB.replace('("firmware_seed", "problem_seed", "renode")', '("firmware_seed",)'),
                   encoding="utf-8")
    assert session.cmd_extract(args) == 1          # the statement is not optional


def test_the_brief_names_renode_only_when_the_workspace_has_it() -> None:
    common = dict(minutes=60, runs=3, hints=2, max_block_runs=2, block_minutes=20)
    assert "`renode/`" in session.render_brief({"id": "x", "name": "X"}, **common)
    assert "renode" not in session.render_brief({"id": "x", "name": "X"}, renode=False, **common)


def test_resume_charges_the_cut_block_and_carries_on(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    steps = [{"twin": True}, {"edit": 12, "twin": True, "kill_driver": True},
             {"twin": True, "pass": True}, {"feedback": str(feedback)}]

    killed = agent(steps)

    session_dir = next((tmp_path / "sessions").iterdir())
    assert killed.returncode == -9
    assert not (session_dir / "private" / "summary.json").exists()
    progress = json.loads((session_dir / "private" / "progress.json").read_text())
    assert [block["n"] for block in progress["blocks"]] == [1]

    resumed = agent.resume(session_dir)

    assert resumed.returncode == 0, resumed.stderr
    summary = json.loads((session_dir / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed"
    assert [block["n"] for block in summary["blocks"]] == [1, 2, 3]
    assert [block.get("interrupted", False) for block in summary["blocks"]] == [False, True, False]
    cut = summary["blocks"][1]
    assert cut["lines_changed"] >= 12 and cut["runs"] == 1 and cut["minutes"] > 0
    assert len(summary["runs"]) == 3
    message = (tmp_path / "events" / f"{session_dir.name}-b03.message").read_text()
    assert "cut short" in message
    assert (tmp_path / "results" / session_dir.name / "summary.json").is_file() or any(
        path.name == "summary.json" for path in (tmp_path / "results").rglob("summary.json"))


def test_resume_refuses_a_finished_session(agent, tmp_path: Path) -> None:
    agent([{"twin": True, "pass": True}, {"feedback": str(write_feedback(tmp_path))}])
    session_dir = next((tmp_path / "sessions").iterdir())

    result = agent.resume(session_dir)

    assert result.returncode == 2
    assert "finished" in result.stderr


def test_resume_after_the_last_block_only_asks_for_feedback(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    agent([{"twin": True, "pass": True}, {"feedback": str(feedback)}])
    session_dir = next((tmp_path / "sessions").iterdir())
    # As if the driver died after the last block and before the feedback round.
    (session_dir / "private" / "summary.json").unlink()
    calls_before = int((tmp_path / "events" / "calls").read_text())

    result = agent.resume(session_dir)

    assert result.returncode == 0, result.stderr
    summary = json.loads((session_dir / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed"
    assert len(summary["blocks"]) == 1
    assert int((tmp_path / "events" / "calls").read_text()) == calls_before + 1


def test_every_hint_file_is_a_ladder_numbered_from_one() -> None:
    files = sorted((session.HERE / "hints").glob("*.md"))
    assert files
    for path in files:
        text = path.read_text(encoding="utf-8")
        numbers = [int(match[1]) for match in map(session.HINT_RE.match, text.splitlines()) if match]
        assert numbers == list(range(1, len(numbers) + 1)) and numbers, path.name
        assert all(session.parse_hints(text)), path.name


def test_extract_run_id_fits_the_lab_limit_and_keeps_the_time():
    from datetime import datetime, timezone
    now = datetime(2026, 12, 27, 3, 17, 7, tzinfo=timezone.utc)
    short = session.extract_run_id("renode-lab/carpatsat:cs15-l1", now)
    assert short == "extract-carpatsat-cs15-l1-20261227t031707z"
    long = session.extract_run_id("renode-lab/pressguard:ps19-l1", now)  # 43 characters before
    assert len(long) <= 42 and long.endswith("-20261227t031707z")
    assert long.startswith("extract-pressguard-ps19-l")
    longer = session.extract_run_id("10.0.0.1:5000/renode-lab/a-very-long-scenario-name:tag-l4", now)
    assert len(longer) <= 42 and longer.endswith("-20261227t031707z") and "--" not in longer


def test_an_unreachable_engine_costs_no_minutes_and_the_session_goes_on(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # The engine drops for blocks 2 and 3 and again for the first feedback round.
    result = agent([{"twin": True}, {"silent": True}, {"silent": True}, {"twin": True, "pass": True},
                    {"silent": True}, {"feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    session_dir = next((tmp_path / "sessions").iterdir())
    summary = json.loads((session_dir / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed" and summary["outages"] == 2
    assert [block["minutes"] for block in summary["blocks"]] == [20.0, 0.0, 0.0, 20.0]
    assert summary["minutes_at_pass"] == summary["runs"][-1]["minute"] <= 40.0
    assert summary["feedback"] and not summary["feedback_problems"]
    message = (tmp_path / "events" / f"{session_dir.name}-b04.message").read_text()
    assert message.startswith("Block 4 starts at minute 20 of 120.") and "cut short" not in message


def test_outages_do_not_use_up_the_block_ceiling(agent, tmp_path: Path) -> None:
    result = agent([{"silent": True}, {"twin": True}, {"twin": True}, {}], "--max-blocks", "2")

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_time" and [b["runs"] for b in summary["blocks"]] == [0, 1, 1]


def test_reopen_continues_a_session_that_ended_on_a_launcher_error(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    # Block 2 is cut while the agent works, then four silent blocks (waits "0 0 0") and four
    # silent tries for the feedback end the session; the engine is back for call 11.
    steps = [{"twin": True}, {"edit": 5, "fail": True}, *[{"silent": True}] * 8,
             {"twin": True, "pass": True}, {"feedback": str(feedback)}]
    ended = agent(steps)
    assert ended.returncode == 0, ended.stderr
    session_dir = next((tmp_path / "sessions").iterdir())
    private = session_dir / "private"
    first = json.loads((private / "summary.json").read_text())
    assert first["end_reason"] == "launcher_error" and first["outages"] == 4

    # A summary written before outages were free: its empty blocks still carry their minutes.
    old = json.loads((private / "progress.json").read_text())
    state = json.loads((private / "state.json").read_text())
    for block in old["blocks"][2:]:
        block.pop("outage")
        block["minutes"] = 20.0
        state["minutes_used"] += 20.0
    (private / "progress.json").write_text(json.dumps(old))
    (private / "state.json").write_text(json.dumps(state))

    refused = agent.resume(session_dir)
    assert refused.returncode != 0 and "is finished" in refused.stderr
    again = agent.resume(session_dir, "--reopen")

    assert again.returncode == 0, again.stderr
    summary = json.loads((private / "summary.json").read_text())
    assert summary["end_reason"] == "passed" and summary["passed_in_budget"] is True
    assert [block["minutes"] for block in summary["blocks"]] == [20.0, 20.0, 0.0, 0.0, 0.0, 0.0, 20.0]
    assert summary["minutes_at_pass"] == 40.0 and len(summary["reopened"]) == 1
    message = (tmp_path / "events" / f"{session_dir.name}-b07.message").read_text()
    assert "cut short" in message
    kept = private / "reopened" / "1"
    assert json.loads((kept / "summary.json").read_text()) == first
    assert (kept / "feedback1").is_dir() and summary["feedback"]


def test_reopen_refuses_a_session_that_ended_by_itself(agent, tmp_path: Path) -> None:
    feedback = write_feedback(tmp_path)
    assert agent([{"twin": True, "pass": True}, {"feedback": str(feedback)}]).returncode == 0
    session_dir = next((tmp_path / "sessions").iterdir())

    result = agent.resume(session_dir, "--reopen")

    assert result.returncode != 0 and "only launcher_error can be reopened" in result.stderr
    assert (session_dir / "private" / "summary.json").is_file()
