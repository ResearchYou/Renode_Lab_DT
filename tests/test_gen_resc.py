"""gen_resc.py: the platform without the banks the board does not have, the paced run and the end marker."""
import re
from pathlib import Path

import pytest

import gen_resc


def script(tmp_path, level=1):
    plan = tmp_path / "plan.txt"
    texts = {1: "METERPLAN 1\nlevel 1\nperiod_ms 1200\nend_us 30000000\ncap 2000000\nhalt 1\nmarks 0\nEND\n",
             2: "METERPLAN 1\nlevel 2\nperiod_ms 1200\nend_us 30000000\ncap 2000000\nhalt 1\nmarks 0\nEND\n"}
    plan.write_text(texts[level], encoding="ascii")
    return gen_resc.script(elf=tmp_path / "fw.elf", plan=plan, out=tmp_path)


@pytest.mark.parametrize("level", [1, 2])
def test_the_banks_the_board_does_not_have_are_unregistered(tmp_path, level):
    text = script(tmp_path, level)
    assert all(f"sysbus Unregister sysbus.{name}" in text for name in ("fsmcBank1", "rom1", "rom2"))
    assert text.index("stm32f4_discovery-kit.repl") < text.index("sysbus Unregister sysbus.fsmcBank1")


@pytest.mark.parametrize("level", [1, 2])
def test_the_run_is_ten_slices_that_count_the_one_machine(tmp_path, level):
    rows = script(tmp_path, level).splitlines()
    runs = [i for i, row in enumerate(rows) if row.startswith("emulation RunFor")]
    marks = [row for row in rows if "LABKIT-AT " in row]
    assert len(runs) == 10 and len(marks) == 9
    assert all(rows[i + 1] == mark for i, mark in zip(runs, marks))
    assert all("busy=' + ' '.join(b)" in mark for mark in marks)
    assert all("x.ToString()=='meter'" in mark for mark in marks)
    slices = [line.split('"')[1] for line in rows if line.startswith("emulation RunFor")]
    total = sum(float(x.split(":")[2]) for x in slices)
    assert abs(total - 30.01) < 1e-9
    assert all(abs(float(x.split(":")[2]) * 10000 - round(float(x.split(":")[2]) * 10000)) < 1e-6 for x in slices)


@pytest.mark.parametrize("level", [1, 2])
def test_the_script_ends_with_the_kit_end_marker_and_quit(tmp_path, level):
    lines = script(tmp_path, level).splitlines()
    assert lines[-1] == "quit" and lines[-2].startswith('echo "LABKIT-END ')
    assert "LABKIT_END_FILE" in lines[-3] and re.search(r"t=(\d+\.\d+)", lines[-2])[1] == "30.000000"
    assert not any(line.startswith("emulation RunFor") for line in lines[-4:])
