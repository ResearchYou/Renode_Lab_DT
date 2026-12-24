"""Tests for the winter power-cut generator gen_resc_run.py (sp-06).

    python3 -m pytest -q trusted/tests/test_winter_tools.py
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))

_spec = importlib.util.spec_from_file_location("gen_resc_run", TOOLS / "gen_resc_run.py")
GEN: Any = importlib.util.module_from_spec(_spec)
assert _spec.loader is not None
sys.modules["gen_resc_run"] = GEN
_spec.loader.exec_module(GEN)

IMAGE_SIZE = 32768


def _script(tmp_path: Path) -> str:
    images = tmp_path / "img"
    images.mkdir()
    for name in GEN.IMAGES:
        (images / f"{name}.bin").write_bytes(b"\0" * 16)
    gw = tmp_path / "gw.elf"
    ts = tmp_path / "ts.elf"
    gw.write_bytes(b"")
    ts.write_bytes(b"")
    return GEN.build_script(gw, ts, images, tmp_path / "run", 3).text()


def test_cut_a_trigger_is_first_get_past_40_and_within_45_percent() -> None:
    assert GEN.IMAGE_SIZE == 32768
    assert GEN.cut_a_triggered(0, IMAGE_SIZE) is False
    assert GEN.cut_a_triggered(12992, IMAGE_SIZE) is False  # 39.65 %
    assert GEN.cut_a_triggered(13456, IMAGE_SIZE) is True   # 41.06 %
    assert GEN.cut_a_triggered(14384, IMAGE_SIZE) is True   # 43.90 %
    assert GEN.cut_a_triggered(14848, IMAGE_SIZE) is False  # 45.31 %


def test_plan_has_repeated_offers_for_resume() -> None:
    times = GEN.offer_times_ms(120.0)
    assert times[0] == 5000
    assert len(times) <= 31
    assert 41000 in times and 117000 in times
    assert all(b - a == 4000 for a, b in zip(times, times[1:]))


def test_generated_resc_has_three_stations_cuts_and_dump_commands(tmp_path: Path) -> None:
    script = _script(tmp_path)
    assert script.count('mach create "n') == 4  # n3 gateway + n0..n2
    assert 'connector Connect sysbus.usart3 radio' in script
    # cut conditions: st-A past 40 %, st-B at 40 s, st-C 2 ms after RESULT ok
    assert "CUT_A_FRACTION = 0.4" in script
    assert "CUT_B_US = 40000000" in script
    assert "CUT_C_DELAY_US = 2000" in script
    assert 'ftype == "RESULT"' in script and 'fields.get("st") == 3' in script
    assert 'ftype == "GET"' in script and 'fields.get("st") == 1' in script
    # resets are per station through machine Reset and keep flash
    assert "trial" in script and "durable-40" in script and "commit" in script
    assert 'monitor.Parse("machine Reset")' in script
    assert 'macro reset "sysbus LoadELF @' in script
    # the twelve dump blocks (4 per station) use monitor reads
    for addr in ("0x08004000", "0x08008000", "0x08020000", "0x08040000"):
        assert addr in script
    assert "sysbus.ReadBytes(addr, size)" in script
    assert 'FLASH st=' in script


def test_driver_slice_and_hook_only_generation(tmp_path: Path) -> None:
    images = tmp_path / "img"
    images.mkdir()
    for name in GEN.IMAGES:
        (images / f"{name}.bin").write_bytes(b"\0" * 16)
    gw = tmp_path / "gw.elf"
    ts = tmp_path / "ts.elf"
    gw.write_bytes(b"")
    ts.write_bytes(b"")
    sliced = GEN.build_script(gw, ts, images, tmp_path / "run5", 3, slice_ms=5.0).text()
    assert "STEP_US = 5000" in sliced
    assert 'python "winter_run()"' in sliced
    hooked = GEN.build_script(gw, ts, images, tmp_path / "runh", 3, hook_only=True).text()
    assert "HOOK_ONLY = True" in hooked
    assert 'AddLineHook "GW t=" "import sp_hook; sp_hook.hook_line(line)"' in hooked
    assert 'sp_hook.run(monitor' in hooked
    assert 'python "winter_run()"' not in hooked
    hook_py = (tmp_path / "runh" / "sp_hook.py").read_text()
    assert "def hook_line(line):" in hook_py
    assert 'MON.Parse("machine Reset")' in hook_py
