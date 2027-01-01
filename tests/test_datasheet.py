"""Every number the participant's datasheet states is the model's (trusted/tools/tm24.py)."""
from __future__ import annotations

import random
import re
from pathlib import Path

import tm24

ROOT = Path(__file__).resolve().parents[1]
TEXT = (ROOT / "ide" / "problem" / "DATASHEET.md").read_text()
FLAT = " ".join(TEXT.split())


def _one(pattern: str) -> str:
    found = re.findall(pattern, FLAT)
    assert found, pattern
    return found[0]


def _section(n: int) -> str:
    return TEXT.split(f"\n## {n}. ")[1].split("\n## ")[0]


def test_conversion_times_and_periods():
    rows = re.findall(r"^\| Conversion time at oversampling (\d+) \(code (\d)\) \| ([\d.]+) \|", TEXT, re.M)
    assert [(int(os), int(code), round(float(ms) * 1000)) for os, code, ms in rows] == [
        (os, code, us) for code, (os, us) in enumerate(zip(tm24.OS_VALUES, tm24.CONV_US))]
    period = float(_one(r"Continuous mode conversion period \| ([\d.]+) \|"))
    d = tm24.draw(1)
    chip = tm24.Chip(d, 2)
    chip.advance_to(tm24.BOOT_US + 300_000)
    chip.frame(chip.now, bytes([tm24.REG_CONTROL, (tm24.OS_CODE_L2 << 2) | 2]))
    start = chip.now
    levels = []
    for k in range(1, 4):
        chip.advance_to(start + tm24.L2_CONV_US + (k - 1) * int(period * 1000))
        levels.append(chip.frame(chip.now, bytes([0x80 | tm24.REG_FIFO_LEVEL, 0]))[1])
    assert levels == [1, 2, 3]


def test_reset_start_up_and_bus_limits():
    assert round(float(_one(r"Soft-reset quiet time[^|]*\| ([\d.]+) \|")) * 1000) == tm24.RESET_QUIET_US
    windows = [tm24.draw(seed)["ff_ms"] for seed in range(1, 4001)]
    assert int(_one(r"for up to (\d+) ms while the PROM is loaded")) == max(windows)
    assert int(_one(r"A frame is at most (\d+) bytes")) == tm24.MAX_FRAME_US
    assert int(_one(r"(\d+)-sample First In, First Out buffer")) == tm24.FIFO_CAP
    assert int(_one(r"watermark at (\d+) samples")) == tm24.WATERMARK
    assert int(_one(r"When FIFO_LEVEL reaches (\d+),")) == tm24.WATERMARK
    assert 1 + 6 * tm24.FIFO_CAP == tm24.MAX_FRAME_US
    assert int(_one(r"\| 0x00 \| CHIP_ID \| R \| (0x\w+)"), 16) == tm24.CHIP_ID
    assert int(_one(r"write (0x\w+) for a soft reset"), 16) == tm24.RESET_MAGIC
    for name, addr in (("STATUS", tm24.REG_STATUS), ("CONTROL", tm24.REG_CONTROL),
                       ("INT_ENABLE", tm24.REG_INT_ENABLE), ("FIFO_LEVEL", tm24.REG_FIFO_LEVEL),
                       ("FIFO_DATA", tm24.REG_FIFO_DATA), ("RESET", tm24.REG_RESET),
                       ("PRESSURE_RAW", tm24.REG_RAW_P), ("TEMPERATURE_RAW", tm24.REG_RAW_T),
                       ("PROM", tm24.REG_PROM)):
        assert int(_one(rf"\| (0x\w\w)(?:-0x\w\w)? \| {name} \|"), 16) == addr, name
    bits = dict((name, int(bit)) for bit, name in re.findall(r"^\| (\d) \| ([A-Z_]+) \|", _section(4), re.M))
    assert {n: 1 << b for n, b in bits.items()} == {
        "BUSY": tm24.ST_BUSY, "DATA_READY": tm24.ST_DATA_READY, "FIFO_WATERMARK": tm24.ST_FIFO_WATERMARK,
        "FIFO_OVERRUN": tm24.ST_FIFO_OVERRUN, "POR_SEEN": tm24.ST_POR_SEEN,
        "PROM_CRC_ERR": tm24.ST_PROM_CRC_ERR}


def test_prom_layout_crc_and_worked_crc_example():
    part = tm24.draw(1)
    prom = tm24.make_prom({**part, "prom_bad": False})
    rows = re.findall(r"^\| (\d+)-(\d+) \| ([^|]+) \|", _section(6), re.M)
    assert [(int(a), int(b)) for a, b, _ in rows] == [(2 * i, 2 * i + 1) for i in range(12)]
    assert [r[2].split(",")[0].strip() for r in rows[:10]] == [f"C{i}" for i in range(1, 11)]
    for (a, b, _), word in zip(rows[:10], part["cal"]):
        assert int.from_bytes(prom[int(a):int(b) + 1], "big", signed=True) == word
    assert prom[20:22] == b"\xff\xff" and len(prom) == int(_one(r"The (\d+)-byte PROM at 0x20"))
    assert "polynomial 0x1021, initial value 0xFFFF" in FLAT
    check = int(_one(r"check value of the ASCII string `123456789` is (0x\w+)"), 16)
    assert check == tm24.prom_crc(b"123456789".ljust(9)) == 0x29B1
    cal = [int(x) for x in _one(r"Worked example: C1\.\.C10 = ([-\d, ]+)\.").split(",")]
    first, full = re.findall(r"^`([0-9a-f]{44,48})`", _section(6), re.M)
    stored = int(_one(r"and the CRC is (0x\w+)"), 16)
    made = tm24.make_prom({"cal": cal, "prom_bad": False, "prom_bit": -1})
    assert made[:22].hex() == first and made.hex() == full
    assert stored == tm24.prom_crc(made) == int.from_bytes(made[22:], "big")
    assert f"bytes 22 and 23 are `{made[22]:02x} {made[23]:02x}`" in FLAT


def test_worked_compensation_example_and_fifo_example():
    cal = [int(x) for x in _one(r"Worked example: C1\.\.C10 = ([-\d, ]+)\.").split(",")]
    p_raw, t_raw = (int(x) for x in re.findall(r"p_raw = (-?\d+) and t_raw = (-?\d+)", FLAT)[0])
    block = _section(9).split("```")[3]
    stated = {k: int(v) for k, v in re.findall(r"\b([A-Za-z]\w*)\s*=\s*(-?\d+)", block)}
    p, t, steps = tm24.compensate_steps(p_raw, t_raw, cal)
    assert stated == {**steps, "P": p, "T": t}
    times = [int(x) for x in re.findall(r"conversions complete at (\d+), (\d+), (\d+) and (\d+) ms", FLAT)[0]]
    assert times == list(tm24.fifo_times(times[-1], tm24.WATERMARK))


def test_the_products_do_not_fit_in_32_bits():
    rng = random.Random(1)
    wide = 0
    for _ in range(50):
        part = tm24.draw(rng.randrange(1, 2**31))
        p_raw, t_raw = tm24.raw_from_true(part, 101000, 2000)
        _, _, steps = tm24.compensate_steps(p_raw, t_raw, part["cal"])
        wide += any(abs(steps[k]) >= 2**31 for k in ("c8dT2", "c4dPdT", "c9dT2"))
    assert wide > 25


def test_it_states_the_chip_not_the_driver():
    for advice in ("evaluate them in signed 64-bit", "unless the pair is read in one frame",
                   "A raw read of both 24-bit values is one read frame", "t_wm - 30", "retry"):
        assert advice not in FLAT, advice


def test_register_abbreviations_and_the_drain_rule_are_written_out():
    assert "R/W1C (write 1 to clear)" in TEXT
    assert "OSR (oversampling ratio)" in TEXT
    assert ("the newest of them was complete at `t + 10 (n - 4)` ms") in FLAT
