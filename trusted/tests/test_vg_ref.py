#!/usr/bin/env python3
"""Python codec and shift-table tests."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import pytest  # noqa: E402

import vg_ref  # noqa: E402


def test_crc_j1850_check_value():
    assert vg_ref.crc8_j1850(b"123456789") == 0x4B
    assert vg_ref.crc8_j1850(b"") == 0x00


def test_e2e_crc_covers_data_id_and_bytes_0_to_6():
    a = bytearray(8)
    a[0] = 0x12
    b = bytearray(a)
    assert vg_ref.e2e_crc8(0x0101, a) != vg_ref.e2e_crc8(0x01A0, b)
    b[7] = 0xAA
    assert vg_ref.e2e_crc8(0x0101, a) == vg_ref.e2e_crc8(0x0101, b)


def test_101_layout():
    data = vg_ref.pack_101(0xA, 5000, 5, 1)
    assert data[0] == 0x0A and data[1] == 0x13 and data[2] == 0x88 and data[3] == 0xB0
    assert data[7] == vg_ref.e2e_crc8(0x0101, data)
    out = vg_ref.unpack(0x101, data)
    assert out["crc_ok"] and out["veh_speed_x100"] == 5000 and out["gear"] == 5
    assert out["ready_to_drive"] == 1


def test_110_wheel_boundaries():
    data = vg_ref.pack_110(3, 0xABC, 0x123, 0xFED, 0x456)
    assert data[0] == 3 and data[1] == 0xAB and data[2] == 0xC1 and data[3] == 0x23
    assert data[4] == 0xFE and data[5] == 0xD4 and data[6] == 0x56
    out = vg_ref.unpack(0x110, data)
    assert (out["wheel_fl"], out["wheel_fr"], out["wheel_rl"], out["wheel_rr"]) == (
        0xABC, 0x123, 0xFED, 0x456)


def test_1a0_signed():
    data = vg_ref.pack_1a0(4, 19, 3500, -1800)
    assert data[2] == 0x0D and data[3] == 0xAC and data[4] == 0xF8 and data[5] == 0xF8
    out = vg_ref.unpack(0x1A0, data)
    assert out["soc_x2"] == 19 and out["packv_x10"] == 3500 and out["packi_x10"] == -1800
    assert out["crc_ok"]


def test_doors_and_cluster():
    g = vg_ref.pack_210(7, vg_ref.DOOR_DRIVER | vg_ref.DOOR_SLIDING)
    assert g[1] == 0x05
    assert vg_ref.unpack(0x210, g)["doors"] == vg_ref.DOOR_DRIVER | vg_ref.DOOR_SLIDING
    b = vg_ref.pack_310(0xF)
    assert b[0] == 0x0F and vg_ref.unpack(0x310, b)["doors"] == 0xF
    c = vg_ref.pack_300(9, 500, 78, 1, 1, 0, -63)
    assert c[0] == 0xF4 and c[1] & 0x0F == 1 and c[3] == 9 and c[4] == 0xC1
    out = vg_ref.unpack(0x300, c)
    assert out["counter"] == 9 and out["disp_speed_x10"] == 500 and out["soc_pct"] == 78
    assert out["speed_valid"] == 1 and out["brake_warn"] == 1 and out["batt_low"] == 0
    assert out["pack_power_kw"] == -63


def test_unused_bits_zero():
    for data in (vg_ref.pack_101(0, 0, 0, 0), vg_ref.pack_110(0, 0, 0, 0, 0),
                 vg_ref.pack_130(0, 0, 0), vg_ref.pack_1a0(0, 0, 0, 0),
                 vg_ref.pack_210(0, 0), vg_ref.pack_300(0, 0, 0, 0, 0, 0, 0)):
        assert all(b == 0 for b in data[:7])
    assert all(b == 0 for b in vg_ref.pack_310(0))


def test_range_validation_and_bad_crc():
    with pytest.raises(ValueError):
        vg_ref.pack_101(16, 0, 0, 0)
    with pytest.raises(ValueError):
        vg_ref.pack_110(0, 4096, 0, 0, 0)
    data = bytearray(vg_ref.pack_101(1, 2500, 1, 1))
    data[7] ^= 1
    out = vg_ref.unpack(0x101, data)
    assert not out["crc_ok"] and out["veh_speed_x100"] == 2500


def test_shift_tables_and_fake_values():
    assert vg_ref.profile_at(0) == (0, 0, 0)
    assert vg_ref.profile_at(1999) == (0, 1, 1)
    assert vg_ref.profile_at(4000) == (5000, 1, 1)
    assert vg_ref.profile_at(9000) == (2500, 1, 1)
    assert vg_ref.doors_at(7000) == 0 and vg_ref.doors_at(7600) == 1
    a, b = vg_ref.f3_fake(1), vg_ref.f3_fake(2)
    assert a["speed_x100"] != b["speed_x100"] or a != b
    assert 17500 <= a["speed_x100"] <= 18500 and a["brake_fault"] == 1
    assert vg_ref.veh_to_disp_raw(5000) == 500
    assert vg_ref.soc_x2_to_pct(19) == 10 and vg_ref.batt_low(19) == 1 and vg_ref.batt_low(156) == 0
    assert vg_ref.F2_BAD_CRC_MS == (9000, 9010, 9020, 9030, 9040, 9050)
    assert vg_ref.F2_REPEAT_MS == (9060, 9070, 9080, 9090, 9100, 9110, 9120, 9130)
    assert vg_ref.F2_END_MS == 9140
    assert vg_ref.soc_x2_at(0) == 156 and vg_ref.soc_x2_at(2000) == 155
    assert vg_ref.soc_x2_at(25800) == 144
    assert vg_ref.packi_x10_at(3000) == -600 and vg_ref.packi_x10_at(6000) == 450
    assert vg_ref.packi_x10_at(7600) == 0 and vg_ref.packi_x10_at(22100) == 450
    assert vg_ref.pack_power_kw(3500, -1800) == -63
    assert vg_ref.pack_power_kw(3500, 450) == 16
    assert vg_ref.pack_power_kw(3500, -600) == -21
    assert vg_ref.pack_power_kw(500, 1100) == 6
    assert vg_ref.pack_power_kw(500, -1100) == -6
    assert vg_ref.pack_power_kw(3500, 32767) == 127
    assert vg_ref.pack_power_kw(3500, -32768) == -127