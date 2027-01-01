"""The trusted nodes read their plan from a binary page: one build serves every seed, and a node that
does not like its page stops."""

import struct
from pathlib import Path

import pytest

import gen_resc
import plan_page
from cs_plan import draw
from hostnode import build_node, run_node, run_page


@pytest.mark.parametrize("node", ["bus", "radio"])
def test_one_build_of_a_node_serves_every_seed(node, tmp_path):
    exe = build_node(node, tmp_path)
    for seed in (1, 6):
        log = run_node(node, draw(seed, 2), [], tmp_path)
        assert f"BOOT node={node} seed={seed} level=2" in log[0]
    assert build_node(node, tmp_path) == exe
    assert [p.name for p in tmp_path.glob("*.exe")] == [exe.name]


def spoiled(page, at):
    return page[:at] + bytes([page[at] ^ 1]) + page[at + 1:]


@pytest.mark.parametrize("node, page", [("bus", plan_page.bus_page), ("radio", plan_page.radio_page)])
@pytest.mark.parametrize("what", ["magic", "version", "node", "length", "crc", "payload", "zeros", "other"])
def test_a_node_that_does_not_like_its_page_prints_planerr_and_stops(node, page, what, tmp_path):
    good = page(draw(1, 2))
    offset = {"magic": 0, "version": 4, "node": 8, "length": 12, "crc": 16, "payload": 24}
    other = plan_page.radio_page if node == "bus" else plan_page.bus_page
    bad = bytes(len(good)) if what == "zeros" else other(draw(1, 2)) if what == "other" else \
        spoiled(good, offset[what])
    assert run_page(node, bad, [], tmp_path) == [f"10 PLANERR node={node}"]


def test_the_pages_have_the_size_of_the_structs():
    plan = draw(1, 2)
    head = struct.calcsize("<5I")
    assert len(plan_page.bus_page(plan)) == head + 20 * 4
    assert len(plan_page.radio_page(plan)) == head + 4 * 4 + plan_page.CMD_MAX * 48


def _script(tmp_path, level):
    plan = draw(1, level)
    work = tmp_path / "work"
    work.mkdir()
    pages = gen_resc.write_pages(plan, work)
    text = gen_resc.build_script(plan, Path("bus.elf"), Path("radio.elf"), Path("obc.elf"), work,
                                 Path("board.repl"), Path("model.cs"), pages)
    return text, work, plan

def test_the_script_loads_a_page_into_bus_and_radio_only(tmp_path):
    """The computer's machine gets its configuration page and nothing of the plan."""
    plan = draw(1, 2)
    pages = gen_resc.write_pages(plan, tmp_path)
    text = gen_resc.build_script(plan, Path("bus.elf"), Path("radio.elf"), Path("obc.elf"), tmp_path,
                                 Path("board.repl"), Path("model.cs"), pages)
    machines = dict(zip(("bus", "radio", "obc"), text.split("mach create ")[1:]))
    for node in ("bus", "radio"):
        load = f"sysbus LoadBinary @{pages[node]} 0x60000000"
        assert machines[node].count(load) == 1 and "0x6000" not in machines[node].replace(load, "")
        assert pages[node].read_bytes() == getattr(plan_page, f"{node}_page")(plan)
    assert "plan_" not in machines["obc"] and "sysbus WriteDoubleWord 0x60000000 0x31435343" in machines["obc"]
    assert "emulation RunFor" in text and text.index("plan_bus.bin") < text.index("emulation RunFor")
    cfg = {}
    exec(gen_resc.hook_config(tmp_path, plan), cfg)
    assert cfg["FLIPS"] == {f["cut"]: (f["which"], f["bit"]) for f in plan.flips}
    assert cfg["COPIES"] == {"A": 0x60000040, "B": 0x60000060}


def test_the_script_fills_the_upper_half_of_sram(tmp_path):
    """Kit 1.8.0's ram_fill covers all 256 KiB of Renode's F4 SRAM, not only the F407's 128 KiB."""
    plan = draw(1, 1)
    pages = gen_resc.write_pages(plan, tmp_path)
    text = gen_resc.build_script(plan, Path("bus.elf"), Path("radio.elf"), Path("obc.elf"), tmp_path,
                                 Path("board.repl"), Path("model.cs"), pages)
    fill = tmp_path / "ram_20000000.bin"
    assert fill.is_file()
    data = fill.read_bytes()
    assert len(data) == 256 * 1024
    assert data == b"\xa5" * (256 * 1024)
    load = f"sysbus LoadBinary @{fill} 0x20000000"
    assert text.count(load) == 3
    assert text.count("sysbus Unregister sysbus.rom1") == 3
    assert text.count("sysbus Unregister sysbus.rom2") == 3
    assert "sysbus Unregister sysbus.fsmcBank1" not in text  # the OBC, bus and radio use it as MRAM

def test_the_reset_macro_starts_from_flash_and_keeps_the_ram_clear(tmp_path):
    """The macro follows LoadELF, sets the vector table and the NVIC, the CAN controller and the
    two RAM fills: a reset or a level 2 power cut clears RAM as commit 2ac7fe43 requires."""
    text, work, plans = _script(tmp_path, 2)
    fill = work / "ram_20000000.bin"
    for name in ("bus", "radio", "obc"):
        block = text.split(f'mach create "{name}"')[1].split("emulation CreateCANHub")[0]
        line = next(x for x in block.splitlines() if x.startswith("macro reset "))
        assert line.startswith('macro reset "sysbus.cpu VectorTableOffset 0x08000000; '
                               'sysbus.nvic Frequency 168000000; ')
        assert "sysbus WriteDoubleWord 0x40006400 0x10000" in line
        assert f"sysbus LoadBinary @{fill} 0x20000000" in line
        assert "sysbus LoadBinary @" in line and "0x10000000" in line
        assert "sysbus LoadELF" not in line
        assert block.index("sysbus LoadELF") < block.index("macro reset ")
        assert block.index("macro reset ") < block.index("runMacro $reset")


@pytest.mark.parametrize("level", [1, 2])
def test_the_run_is_ten_whole_quanta_slices_that_count_only_the_obc(tmp_path, level):
    from cs_plan import draw
    text, _, _ = _script(tmp_path, level)
    seconds = draw(1, level).end_ms / 1000.0 + gen_resc.EXTRA_S
    rows = text.splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [i for i, row in enumerate(rows) if "LABKIT-AT " in row]
    assert len(runs) == gen_resc.MARKS == 10 and len(marks) == 9
    assert all(m == i + 1 for i, m in zip(runs, marks))
    slices = [row.split('"')[1] for row in rows if row.startswith("emulation RunFor")]
    micros = [round(sum(float(x) * m for x, m in zip(part.split(":")[1:], (60, 1))) * 1_000_000)
              for part in slices]
    assert sum(micros) == round(seconds * 1_000_000)
    assert all(part % round(gen_resc.QUANTUM_S * 1_000_000) == 0 for part in micros)
    marks_text = [rows[i] for i in marks]
    assert all(" busy=" in mark and "=='obc'" in mark for mark in marks_text)
    assert all("=='bus'" not in mark and "=='radio'" not in mark for mark in marks_text)
    end_i = next(i for i in range(runs[-1], len(rows)) if "LABKIT-END" in rows[i])
    assert rows[end_i + 1].startswith('echo "LABKIT-END ') and rows[end_i + 2] == "quit"
