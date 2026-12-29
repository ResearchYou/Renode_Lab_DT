"""TimeCage's graded runs note how far they had come (kit pace marks, labkit 1.7.0)."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/native"), str(ROOT / "trusted/model"),
                str(Path.home() / "Renode_Lab_DT-factory/factory/kit")]
import cage  # noqa: E402
import gen_resc  # noqa: E402
import grade  # noqa: E402
from labkit import Results  # noqa: E402


def done(**over):
    run = {"exit_code": 0, "timed_out": False, "cpu_exceeded": False, "output_exceeded": "", "end_reached": True,
           "wall_seconds": 2.0, "cpu_seconds": 9.0, "cpu_budget_seconds": 20.0, "planned_seconds": 20.01,
           "reached_seconds": 20.01, "output_limit_mib": 64.0}
    run.update(over)
    return run


@pytest.fixture
def fly(tmp_path, monkeypatch):
    """One evaluation's runs with Renode replaced; seen['script'] is the graded run.resc."""
    def go(level=1, *, log=None, ended=None, omit=(), console="", seeds="1"):
        monkeypatch.setenv("TC_SEED", seeds)
        monkeypatch.setattr(grade, "OUT", tmp_path / "out")
        (tmp_path / "out").mkdir(exist_ok=True)
        seen = {}

        def fake(resc, renode_log, *, timeout_s, cpu_budget_s, outputs):
            seen["script"] = Path(resc).read_text()
            folder = Path(resc).parent
            lines = log(int(seeds)) if log else model_log(int(seeds), level)
            (folder / "oven.log").write_text("".join(line + "\n" for line in lines))
            (folder / "console.log").write_text(console)
            Path(renode_log).write_text("")
            record = done(cpu_budget_seconds=cpu_budget_s, **(ended or {}))
            for key in omit:
                record.pop(key, None)
            return record
        monkeypatch.setattr(grade, "run_renode", fake)
        results = Results("t", "t")
        code = grade.emulate(results, tmp_path / "work", {}, level, grade.time.monotonic())
        written = results.write(tmp_path / "out")
        doc = json.loads((tmp_path / "out/results.json").read_text())
        return (written if code is None else code), {c["id"]: c for c in doc["checks"]}, doc, seen
    return go


def model_log(seed, level, pol=cage.Policy()):
    plan = cage.draw(seed, level)
    return cage.write_log(cage.simulate(plan, pol))


def test_t1_the_graded_script_slices_the_plan_on_whole_quanta_with_marks(fly, tmp_path):
    code, checks, doc, seen = fly(1)
    lines = seen["script"].splitlines()
    quantum = [i for i, line in enumerate(lines) if line == 'emulation SetGlobalQuantum "00:00:00.000100"']
    runs = [(i, line) for i, line in enumerate(lines) if line.startswith("emulation RunFor ")]
    assert len(quantum) == 1 and len(runs) == 10
    assert lines[quantum[0] - 1] == "emulation SetGlobalAdvanceImmediately true"
    assert quantum[0] < runs[0][0]
    total_us = 0
    for _, line in runs:
        match = re.fullmatch(r'emulation RunFor "(\d+):(\d+):(\d+\.\d{6})"', line)
        assert match, line
        hours, minutes, seconds = int(match[1]), int(match[2]), match[3]
        whole, _, micros = seconds.partition(".")
        us = ((hours * 60 + minutes) * 60 + int(whole)) * 1_000_000 + int(micros)
        assert us % 100 == 0, line
        total_us += us
    assert total_us == 20_010_000
    mark_lines = [line for line in lines if "LABKIT-AT" in line]
    tokens = [token for line in mark_lines for token in re.findall(r"LABKIT-AT ([0-9a-f]+)", line)]
    assert len(mark_lines) == 9 and len(tokens) == 9 and len(set(tokens)) == 1
    assert lines.index("sysbus.oven Finish") > runs[-1][0]

    # gen_resc.script without marks: the text of the unchanged tree, byte for byte.
    plan = tmp_path / "plan.txt"
    plan.write_text("end_us 20000000\n", encoding="ascii")
    text = gen_resc.script(elf=Path("/e/fw.elf"), plan=plan, out=Path("/o"))
    expected = "\n".join([
        f"include @{ROOT / 'trusted/renode/OvenBench.cs'}",
        "logLevel 3",
        "emulation SetGlobalSerialExecution true",
        'mach create "oven"',
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl",
        "sysbus.nvic Frequency 168000000",
        'machine LoadPlatformDescriptionFromString "oven: Miscellaneous.OvenBench @ sysbus 0x50000000 { IRQ -> nvic@62 }"',
        "sysbus LoadELF @/e/fw.elf",
        "sysbus.usart2 CreateFileBackend @/o/console.log true",
        'sysbus.oven LogPath "/o/oven.log"',
        'sysbus.oven StatsPath "/o/stats.txt"',
        "sysbus.oven Logging true",
        f'sysbus.oven Plan "{plan}"',
        "emulation SetGlobalAdvanceImmediately true",
        'emulation RunFor "00:00:20.010000"',
        "sysbus.oven Finish",
        "quit",
    ]) + "\n"
    assert text == expected


def test_t2_a_whole_reference_run_is_complete(fly):
    code, checks, doc, _ = fly(1, ended={"reached_seconds": 20.01})
    assert code == 0 and doc["passed"] is True
    assert checks["run-completes"]["passed"] is True


def test_t3_budget_stop_at_6_s_fails_the_firmware(fly):
    code, checks, doc, _ = fly(1, log=lambda s: model_log(s, 1)[:-1],
                               ended={"cpu_exceeded": True, "cpu_seconds": 20.0, "exit_code": 152,
                                      "end_reached": False, "reached_seconds": 6.0})
    assert code == 1 and checks["run-completes"]["passed"] is False
    detail = checks["run-completes"]["detail"]
    assert "the limit is 50 s" in detail


def test_t4_budget_stop_at_14_s_is_void(fly):
    code, checks, doc, _ = fly(1, log=lambda s: model_log(s, 1)[:-1],
                               ended={"cpu_exceeded": True, "cpu_seconds": 20.0, "exit_code": 152,
                                      "end_reached": False, "reached_seconds": 14.0})
    assert code == 3 and doc["void"] is True
    assert checks["run-completes"]["passed"] is None


def test_t5_budget_stop_at_zero_has_a_reached_time(fly):
    code, checks, doc, _ = fly(1, log=lambda s: model_log(s, 1)[:-1],
                               ended={"cpu_exceeded": True, "cpu_seconds": 20.0, "exit_code": 152,
                                      "end_reached": False, "reached_seconds": 0.0})
    assert code == 1 and checks["run-completes"]["passed"] is False
    detail = checks["run-completes"]["detail"]
    assert "No trusted log says how far" not in detail
    assert "at about 0.0 s of 20.01 s" in detail


def test_t6_a_complete_silent_bench_run_is_complete(fly):
    silent = ["0 MODEL timecage 1 step_us=50", "20000000 END"]
    code, checks, doc, _ = fly(1, log=lambda s: silent, ended={"reached_seconds": 20.01})
    assert code == 3 and doc["void"] is True
    text = doc["infrastructure_error"]["text"]
    assert "the bench's log lacks a trusted event" in text
    assert "did not log its end" not in text and "did not finish" not in text
    assert checks["run-completes"]["passed"] is None


def test_t7_an_old_kit_record_without_reached_seconds_has_no_time(fly):
    code, checks, doc, _ = fly(1, log=lambda s: model_log(s, 1)[:-1],
                               ended={"cpu_exceeded": True, "cpu_seconds": 20.0, "exit_code": 152,
                                      "end_reached": False}, omit=("reached_seconds",))
    assert code == 1 and checks["run-completes"]["passed"] is False
    assert "No trusted log says how far" in checks["run-completes"]["detail"]