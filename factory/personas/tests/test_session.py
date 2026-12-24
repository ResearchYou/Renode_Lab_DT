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
    for name in ("run-twin", "hint", "check"):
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
    assert "about 10 changed code lines per 20-minute block" in brief
    assert "change 20 lines costs 40 minutes" in brief
    assert "there is no `./run-twin` file" in brief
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

    assert session.count_changed_lines(start_dir, end_dir) == 5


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
    assert "Typing 41 changed lines took you 82 minutes last block." in message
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
    result = agent([{"edit": 40}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    first = summary["blocks"][0]
    assert first["lines_changed"] == 41 and first["minutes"] == 82.0  # 41 lines at 10 per 20 minutes
    main_c = (out / "workspace" / "firmware" / "main.c").read_text().splitlines()
    assert main_c.count("/* changed */") == 40
    message = (tmp_path / "events" / f"{out.name}-b02.message").read_text()
    assert message.startswith("Block 2 starts at minute 82 of 120.")
    assert "Typing 41 changed lines took you 82 minutes last block." in message


def test_session_runs_out_of_time_from_typing(agent, tmp_path: Path) -> None:
    result = agent([{"edit": 40}, {"edit": 130}, {}])  # 82 + 180 minutes > 240

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun" and len(summary["blocks"]) == 2


def test_run_twin_allowed_while_the_typing_fits_the_session(agent, tmp_path: Path) -> None:
    result = agent([{"edit": 40, "twin": True}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    state = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "state.json").read_text())
    assert len(state["runs"]) == 1 and state["time_refusals"] == 0


def test_run_twin_refused_when_the_typing_used_up_the_session(agent, tmp_path: Path) -> None:
    result = agent([{"edit": 70, "twin": True}, {"journal": "I GIVE UP"}, {}], "--overrun-factor", "1.0")

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    state = json.loads((out / "private" / "state.json").read_text())
    assert state["time_refusals"] == 1
    assert not any(run.get("passed") for run in state["runs"])
    assert (out / "workspace" / "firmware" / "main.c").read_text().count("/* changed */") == 70


def test_run_twin_allowed_past_budget_but_refused_past_overrun(agent, tmp_path: Path) -> None:
    result = agent([{"edit": 70, "twin": True}, {"journal": "I GIVE UP"}, {}])

    assert result.returncode == 0, result.stderr
    state = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "state.json").read_text())
    assert state["time_refusals"] == 0 and len(state["runs"]) == 1

    other = tmp_path / "past"
    other.mkdir()
    (tmp_path / "events" / "calls").unlink()
    result = agent([{"edit": 130, "twin": True}, {"journal": "I GIVE UP"}, {}],
                   "--sessions-root", str(other))
    assert result.returncode == 0, result.stderr
    state = json.loads((next(other.iterdir()) / "private" / "state.json").read_text())
    assert state["time_refusals"] == 1
    assert (next(other.iterdir()) / "workspace" / "firmware" / "main.c").read_text().count("/* changed */") == 130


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
    assert "about 20 changed code lines per 40-minute block" in brief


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
    assert "At your pace about 20 changed lines fit in this 40-minute block." in message


def test_run_allowed_with_less_than_a_block_left_when_nothing_was_typed(agent, tmp_path: Path) -> None:
    # Block 1 types 55 lines (110 of 120 minutes); block 2 runs at once with 10 minutes left.
    result = agent([{"edit": 54}, {"twin": True}, {}])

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

    # 84 changed lines at 10 per 20 minutes: 168 minutes = 1.4 * 120.
    result = agent([{"edit": 83, "twin": True, "pass": True}, {"feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["passed"] is True and summary["end_reason"] == "passed"
    assert summary["passed_in_budget"] is False
    assert summary["minutes_at_pass"] == 168.0
    assert summary["minutes_budget"] == 120
    assert summary["overrun_minutes"] == 48.0
    assert summary["runs"][0]["minute"] == 168.0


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
    # 131 changed lines cost 262 minutes: past 2 * 120 with no twin run at all.
    result = agent([{"edit": 130}, {"feedback": str(feedback)}])

    assert result.returncode == 0, result.stderr
    out = next((tmp_path / "sessions").iterdir())
    summary = json.loads((out / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun"
    assert summary["passed"] is False and summary["minutes_at_pass"] is None
    assert summary["overrun_minutes"] == 142.0
    [run] = summary["runs"]
    assert run["final_auto"] is True and run["minute"] == 262.0 and run["passed"] is False
    state = json.loads((out / "private" / "state.json").read_text())
    assert state["runs_left"] == 6 and state["block_runs"] == 0  # not counted against the persona
    assert len(state["runs"]) == 1


def test_auto_final_run_is_skipped_when_firmware_is_unchanged(agent, tmp_path: Path) -> None:
    # Block 1 changes the code (142 minutes) and runs it; blocks 2-6 add 20 minutes each
    # to 242 >= 240 without another edit, so the last run already has the final code.
    steps = [{"edit": 70, "twin": True}] + [{} for _ in range(6)]
    result = agent(steps)

    assert result.returncode == 0, result.stderr
    summary = json.loads((next((tmp_path / "sessions").iterdir()) / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "out_of_overrun"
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
    steps = [{"edit": 40}, {"edit": 70, "kill_driver": True},
             {"twin": True, "pass": True}, {"feedback": str(feedback)}]

    killed = agent(steps)
    session_dir = next((tmp_path / "sessions").iterdir())
    assert killed.returncode == -9

    resumed = agent.resume(session_dir)
    assert resumed.returncode == 0, resumed.stderr
    summary = json.loads((session_dir / "private" / "summary.json").read_text())
    assert summary["end_reason"] == "passed" and summary["passed"] is True
    assert summary["minutes_budget"] == 120 and summary["passed_in_budget"] is False
    assert summary["minutes_at_pass"] == 142.0
    assert summary["overrun_minutes"] == 42.0
    assert summary["runs"][0]["minute"] == 142.0
    message = (tmp_path / "events" / f"{session_dir.name}-b03.message").read_text()
    assert "You are 22 minutes past the planned 120." in message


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
