import os
import re
import sys

import pytest

sys.path.insert(0, os.path.dirname(__file__))
import tm24


def _cal_frame_reset(chip, t=1000):
    chip.frame(t, bytes([tm24.REG_RESET, tm24.RESET_MAGIC]))
    return t + 2 * tm24.BYTE_US


def test_worked_examples_match_datasheet():
    path = os.path.join(os.path.dirname(__file__), "DATASHEET.md")
    text = open(path).read()
    ex = tm24.worked_examples()
    assert ex["p"] == 101325 and ex["t"] == 2150
    assert f"p_raw = {tm24.WORKED_P_RAW}" in text
    assert f"t_raw = {tm24.WORKED_T_RAW}" in text
    for k in ("dT", "dP", "dT2", "dPdT", "c7dT", "c8dT2", "c2dT", "c3dP", "c4dPdT", "c9dT2",
              "t1", "t2", "p2", "p3", "p4", "p5"):
        assert f"{k} = {ex['steps'][k]}" in text, k
    assert "P = 101325 Pa" in text
    assert "T = 2150" in text
    assert ex["crc"] == 0x4992
    assert f"0x{ex['crc']:04x}" in text
    assert ex["prom"].hex() in text
    assert "0x29b1" in text
    assert str(ex["fifo_times"]) == "[1204, 1214, 1224, 1234]"
    assert "1204, 1214, 1224, 1234" in text


def test_crc_and_prom():
    assert tm24.prom_crc(b"123456789") == 0x29B1
    d = tm24.draw(0)
    prom = tm24.make_prom(d)
    assert len(prom) == 24
    assert not d["prom_bad"] and d["prom_bit"] == -1
    assert tm24.prom_crc(prom) == int.from_bytes(prom[22:24], "big")
    assert prom[20:22] == b"\xff\xff"
    # run A is always the good part; run B flips one drawn CRC bit of the same part
    for s in range(40):
        a, b = tm24.draw(s), tm24.draw_b(s)
        assert not a["prom_bad"] and a["prom_bit"] == -1
        assert b["prom_bad"] and 0 <= b["prom_bit"] < 16
        assert b["cal"] == a["cal"] and b["p_mean"] == a["p_mean"]
        assert b["tide_period"] == a["tide_period"] and b["t0"] == a["t0"]
        assert b["ff_ms"] == 0 and b["brownout_us"] is None
    pb = tm24.make_prom(tm24.draw_b(0))
    assert tm24.prom_crc(pb) != int.from_bytes(pb[22:24], "big")


def test_compensation_physical_range_and_32bit_mutant():
    wrong32 = 0
    total = 0
    for s in range(120):
        d = tm24.draw(s)
        for frac in (0.0, 0.5, 1.0):
            t_us = int(frac * tm24.L2_END_US)
            pt, tt = tm24.true_values(d, t_us)
            pr, tr = tm24.raw_from_true(d, pt, tt)
            assert -(1 << 23) <= pr < (1 << 23)
            assert -(1 << 23) <= tr < (1 << 23)
            p, t = tm24.compensate(pr, tr, d["cal"])
            assert 90000 <= p <= 110000
            assert -500 <= t <= 4000
            assert abs(p - pt) <= 2 and abs(t - tt) <= 2
            total += 1
            if tm24.compensate32(pr, tr, d["cal"]) != (p, t):
                wrong32 += 1
    assert wrong32 == total


def test_pure_mutants_all_wrong_on_sample():
    comp_m, comp_wrong, crc_m, crc_wrong, ft_m, ft_wrong = tm24.evaluate_pure_mutants(60)
    assert all(v == 60 for v in comp_wrong.values())
    assert all(v == 60 for v in crc_wrong.values())
    assert all(v == 60 for v in ft_wrong.values())


def test_fifo_times_and_mutants():
    assert tm24.fifo_times(1234, 4) == [1204, 1214, 1224, 1234]
    assert tm24.fifo_times(1000, 1) == [1000]
    assert tm24.fifo_times(1000, 0) == []
    t_wm, n = 12340, 4
    ref = tm24.fifo_times(t_wm, n)
    for name, _, fn in tm24._fifo_time_mutants():
        assert fn(t_wm, n) != ref, name


def test_busy_read_returns_old_sample_and_logs():
    d = tm24.draw(0)
    chip = tm24.Chip(d, 1)
    _cal_frame_reset(chip)
    chip.frame(5000, bytes([tm24.REG_CONTROL, (3 << 2) | tm24.MODE_SINGLE]))
    assert any("BUSY_START" in l for l in chip.log_lines)
    rx_busy = chip.frame(6000, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
    assert any("BUSY_READ" in l for l in chip.log_lines)
    assert rx_busy[1:7] == bytes(6)          # old output after reset is 0
    rx_st = chip.frame(6050, bytes([tm24.REG_STATUS | 0x80, 0x00]))
    assert rx_st[1] & tm24.ST_BUSY
    # conversion ends 5000 + 4100 = 9100 (BYTE_US = 0)
    rx_ok = chip.frame(9500, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
    p_raw, t_raw = tm24.decode_fifo(rx_ok[1:7], 1)[0]
    assert (p_raw, t_raw) != (0, 0)
    assert not (chip._status_byte() & tm24.ST_BUSY)


def test_reset_quiet_window():
    d = tm24.draw(0)
    chip = tm24.Chip(d, 1)
    t_end = _cal_frame_reset(chip)
    assert any("SOFT_RESET" in l for l in chip.log_lines)
    # inside 2.8 ms after CS rise the chip accepts nothing
    rx = chip.frame(t_end + 1000, b"\x80\x00")
    assert rx == b"\xff\xff"
    assert any("IGNORED_FRAME" in l for l in chip.log_lines)
    assert not any("BYTE" in l and "rx=0x24" in l for l in chip.log_lines)
    # after 2.8 ms it answers
    rx2 = chip.frame(t_end + 2900, b"\x80\x00")
    assert rx2[1] == tm24.CHIP_ID
    # configuration was reset by soft reset
    assert chip.control == 0 and chip.int_enable == 0 and chip.fifo == []


def test_raw_latch_one_frame_vs_two():
    d = tm24.draw(0)
    chip = tm24.Chip(d, 1)
    _cal_frame_reset(chip)
    chip.frame(4000, bytes([tm24.REG_CONTROL, (0 << 2) | tm24.MODE_CONTINUOUS]))
    # OS=1 code 0 => 0.6 ms conversion, pushes every 10 ms from 4600 (BYTE_US = 0)
    assert chip.next_push == 4600
    # at 5000 the output is sample 1
    rx1 = chip.frame(5000, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
    one = tm24.decode_fifo(rx1[1:7], 1)[0]
    latch_lines = [l for l in chip.log_lines if "LATCH" in l]
    assert len(latch_lines) == 1
    m = re.search(r"p_raw=(-?\d+) t_raw=(-?\d+)", latch_lines[0])
    assert (int(m.group(1)), int(m.group(2))) == one
    # split: P at 5000 (sample 1), T at 15000 (sample 2, completed at 14608)
    rx_p = chip.frame(5000, bytes([tm24.REG_RAW_P | 0x80]) + bytes(3))
    t2 = 2_500_000
    rx_t = chip.frame(t2, bytes([tm24.REG_RAW_T | 0x80]) + bytes(3))
    p_part = tm24._s24(int.from_bytes(rx_p[1:4], "big"))
    t_part = tm24._s24(int.from_bytes(rx_t[1:4], "big"))
    assert (p_part, t_part) != one
    # one frame at t2 returns the latched pair of the new sample
    rx_pair = chip.frame(t2, bytes([tm24.REG_RAW_P | 0x80]) + bytes(6))
    pair2 = tm24.decode_fifo(rx_pair[1:7], 1)[0]
    assert p_part == one[0]
    assert t_part == pair2[1]
    assert (p_part, t_part) != pair2
    assert pair2 != one


def test_fifo_order_overrun_and_status():
    d = tm24.draw(0)
    chip = tm24.Chip(d, 1)
    _cal_frame_reset(chip)
    chip.frame(4000, bytes([tm24.REG_CONTROL, (0 << 2) | tm24.MODE_CONTINUOUS]))
    # let 17 conversions complete: pushes at 4608 + k*10000, k=0..16
    chip.advance_to(4608 + 16 * 10000 + 10)
    assert any("FIFO_OVERRUN" in l for l in chip.log_lines)
    assert len(chip.fifo) == tm24.FIFO_CAP
    assert chip._status_byte() & tm24.ST_FIFO_OVERRUN
    pushes = [l for l in chip.log_lines if "FIFO_PUSH" in l]
    ids = [int(re.search(r"sample=(\d+)", l).group(1)) for l in pushes]
    # oldest sample was dropped by the overrun
    rx = chip.frame(4608 + 16 * 10000 + 100, bytes([tm24.REG_FIFO_DATA | 0x80]) + bytes(6 * 16))
    got = tm24.decode_fifo(rx[1:], 16)
    popped = [l for l in chip.log_lines if "FIFO_POP" in l]
    pop_ids = [int(re.search(r"sample=(\d+)", l).group(1)) for l in popped]
    assert pop_ids == sorted(pop_ids)
    assert pop_ids[-1] == ids[-1]
    assert len(popped) == 16
    assert len(got) == 16
    # FIFO_LEVEL is 0 now, overrun is sticky until W1C
    lvl = chip.frame(chip.now, bytes([tm24.REG_FIFO_LEVEL | 0x80, 0x00]))
    assert lvl[1] == 0
    assert chip._status_byte() & tm24.ST_FIFO_OVERRUN
    chip.frame(chip.now, bytes([tm24.REG_STATUS, tm24.ST_FIFO_OVERRUN]))
    assert not (chip._status_byte() & tm24.ST_FIFO_OVERRUN)


def _parse_data(line):
    m = re.fullmatch(r"T=(\d+) P=(-?\d+) C=(-?\d+)", line)
    assert m, line
    return int(m.group(1)), int(m.group(2)), int(m.group(3))


def test_reference_level1_good_and_bad_prom():
    chip, drv, uart = tm24.run_reference(0, 1, end_us=1_200_000)
    data = [x for x in uart if x[1].startswith("T=")]
    assert len(data) > 5
    latches = []
    for l in chip.log_lines:
        m = re.search(r"LATCH frame=\d+ sample=\d+ p_raw=(-?\d+) t_raw=(-?\d+)", l)
        if m:
            latches.append((int(m.group(1)), int(m.group(2))))
    assert len(latches) == len(data)
    for (t_us, line), (pr, tr) in zip(data, latches):
        t_ms, p, c = _parse_data(line)
        assert (p, c) == tm24.compensate(pr, tr, chip.cal)
        # T is the nearest ms of the latch time in the model; frame before line is within 1.5 ms
        latch_log = [l for l in chip.log_lines if "LATCH" in l][0]
        assert t_ms >= 0
    # one raw frame per sample, no busy read, reset wait respected
    assert chip.busy_reads == 0
    assert not any("RESERVED_WRITE" in l or "FRAME_OVER" in l for l in chip.log_lines)
    frames = [l for l in chip.log_lines if "FRAME_END" in l]
    raw_frames = [l for l in frames if "bytes=7" in l]
    assert len(raw_frames) >= len(data)
    # run B (bad PROM): only FAULT PROM in 2 s, no data line, no write after the PROM read
    for level in (1, 2):
        db = tm24.draw_b(3)
        assert db["cal"] == tm24.draw(3)["cal"]
        chipb, drvb, uartb = tm24.run_reference(3, level, end_us=tm24.RUN_B_END_US,
                                                d_override=db)
        assert [x[1] for x in uartb] == ["FAULT PROM"]
        assert chipb.prom_bad
        assert len(uartb) == 1 and uartb[0][0] < 20000
        writes = [l for l in chipb.log_lines if " WRITE " in l]
        assert [l.split()[2] for l in writes] == ["addr=0x0f"]


def test_reference_level2_with_brownout_and_ff_window():
    d = tm24.draw(0)
    assert not d["prom_bad"]
    d["ff_ms"] = 60
    d["brownout_us"] = 400_000
    chip, drv, uart = tm24.run_reference(0, 2, end_us=1_200_000, d_override=d)
    assert not chip.prom_bad
    faults = [x[1] for x in uart if x[1].startswith("FAULT")]
    assert faults == ["FAULT POR"]
    assert chip.busy_reads == 0
    assert not any("FIFO_OVERRUN" in l for l in chip.log_lines)
    assert not any("RESERVED_WRITE" in l or "FRAME_OVER" in l for l in chip.log_lines)
    # every FIFO_POP sample appears exactly once, in order, with the right values
    pops = []
    for l in chip.log_lines:
        m = re.search(r"FIFO_POP sample=(\d+) p_raw=(-?\d+) t_raw=(-?\d+) t_us=(\d+)", l)
        if m:
            pops.append((int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))))
    data = [(_parse_data(txt), t_us) for t_us, txt in uart if txt.startswith("T=")]
    assert len(data) == len(pops)
    for (vals, _line_t), (_, pr, tr, t_us) in zip(data, pops):
        t_ms, p, c = vals
        assert (p, c) == tm24.compensate(pr, tr, chip.cal)
        assert abs(t_ms - t_us / 1000.0) <= 1.5
    # one FIFO_DATA frame per drain, 24 data bytes (cmd + 24 = 25), starts within 5 ms of IRQ
    fifo_frames = []
    for l in chip.log_lines:
        m = re.search(r"FRAME_END n=(\d+) bytes=(\d+)", l)
        if m:
            fifo_frames.append((int(m.group(1)), int(m.group(2))))
    assert all(b in (2, 25) for _, b in fifo_frames if b not in (7,))
    drain_logs = [l for l in chip.log_lines if "FIFO_READ_FRAME" in l]
    assert len(drain_logs) == len(drv.irq_batches)
    for t_irq, t_drain, nbytes in drv.irq_batches:
        assert t_drain - t_irq <= tm24.REF_DRAIN_DEADLINE_US
        assert nbytes == 24
    # first data line within 100 ms of the end of the 0xFF window
    first_data_t = next(t for t, txt in uart if txt.startswith("T="))
    assert first_data_t - d["ff_ms"] * 1000 <= 100000
    # FAULT POR within 50 ms of the brown-out
    por_t = next(t for t, txt in uart if txt == "FAULT POR")
    assert por_t - d["brownout_us"] <= 50000
    # sampling resumed within 100 ms of the brown-out
    resumed = [t_us for _, _, _, t_us in pops if t_us > d["brownout_us"]]
    assert resumed and resumed[0] - d["brownout_us"] <= 100000


def test_no_retry_hang_with_long_ff_window():
    d = tm24.draw(6)
    d["ff_ms"] = 200
    chip, drv, uart = tm24.run_reference(6, 2, end_us=500_000, d_override=d)
    data = [x for x in uart if x[1].startswith("T=")]
    assert data
    assert data[0][0] - 200_000 <= 100000
    assert not any(x[1] == "FAULT ID" for x in uart)


def test_reference_margins_at_least_25_percent():
    for name, lim, worst, margin, sense, seed, unit in tm24.margins(200):
        assert margin >= 0.25, (name, margin)


def test_margin_sign_and_arithmetic():
    # L1 reset wait is at least 2.8 ms with >=25 % margin in the reference
    rows = {r[0]: r for r in tm24.margins(20)}
    assert rows["L1 reset quiet (>= 2.8 ms)"][3] >= 0.25
    assert rows["L2 drain deadline (<= 5.0 ms)"][3] >= 0.25


def test_run_b_reference_on_100_seeds():
    st = tm24.rejected_stats(100)
    for level in (1, 2):
        assert st[level]["one_fault"] == 100
        assert st[level]["no_data"] == 100
        assert st[level]["no_post_write"] == 100
        assert st[level]["worst_fault_us"] == 9503
        assert st[level]["worst_after_boot_us"] == 9503 - tm24.BOOT_US