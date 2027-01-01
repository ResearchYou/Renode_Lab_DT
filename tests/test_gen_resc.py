"""gen_resc writes the expected machines, wiring, clocks, hub and end marker."""
from pathlib import Path

import pytest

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
    for i in range(20):
        at = 11_000_000 + i * 150_000
        assert f"edge {at} 1\n" in plan and f"edge {at + 120_000} 0\n" in plan
    assert plan.count("fault_assert ") == 20
    assert plan.count("fault_clear ") == 20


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


# ------------------------------------------------------------ the scenario run from a plan
import corridor  # noqa: E402


def _plan_text(tmp_path, level):
    corridor.write_plan(tmp_path / "plan", 4, level)
    return gen_resc.write_from_plan(plan=tmp_path / "plan", elf_ctl=tmp_path / "c.elf",
                                    out=tmp_path / "out").read_text()


@pytest.mark.parametrize("level,run_for", [(2, "00:01:05"), (3, "00:01:30")])
def test_plan_run_level_2_clocks_quantum_centre_config_and_finish(tmp_path, level, run_for):
    text = _plan_text(tmp_path, level)
    d = corridor.draw(4, level)
    assert [x.split('"')[1] for x in text.splitlines() if x.startswith("mach create")] == ["c0", "c1", "c2", "c3"]
    assert 'emulation SetGlobalQuantum "00:00:00.000400"' in text
    assert "emulation SetGlobalSerialExecution true" in text
    for i, node in enumerate(d["nodes"]):
        assert f"sysbus.nvic Frequency {corridor.nvic_hz(node['clock_ppm'])}" in text
        assert f'GetSymbolAddress "uv_cfg_width_mm"` {node["width_mm"]}' in text
    assert text.index('mach create "c3"') < text.index("Miscellaneous.CentreModel @")
    slices = [line.split('"')[1] for line in text.splitlines() if line.startswith("emulation RunFor")]
    h, m, s = map(int, run_for.split(":"))
    assert sum(float(x.split(":")[1]) * 60 + float(x.split(":")[2]) for x in slices) == h * 3600 + m * 60 + s
    assert text.rindex("emulation RunFor") < text.index("sysbus.sh0 Finish")
    assert text.index("sysbus.centre_model Finish") < text.index("LABKIT-END")


def test_plan_run_level_1_has_no_centre_and_marks_the_bus_log(tmp_path):
    text = _plan_text(tmp_path, 1)
    assert "CentreModel" not in text and "centre_model" not in text
    hooks = [x for x in text.splitlines() if x.startswith("sysbus SetHookBeforePeripheralWrite sysbus.nvic")]
    assert len(hooks) == 4 and all(f"tick{i}.log" in hooks[i] and hooks[i].endswith("<0x10 0x10>") for i in range(4))
    assert text.index(hooks[0]) < text.index("emulation RunFor")
    assert "60000000 END" in text and "bus.log" in text


@pytest.mark.parametrize("level", [1, 2, 3])
def test_the_run_is_ten_slices_that_count_every_controllers_instructions(tmp_path, level):
    rows = _plan_text(tmp_path, level).splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert len(runs) == 10 and len(marks) == 9
    assert all(rows[i + 1] == mark for i, mark in zip(runs, marks))
    assert all(f"=='c{i}'" in mark for mark in marks for i in range(4)), marks[0]


@pytest.mark.parametrize("level", [1, 2, 3])
def test_no_machine_keeps_memory_the_board_does_not_have(tmp_path, level):
    machines = _plan_text(tmp_path, level).split("mach create ")[1:]
    assert len(machines) == 4
    for text in machines:
        for name in ("fsmcBank1", "rom1", "rom2"):
            assert text.count(f"sysbus Unregister sysbus.{name}\n") == 1
            assert text.index("stm32f4_discovery-kit.repl") < text.index(f"sysbus.{name}") < text.index("LoadELF")


def test_base_plan_goes_into_the_configuration_block_only_on_request(tmp_path):
    base = corridor.draw(4)["base"]
    assert "uv_cfg_cycle_ms" not in _plan_text(tmp_path, 1)
    text = gen_resc.write_from_plan(plan=tmp_path / "plan", elf_ctl=tmp_path / "c.elf",
                                    out=tmp_path / "tree", base_plan=True).read_text()
    assert f'GetSymbolAddress "uv_cfg_cycle_ms"` {base["cycle"]}' in text
    assert f'GetSymbolAddress "uv_cfg_main_ms"` {base["main"]}' in text
    assert f'GetSymbolAddress "uv_cfg_cross_ms"` {base["cross"]}' in text
    assert base["cross"] == base["cycle"] - base["main"] - 800
    assert text.count("button -> gpioPortC@8; fault -> gpioPortC@9;") == 4
    for i, offset in enumerate(base["offsets"]):
        assert text.count(f'GetSymbolAddress "uv_cfg_offset{i}_ms"` {offset}\n') == 4


@pytest.mark.parametrize("damage", [lambda t: t[:-4], lambda t: t.replace("width_mm 2", "width 2"),
                                    lambda t: t.replace("main_ms ", "main ")])
def test_an_unreadable_run_plan_is_an_error(tmp_path, damage):
    corridor.write_plan(tmp_path, 4, 1)
    path = tmp_path / "run.plan"
    path.write_text(damage(path.read_text()))
    with pytest.raises(ValueError):
        gen_resc.read_run_plan(path)


@pytest.mark.parametrize("level", [1, 2, 3])
def test_a_reset_restarts_every_controller_from_flash_and_keeps_the_ram(tmp_path, level):
    rows = _plan_text(tmp_path, level).splitlines()
    resets = [row for row in rows if row.startswith("macro reset")]
    assert resets == ['macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"'] * 4
    loads = [i for i, row in enumerate(rows) if row.startswith("sysbus LoadELF")]
    assert len(loads) == 4 and all(rows[i + 1] == resets[0] for i in loads)
