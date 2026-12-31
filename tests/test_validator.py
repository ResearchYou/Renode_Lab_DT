"""The check table and the grader's mapping, on native flights (no cluster)."""
from __future__ import annotations

import json
import random
import re
import shutil
from pathlib import Path

import pytest
import yaml

import checks
import flight
import grade
import table

ROOT = Path(__file__).resolve().parents[1]
RUN_CHECKS = {1: checks.RUN_CHECKS_L1, 2: checks.RUN_CHECKS_L2}
# Every run check asks for a positive fact (fifo-overrun asks for a filled FIFO).
VACUOUS = set()


def test_table_names_every_check_function_at_its_level():
    for level in (1, 2):
        own = set(table.ids(level)) - {"build", "host-tests", "trusted-inputs", "run-completes"}
        assert own == set(RUN_CHECKS[level])
    assert set(checks.CHECKS) == set(RUN_CHECKS[1]) | set(RUN_CHECKS[2])


def test_weights_are_the_specs_column_plus_one_for_trusted_inputs():
    assert sum(table.weight(i, 1) for i in table.ids(1)) == 18
    assert sum(table.weight(i, 2) for i in table.ids(2)) == 23
    assert [table.weight(i, 1) for i in ("raw-one-frame", "line-period")] == [2, 2]
    assert table.weight("fifo-config", 2) == 1


def test_requirements_r1_to_r13_are_each_claimed_once_but_the_split_two():
    owners: dict[str, list[str]] = {}
    for row in table.ROWS:
        for req in row.requirements:
            owners.setdefault(req, []).append(row.id)
    assert set(owners) == {f"R{n}" for n in range(1, 14)}
    assert {r: o for r, o in owners.items() if len(o) > 1} == {
        "R6": ["line-period", "line-values"], "R8": ["fifo-config", "fifo-overrun"]}
    assert table.BY_ID["host-tests"].pure == ("R3", "R6", "R10")


def test_scenario_yaml_matches_the_table():
    doc = yaml.safe_load((ROOT / "scenario.yaml").read_text())
    assert set(doc["checks"]) == set(table.BY_ID)
    assert doc["checks_level1"] == table.ids(1)
    assert doc["baseline"] == table.BASELINE


def _graded(tmp_path: Path, eval_dir: Path, level: int):
    code = grade.judge_output(eval_dir, level, tmp_path / "graded")
    doc = json.loads((tmp_path / "graded" / "results.json").read_text())
    return code, doc, {c["id"]: c for c in doc["checks"]}


def _flight(tmp_path: Path, level: int) -> Path:
    flight.run_variant("reference", 1, level, tmp_path / "eval", quiet=True)
    return tmp_path / "eval"


@pytest.mark.parametrize("level", [1, 2])
def test_reference_flight_passes_every_run_check_with_the_tables_weights(tmp_path, level):
    code, doc, got = _graded(tmp_path, _flight(tmp_path, level), level)
    assert code == 0 and doc["verdict"] == "pass"
    want = set(RUN_CHECKS[level]) | {"run-completes"}
    assert set(got) == want and all(got[i]["passed"] for i in want)
    assert {i: got[i]["weight"] for i in want} == {i: table.weight(i, level) for i in want}


@pytest.mark.parametrize("level", [1, 2])
def test_chip_log_cut_in_the_middle_is_void(tmp_path, level):
    eval_dir = _flight(tmp_path, level)
    log = eval_dir / "a" / "tm24.log"
    data = log.read_bytes()
    log.write_bytes(data[: len(data) // 2])
    code, doc, got = _graded(tmp_path, eval_dir, level)
    assert code == 3 and doc["verdict"] == "void" and doc["infrastructure_error"]["text"]
    assert all(c["passed"] is None for c in got.values())


@pytest.mark.parametrize("level", [1, 2])
def test_without_the_drivers_frames_every_check_that_needs_a_fact_fails(tmp_path, level):
    eval_dir = _flight(tmp_path, level)
    for run in ("a", "b"):
        log = eval_dir / run / "tm24.log"
        kept = [ln for ln in log.read_text().splitlines() if re.match(r"\d+ (BROWNOUT|END)\b", ln)]
        log.write_text("\n".join(kept) + "\n")
        (eval_dir / run / "uart.log").write_text("")
    code, doc, got = _graded(tmp_path, eval_dir, level)
    assert code == 1 and doc["verdict"] == "fail" and not doc["void"]
    failed = {i for i, c in got.items() if c["passed"] is False}
    assert VACUOUS == set()
    assert failed == set(RUN_CHECKS[level]) - VACUOUS
    for ident in failed:
        check = got[ident]
        assert check["expected"] and check["actual"] and check["at"], ident


def test_a_failed_check_beats_a_void_one(tmp_path):
    results = grade.Results(grade.SCENARIO, grade.TITLE, variant="level-1")
    grade.record_findings(results, 1, [checks.Finding("identity", "fail", "x at 5000 us"),
                                       checks.Finding("protocol", "void", "not judged: x")])
    assert results.write(tmp_path) == 1
    doc = json.loads((tmp_path / "results.json").read_text())
    assert doc["checks"][0]["at"] == [0.005] and "protocol" in doc["run"]["not_judged"]


def test_only_the_drivers_file_reaches_the_build(tmp_path):
    given = ROOT / "firmware"
    theirs = tmp_path / "theirs"
    for path in sorted(given.rglob("*")):
        if path.is_file():
            copy = theirs / path.relative_to(given)
            copy.parent.mkdir(parents=True, exist_ok=True)
            copy.write_text("/* changed by the participant */\n")
    (theirs / "src" / "extra.h").write_text("#define X 1\n")
    app, refused = grade.assemble(given, theirs, tmp_path)
    assert refused == ""
    built = {p.relative_to(app).as_posix(): p.read_bytes() for p in app.rglob("*") if p.is_file()}
    want = {p.relative_to(given).as_posix(): p.read_bytes() for p in given.rglob("*") if p.is_file()}
    want["src/tm24.c"] = b"/* changed by the participant */\n"
    assert built == want


@pytest.mark.parametrize("how", ["link", "missing"])
def test_a_link_or_no_file_is_not_taken(tmp_path, how):
    (tmp_path / "theirs" / "src").mkdir(parents=True)
    if how == "link":
        (tmp_path / "theirs" / "src" / "tm24.c").symlink_to(
            ROOT / "reference" / "firmware-l1" / "src" / "tm24.c")
    app, refused = grade.assemble(ROOT / "firmware", tmp_path / "theirs", tmp_path / "work")
    assert ("link" if how == "link" else "missing") in refused
    assert not (app / "src" / "tm24.c").exists()



@pytest.mark.parametrize("tree,level,failing", [
    ("reference/firmware-l1", 1, set()),
    ("reference/firmware-l2", 2, set()),
    ("firmware", 1, {"crc", "comp"}),
    ("levels/2/firmware", 2, {"fifo"}),
])
def test_host_suite_cases_on_the_trees(tmp_path, tree, level, failing):
    """The driver and cases of the judged suite, with plain cc and pipes instead of the sandbox."""
    import os
    import subprocess

    import suite
    from labkit import hostjudge

    src = ROOT / tree
    exe = tmp_path / "producer"
    native = ROOT / "trusted" / "native"
    subprocess.run(["cc", "-std=gnu11", "-O1", f"-I{src}/include",
                    f"-I{Path(hostjudge.__file__).parent / 'native'}", "-o", str(exe),
                    str(native / "driver.c"), str(src / "src/tm24.c"), str(src / "tests/host_stubs.c")],
                   check=True)
    cases = suite.cases(random.Random(1), level)
    wrong = set()
    for case in cases:
        line = " ".join(["CALL", "1", case.call, *(hostjudge._encode(a) for a in case.args)]) + "\n"
        out = subprocess.run([str(exe)], input=line.encode(), capture_output=True, check=True,
                             env={**os.environ, "LABKIT_REPLY_FD": "1"}).stdout.split()
        if tuple(int(w) for w in out[2:]) != (case.expect if isinstance(case.expect, tuple)
                                              else (case.expect,)):
            wrong.add(case.call)
    assert wrong == failing


@pytest.mark.parametrize("touched", [False, True])
def test_trusted_inputs_is_recorded_on_every_evaluation(tmp_path, monkeypatch, touched):
    """grade.main with the build and the emulation replaced: the check is there, changed or not."""
    harness = tmp_path / "harness"
    (harness / "level").mkdir(parents=True)
    (harness / "level" / "LEVEL").write_text("1\n")
    shutil.copytree(ROOT / "firmware", harness / "level" / "firmware")
    (tmp_path / "scripts").mkdir()
    for name, value in (("HARNESS_ROOT", harness), ("FIRMWARE", ROOT / "firmware"),
                        ("OUT", tmp_path / "out"), ("SCRIPTS", tmp_path / "scripts"), ("QUICK", ())):
        monkeypatch.setattr(grade, name, value)

    def steps(results, level, app, work, cases, run_anyway, wall):
        results.build(True)
        grade.record(results, level, "build", True, "built")
        (work / "fw.elf").write_bytes(b"\x7fELF")
        if touched:
            (harness / "level" / "LEVEL").write_text("2\n")
        return ""

    monkeypatch.setattr(grade, "participant_steps", steps)
    monkeypatch.setattr(grade, "emulate", lambda *args: None)
    grade.main()
    got = {c["id"]: c for c in json.loads((tmp_path / "out" / "results.json").read_text())["checks"]}
    assert got["trusted-inputs"]["passed"] is (not touched) and got["trusted-inputs"]["weight"] == 1
    assert ("trusted files differ" in got["trusted-inputs"]["detail"]) is touched
    assert all(table.BASELINE[level] == ["build", "trusted-inputs"] for level in (1, 2))


@pytest.mark.parametrize("keep", [0, 700])
def test_fifo_overrun_needs_a_filled_fifo_in_continuous_mode(tmp_path, keep):
    """A firmware that never filled the FIFO (or too little of it) fails fifo-overrun."""
    eval_dir = _flight(tmp_path, 2)
    log = eval_dir / "a" / "tm24.log"
    lines = log.read_text(encoding="utf-8").splitlines()
    out, seen = [], 0
    for line in lines:
        if " FIFO_PUSH " in line:
            if seen < keep:
                out.append(line)
            seen += 1
        else:
            out.append(line)
    log.write_text("\n".join(out) + "\n", encoding="utf-8")
    code, doc, got = _graded(tmp_path, eval_dir, 2)
    assert code == 1 and doc["verdict"] == "fail"
    assert got["fifo-overrun"]["passed"] is False
    said = "never filled" if keep == 0 else "not kept filling"
    assert f"the FIFO was {said} in continuous mode" in got["fifo-overrun"]["detail"]
    assert got["fifo-overrun"]["expected"] and got["fifo-overrun"]["actual"]
