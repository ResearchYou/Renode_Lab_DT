"""results.json and the exit code through labkit (LABKIT=<directory above labkit/>)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import judge
import pytest
import token_script as ts

lab_results = pytest.importorskip("lab_results")
from test_judge import flash, host_log  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def run(tmp_path: Path, *extra: str, log: str | None = None, dumps: bool = True):
    (tmp_path / "renode.log").write_text(host_log() if log is None else log)
    console, control = flash()
    if dumps:
        (tmp_path / "console.log").write_text(console)
    (tmp_path / "flash_cr.log").write_text(control)
    code = lab_results.main(["--output", str(tmp_path), "--run-dir", str(tmp_path), "--seed", "3", *extra])
    return code, json.loads((tmp_path / "results.json").read_text())


def yaml_list(key: str) -> list[str]:
    text = (ROOT / "scenario.yaml").read_text()
    return re.findall(r"  - (\w+)", re.search(rf"^{key}:\n((?:  - \w+\n?)+)", text, re.M).group(1))


def test_a_pass(tmp_path):
    code, doc = run(tmp_path)
    assert (code, doc["verdict"], doc["run"]["seed"]) == (0, "pass", 3)
    assert (tmp_path / "report.html").is_file()


def test_a_fail_names_the_function_to_look_at(tmp_path):
    log = host_log().replace("IN row=7 ", "XX row=7 ")
    log = log[:log.index("OUT row=8 ")]
    log += "MOCK_USB_HOST: LATE row=7 label=x\n"
    code, doc = run(tmp_path, log=log)
    assert (code, doc["verdict"]) == (1, "fail")
    check = next(c for c in doc["checks"] if c["id"] == "low_nonce_not_full")
    assert "persist_state" in check["hint"] or "restore_state" in check["hint"]


@pytest.mark.parametrize("change", [dict(log=""), dict(dumps=False)])
def test_missing_evidence_voids_the_run(tmp_path, change):
    code, doc = run(tmp_path, **change)
    assert (code, doc["verdict"], doc["void"], doc["passed"]) == (3, "void", True, False)
    assert {c["passed"] for c in doc["checks"]} == {None}


def test_a_crash_of_the_judge_voids_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "judge", lambda *a: 1 / 0)
    code, doc = run(tmp_path)
    assert code == 3 and "ZeroDivisionError" in doc["infrastructure_error"]["text"]


def test_a_failed_build_is_a_fail_with_every_check(tmp_path):
    (tmp_path / "build.log").write_text("main.c:1:1: error: nope\n")
    code, doc = run(tmp_path, "--build-failed", "--build-log", str(tmp_path / "build.log"))
    assert code == 1 and doc["build"]["ok"] is False and "nope" in doc["build"]["errors"][0]
    assert [c["id"] for c in doc["checks"]] == yaml_list("checks")


def test_the_manifest_lists_the_checks_and_the_baseline(tmp_path):
    _, doc = run(tmp_path)
    assert [c["id"] for c in doc["checks"]] == yaml_list("checks")
    assert lab_results.baseline_ids() == yaml_list("baseline")
    assert set(ts.LABELS) >= set(lab_results.AFTER_CUT)
