"""The comparison with an earlier run: right findings, never a changed verdict, never a crash."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from labkit import Results
from labkit import compare as cmp
from labkit.report import render

KIT_DIR = Path(__file__).resolve().parents[1]


def run(states: dict[str, bool | None], *, details: dict[str, str] | None = None, period: float = 100.0,
        seed: int = 1, variant: str = "level1") -> Results:
    results = Results("demo", "Demo", variant=variant)
    for ident, passed in states.items():
        results.check(ident, f"Title {ident}", passed, detail=(details or {}).get(ident, ""))
    results.metric("poll_period_ms", period, unit="ms", target="<= 110")
    results.run_info(seed=seed)
    return results


def write(tmp_path: Path, name: str, results: Results) -> Path:
    results.write(tmp_path / name)
    return tmp_path / name / "results.json"


def test_fixed_broken_and_still_failing(tmp_path, capsys):
    old = write(tmp_path, "r1", run({"a": False, "b": True, "c": False, "d": False, "e": True},
                                    details={"c": "late 5 ms", "d": "no boot"}, period=140.0))
    new = run({"a": True, "b": False, "c": False, "d": False, "e": True},
              details={"c": "late 2 ms", "d": "no boot"}, period=101.0)
    capsys.readouterr()
    assert new.write(tmp_path / "r2", previous=old) == 1
    diff = json.loads((tmp_path / "r2" / "results.json").read_text())["previous"]

    assert [c["id"] for c in diff["fixed"]] == ["a"]
    assert [c["id"] for c in diff["broken"]] == ["b"]
    assert [(c["id"], c["message_changed"]) for c in diff["still_failing"]] == [("c", True), ("d", False)]
    assert diff["still_failing"][0]["was"] == "late 5 ms"
    assert (diff["score_from"], diff["score_to"]) == (2, 2)
    assert [(m["name"], m["from"], m["to"]) for m in diff["metrics"]] == [("poll_period_ms", 140.0, 101.0)]
    assert diff["draw_changed"] == []
    out = capsys.readouterr().out
    assert "Since the earlier run: 1 fixed, 1 broken, 2 still failing (points 2 -> 2)." in out
    assert out.rstrip().splitlines()[-1].startswith("LAB_RESULT ")

    page = (tmp_path / "r2" / "report.html").read_text()
    assert "Since your earlier run" in page and "Broken, passed before: Title b" in page
    assert "before: late 5 ms" in page


def test_a_changed_draw_is_said(tmp_path):
    old = run({"a": True}, seed=7).to_dict()
    diff = cmp.compare(old, run({"a": True}, seed=8).to_dict())
    assert diff["draw_changed"] == ["seed"]
    assert "may come from the plant" in cmp.lines(diff)[-1]


@pytest.mark.parametrize("old, reason", [
    (run({"a": True}, variant="level2"), "another level"),
    (run({"a": None}), "earlier run was void"),
])
def test_not_comparable(old, reason):
    diff = cmp.compare(old.to_dict(), run({"a": True}).to_dict())
    assert diff["comparable"] is False and reason in diff["reason"]
    assert reason in render({**run({"a": True}).to_dict(), "previous": diff})


@pytest.mark.parametrize("content", [
    "", "not json", "[]", "{}", '{"checks": 3}', "[" * 100000,
    '{"checks": [1, {"id": "a"}, {"id": ["x"], "passed": false}], "scenario": 4, "score": [], "metrics": {}, "run": 1}',
    '{"checks": [], "scenario": {"id": "demo", "variant": "level1"}, "score": {"earned": 1' + "0" * 400 + '},'
    ' "metrics": [{"name": "poll_period_ms", "value": NaN}, 3], "run": null, "run_id": {"a": 1}}',
])
def test_a_bad_earlier_document_never_changes_the_run(tmp_path, content):
    path = tmp_path / "old.json"
    path.write_text(content)
    results = run({"a": True})
    assert results.write(tmp_path / "out", previous=path) == 0
    doc = json.loads((tmp_path / "out" / "results.json").read_text())
    previous = doc.pop("previous")
    assert isinstance(previous["comparable"], bool)
    plain = results.to_dict()
    assert {**doc, "generated_at": ""} == {**plain, "generated_at": ""}


def test_environment_names_the_earlier_run_even_in_the_same_directory(tmp_path, monkeypatch):
    out = tmp_path / "out"
    run({"a": False}).write(out)
    monkeypatch.setenv("LAB_PREVIOUS_RESULTS", str(out / "results.json"))
    run({"a": True}).write(out)
    assert [c["id"] for c in json.loads((out / "results.json").read_text())["previous"]["fixed"]] == ["a"]


def test_without_an_earlier_run_the_document_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_PREVIOUS_RESULTS", raising=False)
    run({"a": True}).write(tmp_path)
    assert "previous" not in json.loads((tmp_path / "results.json").read_text())


def test_text_from_the_earlier_run_is_escaped():
    old = run({"a": False}, details={"a": "<script>x</script>"}).to_dict()
    new = run({"a": False}, details={"a": "other"}).to_dict()
    page = render({**new, "previous": cmp.compare(old, new)})
    assert "<script" not in page and "&lt;script&gt;x" in page


def test_command_line(tmp_path):
    old, new = write(tmp_path, "r1", run({"a": False})), write(tmp_path, "r2", run({"a": True}))

    def call(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", *args], cwd=KIT_DIR, capture_output=True, text=True)

    done = call("labkit.compare", str(old), str(new))
    assert (done.returncode, done.stderr) == (0, "")
    assert "fixed    a: Title a" in done.stdout
    assert call("labkit.compare", str(tmp_path / "none"), str(new)).returncode == 0
    assert call("labkit.compare", str(old), str(tmp_path / "none")).returncode == 1
    assert call("labkit.report", str(new.parent), "--previous", str(old)).returncode == 0
    assert "Fixed: Title a" in (new.parent / "report.html").read_text()
