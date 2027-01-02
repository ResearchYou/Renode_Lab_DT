"""HALO on labkit 1.8.0: the jump to nowhere, the banks the board lacks, the budget rule."""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "trusted/tools"))
import gen_resc  # noqa: E402
import run_end  # noqa: E402

LOG = "HALO_EV t=1000 plan sci=0\nHALO_EV t=10010000 end frames=0 \n"


def jump_run(machine: str) -> dict:
    return {"exit_code": 154, "end_reached": False, "planned_seconds": 10.6,
            "cpu_abort": {"machine": machine, "pc": "0x60000001",
                          "line": f"[ERROR] {machine}/cpu: CPU abort [PC=0x60000001]: instruction abort"}}


def test_a_jump_on_the_flight_computer_fails_and_names_the_address(tmp_path: Path) -> None:
    evidence = tmp_path / "bc.log"
    evidence.write_text(LOG)
    ending = run_end.judge(jump_run("n0"), evidence)
    assert ending.cause == "firmware" and not ending.complete
    assert "0x60000001" in ending.text and "neither RAM nor flash" in ending.text


def test_a_jump_on_the_bus_controller_is_void(tmp_path: Path, monkeypatch, capsys) -> None:
    evidence = tmp_path / "bc.log"
    evidence.write_text(LOG)
    ending = run_end.judge(jump_run("n1"), evidence)
    assert ending.cause == "platform" and not ending.complete
    assert "trusted machine n1" in ending.text and "0x60000001" in ending.text
    run = tmp_path / "run.json"
    import json
    run.write_text(json.dumps(jump_run("n1")))
    monkeypatch.setattr(sys, "argv", ["run_end.py", str(run), str(evidence)])
    assert run_end.main() == 3
    assert capsys.readouterr().out.startswith("VOID:")


def test_a_budget_stop_is_the_firmwares_even_late_in_the_plan(tmp_path: Path) -> None:
    evidence = tmp_path / "bc.log"
    evidence.write_text("HALO_EV t=1000 plan sci=0\nHALO_EV t=7400000 sync frame=740\n")
    run = {"exit_code": 152, "cpu_exceeded": True, "cpu_seconds": 600.4, "cpu_budget_seconds": 600,
           "end_reached": False, "planned_seconds": 10.6, "reached_seconds": None}
    ending = run_end.judge(run, evidence)
    assert ending.cause == "firmware" and "No trusted log says how far" in ending.text


def test_the_banks_the_board_does_not_have_are_unregistered(tmp_path: Path) -> None:
    text = gen_resc.build_script(Path("/fc.elf"), Path("/bc.elf"), tmp_path, 1e-4, 10.6)
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert text.count(f"sysbus Unregister sysbus.{name}") == 2
    for node in ("n0", "n1"):
        start = text.index(f'mach create "{node}"')
        end = text.index(f'mach set "{node}"')
        block = text[start:end]
        assert block.index("LoadPlatformDescription") < block.index("sysbus Unregister sysbus.fsmcBank1")
        assert block.index("sysbus Unregister sysbus.rom2") < block.index("LoadELF")


def test_the_run_has_ten_slices_marks_and_a_reset_macro(tmp_path: Path) -> None:
    text = gen_resc.build_script(Path("/fc.elf"), Path("/bc.elf"), tmp_path, 1e-4, 10.6)
    lines = text.splitlines()
    slices = [line for line in lines if line.startswith("emulation RunFor")]
    assert slices == ['emulation RunFor "00:00:01.060000"'] * 10  # 10 600 quanta of 100 us each
    marks = [line for line in lines if "LABKIT-AT" in line]
    assert len(marks) == 9 and all("ExecutedInstructions" in m and "'n0'" in m and "'n1'" not in m for m in marks)
    macro = 'macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'
    assert lines.count(macro) == 1 and lines[lines.index(macro) - 1] == "sysbus LoadELF @/fc.elf"


def test_both_ways_to_fly_take_the_script_from_gen_resc() -> None:
    for name in ("harness/run_eval.sh", "run_bc.sh"):
        text = (REPO / "trusted" / name).read_text()
        assert "gen_resc.py" in text and "RunFor" not in text and "macro reset" not in text, name


def test_the_statement_says_how_a_run_ends() -> None:
    text = (REPO / "ide/problem/problem.md").read_text()
    assert ("A run also ends at once, and fails, when your code jumps to an address where the chip has "
            "neither RAM nor flash; the report names the address.") in text
    assert ("A run stopped at this limit fails when your firmware used it up: less than half of the run was "
            "reached") in text
    assert "Otherwise it is not judged" in text
    assert "A reset of the chip starts your firmware again from flash and keeps the RAM" in text
    assert "290 s of processor time" in text and "600 s of processor time" not in text
