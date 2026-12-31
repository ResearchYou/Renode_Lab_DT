"""gen_resc.py: script lines, clock drift as a frequency and the n7 table (task qn-02).

    python3 -m pytest -q tools/tests
"""

from __future__ import annotations

import importlib.util
import struct
import sys
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "gen_resc.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("gen_resc", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["gen_resc"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


GR = _load()


def test_drift_is_a_frequency_in_hz() -> None:
    assert GR.clock_hz(0) == 168_000_000
    assert GR.clock_hz(400) == 168_067_200
    assert GR.clock_hz(-90) == 167_984_880
    assert GR.DRIFT_PPM == {0: 30, 1: -40, 2: 400, 3: 25, 4: -90, 5: 10, 6: -15, 7: 0}
    assert GR.BOOT_OFFSET_MS[2] == 1200


def test_table_words_and_bytes() -> None:
    flags = GR.N7_FLAG_VALID | GR.N7_FLAG_F4 | GR.N7_FLAG_F5
    words = GR.n7_table_words(20000, 20000, flags, 5000)
    assert words == [20000, 20000, flags, 5000, 0]
    data = GR.n7_table_bytes(20000, 20000, True, False, 0)
    assert struct.unpack("<5I", data) == (20000, 20000, GR.N7_FLAG_VALID | GR.N7_FLAG_F4, 0, 0)


def test_role_word_layout() -> None:
    # bits 0..7 role, bits 8..15 station id (test station), bits 16..31 table magic
    n7 = GR.role_word(GR.ROLE_N7, True)
    assert n7 & 0xFF == 7
    assert (n7 >> 16) & 0xFFFF == GR.ROLE_MAGIC
    st = GR.role_word(0, True, 2)
    assert (st >> 16) & 0xFFFF == GR.ROLE_MAGIC
    assert (st >> 8) & 0xFF == 2 and st & 0xFF == 0
    plain = GR.role_word(3, False)
    assert plain == 3


def test_script_has_serial_execution_and_hub(tmp_path: Path) -> None:
    elf = tmp_path / "x.elf"
    elf.write_bytes(b"\x7fELF")
    machines = GR.build_machines(
        n7=elf, stations=[2, 4], test_stations={2, 4}, teststation=elf, station_elf=None,
        centre=None, resd_dir=None)
    table = tmp_path / "n7_table.bin"
    table.write_bytes(GR.n7_table_bytes(20000, 20000, True, True, 5000))
    text = GR.build_script(machines, out_dir=tmp_path, n7_table=table, seconds=40).text()
    assert "emulation SetGlobalSerialExecution true" in text
    assert 'emulation CreateUARTHub "radio"' in text
    assert "cpu IsHalted true" in text
    assert f"sysbus.nvic Frequency {GR.clock_hz(400)}" in text
    assert f"sysbus.nvic Frequency {GR.clock_hz(-90)}" in text
    assert f"sysbus.nvic Frequency {GR.clock_hz(0)}" in text
    # no counter of true time is left on any machine
    for name in ("timer1", "timer2", "timer14", "rtc", "iwdg"):
        assert text.count(f"sysbus Unregister sysbus.{name}\n") == text.count("mach create")
    # nor memory the board does not have: the FSMC bank at 0x60000000 and the two ROM banks
    assert GR.MISSING_MEMORY == ("fsmcBank1", "rom1", "rom2")
    for name in GR.MISSING_MEMORY:
        assert text.count(f"sysbus Unregister sysbus.{name}\n") == text.count("mach create")
    assert text.count(f"sysbus LoadBinary @{table.resolve()} 0x{GR.N7_TABLE_ADDR:08X}") == 3
    assert text.count("sysbus.usart2 CreateFileBackend @") == 3
    assert text.count("connector Connect sysbus.usart3 radio") == 3
    # one record of each station's own transmitter, none of n7's
    assert [ln.split("/")[-1] for ln in text.splitlines()
            if ln.startswith("sysbus.usart3 CreateFileBackend @")] == ["n2.radio true",
                                                                      "n4.radio true"]
    assert text.count("cpu IsHalted true") == 2  # S4 (250 ms) and S2 (1200 ms)
    assert text.count("cpu IsHalted false") == 2


def test_accel_only_for_stations_with_resd(tmp_path: Path) -> None:
    elf = tmp_path / "x.elf"
    elf.write_bytes(b"\x7fELF")
    resd_dir = tmp_path / "run"
    resd_dir.mkdir()
    machines = GR.build_machines(
        n7=elf, stations=[1, 2], test_stations=set(), teststation=None, station_elf=elf,
        centre=None, resd_dir=resd_dir)
    table = tmp_path / "n7_table.bin"
    table.write_bytes(GR.n7_table_bytes(0, 0, False, False, 0))
    text = GR.build_script(machines, out_dir=tmp_path, n7_table=table, seconds=10).text()
    assert text.count("Miscellaneous.QnAccel") == 2
    assert f"sysbus.acc Path @{(resd_dir / 'S1.resd').resolve()}" in text
    assert f"sysbus.acc Path @{(resd_dir / 'S2.resd').resolve()}" in text
    assert "include @" in text and "QnAccel.cs" in text


def test_no_teststation_uses_station_elf(tmp_path: Path) -> None:
    elf = tmp_path / "x.elf"
    elf.write_bytes(b"\x7fELF")
    centre = tmp_path / "c.elf"
    centre.write_bytes(b"\x7fELF")
    machines = GR.build_machines(
        n7=elf, stations=[0, 1], test_stations=set(), teststation=None, station_elf=elf,
        centre=centre, resd_dir=None)
    names = [m.name for m in machines]
    assert names == ["n7", "n0", "n1"]
    assert machines[1].elf == centre and machines[1].role == 0
    assert machines[2].elf == elf and machines[2].role == 1


def test_table_carries_f6_and_the_length_of_the_beacon_gap() -> None:
    data = GR.n7_table_bytes(20000, 15200, True, True, 0, f6=True, f5_skips=40)
    assert int.from_bytes(data[8:12], "little") == 0x80000000 | 0x07 | 40 << 8
    assert int.from_bytes(GR.n7_table_bytes(0, 0, False, True, 0)[8:12], "little") == 0x80000002


def test_sensor_stream_starts_at_the_first_sample_time(tmp_path: Path) -> None:
    """Sample 0 is stamped CTRL + 10 ms: it must be the ground motion of that time."""
    elf = tmp_path / "a.elf"
    elf.write_bytes(b"\x7fELF")
    for k in range(1, 7):
        (tmp_path / f"S{k}.resd").write_bytes(b"")
    machines = GR.build_machines(n7=elf, stations=[1, 2, 3], test_stations=set(),
                                 teststation=None, station_elf=elf, centre=None,
                                 resd_dir=tmp_path)
    path = GR.build_script(machines, out_dir=tmp_path, n7_table=tmp_path / "t.bin",
                           seconds=45).write(tmp_path / "x.resc")
    skips = [ln for ln in path.read_text().splitlines() if "acc Skip" in ln]
    assert skips == ['sysbus.acc Skip "11"', 'sysbus.acc Skip "121"', 'sysbus.acc Skip "6"']


def test_n7s_table_carries_f7() -> None:
    word = int.from_bytes(GR.n7_table_bytes(20000, 15200, True, True, 0, f6=True, f5_skips=40,
                                                  f7_cut=4, f7_nacks=3)[8:12], "little")
    assert word == 0x80000000 | 0xF | 40 << 8 | 4 << 16 | 3 << 20
    for bad in ({"f7_cut": 16}, {"f7_cut": 2, "f7_nacks": 4}):
        with pytest.raises(ValueError):
            GR.n7_table_bytes(0, 0, False, False, 0, **bad)
    off = GR.n7_table_bytes(20000, 15200, True, True, 0, f6=True, f5_skips=40)
    assert int.from_bytes(off[8:12], "little") == 0x80000000 | 0x7 | 40 << 8


def test_the_drift_of_a_run_is_that_of_its_truth_file(tmp_path: Path) -> None:
    truth = tmp_path / "truth.json"
    truth.write_text('{"stations": {"S2": {"drift_ppm": -123}, "S4": {"drift_ppm": 456}}}')
    assert GR.drift_from_truth(truth) == {2: -123, 4: 456}
    elf = tmp_path / "x.elf"
    elf.write_bytes(b"\x7fELF")
    machines = GR.build_machines(
        n7=elf, stations=[2, 4], test_stations=set(), teststation=None, station_elf=elf,
        centre=None, resd_dir=None, drift=GR.drift_from_truth(truth))
    assert [m.drift_ppm for m in machines] == [0, -123, 456]
    assert GR.drift_from_truth(None) == {}


def test_the_lost_acks_of_a_run_go_into_the_table(tmp_path: Path) -> None:
    truth = tmp_path / "truth.json"
    truth.write_text('{"pick_nacks": {"S1": 2, "S3": 3, "S4": 1}}')
    assert GR.nacks_from_truth(truth) == {1: 2, 3: 3, 4: 1}
    data = GR.n7_table_bytes(0, 0, True, True, 0, f6=True, nacks=GR.nacks_from_truth(truth))
    assert struct.unpack("<5I", data)[4] == 2 << 2 | 3 << 6 | 1 << 8
    truth.write_text('{"pick_nacks": {"S1": 3, "S3": 2}, "f7_cut": 2}')
    assert GR.nacks_from_truth(truth) == {3: 2}  # S1 of level 2 is F7's
