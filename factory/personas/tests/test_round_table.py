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
