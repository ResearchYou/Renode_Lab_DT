"""grade.py from the emulated run on, with the host twin in the place of Renode."""

import json
import tempfile
from pathlib import Path

import checks
import grade
import host_twin
import labkit
import pytest
from gs_plan import MS, Plan
from labkit import Results

ROOT = Path(__file__).resolve().parents[1]
SEED = 11
KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))

STOCK = "\n".join([f"timer{i}: Timers.STM32_Timer @ sysbus 0x40000000" for i in range(1, 15)]
                  + ["rtc: Timers.STM32F4_RTC @ sysbus 0x40002800",
                     "iwdg: Timers.STM32_IndependentWatchdog @ sysbus 0x40003000",
                     "usart2: UART.STM32_UART @ sysbus 0x40004400"]) + "\n"


@pytest.fixture
def run(tmp_path, monkeypatch):
    for name in ("work", "out", "lib"):
        (tmp_path / name).mkdir()
    renode = tmp_path / "renode"
    (renode / "platforms/cpus").mkdir(parents=True)
    (renode / "platforms/cpus/stm32f4.repl").write_text(STOCK)
    monkeypatch.setattr(grade, "WORK", tmp_path / "work")
    monkeypatch.setattr(grade, "OUT", tmp_path / "out")
    monkeypatch.setattr(grade, "HARNESS", ROOT / "trusted")
    monkeypatch.setattr(grade, "RENODE", renode)

    def go(tree, spoil=lambda name, lines, plan: lines, **ending):
        library = host_twin.build(tree, 1, Path(tempfile.mkdtemp(dir=tmp_path / "lib")))

        def renode_run(script, log, **_limits):
            for plan in (Plan(SEED, node, 1) for node in range(3)):
                clock = host_twin.run_node(library, plan, Path(tempfile.mkdtemp(dir=tmp_path / "lib")))
                logs = tmp_path / "work" / f"pmu{plan.node + 1}"
                for name, lines in (("truth.csv", clock.truth), ("events.log", clock.events)):
                    (logs / name).write_text("\n".join(spoil(name, lines, plan)) + "\n")
                (logs / "uart.log").write_text("")
            Path(log).write_text("")
            return {"exit_code": 0, "end_reached": True, "planned_seconds": (Plan(SEED, 0, 1).end + 20 * MS) / 1e9,
                    "wall_seconds": 1.0, "cpu_seconds": 1.0, "timed_out": False,
                    "cpu_exceeded": False, "cpu_budget_seconds": 300, **ending}

        monkeypatch.setattr(grade, "run_renode", renode_run)
        results = Results("gridsync", "GridSync: microsecond time for a power grid", variant="level-1")
        for name in ("build", "native-tests", "trusted-inputs"):
            results.check(name, name, True)
        code = grade.emulate(results, 1, SEED)
        code = results.write(tmp_path / "out") if code is None else code
        return code, json.loads((tmp_path / "out/results.json").read_text())

    return go


def verdicts(document):
    return {c["id"]: c["passed"] for c in document["checks"]}


def time_ns(name, line, plan):
    if line.startswith("END "):
        return int(line.split()[1]) * plan.tick_ns
    if name == "truth.csv":
        if line.startswith("t_ns,"):
            return None
        return int(line.split(",")[0])
    return int(line.split()[1]) * plan.tick_ns


def cut(share: float):
    """Every trusted log cut at a share of the plan."""
    def spoil(name, lines, plan):
        return [line for line in lines if time_ns(name, line, plan) is not None
                and time_ns(name, line, plan) < share * plan.end]
    return spoil


def test_reference_run_is_complete(run):
    code, doc = run(ROOT / "reference/firmware-l1")
    assert code == 0 and doc["passed"] and verdicts(doc)["run-completes"] is True
    assert set(verdicts(doc)) == {row["id"] for row in checks.table(1)}


def test_a_processor_budget_stop_at_0_3_of_the_plan_fails_the_firmware(run):
    """Every trusted log is cut at 0.3 of the plan: the last truth row says the run had not come
    half of its plan, so the processor budget stop is the firmware's (exit 1)."""
    code, doc = run(ROOT / "reference/firmware-l1", spoil=cut(0.3), cpu_exceeded=True, exit_code=152,
                    end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "the limit is 300 s" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_0_7_of_the_plan_is_void(run):
    """Every trusted log is cut at 0.7 of the plan: the last truth row says the run had come more
    than half of its plan, so the processor budget stop is the platform's (void, exit 3)."""
    code, doc = run(ROOT / "reference/firmware-l1", spoil=cut(0.7), cpu_exceeded=True, exit_code=152,
                    end_reached=False)
    assert code == 3
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert row["passed"] is None
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs"}


def test_a_missing_end_line_without_a_budget_stop_is_the_firmware_s(run):
    """A full run whose logs have no END line and no budget stop: the missing END is the
    firmware's (exit 1), as it was before the stamp was added."""
    def drop_end(name, lines, plan):
        return [line for line in lines if not line.startswith("END ")]

    code, doc = run(ROOT / "reference/firmware-l1", spoil=drop_end)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "did not log its end" in row["detail"]
    assert {c["id"] for c in doc["checks"] if c["passed"] is not None} == {
        "build", "native-tests", "trusted-inputs", "run-completes"}


def test_firmware_caused_lines_at_0_9_do_not_move_the_reached_time(run):
    """Lines the firmware can cause in events.log (STEP, ADJ, QUAL, TX, RESET) at 0.9 of the plan,
    appended to logs cut at 0.3: the truth row's own time still decides, so exit 1."""
    def spoil(name, lines, plan):
        kept = cut(0.3)(name, lines, plan)
        if name != "events.log":
            return kept
        k = int(0.9 * plan.end / plan.tick_ns)
        return [*kept, f"ADJ {k} 1000", f"STEP {k} 5000", f"QUAL {k} 1", f"TX {k} 123456789 00", f"RESET {k}"]

    code, doc = run(ROOT / "reference/firmware-l1", spoil=spoil, cpu_exceeded=True, exit_code=152,
                    end_reached=False)
    assert code == 1 and verdicts(doc)["run-completes"] is False
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert "the limit is 300 s" in row["detail"]