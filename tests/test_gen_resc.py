"""The Renode script: ten whole-quantum slices with busy marks, the banks the board lacks removed,
the end marker from labkit.resc, and the run still ends at the plan's end plus 10 ms."""
from pathlib import Path

import pytest

import bus
import gen_resc


def script_for(tmp_path, level):
    plan = bus.draw(level, 1)
    import gen_plan
    gen_plan.main(["--level", str(level), "--seed", "1", "--out", str(tmp_path / "p")])
    out = tmp_path / "out"
    out.mkdir()
    return gen_resc.script(elf=tmp_path / "fw.elf", plan=tmp_path / "p.txt", out=out), plan


@pytest.mark.parametrize("level", [1, 2])
def test_the_run_is_ten_quanta_slices_that_count_n0_instructions(tmp_path, level):
    text, plan = script_for(tmp_path, level)
    rows = text.splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert gen_resc.MARKS == 10 and len(runs) == 10 and len(marks) == 9
    assert all(rows[i + 1] == mark for i, mark in zip(runs, marks))
    assert all("=='n0'" in mark and "busy=" in mark for mark in marks)
    quantum = 100
    got = []
    for i in runs:
        h, m, s = rows[i].split('"')[1].split(":")
        got.append(round((int(h) * 3600 + int(m) * 60 + float(s)) * 1_000_000))
    assert sum(got) == plan["end"] + 10_000
    assert all(x % quantum == 0 for x in got)
    assert sum(got[:5]) * 2 == sum(got)


@pytest.mark.parametrize("level", [1, 2])
def test_the_banks_the_board_lacks_are_removed_before_the_elf_is_loaded(tmp_path, level):
    text, _ = script_for(tmp_path, level)
    rows = text.splitlines()
    platform = next(i for i, row in enumerate(rows) if row.startswith("machine LoadPlatformDescription"))
    elf = next(i for i, row in enumerate(rows) if row.startswith("sysbus LoadELF"))
    for bank in ("fsmcBank1", "rom1", "rom2"):
        line = f"sysbus Unregister sysbus.{bank}"
        assert rows.count(line) == 1 and platform < rows.index(line) < elf


@pytest.mark.parametrize("level", [1, 2])
def test_the_end_marker_is_written_right_before_quit(tmp_path, level):
    text, plan = script_for(tmp_path, level)
    rows = text.splitlines()
    ends = [i for i, row in enumerate(rows) if "LABKIT-END " in row]
    assert len(ends) == 2 and rows[-1] == "quit"
    assert max(ends) < rows.index("quit")
    assert f"t={plan['end'] / 1_000_000:.6f}" in text
    assert rows.index("sysbus.bus Finish") < min(ends)


@pytest.mark.parametrize("level", [1, 2])
def test_a_reset_restarts_from_flash_and_leaves_the_ram_alone(tmp_path, level):
    text, _ = script_for(tmp_path, level)
    rows = text.splitlines()
    resets = [row for row in rows if row.startswith("macro reset")]
    assert resets == ['macro reset "sysbus.cpu VectorTableOffset 0x08000000; sysbus.nvic Frequency 168000000"']
    assert "LoadELF" not in resets[0]
    assert rows.index(resets[0]) < next(i for i, row in enumerate(rows) if row.startswith("emulation RunFor"))
