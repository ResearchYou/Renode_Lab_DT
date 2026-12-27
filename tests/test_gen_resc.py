"""gen_resc writes the expected machines, wiring, clocks, hub and end marker."""
from pathlib import Path

import gen_resc


def test_one_mode_has_one_machine_head_wiring_and_events(tmp_path):
    resc = gen_resc.write(mode="one", out=tmp_path, seconds=16.0, elf_one=Path("/tmp/one.elf"))
    text = resc.read_text()
    assert text.count('mach create "') == 1
    assert "Miscellaneous.SignalHead @ sysbus 0x50000000" in text
    assert "button -> gpioPortC@0" in text and "strap1 -> gpioPortC@3" in text
    assert "gpioPortB: { 0 -> sh0@0;" in text
    assert "emulation SetGlobalSerialExecution true" in text
    assert 'emulation SetGlobalQuantum "00:00:00.000100"' in text
    assert 'emulation RunFor "00:00:16.000000"' in text
    assert 'echo "LABKIT-END ' in text and text.rstrip().endswith("quit")
    plan = (tmp_path / "plan0.txt").read_text()
    assert "strap 3" in plan
    assert plan.count("btn_press_us") == 20
    assert plan.count("fault_assert_us") == 20
    assert plan.count("fault_clear_us") == 20


def test_five_mode_has_four_controllers_one_centre_and_clocks(tmp_path):
    resc = gen_resc.write(mode="five", out=tmp_path, seconds=90.0,
                          elf_ctl=Path("/tmp/ctl.elf"), elf_centre=Path("/tmp/centre.elf"))
    text = resc.read_text()
    assert text.count('mach create "') == 5
    assert text.count("Miscellaneous.SignalHead @") == 4
    assert text.count("CreateFileBackend") >= 10
    assert 'emulation CreateUARTHub "rs485"' in text
    assert text.count("connector Connect sysbus.usart3 rs485") == 5
    assert "sysbus.nvic Frequency 168030240" in text  # +180 ppm
    assert 'emulation RunFor "00:01:30.000000"' in text
    for i in range(4):
        assert f"strap {i}" in (tmp_path / f"plan{i}.txt").read_text()


def test_wiring_variants_b_and_c_and_logger(tmp_path):
    for w in ("A", "B", "C"):
        p = gen_resc.write(mode="one", out=tmp_path / w, seconds=1.0,
                           elf_one=Path("/tmp/one.elf"), wiring=w)
        assert "Miscellaneous.SignalHead" in p.read_text()
    p = gen_resc.write(mode="five", out=tmp_path / "hub", seconds=1.0,
                       elf_ctl=Path("/tmp/ctl.elf"), elf_centre=Path("/tmp/centre.elf"),
                       hub="logger")
    text = p.read_text()
    assert "BusLogger.cs" in text and "sysbus.buslog LogPath" in text
    assert "connector Connect sysbus.buslog rs485" in text


def test_five_csharp_has_four_controllers_and_centre_model(tmp_path):
    p = gen_resc.write(mode="five_csharp", out=tmp_path, seconds=90.0,
                       elf_ctl=Path("/tmp/ctl.elf"))
    text = p.read_text()
    assert text.count('mach create "') == 4
    assert "CentreModel.cs" in text and "Miscellaneous.CentreModel @" in text
    assert "sysbus.centre_model Start 1" in text
    assert "connector Connect sysbus.centre_model rs485" in text
    assert 'emulation RunFor "00:01:30.000000"' in text

def test_quantum_option_sets_grid(tmp_path):
    for us, text in ((100, "00:00:00.000100"), (1000, "00:00:00.001000"),
                     (5000, "00:00:00.005000")):
        p = gen_resc.write(mode="five_csharp", out=tmp_path / str(us), seconds=60.0,
                           elf_ctl=Path("/tmp/ctl.elf"), quantum_us=us)
        assert f'emulation SetGlobalQuantum "{text}"' in p.read_text()


def test_variant_switches_reorder_and_drop_emulation_settings(tmp_path):
    base = gen_resc.write(mode="five_csharp", out=tmp_path / "a", seconds=1.0,
                          elf_ctl=tmp_path / "c.elf").read_text()
    var = gen_resc.write(mode="five_csharp", out=tmp_path / "b", seconds=1.0,
                         elf_ctl=tmp_path / "c.elf", serial=False, advance=False,
                         reverse=True, idle_last=True).read_text()
    assert "SetGlobalSerialExecution" in base and "SetGlobalAdvanceImmediately" in base
    assert "SetGlobalSerialExecution" not in var and "SetGlobalAdvanceImmediately" not in var
    assert var.index('mach create "c3"') < var.index('mach create "c0"') < var.index('mach create "idle"')
    assert "IsHalted true" in var and "IsHalted" not in base


def test_late_settings_move_quantum_and_serial_after_the_machines(tmp_path):
    text = gen_resc.write(mode="five_csharp", out=tmp_path, seconds=1.0,
                          elf_ctl=tmp_path / "c.elf", late_settings=True).read_text()
    for setting in ("emulation SetGlobalSerialExecution", "emulation SetGlobalQuantum"):
        assert text.count(setting) == 1
        assert text.rindex('mach create') < text.index(setting) < text.index("emulation RunFor")
