from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

TWIN = Path(__file__).resolve().parents[1] / "twin.py"


def read_state(private: Path) -> dict:
    return json.loads((private / "state.json").read_text())


def run_twin(private: Path, fake_lab: Path, *, passed: bool = True, last: bool = False) -> subprocess.CompletedProcess:
    workspace = Path(read_state(private)["workspace"])
    command = [str(workspace / "run-twin")] + (["--last"] if last else [])
    return subprocess.run(command, capture_output=True, text=True, timeout=120,
                          env={**os.environ, "FAKE_PASS": "1" if passed else "0"})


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
    result = subprocess.run([str(workspace / "run-twin")], capture_output=True, text=True, timeout=120,
                            env={**os.environ, "FAKE_INFRA": "1"})

    assert result.returncode == 2
    assert "The twin could not start (platform problem, not your code). This run was not counted." in result.stdout
    state = read_state(session)
    assert (state["runs_left"], state["block_runs"], state["passed"]) == (18, 0, False)
    assert state["runs"][0]["infra_error"] is True


def test_participant_view_hides_lab_markers(session: Path) -> None:
    run_twin(session, session)

    view = (session / "runs" / "r01" / "participant.txt").read_text()
    assert "@@LAB_" not in view
    assert "@@LAB_START@@" not in view and "@@LAB_METRICS@@" not in view
    assert "build ok" in view
    assert "[PASS] frame crc" in view
    assert view.rstrip().endswith("Full report: output/report.html")


def test_report_section_from_results_json(session: Path) -> None:
    workspace = Path(read_state(session)["workspace"])
    result = subprocess.run([str(workspace / "run-twin")], capture_output=True, text=True, timeout=120,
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
    return subprocess.run(["./hint"], capture_output=True, text=True, cwd=workspace, timeout=60)