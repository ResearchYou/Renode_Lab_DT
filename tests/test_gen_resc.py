"""gen_resc.py's script: the model at 0x50000000, the request IRQ, the pins, the plan, the
unregistered memory banks of D4, and RunFor."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_resc  # noqa: E402


def test_script_has_model_pins_plan_and_unregistered_banks(tmp_path):
    s = gen_resc.script(elf=Path("/tmp/z.elf"), plan=Path("/tmp/plan.txt"), out=tmp_path)
    lines = s.splitlines()
    assert lines[0].startswith("include @")
    assert lines[0].endswith("trusted/renode/StagePlant.cs")
    assert any("Miscellaneous.StagePlant @ sysbus 0x50000000" in x for x in lines)
    assert any("IRQ -> nvic@62" in x for x in lines)
    assert any("HomeX -> gpioPortC@6" in x for x in lines)
    assert any("HomeY -> gpioPortC@7" in x for x in lines)
    assert any("Mark -> gpioPortC@8" in x for x in lines)
    assert any("gpioPortD: { 0 -> plant@0; 1 -> plant@1; 2 -> plant@2; "
               "3 -> plant@3; 4 -> plant@4; 5 -> plant@5 }" in x for x in lines)
    # D4: the banks the board has not are taken away right after the platform loads
    load = next(i for i, x in enumerate(lines) if x.startswith("machine LoadPlatformDescription @"))
    unreg = {x: i for i, x in enumerate(lines) if x.startswith("sysbus Unregister")}
    assert set(unreg) == {"sysbus Unregister sysbus.fsmcBank1",
                          "sysbus Unregister sysbus.rom1",
                          "sysbus Unregister sysbus.rom2"}
    assert all(i > load for i in unreg.values())
    elf = next(i for i, x in enumerate(lines) if x.startswith("sysbus LoadELF"))
    assert all(i < elf for i in unreg.values())
    assert any('sysbus.plant LogPath' in x and "stage.log" in x for x in lines)
    assert any('sysbus.plant Plan "/tmp/plan.txt"' in x for x in lines)
    assert any('emulation RunFor "00:00:41.000000"' in x for x in lines)
    assert lines[-1] == "quit"
    assert 'emulation SetGlobalQuantum "00:00:00.000020"' in lines
    # the timers count at the board's clocks, not at the platform file's 10 MHz
    assert "sysbus.timer2 Frequency 84000000" in lines
    assert "sysbus.timer1 Frequency 168000000" in lines
    assert sum(x.startswith("sysbus.timer") for x in lines) == 14


def test_the_staged_script_is_unchanged_and_the_grader_only_adds_its_include_and_marker(tmp_path):
    """The script of a staged run stays byte for byte the same; grade.py only names its own path
    and puts labkit's end marker before quit."""
    import grade

    (tmp_path / "plan.txt").write_text("SSPLAN 1\nlevel 1\nseed 1\nEND\n")
    own = gen_resc.script(elf=Path("/tmp/z.elf"), plan=tmp_path / "plan.txt", out=tmp_path)
    assert "LABKIT-END" not in own and own.endswith("\nsysbus.plant Finish\nquit\n")
    flown = grade.write_script(Path("/tmp/z.elf"), tmp_path / "plan.txt", tmp_path, 1).read_text()
    rows, base = flown.splitlines(), own.splitlines()
    assert rows[0] == f"include @{grade.HARNESS / 'renode/StagePlant.cs'}"
    assert rows[0] == base[0]
    # gen_resc's RunFor line becomes the paced slices with busy shares (ss10)
    assert sum("emulation RunFor" in r for r in rows) == grade.MARK_SLICES
    assert sum("LABKIT-AT " in r for r in rows) == grade.MARK_SLICES - 1
    plain = [r for r in rows if "LABKIT-AT " not in r and "emulation RunFor" not in r]
    plain_base = [r for r in base if "emulation RunFor" not in r]
    assert plain[1:-3] == plain_base[1:-1]
    assert rows[-1] == base[-1] == "quit"
    assert rows[-2].startswith('echo "LABKIT-END ')
