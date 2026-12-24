"""Void runs, their limit per binary, and the results of the previous run."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

import twin
from helpers import read_state, write_script

ELF, DIGEST = "e" * 64, "sha256:" + "a" * 64

# Plays the next entry of plan.json: {"code": exit code, "doc": results.json or null, "status": ...}.
PLANNED_LAB = '''#!/usr/bin/env python3
import json, sys
from pathlib import Path
here = Path(__file__).parent
args = sys.argv[1:]
plan = json.loads((here / "plan.json").read_text())
calls = json.loads((here / "calls.json").read_text()) if (here / "calls.json").exists() else []
step = plan[min(len(calls), len(plan) - 1)]
previous = json.loads(Path(args[args.index("--previous") + 1]).read_text()) if "--previous" in args else None
calls.append({"args": args, "previous": previous})
(here / "calls.json").write_text(json.dumps(calls))
out = Path(args[args.index("--out") + 1])
(out / "output" / "output").mkdir(parents=True, exist_ok=True)
(out / "log.txt").write_text("build ok\\n")
if step.get("doc") is not None:
    (out / "output" / "output" / "results.json").write_text(json.dumps(step["doc"]))
if step.get("status", "completed"):
    (out / "metrics.json").write_text(json.dumps({"status": step.get("status", "completed"),
                                                  "image_id": "reg/x@sha256:" + "a" * 64, "cmd_seconds": 1}))
sys.exit(step["code"])
'''


def judged(trip: bool, **extra: Any) -> dict[str, Any]:
    return {"code": 0 if trip else 1, "doc": {
        "schema": "labkit.results/1", "scenario": {"id": "boiler", "variant": "participant"}, "summary": "s",
        "checks": [{"id": "trip", "title": "Trip", "passed": trip, "detail": "812 ms", "evidence": ["n1 line"]}],
        "logs": [{"name": "n1", "tail": ["x"]}], "series": [{"id": "p"}], **extra}}


def void(firmware: str | None = ELF) -> dict[str, Any]:
    doc = {"scenario": {"id": "boiler", "variant": "participant"}, "void": True, "verdict": "void",
           "summary": "The platform could not judge this run; it does not count.", "checks": [],
           "infrastructure_error": {"text": "the plant logged nothing"}}
    return {"code": 3, "doc": {**doc, "firmware": {"sha256": firmware}} if firmware else doc}


class Bench:
    def __init__(self, private: Path, lab: Path) -> None:
        self.private, self.lab = private, lab
        self.workspace = Path(read_state(private)["workspace"])
        write_script(lab, PLANNED_LAB)

    def run(self, *steps: dict[str, Any], final: bool = False) -> subprocess.CompletedProcess:
        (self.lab.parent / "plan.json").write_text(json.dumps(steps))
        (self.lab.parent / "calls.json").unlink(missing_ok=True)
        command = ["python3", str(Path(twin.__file__)), "final-run", "--session", str(self.private)] if final else \
            [str(self.private / "bin" / "run-twin")]
        return subprocess.run(command, capture_output=True, text=True, timeout=60)

    @property
    def calls(self) -> list[dict[str, Any]]:
        path = self.lab.parent / "calls.json"
        return json.loads(path.read_text()) if path.exists() else []

    def edit(self, text: str) -> None:
        (self.workspace / "firmware" / "main.c").write_text(text)

    @property
    def budget(self) -> tuple[int, int]:
        state = read_state(self.private)
        return state["runs_left"], state["block_runs"]


@pytest.fixture
def bench(session: Path, lab: Path) -> Bench:
    return Bench(session, lab)


# ---- the previous run --------------------------------------------------------------------


def test_second_run_gets_the_results_of_the_first_from_the_archive(bench: Bench) -> None:
    assert bench.run(judged(False)).returncode == 1
    assert bench.calls[0]["previous"] is None
    # What the participant does to the copy in the workspace must not matter.
    (bench.workspace / "output" / "results.json").write_text('{"checks": [{"id": "trip", "passed": true}]}')

    assert bench.run(judged(True)).returncode == 0

    [call] = bench.calls
    previous = call["previous"]
    assert previous["scenario"]["id"] == "boiler"
    assert previous["checks"] == [{"id": "trip", "title": "Trip", "passed": False, "detail": "812 ms"}]
    assert "logs" not in previous and "series" not in previous and "voids" not in previous
    sent = Path(call["args"][call["args"].index("--previous") + 1])
    assert sent == bench.private / "runs" / "r02" / "previous-results.json"
    assert bench.workspace not in sent.parents
    assert read_state(bench.private)["runs"][1]["previous_results"] == "previous-results.json"


def test_previous_skips_void_runs_but_carries_their_count(bench: Bench) -> None:
    bench.run(judged(False))
    bench.run(void(), void())
    bench.run(judged(True))
    previous = bench.calls[0]["previous"]
    assert previous["checks"][0]["passed"] is False
    assert previous["voids"] == [{"firmware": ELF, "count": 2, "text": "the plant logged nothing"}]


def test_the_kit_reads_the_file(bench: Bench, monkeypatch) -> None:
    """Contract with labkit: the shortened document gives the comparison and the repeated void."""
    monkeypatch.syspath_prepend(str(Path(twin.__file__).resolve().parents[1] / "kit"))
    from labkit.results import Results

    bench.run(judged(False))
    bench.run(void())
    bench.run(judged(True))
    sent = bench.private / "runs" / "r03" / "previous-results.json"
    (bench.workspace / "elf").write_bytes(b"x")

    def results(trip: bool | None) -> tuple[int, dict]:
        now = Results("boiler", "Boiler")
        now.firmware(bench.workspace / "elf")
        now._firmware = ELF  # the binary the fake lab named
        now.check("trip", "Trip", trip, detail="x")
        code = now.write(bench.private / "kit", previous=sent)
        return code, json.loads((bench.private / "kit" / "results.json").read_text())
    code, doc = results(True)
    assert code == 0 and doc["previous"]["comparable"] is True
    assert [check["id"] for check in doc["previous"]["fixed"]] == ["trip"]
    code, doc = results(None)
    assert code == 3 and doc["findings"][0]["id"] == "void-repeated" and doc["findings"][0]["count"] == 3


def test_a_runner_that_refuses_the_file_does_not_cost_the_run(bench: Bench) -> None:
    bench.run(judged(False))
    result = bench.run({"code": 2, "doc": None, "status": ""}, judged(True))
    assert result.returncode == 0
    assert [call["previous"] is None for call in bench.calls] == [False, True]
    record = read_state(bench.private)["runs"][1]
    assert record["previous_dropped"] is True and "previous_results" not in record


def test_results_too_large_to_travel_are_left_out(bench: Bench) -> None:
    bench.run(judged(False, metrics=[{"name": "x" * twin.PREVIOUS_MAX_BYTES}]))
    bench.run(judged(True))
    assert bench.calls[0]["previous"] is None


# ---- void runs ---------------------------------------------------------------------------


def test_exit_3_without_results_is_void_and_not_a_failure(bench: Bench) -> None:
    result = bench.run({"code": 3, "doc": None})
    assert result.returncode == 2 and "platform problem, not your code" in result.stdout
    [record] = read_state(bench.private)["runs"]
    assert record["void"] is True and bench.budget == (18, 0)


def test_a_void_document_with_exit_0_is_no_pass(bench: Bench) -> None:
    assert bench.run({**void(), "code": 0}).returncode == 2
    state = read_state(bench.private)
    assert state["passed"] is False and state["runs"][0]["void"] is True


def test_the_limit_counts_attempts_of_one_binary(bench: Bench) -> None:
    first = bench.run(void())
    assert len(bench.calls) == 2 and "platform problem, not your code" in first.stdout

    second = bench.run(void())
    assert len(bench.calls) == 1  # third attempt of this binary: no second try
    assert "has now ended 3 attempts without a verdict" in second.stdout
    assert "platform problem, not your code" not in second.stdout
    assert bench.budget == (18, 0)

    # The participant's files cannot reset the count.
    for path in (bench.workspace / "output").glob("*"):
        path.unlink()
    refused = bench.run(judged(True))
    assert refused.returncode == 4 and bench.calls == []
    assert "No run was used" in refused.stdout and len(read_state(bench.private)["runs"]) == 2


def test_the_same_binary_from_other_source_keeps_its_place_in_the_block(bench: Bench) -> None:
    bench.run(void())
    bench.run(void())
    bench.edit("/* a comment */ int main(void) { return 0; }\n")
    assert bench.run(void()).returncode == 2
    assert len(bench.calls) == 1
    assert bench.budget == (18, 1)  # the session's runs are untouched
    assert bench.run(judged(True)).returncode == 4  # this tree is known now, too


def test_another_binary_starts_its_own_count(bench: Bench) -> None:
    bench.run(void())
    bench.run(void())
    bench.edit("int main(void) { return 2; }\n")
    result = bench.run(void("f" * 64), judged(True))
    assert result.returncode == 0 and len(bench.calls) == 2
    record = read_state(bench.private)["runs"][-1]
    assert "void" not in record and len(record["void_attempts"]) == 1


def test_a_binary_nobody_named_is_counted_by_its_source(bench: Bench) -> None:
    bench.run(void(None))
    bench.run(void(None))
    assert bench.run(judged(True)).returncode == 4
    bench.edit("int main(void) { return 2; }\n")
    assert bench.run(judged(True)).returncode == 0


def test_firmware_that_ends_the_run_fails_and_counts(bench: Bench) -> None:
    doc = judged(False)
    doc["doc"]["checks"].append({"id": "run-completes", "title": "The simulation runs to its end", "passed": False,
                                 "detail": "stopped at about 3.0 s"})
    result = bench.run(doc)
    assert result.returncode == 1
    assert "Your firmware did not let the run end" in result.stdout
    assert read_state(bench.private)["runs"][0]["firmware_ended_run"] is True
    assert bench.budget == (17, 1)


@pytest.mark.parametrize("step", [void(), {"code": 1, "doc": None, "status": ""}])
def test_the_automatic_final_run_refunds_nothing(bench: Bench, step: dict) -> None:
    """It takes no run from the budget, so a void or failed one must not add one either."""
    bench.run(step, final=True)
    assert bench.budget == (18, 0)


def test_the_run_records_the_build_it_used(bench: Bench) -> None:
    bench.run(judged(True))
    assert read_state(bench.private)["runs"][0]["image_digest"] == DIGEST
