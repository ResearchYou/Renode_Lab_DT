"""The Renode script: ten whole-quantum slices with busy marks, the banks the board lacks removed,
the end marker from labkit.resc, and the run still ends at the plan's end plus 10 ms."""
import re
from pathlib import Path

import pytest

import gen_plan
import gen_resc


def script_for(tmp_path, level):
    plan = tmp_path / f"l{level}s1"
    gen_plan.write(level, 1, plan)
    plan = plan.with_suffix(".txt")
    out = tmp_path / "out"
    out.mkdir()
    return gen_resc.script(elf=tmp_path / "fw.elf", plan=plan, out=out), plan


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
    assert sum(got) == gen_resc.end_us(plan) + 10_000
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
    assert f"t={gen_resc.end_us(plan) / 1_000_000:.6f}" in text
    assert rows.index("sysbus.plant Finish") < min(ends)
