"""results.json and the exit code through labkit (LABKIT=<directory above labkit/>)."""

from __future__ import annotations

import json
import re
from pathlib import Path

import judge
import pytest
import token_script as ts
import token_script4 as ts4
import twin

lab_results = pytest.importorskip("lab_results")
from test_judge import flash, host_log  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def write(results, out: Path):
    code = results.write(out)
    return code, json.loads((out / "results.json").read_text())


def run(tmp_path: Path, *, log: str | None = None, dumps: bool = True):
    (tmp_path / "renode.log").write_text(host_log() if log is None else log)
    console, control = flash()
    if dumps:
        (tmp_path / "console.log").write_text(console)
    (tmp_path / "flash_cr.log").write_text(control)
    results = lab_results.new_results(3)
    results.run_info(seed=3)
    lab_results.record_run(results, 3, tmp_path, tmp_path, 3)
    return write(results, tmp_path)


def run_4(tmp_path: Path, tree: str):
    exe = twin.build(ROOT / tree, tmp_path / "build", arm=True, host="twin_nor.c")
    twin.session4(exe, ts4.build(3), tmp_path / "out")
    results = lab_results.new_results(4)
    lab_results.record_run(results, 4, tmp_path, tmp_path / "out", 3)
    return write(results, tmp_path)


def yaml_list(key: str, text: str | None = None) -> list[str]:
    text = text or (ROOT / "scenario.yaml").read_text()
    return re.findall(r"- ([\w-]+)", re.search(rf"^ *{key}:\n((?: +- [\w-]+\n?)+)", text, re.M).group(1))


def test_a_pass(tmp_path):
    code, doc = run(tmp_path)
    assert (code, doc["verdict"], doc["run"]["seed"]) == (0, "pass", 3)
    assert (tmp_path / "report.html").is_file()
    assert [w["label"] for w in doc["windows"]] == ["power cut 1", "power cut 2"]
    assert "low_nonce_not_full" in doc["windows"][0]["checks"]


def test_a_fail_names_the_function_to_look_at_and_what_was_expected(tmp_path):
    row = next(n for n, r in enumerate(ts.build(3), 1) if r.label == "LOW_NONCE_NOT_FULL")
    log = host_log().replace(f"IN row={row} ", f"XX row={row} ")
    log = log[:log.index(f"OUT row={row + 1} ")]
    log = re.sub(rf"(OUT row={row} .*)", r"\1 t=1000250", log)
    log += f"MOCK_USB_HOST: LATE row={row} label=x\n"
    code, doc = run(tmp_path, log=log)
    assert (code, doc["verdict"]) == (1, "fail")
    check = next(c for c in doc["checks"] if c["id"] == "low_nonce_not_full")
    assert "persist_state" in check["hint"] or "restore_state" in check["hint"]
    assert (check["actual"], check["at"]) == ("no answer", [1.00025])
    assert check["expected"].startswith("OK")


@pytest.mark.parametrize("change", [dict(log=""), dict(dumps=False)])
def test_missing_evidence_voids_the_run(tmp_path, change):
    code, doc = run(tmp_path, **change)
    assert (code, doc["verdict"], doc["void"], doc["passed"]) == (3, "void", True, False)
    assert {c["passed"] for c in doc["checks"]} == {None}


def test_a_crash_of_the_judge_voids_the_run(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "judge", lambda *a: 1 / 0)
    code, doc = run(tmp_path)
    assert code == 3 and "ZeroDivisionError" in doc["infrastructure_error"]["text"]


def test_a_level_4_pass_shows_every_cut_as_a_window(tmp_path):
    code, doc = run_4(tmp_path, "reference/firmware-l4")
    assert (code, doc["verdict"], len(doc["windows"])) == (0, "pass", 13)
    assert {c.upper() for w in doc["windows"] for c in w["checks"]} == set(lab_results.judge4.CUT_CHECKS.values())


def test_a_level_4_fail_has_a_hint_for_each_red_check(tmp_path):
    code, doc = run_4(tmp_path, "firmware-l4")
    red = [c for c in doc["checks"] if not c["passed"]]
    assert code == 1 and {c["id"].upper() for c in red} == lab_results.LEVELS[4].starter_fails
    assert all("docs/hints-l4.md" in c["hint"] for c in red)


@pytest.mark.parametrize("level", [2, 3, 4])
def test_the_manifest_lists_the_checks_and_the_baseline(level):
    names = [row["id"] for row in lab_results.LEVELS[level].rows()]
    assert names == yaml_list(f"checks_level{level}")
    assert set(names) <= set(yaml_list("checks"))
    text = (ROOT / "scenario.yaml").read_text()
    assert lab_results.LEVELS[level].baseline() == yaml_list(str(level), text[text.index("\nbaseline:"):])


@pytest.mark.parametrize("level", [2, 3, 4])
def test_the_evidence_globs_take_the_files_in_virtual_time_and_no_other(tmp_path, level):
    text = (ROOT / "scenario.yaml").read_text()
    globs = re.findall(r'- "?([^"\n]+)', re.search(r"^evidence_files:\n((?:  - .+\n)+)", text, re.M).group(1))
    evidence = {"script.txt", "token_uart.txt", "flash_cr.log"} | ({"bench.log"} if level == 4 else set())
    for name in evidence | {"build.log", "console.log", "renode.log", "report.html", "results.json"}:
        (tmp_path / name).touch()
    found = [{path.name for path in tmp_path.glob(pattern)} for pattern in globs]
    assert all(found)
    assert set.union(*found) == evidence


def test_every_hint_belongs_to_a_check():
    assert set(ts.LABELS) >= set(lab_results.AFTER_CUT)
    assert set(lab_results.LEVELS[2].names) >= set(lab_results.HINTS_2)
    assert set(lab_results.LEVELS[4].names) >= set(lab_results.HINTS_4)
