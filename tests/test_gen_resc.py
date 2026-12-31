"""gen_resc.py: which symbol is taken from the ELF, and how a wrong map is refused."""
import sys
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))

import gen_resc  # noqa: E402

GOOD = {"ps_scratch": 0x20000200, "ps_neighbour": 0x20000300, "ps_far": 0x20000C00, "ps_below": 0x20001000,
        "ps_plugin_stack": 0x20001400, "ps_plugin_run": 0x08000101, "k_sys_fatal_error_handler": 0x08000201,
        "_kernel": 0x20002000, "z_user_stacks_start": 0x20001000, "z_user_stacks_end": 0x20001C00}


class Symbol(dict):
    pass


def symbol(value, bind="STB_GLOBAL", size=1024):
    return Symbol(st_value=value, st_size=size, st_info={"type": "STT_OBJECT", "bind": bind})


def fake_elf(monkeypatch, tmp_path, extra):
    """elftools is not on every machine: a table with the same two calls."""
    table = {name: [symbol(value)] for name, value in GOOD.items()}
    for name, more in extra.items():
        table[name] = more

    class Table:
        def get_symbol_by_name(self, name):
            return table.get(name) or None

    class ELFFile:
        def __init__(self, _handle):
            pass

        def get_section_by_name(self, name):
            assert name == ".symtab"
            return Table()

    module = types.ModuleType("elftools.elf.elffile")
    module.ELFFile = ELFFile
    for name, mod in (("elftools", types.ModuleType("elftools")), ("elftools.elf", types.ModuleType("elftools.elf")),
                      ("elftools.elf.elffile", module)):
        monkeypatch.setitem(sys.modules, name, mod)
    elf = tmp_path / "zephyr.elf"
    elf.write_bytes(b"\x7fELF")
    return elf


def test_a_static_of_the_same_name_changes_nothing(tmp_path, monkeypatch):
    mine = symbol(0x20009999, bind="STB_LOCAL", size=4)
    real = symbol(GOOD["ps_far"], size=4)
    elf = fake_elf(monkeypatch, tmp_path, {"ps_far": [mine, real], "ps_below": [symbol(GOOD["ps_below"]), mine]})
    found = gen_resc.elf_symbols(elf)
    assert found["ps_far"] == (GOOD["ps_far"], 4) and found["ps_below"] == (GOOD["ps_below"], 1024)


def test_only_a_static_is_not_enough(tmp_path, monkeypatch):
    elf = fake_elf(monkeypatch, tmp_path, {"ps_far": [symbol(4, bind="STB_LOCAL")]})
    with pytest.raises(gen_resc.MapError, match="symbol ps_far: 0 found"):
        gen_resc.elf_symbols(elf)


def test_a_wrong_map_is_a_map_error_and_main_exits_1(tmp_path, monkeypatch):
    elf = fake_elf(monkeypatch, tmp_path, {"ps_below": [symbol(0x20000800)]})
    with pytest.raises(gen_resc.MapError, match="guard block ends at the stack object"):
        gen_resc.addresses(gen_resc.elf_symbols(elf), 8)
    header = tmp_path / "include/generated/zephyr"
    header.mkdir(parents=True)
    (header / "offsets.h").write_text("#define ___cpu_t_current_OFFSET 0x8\n")
    (tmp_path / "plan.txt").write_text("end 100\n")
    with pytest.raises(SystemExit) as stop:
        gen_resc.main(["--elf", str(elf), "--plan", str(tmp_path / "plan.txt"), "--out", str(tmp_path / "out")])
    assert "memory map: not true" in str(stop.value.code)  # a text: the process exits 1


def test_the_machine_keeps_no_memory_the_board_does_not_have(tmp_path, monkeypatch):
    monkeypatch.setattr(gen_resc, "end_us", lambda plan: 1_000_000)
    syms = {key: 0x20000000 for key in ("scratch", "neigh", "far", "below", "run", "fault", "current")}
    text = gen_resc.script(elf=tmp_path / "a.elf", plan=tmp_path / "plan", out=tmp_path, syms=syms, watch=True)
    for name in ("fsmcBank1", "rom1", "rom2"):
        assert text.count(f"sysbus Unregister sysbus.{name}\n") == 1
        assert text.index("stm32f4_discovery-kit.repl") < text.index(f"sysbus.{name}") < text.index("LoadELF")


def test_the_run_is_ten_slices_that_count_the_only_machines_instructions(tmp_path, monkeypatch):
    monkeypatch.setattr(gen_resc, "end_us", lambda plan: 6_300_000)
    syms = {key: 0x20000000 for key in ("scratch", "neigh", "far", "below", "run", "fault", "current")}
    rows = gen_resc.script(elf=tmp_path / "a.elf", plan=tmp_path / "plan", out=tmp_path,
                           syms=syms, watch=True).splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert len(runs) == 10 and len(marks) == 9
    assert all(rows[i + 1] == mark for i, mark in zip(runs, marks))
    assert all("=='n0'" in mark for mark in marks), marks[0]
    assert "busy=" in marks[0]
