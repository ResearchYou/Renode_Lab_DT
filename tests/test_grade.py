"""grade.py: host-suite script, limits, the model path and the sandbox order."""
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", "/opt/labkit"))
if not (KIT / "labkit").is_dir():
    KIT = Path.home() / "Renode_Lab_DT-factory" / "factory" / "kit"
sys.path.insert(0, str(ROOT / "trusted" / "model"))
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
sys.path.insert(0, str(ROOT / "trusted" / "native"))
sys.path.insert(0, str(KIT))


def test_write_script_has_the_renode_script_parts(tmp_path):
    import grade
    elf = tmp_path / "fw.elf"
    elf.write_bytes(b"\x7fELF")
    plan = tmp_path / "plan.txt"
    plan.write_text("end 7900000\n")
    resc = grade.write_script(elf, plan, tmp_path, 7_900_000)
    text = resc.read_text()
    assert "PanelPlant.cs" in text
    assert "PanelDisplay" in text
    assert "gpioPortA: { 4 -> display@0 }" in text
    assert "gpioPortB: { 5 -> plant@0; 6 -> plant@1 }" in text
    assert "stm32f4_discovery-kit.repl" in text
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert f"sysbus Unregister sysbus.{name}" in text.splitlines()
    assert text.index("sysbus Unregister sysbus.rom2") < text.index("LoadELF")
    assert "SetGlobalQuantum" in text and "SetGlobalAdvanceImmediately true" in text
    assert "SetGlobalSerialExecution true" in text
    assert text.count("emulation RunFor") == 10
    assert "LABKIT-AT" in text and "busy=" in text and "n0:" in text
    reset = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'
    assert reset in text.splitlines()
    assert text.index("sysbus LoadELF") < text.index(reset)
    assert "sysbus.plant Finish" in text
    assert "LABKIT-END" in text
    assert text.rstrip().splitlines()[-1] == "quit"


def test_measured_limits():
    import grade
    assert grade.WALL_LIMIT_S == 240.0
    assert grade.CPU_BUDGET_S == {1: 50, 2: 50}
    assert grade.BUSY_LIMIT == 0.6


def test_grade_points_the_model_at_the_harness():
    import grade
    assert (grade.HARNESS / "model" / "panel.py").is_file()
    assert grade.os.environ["MP_HUB"] == str(grade.HARNESS / "model")
    assert Path(grade.panel.__file__).resolve() == (grade.HARNESS / "model" / "panel.py").resolve()


def test_results_name_the_evidence_file():
    import grade
    doc = grade.Results("medpanel", "MedPanel").to_dict()
    assert doc["evidence_files"] == ["panel.log"]


def test_grade_passes_wall_limit_and_the_level_budget(tmp_path, monkeypatch):
    import grade
    for level in (1, 2):
        monkeypatch.setattr(grade, "LEVEL", level)
        (tmp_path / f"work{level}").mkdir()
        (tmp_path / f"out{level}").mkdir()
        monkeypatch.setattr(grade, "WORK", tmp_path / f"work{level}")
        monkeypatch.setattr(grade, "OUT", tmp_path / f"out{level}")
        monkeypatch.setattr(grade, "write_script", lambda *a, **k: tmp_path / "run.resc")
        seen = {}

        class Stop(Exception):
            pass

        def fake_run(*args, **kwargs):
            seen.update(kwargs)
            raise Stop()

        monkeypatch.setattr(grade, "run_renode", fake_run)
        with pytest.raises(Stop):
            grade.emulate(None, 1)
        assert seen["cpu_budget_s"] == grade.CPU_BUDGET_S[level] == 50
        assert seen["busy_limit"] == grade.BUSY_LIMIT == 0.6
        assert seen["timeout_s"] == 240.0
        assert seen["hold_stdin"] is True
        assert seen["args"] == ("--disable-xwt", "--console", "--plain")
        assert (tmp_path / f"out{level}" / "plan.txt").is_file()


def test_assemble_restores_the_given_harness_files(tmp_path, monkeypatch):
    import grade
    fw = tmp_path / "firmware"
    (fw / "include").mkdir(parents=True)
    (fw / "src").mkdir(parents=True)
    (fw / "include" / "medpanel.h").write_text("participant copy\n")
    (fw / "src" / "main.c").write_text("participant copy\n")
    (fw / "src" / "mp_pure.c").write_text("mine\n")
    (fw / "src" / "medpanel.c").write_text("mine too\n")
    given = tmp_path / "given"
    (given / "include").mkdir(parents=True)
    (given / "src").mkdir(parents=True)
    (given / "include" / "medpanel.h").write_text("trusted header\n")
    (given / "src" / "main.c").write_text("trusted main\n")
    monkeypatch.setattr(grade, "FIRMWARE", fw)
    monkeypatch.setattr(grade, "GIVEN", given)
    work = tmp_path / "work"
    work.mkdir()
    app = grade.assemble(work)
    assert (app / "include" / "medpanel.h").read_text() == "trusted header\n"
    assert (app / "src" / "main.c").read_text() == "trusted main\n"
    assert (app / "src" / "mp_pure.c").read_text() == "mine\n"
    assert (app / "src" / "medpanel.c").read_text() == "mine too\n"

def _abort_record(machine="", pc="0x60000001"):
    return {"exit_code": 154, "wall_seconds": 7.5, "cpu_seconds": 1.0,
            "cpu_exceeded": False, "timed_out": False, "end_reached": False,
            "output_exceeded": "", "output_mib": 0.0, "output_limit_mib": 64.0,
            "end_seen_in": [], "planned_seconds": 20.7, "virtual_seconds": None,
            "reached_seconds": None,
            "cpu_abort": {"machine": machine, "pc": pc,
                          "line": f"[ERROR] {machine + '/' if machine else ''}cpu: CPU abort [PC={pc}]: "
                                  f"Trying to execute code outside RAM or ROM at {pc}."}}


def test_a_jump_to_nowhere_fails_run_completes_with_the_address(tmp_path, monkeypatch):
    import grade
    work, out = tmp_path / "work", tmp_path / "out"
    work.mkdir(); out.mkdir()
    monkeypatch.setattr(grade, "WORK", work)
    monkeypatch.setattr(grade, "OUT", out)
    monkeypatch.setattr(grade, "write_script", lambda *a, **k: tmp_path / "run.resc")
    monkeypatch.setattr(grade, "run_renode", lambda *a, **k: _abort_record())
    results = grade.Results("medpanel", "MedPanel", variant="level-1")
    results.check("build", "The firmware builds", True, group="build")
    assert grade.emulate(results, 1) == 1
    doc = json.loads((out / "results.json").read_text(encoding="ascii"))
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert doc["verdict"] == "fail" and row["passed"] is False
    assert "0x60000001" in row["detail"]


def test_a_jump_on_another_machine_is_void(tmp_path):
    import grade
    from labkit import completion
    log = tmp_path / "trusted.log"
    log.write_text("0 boot\n1 END\n", encoding="ascii")
    ending = completion.judge(
        _abort_record(machine="plant"),
        [completion.TrustedLog("trusted", log, end=r"\d+ END", reached=False)],
        participants=r"n0")
    assert ending.cause == "platform" and "0x60000001" in ending.text and "plant" in ending.text
    results = grade.Results("medpanel", "MedPanel", variant="level-1")
    out = tmp_path / "out"
    out.mkdir()
    assert ending.stop(results, grade.checks.table(1), out) == 3
    doc = json.loads((out / "results.json").read_text(encoding="ascii"))
    row = next(c for c in doc["checks"] if c["id"] == "run-completes")
    assert doc["verdict"] == "void" and row["passed"] is None


def test_gen_resc_script_removes_the_banks_the_board_lacks(tmp_path):
    import gen_resc
    plan = tmp_path / "plan.txt"
    plan.write_text("end 1000\n", encoding="ascii")
    text = gen_resc.script(elf=tmp_path / "fw.elf", plan=plan, out=tmp_path)
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert f"sysbus Unregister sysbus.{name}" in text.splitlines()
    assert text.index("sysbus Unregister sysbus.rom2") < text.index("sysbus LoadELF")
    assert 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"' in text
    assert text.count("emulation RunFor") == 10
    assert "LABKIT-AT" in text and "busy=" in text
