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
    platform = lines.index("machine LoadPlatformDescription @/o/board.repl")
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


def test_the_platform_text_clocks_tim4_at_10_kHz():
    assert gen_resc.board_repl() == (
        'using "platforms/boards/stm32f4_discovery-kit.repl"\n\ntimer4:\n    frequency: 10000\n')
    assert "machine LoadPlatformDescription @/o/board.repl" in script()


def test_main_writes_the_platform_text_beside_the_script(tmp_path):
    elf, plan = tmp_path / "e.elf", tmp_path / "p.txt"
    gen_resc.main(["--elf", str(elf), "--plan", str(plan), "--out", str(tmp_path / "o")])
    out = (tmp_path / "o").resolve()
    assert (out / "board.repl").read_text() == gen_resc.board_repl()
    assert f"@{out / 'board.repl'}" in (out / "run.resc").read_text()


def test_the_quantum_is_the_kernels_tick():
    assert gen_resc.QUANTUM_US == 1000
    assert 'emulation SetGlobalQuantum "00:00:00.001000"' in script()


def test_the_duty_needs_the_channel_and_the_counter_and_every_write_width():
    src = (ROOT / "trusted" / "renode" / "SolarPlant.cs").read_text(encoding="utf-8")
    assert "(cr1 & 1) != 0 && (ccer & 1) != 0" in src
    for name in ("OnTimerWrite", "OnAdcWrite"):
        for width in ("32", "16", "8"):
            assert f"{name}{width}(" in src
    for width in ("uint", "ushort", "byte"):
        assert f"typeof({width}), prefix" in src


def test_reset_clears_the_timers_shadow_registers():
    src = (ROOT / "trusted" / "renode" / "SolarPlant.cs").read_text(encoding="utf-8")
    at = src.index("public void Reset()")
    assert "arr = 0; ccr1 = 0; ccer = 0; cr1 = 0;" in src[at:src.index("public void Finish()", at)]
