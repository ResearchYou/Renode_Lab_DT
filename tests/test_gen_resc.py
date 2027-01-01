"""The Renode script (D8) and what the model does over a reset of the processor."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_resc  # noqa: E402


def script():
    return gen_resc.script(elf="/e.elf", plan="/p.txt", out=Path("/o")).splitlines()


def test_absent_memories_are_unregistered_after_the_platform():
    lines = script()
    platform = lines.index(
        "machine LoadPlatformDescription @platforms/boards/stm32f4_discovery-kit.repl")
    for bank in ("fsmcBank1", "rom1", "rom2"):
        assert lines.index(f"sysbus Unregister sysbus.{bank}") > platform


def test_the_reset_macro_follows_the_elf():
    lines = script()
    at = lines.index("sysbus LoadELF @/e.elf")
    assert lines[at + 1] == ('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                             'sysbus.nvic Frequency 168000000"')


def test_one_runfor_in_whole_quanta():
    lines = script()
    runs = [x for x in lines if x.startswith("emulation RunFor")]
    assert len(runs) == 1
    span = runs[0].split('"')[1]
    h, m, s = span.split(":")
    us = (int(h) * 3600 + int(m) * 60) * 1_000_000 + int(s.replace(".", ""))
    assert us % gen_resc.QUANTUM_US == 0
    assert us > 30_000_000
    assert sum(x.startswith("emulation SetGlobalQuantum") for x in lines) == 1


def test_the_plant_is_loaded_and_closed_in_the_script():
    lines = script()
    assert any("Miscellaneous.SolarPlant @ sysbus 0x50000000" in x for x in lines)
    assert any("0 -> plant@0" in x for x in lines)
    assert lines[-2] == "sysbus.plant Finish"
    assert lines.index("emulation RunFor \"00:00:30.100000\"") < lines.index("sysbus.plant Finish")


def test_the_model_keeps_its_state_and_clears_its_inputs_on_reset():
    src = (ROOT / "trusted" / "renode" / "SolarPlant.cs").read_text(encoding="utf-8")
    at = src.index("public void Reset()")
    body = src[at:src.index("public void Finish()", at)]
    assert "SetInputs(0, false, t)" in body
    assert "CatchUp(t)" in body
    # the state (grid index, panel voltage, current, charge) is not reassigned here
    for keep in ("stepIndex =", "vp =", "ip =", "q =", "vout =", "il ="):
        assert keep not in body
