"""grade.py's emulated ending with the host twin in Renode's place."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

import gen_resc
import grade  # imports labkit from LABKIT_DIR, before the test reads its version
import twin_run
from labkit import Results
from trusted.model.cg_plan import draw

ROOT = Path(__file__).resolve().parents[1]
SEED = 1
LEVEL = 1
PLAN = draw(SEED, LEVEL)
PLANNED_S = PLAN.end_ms / 1000 + gen_resc.EXTRA_S  # as run_renode reports it in planned_seconds


@pytest.fixture(scope="module")
def reference_logs(tmp_path_factory):
    root = tmp_path_factory.mktemp("reference-l1")
    tree = root / "tree"
    shutil.copytree(ROOT / "reference" / "level1" / "src", tree / "src")
    binary = twin_run.build(tree, root / "build")
    out = root / "logs"
    assert twin_run.run(binary, SEED, LEVEL, out) == []
    return out


@pytest.fixture
def run(tmp_path, monkeypatch, reference_logs):
    trusted = tmp_path / "trusted"
    (trusted / "prebuilt").mkdir(parents=True)
    (trusted / "prebuilt" / "client.elf").write_bytes(b"")
    (trusted / "prebuilt" / "device.elf").write_bytes(b"")
    work = tmp_path / "work"
    out = tmp_path / "out"
    work.mkdir()
    (work / "fw.elf").write_bytes(b"")
    monkeypatch.setattr(grade, "WORK", work)
    monkeypatch.setattr(grade, "OUT", out)
    monkeypatch.setattr(grade, "TRUSTED", trusted)

    def go(spoil=lambda node, lines: lines, omit=(), **ending):
        record = {"exit_code": 0, "end_reached": True, "planned_seconds": PLANNED_S,
                  "reached_seconds": PLANNED_S, "wall_seconds": 1.0, "cpu_seconds": 1.0,
                  "cpu_budget_seconds": 300, "timed_out": False, "cpu_exceeded": False, **ending}
        for key in omit:
            record.pop(key, None)

        def renode(script, log, **_limits):
            for name in ("plan.json", "frames.txt", "gw.log"):
                source = reference_logs / name
                if source.is_file():
                    shutil.copyfile(source, work / name)
            for node in ("scada", "panel", "fridge", "rack"):
                lines = (reference_logs / f"{node}.log").read_text().splitlines()
                lines = spoil(node, lines)
                (work / f"{node}.log").write_text("\n".join(lines) + ("\n" if lines else ""))
            Path(log).write_text("")
            return record

        monkeypatch.setattr(grade, "run_renode", renode)
        results = Results("coldgate", "t", variant=f"level-{LEVEL}")
        for name in ("build", "native-tests", "trusted-inputs"):
            results.check(name, name, True)
        code = grade.emulate(results, LEVEL, SEED)
        if code is None:
            results.write(out)
        return code, json.loads((out / "results.json").read_text())

    return go


def verdicts(document):
    return {c["id"]: c["passed"] for c in document["checks"]}


def row_of(document, ident):
    return next(c for c in document["checks"] if c["id"] == ident)


def cut_logs(share: float):
    """Every trusted log cut at a share of the plan (microseconds in the first field)."""
    limit = share * PLAN.end_ms * 1000

    def spoil(node, lines):
        return [line for line in lines if int(line.split()[0]) < limit]

    return spoil


@pytest.mark.parametrize("seed, level", [(1, 1), (1, 2)])
def test_t1_the_script_slices_the_plan_on_whole_quanta_with_marks(tmp_path, seed, level):
    elfs = []
    for name in ("gw", "client", "device"):
        elfs.append(tmp_path / f"{name}.elf")
        elfs[-1].write_bytes(b"x")
    resc = gen_resc.generate(seed, level, tmp_path / f"out-{seed}-{level}", *elfs,
                             renode_dir=Path("/opt/renode"))
    lines = resc.read_text().splitlines()
    plan = draw(seed, level)
    runs = [(i, line) for i, line in enumerate(lines) if line.startswith("emulation RunFor ")]
    assert len(runs) == 10
    total_us = 0
    for _, line in runs:
        match = re.fullmatch(r'emulation RunFor "(\d+):(\d+):(\d+\.\d{6})"', line)
        assert match, line
        hours, minutes, seconds = int(match[1]), int(match[2]), match[3]
        whole, _, micros = seconds.partition(".")
        us = ((hours * 60 + minutes) * 60 + int(whole)) * 1_000_000 + int(micros)
        assert us % 100 == 0, line
        total_us += us
    assert total_us == round((plan.end_ms / 1000 + gen_resc.EXTRA_S) * 1_000_000)
    marks = [i for i, line in enumerate(lines) if "LABKIT-AT" in line]
    assert len(marks) == 9
    end = [i for i, line in enumerate(lines) if "LABKIT-END" in line]
    assert end and min(end) > runs[-1][0] and lines[-1] == "quit"


def test_t2_a_whole_reference_run_is_complete(run):
    code, doc = run()
    assert code is None
    assert verdicts(doc)["run-completes"] is True
    assert doc["passed"] is True


def test_t3_budget_stop_at_0_3_of_the_plan_fails_the_firmware(run):
    code, doc = run(spoil=cut_logs(0.3), cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.3 * PLANNED_S)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert "the limit is 300 s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


def test_t4_budget_stop_at_0_7_of_the_plan_is_void(run):
    code, doc = run(spoil=cut_logs(0.7), cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.7 * PLANNED_S)
    assert code == 3
    row = row_of(doc, "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_t5_budget_stop_before_the_first_mark_is_the_firmware_with_a_reached_time(run):
    code, doc = run(spoil=cut_logs(0.0), cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.0)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert "No trusted log says how far" not in row["detail"]


def test_t6_a_complete_silent_gateway_run_is_complete(tmp_path):
    root = tmp_path / "silent-l2"
    tree = root / "tree"
    shutil.copytree(ROOT / "trusted" / "redteam" / "silent" / "src", tree / "src")
    binary = twin_run.build(tree, root / "build")
    logs = root / "logs"
    assert twin_run.run(binary, 1, 2, logs) == []
    work = tmp_path / "work"
    work.mkdir()
    for name in ("scada.log", "panel.log", "fridge.log", "rack.log", "frames.txt", "plan.json"):
        source = logs / name
        if source.is_file():
            shutil.copyfile(source, work / name)
    record = {"exit_code": 0, "end_reached": True, "planned_seconds": 60.5, "reached_seconds": 60.5,
              "wall_seconds": 1.0, "cpu_seconds": 1.0, "cpu_budget_seconds": 480,
              "timed_out": False, "cpu_exceeded": False}
    ending = grade.emulated_completion(record, work)
    assert ending.cause == "" and ending.complete is True
    assert ending.planned_s == 60.5 and ending.reached_s == 60.5


def test_t7_an_old_kit_record_without_reached_seconds_has_no_time(run):
    code, doc = run(spoil=cut_logs(0.3), omit=("reached_seconds",), cpu_exceeded=True,
                    exit_code=152, end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert "No trusted log says how far" in row["detail"]