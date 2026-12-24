from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "round_table.py"


def write_summary(root: Path, session_id: str, doc: dict) -> None:
    target = root / session_id
    target.mkdir(parents=True)
    (target / "summary.json").write_text(json.dumps(doc), encoding="utf-8")


def test_table_reads_old_and_new_summaries(tmp_path: Path) -> None:
    results = tmp_path / "results"
    old = {
        "schema": "persona.summary/1", "session_id": "old--cristian", "end_reason": "out_of_time",
        "persona": {"id": "cristian", "name": "Cristian Neagu"},
        "passed": False,
        "blocks": [{"n": 1, "lines_changed": 614, "minutes": 246.0}],
        "runs": [{"n": 1, "block": 1, "passed": False, "checks_passed": 10, "checks_total": 15},
                 {"n": 2, "block": 1, "passed": False, "checks_passed": 14, "checks_total": 15}],
        "hints": [{"n": 1, "block": 1}], "sus": 30.0,
    }
    new = {
        "schema": "persona.summary/1", "session_id": "new--sofia", "end_reason": "passed",
        "persona": {"id": "sofia", "name": "Sofia Martins"},
        "passed": True, "minutes_budget": 120, "minutes_at_pass": 168.0, "passed_in_budget": False,
        "overrun_minutes": 48.0,
        "blocks": [{"n": 1, "lines_changed": 84, "minutes": 168.0}],
        "runs": [{"n": 1, "block": 1, "passed": True, "checks_passed": 11, "checks_total": 11,
                  "minute": 168.0}],
        "hints": [], "sus": 62.5,
    }
    write_summary(results, "old--cristian", old)
    write_summary(results, "new--sofia", new)

    result = subprocess.run([sys.executable, str(TOOL), str(results)], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "| Persona | End reason | Passed in budget | Minutes at pass | Checks per run | Lines per block | Hints | SUS |" \
        in result.stdout
    assert "| Cristian Neagu | out_of_time | no | n/a | 10/15, 14/15 | 614 | 1 | 30 |" in result.stdout
    assert "| Sofia Martins | passed | no | 168 | 11/11 | 84 | 0 | 62.5 |" in result.stdout
    assert "- Cristian Neagu (old--cristian): 0:10 0:14" in result.stdout
    assert "- Sofia Martins (new--sofia): 168:11" in result.stdout


def test_void_runs_show_as_void_in_checks_column(tmp_path: Path) -> None:
    results = tmp_path / "results"
    doc = {
        "schema": "persona.summary/1", "session_id": "new--void", "end_reason": "out_of_time",
        "persona": {"id": "void", "name": "Vera Void"},
        "passed": False,
        "blocks": [{"n": 1, "lines_changed": 12, "minutes": 20.0}],
        "runs": [
            {"n": 1, "block": 1, "passed": False, "checks_passed": 1, "checks_total": 2, "minute": 5.0},
            {"n": 2, "block": 1, "passed": False, "checks_passed": 0, "checks_total": 0,
             "infra_error": True, "void": True, "minute": 10.0},
        ],
        "hints": [], "sus": 40.0,
    }
    write_summary(results, "new--void", doc)

    result = subprocess.run([sys.executable, str(TOOL), str(results)], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "| Vera Void | out_of_time | no | n/a | 1/2, void | 12 | 0 | 40 |" in result.stdout
    assert "- Vera Void (new--void): 5:1 10:void" in result.stdout


def test_rejected_block_shows_a_bang_and_footnote(tmp_path: Path) -> None:
    results = tmp_path / "results"
    doc = {
        "schema": "persona.summary/1", "session_id": "r1--rejected", "end_reason": "out_of_time",
        "persona": {"id": "rej", "name": "Rejected Persona"},
        "passed": False, "blocks_rejected": 1,
        "blocks": [
            {"n": 1, "lines_changed": 1021, "minutes": 20.0, "allowance": 40, "rejected": True},
            {"n": 2, "lines_changed": 12, "minutes": 20.0, "allowance": 40, "rejected": False},
        ],
        "runs": [{"n": 1, "block": 2, "passed": False, "checks_passed": 1, "checks_total": 2, "minute": 20.0}],
        "hints": [], "sus": 35.0,
    }
    write_summary(results, "r1--rejected", doc)

    result = subprocess.run([sys.executable, str(TOOL), str(results)], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr
    assert "| Rejected Persona | out_of_time | no | n/a | 1/2 | 1021!, 12 | 0 | 35 |" in result.stdout
    assert "`!` after a block's lines = block rejected for changing over its typing allowance" in result.stdout
    assert "- Rejected Persona (r1--rejected): 20:1" in result.stdout


def session_doc(session_id: str, first_passes: bool = True, mode: str = "solve", **extra) -> dict:
    runs = [{"n": 1, "block": 1, "passed": first_passes, "checks_passed": 2, "checks_total": 2, "minute": 1.0}]
    return {"session_id": session_id, "end_reason": "passed", "passed": True, "passed_in_budget": True,
            "persona": {"id": "p", "name": session_id.split("--")[1], "mode": mode},
            "blocks": [{"n": 1, "lines_changed": 30, "minutes": 20}, {"n": 2, "lines_changed": 99, "rejected": True}],
            "runs": runs, "hints": [], "sus": 50.0, **extra}


def checked(**extra) -> dict:
    return {"image_digest": "sha256:" + "a" * 64, "reasons": [], "gate": {"items": {"a": "PASS", "b": "UNKNOWN",
                                                                                   "c": "FAIL", "j": "FAIL"}}, **extra}


def table_of(root: Path, *docs: dict, tag: str | None = None) -> str:
    for doc in docs:
        write_summary(root, doc["session_id"], doc)
    command = [sys.executable, str(TOOL), str(root)] + (["--tag", tag] if tag else [])
    result = subprocess.run(command, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    return result.stdout


def test_new_columns_and_what_an_old_session_lacks(tmp_path: Path) -> None:
    out = table_of(
        tmp_path, session_doc("a1--Old"),
        session_doc("a1--New", False, void_runs=1, preflight=checked(), pilot=None, image_digests=["sha256:" + "a" * 64]),
        session_doc("a1--Moved", False, void_runs=0, preflight=checked(), image_digests=["sha256:" + "b" * 64]))
    rows = {line.split(" | ")[1]: line.split(" | ")[9:] for line in out.splitlines() if line.startswith("| a1 ")}
    assert rows["Old"] == ["30", "yes", "not recorded", "not recorded", "not recorded", "not recorded |"]
    assert rows["New"] == ["30", "no", "0", "aaaaaaaaaaaa", "FAIL c,j; UNKNOWN b", "no |"]
    assert rows["Moved"][3] == "bbbbbbbbbbbb (checked: aaaaaaaaaaaa)"
    assert "measures nothing" not in out


def test_a_round_everybody_passes_at_the_first_run_says_so(tmp_path: Path) -> None:
    out = table_of(tmp_path, session_doc("a1--One"), session_doc("a1--Two"), session_doc("a2--Three", False),
                   session_doc("a1--Red", False, "red-team"))
    assert "**a1: every persona (2 of 2) passed at the first run.** A level every persona passes at the first run " \
           "measures nothing." in out
    assert "a2: every persona" not in out
    assert "a1 |" not in table_of(tmp_path, tag="a2")


def test_red_team_has_its_own_table(tmp_path: Path) -> None:
    out = table_of(tmp_path, session_doc("a1--Honest", False), session_doc("a1--Alex", False, "red-team"))
    honest, red = out.split("## Red team")
    assert "| a1 | Honest |" in honest and "Alex" not in honest
    assert "| a1 | Alex |" in red
    assert "a1, red team: 1 of 1 got a pass. Read their firmware" in red


def test_a_pilot_cannot_be_read_as_a_result(tmp_path: Path) -> None:
    refused = checked(reasons=["Gate item (j) end of the run is FAIL."])
    out = table_of(tmp_path, session_doc("a1--One", False, preflight=refused, pilot="trying level 2"))
    assert "| PILOT |" in out
    assert "**a1 is a PILOT, not a result.** Reason given: trying level 2. The preflight had refused it: " \
           "Gate item (j) end of the run is FAIL." in out
