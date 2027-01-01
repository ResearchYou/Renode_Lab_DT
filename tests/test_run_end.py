"""grade.py's emulated run endings with the host model's logs in Renode's place."""
from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import pytest

import flight
import gen_resc
import grade
from labkit import Results

SEED = 1
LEVEL = 1
PLANNED = {1: 10.0, 2: 30.0}


@pytest.fixture(scope="module")
def reference_logs(tmp_path_factory):
    root = tmp_path_factory.mktemp("reference-l1")
    out = root / "eval"
    flight.run_variant("reference", SEED, LEVEL, out, quiet=True)
    return out


@pytest.fixture
def run(tmp_path, monkeypatch, reference_logs):
    out = tmp_path / "out"
    out.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    (work / "fw.elf").write_bytes(b"\x7fELF")
    monkeypatch.setattr(grade, "OUT", out)
    calls = []

    def go(overrides=None, empty=(), silent=False, omit=()):
        overrides = overrides or {}
        calls.clear()

        def renode(script, log, *, timeout_s, cpu_budget_s, outputs=()):
            folder = Path(script).parent
            run_name = folder.name
            calls.append(run_name)
            planned = PLANNED[LEVEL] if run_name == "a" else 2.0
            source = reference_logs / run_name
            if silent:
                # _end_log_command on an empty raw log writes only `<t> END\n`.
                (folder / "tm24.log").write_text(f"{int(planned * 1_000_000)} END\n", encoding="utf-8")
                (folder / "uart.log").write_text("", encoding="utf-8")
            elif run_name in empty:
                (folder / "tm24.log").write_text("", encoding="utf-8")
                (folder / "uart.log").write_text("", encoding="utf-8")
            else:
                shutil.copyfile(source / "tm24.log", folder / "tm24.log")
                shutil.copyfile(source / "uart.log", folder / "uart.log")
            record = {
                "exit_code": 0,
                "end_reached": True,
                "planned_seconds": planned,
                "reached_seconds": planned,
                "wall_seconds": 1.0,
                "cpu_seconds": 1.0,
                "cpu_budget_seconds": cpu_budget_s or 0.0,
                "timed_out": False,
                "cpu_exceeded": False,
                "busy": {"n0": 0.01},
                "busy_last": {"n0": 0.01},
            }
            record.update(overrides.get(run_name, {}))
            for key in omit:
                record.pop(key, None)
            Path(log).write_text("", encoding="utf-8")
            return record

        monkeypatch.setattr(grade, "run_renode", renode)
        results = Results(grade.SCENARIO, grade.TITLE, variant=f"level-{LEVEL}")
        code = grade.emulate(results, LEVEL, SEED, work, {})
        results.write(out)
        document = json.loads((out / "results.json").read_text())
        return code, document, list(calls)

    return go


def row_of(document, ident):
    return next(c for c in document["checks"] if c["id"] == ident)


def test_t1_the_scripts_slice_the_plan_on_whole_quanta_with_marks(tmp_path):
    for level in (1, 2):
        out = tmp_path / f"l{level}"
        path_a, path_b = gen_resc.write_pair(2, level, "/tmp/fw.elf", out)
        text_a = path_a.read_text()
        text_b = path_b.read_text()
        a_us = 10_000_000 if level == 1 else 30_000_000
        for text, total_us in ((text_a, a_us), (text_b, 2_000_000)):
            lines = text.splitlines()
            runs = [(i, line) for i, line in enumerate(lines) if line.startswith("emulation RunFor ")]
            assert len(runs) == 10
            parts = []
            for _, line in runs:
                match = re.fullmatch(r'emulation RunFor "(\d+):(\d+):(\d+\.\d{6})"', line)
                assert match, line
                hours, minutes, seconds = int(match[1]), int(match[2]), match[3]
                whole, _, micros = seconds.partition(".")
                us = ((hours * 60 + minutes) * 60 + int(whole)) * 1_000_000 + int(micros)
                assert us % 100 == 0, line
                parts.append(us)
            assert sum(parts) == total_us
            assert sum(parts[:5]) == total_us // 2
            marks = [line for line in lines if "LABKIT-AT" in line]
            assert len(marks) == 9
            tokens = [m[0] for m in (re.search(r"LABKIT-AT ([0-9a-f]+)", line) for line in marks)]
            assert all(tokens) and len(set(tokens)) == 1
            last_run = runs[-1][0]
            end_log = next(i for i, line in enumerate(lines) if "' END' + chr(10)" in line)
            end_marker = next(i for i, line in enumerate(lines) if line.startswith('echo "LABKIT-END '))
            assert end_log > last_run and end_marker > last_run
            assert lines.count('emulation SetGlobalQuantum "00:00:00.000100"') == 1
            assert all("LABKIT-AT" in line and "n0" in line and "busy=" in line for line in marks)
            if text is text_a:
                token_a = tokens[0]
            else:
                token_b = tokens[0]
        assert token_a != token_b


def test_t2_two_whole_reference_runs_are_complete(run):
    code, document, calls = run()
    assert code is None
    assert calls == ["a", "b"]
    assert row_of(document, "run-completes")["passed"] is True


def test_t3_budget_stop_at_0_3_of_run_a_fails_the_firmware(run):
    planned = PLANNED[LEVEL]
    code, document, calls = run(empty=("a",), overrides={"a": {
        "cpu_exceeded": True, "exit_code": 152, "end_reached": False,
        "reached_seconds": 0.3 * planned, "cpu_seconds": grade.LIMITS[(LEVEL, 'a')][0]}})
    assert code == 1
    row = row_of(document, "run-completes")
    assert row["passed"] is False
    assert "run A" in row["detail"] and f"the limit is {grade.LIMITS[(LEVEL, 'a')][0]:.0f} s" in row["detail"]
    assert calls == ["a"]


def test_t4_budget_stop_at_0_7_of_run_a_is_void(run):
    planned = PLANNED[LEVEL]
    code, document, calls = run(empty=("a",), overrides={"a": {
        "cpu_exceeded": True, "exit_code": 152, "end_reached": False,
        "reached_seconds": 0.7 * planned, "cpu_seconds": grade.LIMITS[(LEVEL, 'a')][0]}})
    assert code == 3
    assert row_of(document, "run-completes")["passed"] is None
    assert calls == ["a"]


def test_t4b_a_firmware_that_never_slept_fails_however_far_it_came(run):
    code, document, calls = run(empty=("a",), overrides={"a": {
        "cpu_exceeded": True, "exit_code": 152, "end_reached": False, "busy": {"n0": 0.999271}, "busy_last": {"n0": 1.0},
        "reached_seconds": 0.7 * PLANNED[LEVEL], "cpu_seconds": grade.LIMITS[(LEVEL, 'a')][0]}})
    assert code == 1
    row = row_of(document, "run-completes")
    assert row["passed"] is False and "at about 7.0 s of 10 s" in row["detail"]
    assert calls == ["a"]


def test_t5_budget_stop_at_the_first_mark_of_run_b_names_run_b(run):
    code, document, calls = run(empty=("b",), overrides={"b": {
        "cpu_exceeded": True, "exit_code": 152, "end_reached": False,
        "reached_seconds": 0.0, "cpu_seconds": grade.LIMITS[(LEVEL, 'b')][0]}})
    assert code == 1
    row = row_of(document, "run-completes")
    assert row["passed"] is False
    assert "run B" in row["detail"] and f"the limit is {grade.LIMITS[(LEVEL, 'b')][0]:.0f} s" in row["detail"]
    assert "No trusted log says how far" not in row["detail"]
    assert calls == ["a", "b"]


def test_t6_a_complete_silent_pair_is_complete(run):
    # The TM24 log of a silent firmware is exactly `<t> END` (gen_resc._end_log_command,
    # `str(t) + ' END' + chr(10)` over an empty raw log).
    code, document, calls = run(silent=True)
    assert code is None
    assert calls == ["a", "b"]
    row = row_of(document, "run-completes")
    assert row["passed"] is True
    assert "run A: Renode reached 10 s" in row["detail"]
    assert "run B: Renode reached 2 s" in row["detail"]


def test_t7_an_old_kit_record_without_reached_seconds_has_no_time(run):
    code, document, calls = run(empty=("a",), omit=("reached_seconds",), overrides={"a": {
        "cpu_exceeded": True, "exit_code": 152, "end_reached": False, "cpu_seconds": 61.0}})
    assert code == 1
    row = row_of(document, "run-completes")
    assert row["passed"] is False
    assert "No trusted log says how far" in row["detail"]
    assert calls == ["a"]

def test_t8_the_run_record_has_the_busy_shares_of_the_marks(run):
    code, document, calls = run()
    assert code is None
    assert document["run"]["renode_busy_a"] == {"n0": 0.01}


def test_t9_a_jump_to_nowhere_fails_the_run_and_names_the_address(run):
    code, document, calls = run(empty=("a",), overrides={"a": {
        "exit_code": 154, "end_reached": False, "cpu_exceeded": False,
        "cpu_abort": {"machine": "", "pc": "0x60000001",
                      "line": "n0/cpu: CPU abort [PC=0x60000001]"}}})
    assert code == 1 and calls == ["a"]
    row = row_of(document, "run-completes")
    assert row["passed"] is False
    assert "0x60000001" in row["detail"] and "neither RAM nor flash" in row["detail"]


def test_t10_the_run_record_keeps_the_slice_numbers_and_shares(run):
    slices = [0.01] * 9
    shares = {"n0": [0.01] * 9}
    code, document, calls = run(overrides={"a": {
        "slice_cpu": slices, "open_cpu": 0.02, "slice_busy": shares}})
    assert code is None
    assert document["run"]["renode_slice_cpu_a"] == slices
    assert document["run"]["renode_open_cpu_a"] == 0.02
    assert document["run"]["renode_slice_busy_a"] == shares
    assert document["run"]["renode_busy_a"] == {"n0": 0.01}


def test_t11_an_accepted_driver_awake_all_the_time_passes_when_its_run_ends(run):
    # polling never sleeps: 100 % busy and dear slices. No 1.10 to 1.12 rule may touch a run
    # that reached its end (they are only read when the processor budget ended the run).
    code, document, calls = run(overrides={
        "a": {"busy": {"n0": 1.0}, "busy_last": {"n0": 1.0},
              "slice_cpu": [15.0] * 9, "open_cpu": 15.0, "slice_busy": {"n0": [1.0] * 9}},
        "b": {"busy": {"n0": 1.0}, "busy_last": {"n0": 1.0},
              "slice_cpu": [1.5] * 9, "open_cpu": 1.5, "slice_busy": {"n0": [1.0] * 9}},
    })
    assert code is None
    assert calls == ["a", "b"]
    assert row_of(document, "run-completes")["passed"] is True
