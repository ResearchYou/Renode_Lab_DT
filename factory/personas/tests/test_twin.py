from __future__ import annotations

import json
import os
import subprocess

import twin
from pathlib import Path

TWIN = Path(__file__).resolve().parents[1] / "twin.py"


def read_state(private: Path) -> dict:
    return json.loads((private / "state.json").read_text())


def run_twin(private: Path, fake_lab: Path, *, passed: bool = True, last: bool = False) -> subprocess.CompletedProcess:
    command = [str(private / "bin" / "run-twin")] + (["--last"] if last else [])
    return subprocess.run(command, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "FAKE_PASS": "1" if passed else "0"})


def start_block(private: Path, *, pace_lines: int = 10, block_minutes: int = 20) -> None:
    """Give the session a block-start snapshot and a typing pace."""
    import shutil
    shape = read_state(private)
    workspace = Path(shape["workspace"])
    start = private / "blocks" / "b01" / "start"
    start.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(workspace / "firmware", start)
    shape.update({"pace_lines": pace_lines, "block_minutes": block_minutes})
    (private / "state.json").write_text(json.dumps(shape))


def test_run_counts_budget_and_records_pass(session: Path) -> None:
    result = run_twin(session, session)

    assert result.returncode == 0
    state = read_state(session)
    assert state["runs_left"] == 17
    assert state["block_runs"] == 1
    assert state["passed"] is True
    [record] = state["runs"]
    assert {k: record[k] for k in ("n", "block", "exit_code", "passed", "infra_error", "checks_passed",
                                   "checks_total", "node", "cmd_seconds", "memory_peak_bytes")} == {
        "n": 1, "block": 1, "exit_code": 0, "passed": True, "infra_error": False,
        "checks_passed": 1, "checks_total": 2, "node": "worker-3", "cmd_seconds": 1.5,
        "memory_peak_bytes": 2048}
    assert record["started"].endswith("Z")
    assert "wall_seconds" in record
    run_dir = session / "runs" / "r01"
    for name in ("firmware.tgz", "console.txt", "participant.txt"):
        assert (run_dir / name).is_file()


def test_run_refuses_when_block_cap_hit(session: Path) -> None:
    state = read_state(session)
    state["block_runs"] = 4
    (session / "state.json").write_text(json.dumps(state))

    result = run_twin(session, session)

    assert result.returncode == 3
    assert "You already ran the twin 4 times in this block." in result.stdout
    assert "BLOCK DONE" in result.stdout
    after = read_state(session)
    assert (after["runs_left"], after["block_runs"], after["runs"]) == (18, 4, [])
    assert not (session / "runs" / "r01").exists()


def test_run_refuses_when_out_of_runs(session: Path) -> None:
    state = read_state(session)
    state["runs_left"] = 0
    (session / "state.json").write_text(json.dumps(state))

    result = run_twin(session, session)

    assert result.returncode == 3
    assert result.stdout == "No runs left: the lab time is over. Write your journal.\n"
    assert read_state(session)["runs"] == []


def test_infra_failure_refunds_run(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_INFRA": "1"})

    assert result.returncode == 2
    assert "The twin could not start (platform problem, not your code). This run was not counted." in result.stdout
    assert "trying once more" in result.stdout
    assert "Cause: the lab command ended with code 1 without a result." in result.stdout
    state = read_state(session)
    assert (state["runs_left"], state["block_runs"], state["passed"]) == (18, 0, False)
    assert state["runs"][0]["infra_error"] is True
    assert state["runs"][0]["retried"] is True
    assert "Nothing was built or run" in (workspace / "logs" / "run-01.log").read_text()


def test_one_platform_failure_is_retried_and_the_run_counts(session: Path) -> None:
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_INFRA_ONCE": "1", "FAKE_PASS": "1"})

    assert result.returncode == 0
    assert "the run was stopped on the cluster before it started); trying once more." in result.stdout
    state = read_state(session)
    assert state["runs"][0]["infra_error"] is False and state["runs"][0]["retried"] is True
    assert state["passed"] is True
    args = json.loads((session / "runs" / "r01" / "args.json").read_text())
    assert args[args.index("--id") + 1].endswith("-r01b")


def test_participant_view_hides_lab_markers(session: Path) -> None:
    run_twin(session, session)

    view = (session / "runs" / "r01" / "participant.txt").read_text()
    assert "@@LAB_" not in view
    assert "@@LAB_START@@" not in view and "@@LAB_METRICS@@" not in view
    assert "build ok" in view
    assert "[PASS] frame crc" in view
    assert "lines not shown" not in view
    assert view.rstrip().endswith("Full log: logs/run-01.log\nFull report: output/report.html")
    workspace = Path(read_state(session)["workspace"])
    saved = (workspace / "logs" / "run-01.log").read_text()
    assert saved == "build ok\n[PASS] frame crc\n[FAIL] replay refused: got accept\n"


def test_participant_view_names_report_html_only_when_written() -> None:
    log = "@@LAB_START@@\nbuild ok\n"
    assert "Full report:" not in twin.participant_view(log, None, "logs/run-01.log", has_report=False)
    assert twin.participant_view(log, None, "logs/run-01.log").rstrip().endswith("Full report: output/report.html")


def test_long_log_shows_head_and_tail_and_saves_the_whole_log(session: Path) -> None:
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_LONG_LOG": "400"})

    lines = result.stdout.splitlines()
    # 403 log lines: build ok, line 1..400, two check lines. Head 60, marker, tail 200.
    assert lines[1] == "build ok" and lines[60] == "line 59"
    assert lines[61] == "[... 143 lines not shown here; the whole log is in logs/run-01.log ...]"
    assert lines[62] == "line 203"
    assert "line 60\n" not in result.stdout and "line 202\n" not in result.stdout
    assert "[FAIL] replay refused: got accept" in result.stdout
    workspace = Path(read_state(session)["workspace"])
    saved = (workspace / "logs" / "run-01.log").read_text().splitlines()
    assert len(saved) == 403 and saved[60] == "line 60" and saved[-1] == "[FAIL] replay refused: got accept"
    assert not (workspace / "firmware" / "logs").exists()


def test_report_section_from_results_json(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_RESULTS": "1"})

    report = result.stdout.split("=== Report ===", 1)[1]
    assert "2 of 3 checks passed" in report
    assert "[PASS] frame crc\n" in report
    assert "[FAIL] replay refused: got accept" in report
    assert "    hint: check the epoch" in report
    assert "[FAIL] energy: 81 units" in report
    assert report.rstrip().endswith("Full report: output/report.html")


def test_output_dir_replaced_with_collected_files(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    (workspace / "output").mkdir()
    (workspace / "output" / "stale.html").write_text("old")

    run_twin(session, session)

    output = workspace / "output"
    assert sorted(path.name for path in output.iterdir()) == ["report.html"]
    assert (output / "report.html").read_text() == "<html>report</html>"


def test_output_keeps_the_run_directories(tmp_path: Path, monkeypatch) -> None:
    """The statements send participants to files such as output/run1/centre.log (UndaVerde)."""
    source = tmp_path / "r01" / "output" / "output"
    (source / "run1" / "plan").mkdir(parents=True)
    (source / "report.html").write_text("report")
    (source / "run1" / "centre.log").write_text("centre")
    (source / "run1" / "plan" / "plan.csv").write_text("plan")
    (source / "run1" / "huge.log").write_text("x" * 101)
    (tmp_path / "elsewhere.txt").write_text("not of this run")
    (source / "run1" / "link.log").symlink_to(tmp_path / "elsewhere.txt")
    (source / "run2").symlink_to(source / "run1")
    monkeypatch.setattr(twin, "MAX_OUTPUT_BYTES", 100)
    output = tmp_path / "workspace-output"

    twin.collect_output(tmp_path / "r01", output)

    files = sorted(str(p.relative_to(output)) for p in output.rglob("*") if p.is_file())
    assert files == ["LEFT_OUT.txt", "report.html", "run1/centre.log", "run1/plan/plan.csv"]
    assert (output / "LEFT_OUT.txt").read_text() == "Too large to copy here:\nrun1/huge.log (101 bytes)\n"


def test_output_total_is_limited_and_the_report_comes_first(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "r01" / "output" / "output"
    (source / "a").mkdir(parents=True)
    (source / "a" / "long.log").write_text("x" * 90)
    (source / "report.html").write_text("y" * 20)
    monkeypatch.setattr(twin, "MAX_OUTPUT_TOTAL", 100)
    output = tmp_path / "workspace-output"

    twin.collect_output(tmp_path / "r01", output)

    assert (output / "report.html").is_file()
    assert not (output / "a" / "long.log").exists()
    assert "a/long.log (90 bytes)" in (output / "LEFT_OUT.txt").read_text()



def test_last_shows_previous_run_without_cost(session: Path) -> None:
    first = run_twin(session, session)
    before = read_state(session)

    result = run_twin(session, session, last=True)

    assert first.returncode == 0
    assert result.returncode == 0
    assert "Full report: output/report.html" in result.stdout
    assert read_state(session) == before


def test_last_without_runs_says_so(session: Path) -> None:
    result = run_twin(session, session, last=True)
    assert result.returncode == 0
    assert result.stdout == "No runs yet.\n"


def test_hints_in_order_and_budget(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    assert run_hint(session).stdout == "Hint 1: first hint\n"
    assert run_hint(session).stdout == "Hint 2: second hint\n"

    state = read_state(session)
    assert state["hints_left"] == 4
    assert [hint["n"] for hint in state["hints"]] == [1, 2]
    assert (workspace / "hints-seen.md").read_text() == "\n## Hint 1\nfirst hint\n\n## Hint 2\nsecond hint\n"

    state["hints_left"] = 0
    (session / "state.json").write_text(json.dumps(state))
    result = run_hint(session)
    assert result.returncode == 3
    assert result.stdout == "No hints left.\n"
    assert len(read_state(session)["hints"]) == 2


def run_hint(private: Path) -> subprocess.CompletedProcess:
    workspace = Path(read_state(private)["workspace"])
    return subprocess.run([str(private / "bin" / "hint")], capture_output=True, text=True, cwd=workspace, timeout=60)

def run_cmd(private: Path, name: str, *args: str) -> subprocess.CompletedProcess:
    workspace = Path(read_state(private)["workspace"])
    return subprocess.run([str(private / "bin" / name), *args], capture_output=True, text=True,
                          cwd=workspace, timeout=60)


def test_hint_by_number_and_repeat_is_free(session: Path) -> None:
    assert run_cmd(session, "hint", "3").stdout == "Hint 3: third hint\n"
    assert run_cmd(session, "hint").stdout == "Hint 1: first hint\n"
    again = run_cmd(session, "hint", "3")
    assert again.returncode == 0
    assert again.stdout == "Hint 3 (taken before): third hint\n"
    state = read_state(session)
    assert state["hints_left"] == 4
    assert [hint["n"] for hint in state["hints"]] == [3, 1]
    missing = run_cmd(session, "hint", "9")
    assert missing.returncode == 3
    assert missing.stdout == "There is no hint 9; the hints are numbered 1 to 3.\n"


def test_last_says_when_firmware_changed(session: Path) -> None:
    run_twin(session, session)
    fresh = run_twin(session, session, last=True)
    assert "has changed since that run" not in fresh.stdout

    workspace = Path(read_state(session)["workspace"])
    (workspace / "firmware" / "main.c").write_text("int main(void) { return 1; }\n")
    stale = run_twin(session, session, last=True)
    assert stale.stdout.rstrip().endswith(
        "(This is run 1. Your firmware has changed since that run; run-twin builds the current code.)")


def test_check_without_command_is_refused(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    result = run_cmd(session, "check")
    assert result.returncode == 3
    assert result.stdout == "This lab has no quick check; use run-twin.\n"


def test_check_runs_lab_with_command_and_cap(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    state = read_state(session)
    state.update({"check_cmd": "make -C /workspace/firmware test", "max_block_checks": 1})
    (session / "state.json").write_text(json.dumps(state))

    first = run_cmd(session, "check")
    assert first.returncode == 1  # the fake lab exits 1 unless FAKE_PASS=1
    assert "[PASS] frame crc" in first.stdout
    assert "@@LAB_" not in first.stdout
    assert first.stdout.rstrip().endswith("Full log: logs/check-01.log\ncheck finished with exit code 1.")
    workspace = Path(state["workspace"])
    assert "[PASS] frame crc" in (workspace / "logs" / "check-01.log").read_text()
    args = json.loads((session / "checks" / "c01" / "args.json").read_text())
    assert args[args.index("--cmd") + 1] == "make -C /workspace/firmware test"
    assert args[args.index("--id") + 1] == "p-0123abcd-c01"
    after = read_state(session)
    assert after["block_checks"] == 1
    assert after["runs_left"] == state["runs_left"]
    assert after["runs"] == []
    [record] = after["checks"]
    assert record["n"] == 1 and record["infra_error"] is False and record["exit_code"] == 1

    capped = run_cmd(session, "check")
    assert capped.returncode == 3
    assert capped.stdout == "You already used check 1 times in this block.\n"


def test_failures_in_the_hidden_part_are_lifted_into_the_view() -> None:
    import twin

    lines = [f"build {i}" for i in range(100)]
    lines[70:73] = ["[FAIL] endurance: erase count", "       expected 1  got 0", "[PASS] rollover"]
    lines += [f"tail {i}" for i in range(250)]

    view = twin.visible_lines(lines, "logs/run-01.log").splitlines()

    marker = view.index("[... 90 lines not shown here; the whole log is in logs/run-01.log ...]")
    assert marker == twin.LOG_HEAD_LINES
    assert view[marker + 1:marker + 5] == [
        "[failure lines from the part not shown:]",
        "[FAIL] endurance: erase count",
        "       expected 1  got 0",
        "[... end of those failure lines ...]",
    ]
    assert "[PASS] rollover" not in view and view[-1] == "tail 249"


def test_no_failure_section_when_the_hidden_part_has_none() -> None:
    import twin

    lines = [f"line {i}" for i in range(400)]

    view = twin.visible_lines(lines, "logs/run-01.log")

    assert "failure lines" not in view


def test_lifted_failure_lines_are_capped() -> None:
    import twin

    hidden = [f"[FAIL] check {i}" for i in range(100)]

    assert len(twin.hidden_failures(hidden)) == twin.LOG_LIFTED_LINES


def test_a_check_the_platform_did_not_start_is_retried_once(session: Path) -> None:
    """Round 6: an evicted check pod read as the participant's own compile error."""
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    state = read_state(session)
    state.update({"check_cmd": "make -C /workspace/firmware test", "max_block_checks": 2})
    (session / "state.json").write_text(json.dumps(state))
    workspace = Path(state["workspace"])

    result = subprocess.run([str(session / "bin" / "check")], capture_output=True, text=True, cwd=workspace,
                            timeout=60, env={**os.environ, "FAKE_INFRA_ONCE": "1"})

    assert "The check did not start (the run was stopped on the cluster before it started); trying once more." \
        in result.stdout
    assert result.returncode == 1 and "[PASS] frame crc" in result.stdout
    args = json.loads((session / "checks" / "c01" / "args.json").read_text())
    assert args[args.index("--id") + 1] == "p-0123abcd-c01b"
    [record] = read_state(session)["checks"]
    assert record["infra_error"] is False and record["retried"] is True
    assert read_state(session)["block_checks"] == 1


def test_a_check_that_never_starts_is_not_counted_and_says_why(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    state = read_state(session)
    state.update({"check_cmd": "make -C /workspace/firmware test"})
    (session / "state.json").write_text(json.dumps(state))

    result = subprocess.run([str(session / "bin" / "check")], capture_output=True, text=True,
                            cwd=Path(state["workspace"]), timeout=60, env={**os.environ, "FAKE_INFRA": "1"})

    assert result.returncode == 2
    assert result.stdout.rstrip().endswith(
        "The check could not start (the lab command ended with code 1 without a result): "
        "a platform problem, not your code. It was not counted.")
    after = read_state(session)
    assert after.get("block_checks", 0) == 0
    [record] = after["checks"]
    assert record["infra_error"] is True and record["retried"] is True


def test_queue_wait_recorded_and_notice_format(session: Path) -> None:
    state = read_state(session)
    state["minutes_used"] = 0.0
    (session / "state.json").write_text(json.dumps(state))
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_SLEEP": "0.5", "FAKE_CMD_SECONDS": "0.1",
                                 "FAKE_PASS": "1"})
    assert result.returncode == 0
    after = read_state(session)
    [record] = after["runs"]
    assert record["queue_seconds"] >= 0.3
    assert record["minute"] == 0.0 and after["minutes_used"] == 0.0
    assert twin.queue_notice(660.0) == "The twin was busy for 11 minutes; that wait is not counted."
    assert twin.queue_notice(120.0) == ""
    assert twin.queue_notice(121.0) == "The twin was busy for 2 minutes; that wait is not counted."


def test_void_run_is_refunded_retried_and_counts_when_judged(session: Path) -> None:
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_VOID": "once", "FAKE_PASS": "1"})

    assert result.returncode == 0
    assert "The twin could not judge this run (replay differs from the logged TRUTH: first differing tick=10); " \
           "trying once more." in result.stdout
    state = read_state(session)
    assert (state["runs_left"], state["block_runs"], state["passed"]) == (17, 1, True)
    [record] = state["runs"]
    assert record["infra_error"] is False and record["retried"] is True and "void" not in record
    args = json.loads((session / "runs" / "r01" / "args.json").read_text())
    assert args[args.index("--id") + 1].endswith("-r01b")


def test_second_void_is_reported_and_not_counted(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    result = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_VOID": "1"})

    assert result.returncode == 2
    assert result.stdout.rstrip().endswith(
        "The twin could not judge this run (platform problem, not your code). This run was not counted.")
    state = read_state(session)
    assert (state["runs_left"], state["block_runs"], state["passed"]) == (18, 0, False)
    [record] = state["runs"]
    assert record["infra_error"] is True
    assert record["void"] is True
    assert record["retried"] is True
    assert record["infra_reason"] == "replay differs from the logged TRUTH: first differing tick=10"
    assert record["exit_code"] == 3 and record["passed"] is False
    log = (workspace / "logs" / "run-01.log").read_text()
    assert "could not judge this run" in log and "not counted" in log


def test_participant_view_shows_not_judged_checks() -> None:
    view = twin.participant_view("", {"summary": "1 check not judged", "checks": [
        {"title": "thermal", "passed": None, "detail": "infrastructure error: replay differs"},
        {"title": "frame crc", "passed": True, "detail": ""},
    ]}, "logs/run-01.log")
    assert "[NOT JUDGED] thermal: infrastructure error: replay differs" in view
    assert "[PASS] frame crc" in view


def test_typing_left_reports_changed_lines_allowance_and_minutes(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "typing-left", "typing-left", session)
    start_block(session)
    workspace = Path(read_state(session)["workspace"])
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 10)

    result = run_cmd(session, "typing-left")

    assert result.returncode == 0
    # 10 lines replace the 1 starter line (deleting it is free): 10 typed lines of the
    # 20-line allowance; 10 lines at 10 per 20 minutes cost 20 minutes.
    assert result.stdout == (
        "Typing this block: 10 typed lines (new or rewritten; deleting and moving code is free) "
        "of your 20-line allowance; as it stands this block costs 20 minutes of session time.\n")
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 30)
    over = run_cmd(session, "typing-left")
    assert "30 typed lines (new or rewritten; deleting and moving code is free) of your 20-line allowance" in over.stdout
    assert "10 lines over the allowance" in over.stdout
    assert "reduce this block's change" in over.stdout


def test_typing_status_line_printed_before_run_and_check(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    start_block(session)
    state = read_state(session)
    state["check_cmd"] = "make test"
    (session / "state.json").write_text(json.dumps(state))
    workspace = Path(state["workspace"])
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 10)
    expected = ("Typing this block: 10 typed lines (new or rewritten; deleting and moving code is free) "
                "of your 20-line allowance; as it stands this block costs 20 minutes of session time.")

    run = subprocess.run([str(session / "bin" / "run-twin")], capture_output=True, text=True, timeout=60)
    check = subprocess.run([str(session / "bin" / "check")], capture_output=True, text=True, timeout=60)

    assert run.stdout.splitlines()[0] == expected
    assert check.stdout.splitlines()[0] == expected


def test_run_twin_refuses_over_the_allowance_without_deleting_code(session: Path) -> None:
    start_block(session)
    workspace = Path(read_state(session)["workspace"])
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 30)

    result = run_twin(session, session)

    assert result.returncode == 4
    # 30 lines replace the 1 starter line (deleting it is free): 30 typed, 10 over the
    # allowance of 20.
    assert result.stdout == (
        "This block has 30 typed lines (new or rewritten; deleting and moving code is free), "
        "which is 10 lines over the allowance of 20 lines. "
        "Reduce this block's change by reverting part of it yourself (you may move that work to "
        "the next block); run-twin will not start until the block is within the allowance.\n")
    state = read_state(session)
    assert state["runs"] == [] and state["runs_left"] == 18
    assert (workspace / "firmware" / "main.c").read_text().count("/* changed */") == 30
    assert not (session / "runs" / "r01").exists()


def test_check_refuses_over_the_allowance_without_deleting_code(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "check", "check", session)
    start_block(session)
    state = read_state(session)
    state["check_cmd"] = "make test"
    (session / "state.json").write_text(json.dumps(state))
    workspace = Path(state["workspace"])
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 30)

    result = run_cmd(session, "check")

    assert result.returncode == 4
    assert result.stdout == (
        "This block has 30 typed lines (new or rewritten; deleting and moving code is free), "
        "which is 10 lines over the allowance of 20 lines. "
        "Reduce this block's change by reverting part of it yourself (you may move that work to "
        "the next block); check will not start until the block is within the allowance.\n")
    after = read_state(session)
    assert after.get("checks", []) == [] and after.get("block_checks", 0) == 0
    assert (workspace / "firmware" / "main.c").read_text().count("/* changed */") == 30


def test_no_pace_state_keeps_run_twin_unchanged(session: Path) -> None:
    from helpers import wrapper
    wrapper(session / "bin" / "typing-left", "typing-left", session)
    state = read_state(session)
    assert "pace_lines" not in state
    workspace = Path(state["workspace"])
    (workspace / "firmware" / "main.c").write_text("/* changed */\n" * 30)

    result = run_twin(session, session, passed=False)

    assert result.returncode == 1
    assert "Typing this block" not in result.stdout
    assert len(read_state(session)["runs"]) == 1
    assert run_cmd(session, "typing-left").stdout == "No typing clock in this session.\n"


def test_participant_view_prints_the_first_error_of_a_red_build() -> None:
    view = twin.participant_view("", {
        "summary": "0 of 2 points; build failed",
        "build": {"ok": False, "first_error": [
            "src/main.c:12:10: error: 'struct k_mem_partition' has no member named 'attrs'",
            "   12 |         .attrs = K_MEM_PARTITION_P_RX_U_RX,",
            "      |          ^~~~~",
        ]},
        "checks": [{"title": "build", "passed": False, "detail": "the build failed"}],
    }, "logs/run-01.log")
    assert "The first error:" in view
    assert "error: 'struct k_mem_partition' has no member named 'attrs'" in view
    assert "   12 |         .attrs = K_MEM_PARTITION_P_RX_U_RX," in view
    assert "      |          ^~~~~" in view
    assert view.index("0 of 2 points; build failed") < view.index("The first error:") < view.index("[FAIL] build")
    assert twin.participant_view("", {"summary": "ok", "build": {"ok": False}, "checks": []},
                                 "logs/run-01.log").count("The first error:") == 0
