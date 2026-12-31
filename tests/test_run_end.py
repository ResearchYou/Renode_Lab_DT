"""grade.py's emulated ending with the host twin in Renode's place."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import gen_resc
import grade  # imports labkit from LABKIT_DIR, before the test reads its version
import gv_plan
import host_twin
from labkit import Results

ROOT = Path(__file__).resolve().parents[1]
SEED = 5
LEVEL = 1
PLAN = gv_plan.Plan(SEED, LEVEL)
PLANNED_S = gv_plan.SECONDS[LEVEL] + 0.02


@pytest.fixture(scope="module")
def reference_run(tmp_path_factory):
    root = tmp_path_factory.mktemp("reference-l1")
    build_dir = root / "build"
    build_dir.mkdir()
    binary = host_twin.build(ROOT / "reference" / "firmware-l1", build_dir)
    logs = root / "logs"
    logs.mkdir()
    plan = gv_plan.Plan(SEED, LEVEL)
    codec = host_twin.run(binary, plan, logs)
    return list(codec.events), codec.dac


@pytest.fixture
def run(tmp_path, monkeypatch, reference_run):
    work = tmp_path / "work"
    out = tmp_path / "out"
    work.mkdir()
    out.mkdir()
    monkeypatch.setattr(grade, "WORK", work)
    monkeypatch.setattr(grade, "OUT", out)
    monkeypatch.setattr(grade, "LEVEL", LEVEL)
    events0, dac0 = reference_run

    def go(spoil=lambda lines: lines, omit=(), silent=False, **ending):
        record = {"exit_code": 0, "end_reached": True, "planned_seconds": PLANNED_S,
                  "reached_seconds": PLANNED_S, "wall_seconds": 1.0, "cpu_seconds": 1.0,
                  "cpu_budget_seconds": grade.CPU_BUDGET_S, "timed_out": False,
                  "cpu_exceeded": False, **ending}
        for key in omit:
            record.pop(key, None)

        def renode(script, log, **_limits):
            if silent:
                (work / "events.log").write_text(f"BOOT bursts={PLAN.bursts}\nEND {PLAN.bursts}\n")
                gv_plan.save(gv_plan.array("h", bytes(2 * (PLAN.samples + gv_plan.BURST))), work / "dac.s16")
            else:
                lines = spoil(list(events0))
                (work / "events.log").write_text("\n".join(lines) + ("\n" if lines else ""))
                gv_plan.save(dac0, work / "dac.s16")
            Path(log).write_text("")
            return record

        monkeypatch.setattr(grade, "run_renode", renode)
        results = Results("garavoce", "t", variant=f"level-{LEVEL}")
        for name in ("build", "native-tests", "trusted-inputs"):
            results.check(name, name, True)
        code = grade.emulate(results, SEED)
        if code is None:
            results.write(out)
        return code, json.loads((out / "results.json").read_text())

    return go


def verdicts(document):
    return {c["id"]: c["passed"] for c in document["checks"]}


def row_of(document, ident):
    return next(c for c in document["checks"] if c["id"] == ident)


def drop_end(lines):
    return [line for line in lines if not line.startswith("END ")]


@pytest.mark.parametrize("seed, level", [(5, 1), (5, 2)])
def test_t1_the_script_slices_the_plan_on_whole_quanta_with_marks(tmp_path, seed, level):
    plan = gv_plan.Plan(seed, level)
    resc = gen_resc.write_run(Path("/x/cabinet.elf"), Path("/x/GaraCodec.cs"), tmp_path, plan)
    lines = resc.read_text().splitlines()
    quantum = 'emulation SetGlobalQuantum "00:00:00.000100"'
    qlines = [i for i, line in enumerate(lines) if line == quantum]
    runs = [(i, line) for i, line in enumerate(lines) if line.startswith("emulation RunFor ")]
    assert len(qlines) == 1 and len(runs) == 8
    assert qlines[0] < runs[0][0]
    slices = []
    for _, line in runs:
        match = re.fullmatch(r'emulation RunFor "(\d+):(\d+):(\d+\.\d{6})"', line)
        assert match, line
        hours, minutes, seconds = int(match[1]), int(match[2]), match[3]
        whole, _, micros = seconds.partition(".")
        us = ((hours * 60 + minutes) * 60 + int(whole)) * 1_000_000 + int(micros)
        assert us % 100 == 0, line
        slices.append(us)
    expected = round((gv_plan.SECONDS[level] + 0.02) * 1_000_000)
    assert sum(slices) == expected
    assert sum(slices[:4]) * 2 == expected
    marks = [line for line in lines if "LABKIT-AT" in line]
    assert len(marks) == 7 and all("busy=" in line and "cabinet:" in line for line in marks)
    ends = [i for i, line in enumerate(lines) if "LABKIT-END" in line]
    assert ends and min(ends) > runs[-1][0]
    platform = next(i for i, line in enumerate(lines) if line.startswith("machine LoadPlatformDescription"))
    elf = next(i for i, line in enumerate(lines) if line.startswith("sysbus LoadELF"))
    for bank in ("fsmcBank1", "rom1", "rom2"):
        line = f"sysbus Unregister sysbus.{bank}"
        assert lines.count(line) == 1 and platform < lines.index(line) < elf


def test_t2_a_whole_reference_run_is_complete(run):
    code, doc = run()
    assert code is None
    assert verdicts(doc)["run-completes"] is True


def test_t3_budget_stop_at_0_3_of_the_plan_fails_the_firmware(run):
    code, doc = run(spoil=drop_end, cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.3 * PLANNED_S)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert f"the limit is {grade.CPU_BUDGET_S:.0f} s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


def test_t4_budget_stop_at_0_7_of_the_plan_is_void(run):
    code, doc = run(spoil=drop_end, cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.7 * PLANNED_S, busy={"cabinet": 1.0}, busy_last={"cabinet": 1.0})
    assert code == 3
    row = row_of(doc, "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_t5_budget_stop_before_the_first_mark_is_the_firmware_with_a_reached_time(run):
    code, doc = run(spoil=drop_end, cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.0)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert "No trusted log says how far" not in row["detail"]


def test_t6_a_complete_silent_codec_run_is_complete(run):
    code, doc = run(silent=True)
    assert code is None
    assert verdicts(doc)["run-completes"] is True


def test_t7_an_old_kit_record_without_reached_seconds_has_no_time(run):
    code, doc = run(spoil=drop_end, omit=("reached_seconds",), cpu_exceeded=True, exit_code=152,
                    end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = row_of(doc, "run-completes")
    assert "No trusted log says how far" in row["detail"]


def test_t8_busy_shares_are_recorded_but_there_is_no_busy_limit(run):
    code, doc = run(spoil=drop_end, cpu_exceeded=True, exit_code=152, end_reached=False,
                    reached_seconds=0.3 * PLANNED_S, busy={"cabinet": 1.0}, busy_last={"cabinet": 1.0})
    assert code == 1 and verdicts(doc)["run-completes"] is False
    assert doc["run"]["renode_busy"] == {"cabinet": 1.0}
    assert doc["run"]["renode_busy_last"] == {"cabinet": 1.0}
    assert f"the limit is {grade.CPU_BUDGET_S:.0f} s" in row_of(doc, "run-completes")["detail"]


def test_t9_a_jump_to_nowhere_fails_the_run_and_names_the_address(run):
    code, doc = run(spoil=drop_end, exit_code=154, end_reached=False,
                    cpu_abort={"machine": "", "pc": "0x60000001", "line": "cpu: CPU abort [PC=0x60000001]"})
    assert code == 1 and verdicts(doc)["run-completes"] is False
    detail = row_of(doc, "run-completes")["detail"]
    assert "0x60000001" in detail and "neither RAM nor flash" in detail
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}
