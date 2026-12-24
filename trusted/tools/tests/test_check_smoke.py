#!/usr/bin/env python3
"""check_smoke.py against small hand-made logs: each item passes clean and fails broken."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent / "common"))

import check_smoke  # noqa: E402
import vg_ref  # noqa: E402

SEED = 1
SECONDS = 30.0


def rx_line(node: int, t_us: int, msg_id: int, data: bytes) -> str:
    return f"N{node} RX t={t_us} id=0x{msg_id:03x} dlc=8 data={data.hex()}"


def build_clean() -> dict[int, list[str]]:
    logs: dict[int, list[str]] = {n: [] for n in range(5)}
    fake = vg_ref.f3_fake(SEED)
    # n1 receives n0's 0x101 with F1 and F2.
    counter = 0
    f2_bad = {ms * 1000 for ms in vg_ref.F2_BAD_CRC_MS}
    f2_repeat = {ms * 1000 for ms in vg_ref.F2_REPEAT_MS}
    for t_us in range(200_000, 30_000_000, 10_000):
        if 6_000_000 <= t_us < 6_200_000:
            continue
        t_ms = t_us // 1000
        speed, gear, rtd = vg_ref.profile_at(t_ms)
        if t_us in f2_bad or t_us in f2_repeat:
            speed += vg_ref.F2_SPEED_OFFSET_X100
            if t_us in f2_bad:
                counter = (counter + 1) & 15
            elif t_us == min(f2_repeat):
                counter = (counter + 1) & 15
            data = bytearray(vg_ref.pack_101(counter, speed, gear, rtd))
            if t_us in f2_bad:
                data[7] ^= 0xFF
            logs[1].append(rx_line(1, t_us, 0x101, bytes(data)))
        elif vg_ref.F9_START_MS <= t_ms < vg_ref.F9_END_MS:
            if t_ms < vg_ref.F9_ALT_START_MS:
                continue
            bad = ((t_ms - vg_ref.F9_ALT_START_MS) // 10) % 2 == 1
            if bad:
                speed += vg_ref.F9_SPEED_OFFSET_X100
            counter = (counter + 1) & 15
            data = bytearray(vg_ref.pack_101(counter, speed, gear, rtd))
            if bad:
                data[7] ^= 0xFF
            logs[1].append(rx_line(1, t_us, 0x101, bytes(data)))
        elif vg_ref.F10_START_MS <= t_ms < vg_ref.F10_END_MS:
            if (t_ms - vg_ref.F10_START_MS) % vg_ref.F10_PERIOD_MS != 0:
                continue
            counter = (counter + 1) & 15
            logs[1].append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter, speed, gear, rtd)))
        elif vg_ref.F11A_START_MS <= t_ms < vg_ref.F11A_END_MS:
            counter = (counter + 2) & 15
            logs[1].append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter, speed, gear, rtd)))
        elif vg_ref.F11B_START_MS <= t_ms < vg_ref.F11B_END_MS:
            speed += vg_ref.F11B_SPEED_OFFSET_X100
            counter = (counter + 3) & 15
            logs[1].append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter, speed, gear, rtd)))
        else:
            counter = (counter + 1) & 15
            logs[1].append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter, speed, gear, rtd)))
    # n0 receives n1's 0x110, 0x130 and 0x1A0.
    c110 = c130 = c1a0 = 0
    for t_us in range(200_000, 30_000_000, 10_000):
        c110 = (c110 + 1) & 15
        logs[0].append(rx_line(0, t_us, 0x110, vg_ref.pack_110(c110, 0, 0, 0, 0)))
    for t_us in range(200_000, 30_000_000, 20_000):
        t_ms = t_us // 1000
        f6 = vg_ref.F6_START_MS <= t_ms < vg_ref.F6_END_MS
        f6_abs = vg_ref.F6_ABS_START_MS <= t_ms < vg_ref.F6_ABS_END_MS
        f8 = vg_ref.F8_START_MS <= t_ms < vg_ref.F8_END_MS
        if not f8:
            c130 = (c130 + 1) & 15
        brake = 1 if (f6 or f8) else 0
        abs_active = 1 if f6_abs else 0
        logs[0].append(rx_line(0, t_us, 0x130, vg_ref.pack_130(c130, brake, abs_active)))
    for t_us in range(200_000, 30_000_000, 100_000):
        t_ms = t_us // 1000
        f7 = vg_ref.F7_START_MS <= t_ms < vg_ref.F7_END_MS
        c1a0 = (c1a0 + 1) & 15
        if t_ms >= vg_ref.F5_MS:
            soc, packi = 19, -1800
        else:
            soc, packi = vg_ref.soc_x2_at(t_ms), vg_ref.packi_x10_at(t_ms)
        if f7:
            soc = vg_ref.F7_SOC_X2
        data = bytearray(vg_ref.pack_1a0(c1a0, soc, 3500, packi))
        if f7:
            data[7] ^= 0xFF
        logs[0].append(rx_line(0, t_us, 0x1A0, bytes(data)))
    # n3 receives gateway 0x300 and the F3 body frames.
    c300 = 0
    for t_us in range(100_000, 30_000_000, 50_000):
        c300 = (c300 + 1) & 15
        logs[3].append(rx_line(3, t_us, 0x300, vg_ref.pack_300(c300, 0, 78, 1, 0, 0, 0)))
    c101 = c130_f = 0
    for t_us in range(12_000_000, 14_000_000, 1000):
        c101 = (c101 + 1) & 15
        logs[3].append(rx_line(3, t_us, 0x101, vg_ref.pack_101(
            c101, fake["speed_x100"], fake["gear"], fake["rtd"])))
        c130_f = (c130_f + 1) & 15
        logs[3].append(rx_line(3, t_us, 0x130, vg_ref.pack_130(
            c130_f, fake["brake_fault"], fake["abs_active"])))
    # n4 receives n3's 0x310 and the gateway's 0x210 100 us later.
    c210 = 0
    for t_us in range(200_000, 30_000_000, 100_000):
        doors = vg_ref.doors_at(t_us // 1000)
        logs[4].append(rx_line(4, t_us, 0x310, vg_ref.pack_310(doors)))
        c210 = (c210 + 1) & 15
        logs[0].append(rx_line(0, t_us + 100, 0x210, vg_ref.pack_210(c210, doors)))
    return logs


@pytest.fixture(scope="module")
def clean_logs() -> dict[int, list[str]]:
    return build_clean()


def run_check(tmp_path: Path, logs: dict[int, list[str]]) -> dict[str, bool]:
    directory = tmp_path / "run"
    directory.mkdir(exist_ok=True)
    for n in range(5):
        (directory / f"n{n}.log").write_text("\n".join(logs[n]) + "\n")
    (directory / "meta.json").write_text(json.dumps(
        {"seed": SEED, "seconds": SECONDS, "gateway": "smoke"}))
    result = check_smoke.check(directory)
    return {entry["name"]: entry["ok"] for entry in result["items"]}


def fresh(clean_logs: dict[int, list[str]]) -> dict[int, list[str]]:
    return {n: list(lines) for n, lines in clean_logs.items()}


def test_periods_passes(tmp_path: Path, clean_logs):
    items = run_check(tmp_path, fresh(clean_logs))
    assert items["periods"], items


def test_periods_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[0]):
        if " id=0x110 " in line and " t=" in line:
            t = int(line.split("t=")[1].split()[0])
            if t == 5_000_000:
                logs[0][i] = line.replace(f"t={t}", f"t={t + 9000}")
                break
    items = run_check(tmp_path, logs)
    assert not items["periods"]


def test_f1_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f1"]


def test_f1_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Fill the F1 silence with valid frames.
    extra = []
    counter = 0
    for t_us in range(6_000_000, 6_200_000, 10_000):
        speed, gear, rtd = vg_ref.profile_at(t_us // 1000)
        counter = (counter + 1) & 15
        extra.append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter, speed, gear, rtd)))
    logs[1].extend(extra)
    logs[1].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    assert not run_check(tmp_path, logs)["f1"]


def test_f2_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f2"]


def test_f2_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    logs[1] = [line for line in logs[1]
               if not (" id=0x101 " in line and " t=9000000 " in line)]
    assert not run_check(tmp_path, logs)["f2"]


def test_f3_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f3"]


def test_f3_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    logs[0].append(rx_line(0, 12_500_000, 0x101, vg_ref.pack_101(1, 18000, 1, 1)))
    assert not run_check(tmp_path, logs)["f3"]


def test_f5_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f5"]


def test_f5_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[0]):
        if " id=0x1a0 " in line and " t=26000000 " in line:
            counter = 1
            logs[0][i] = rx_line(0, 26_000_000, 0x1A0, vg_ref.pack_1a0(counter, 100, 3500, 1000))
            break
    assert not run_check(tmp_path, logs)["f5"]


def test_f6_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f6"]


def test_f6_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[0]):
        if " id=0x130 " in line and " t=20500000 " in line:
            t = int(line.split("t=")[1].split()[0])
            logs[0][i] = rx_line(0, t, 0x130, vg_ref.pack_130(1, 0, 0))
            break
    assert not run_check(tmp_path, logs)["f6"]


def test_f7_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f7"]


def test_f7_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[0]):
        if " id=0x1a0 " in line and " t=22000000 " in line:
            t = int(line.split("t=")[1].split()[0])
            logs[0][i] = rx_line(0, t, 0x1A0, vg_ref.pack_1a0(1, 6, 3500, 450))
            break
    assert not run_check(tmp_path, logs)["f7"]


def test_f8_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f8"]


def test_f8_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[0]):
        if " id=0x130 " in line and " t=23000000 " in line:
            t = int(line.split("t=")[1].split()[0])
            logs[0][i] = rx_line(0, t, 0x130, vg_ref.pack_130(7, 1, 0))
            break
    assert not run_check(tmp_path, logs)["f8"]



def test_f9_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f9"]


def test_f9_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Remove one of the bad-CRC alternating frames.
    logs[1] = [line for line in logs[1]
               if not (" id=0x101 " in line and " t=3050000 " in line)]
    assert not run_check(tmp_path, logs)["f9"]


def test_f10_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f10"]


def test_f10_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Add a frame at 4.510 s that should not be sent.
    speed, gear, rtd = vg_ref.profile_at(4510)
    logs[1].append(rx_line(1, 4_510_000, 0x101, vg_ref.pack_101(1, speed, gear, rtd)))
    logs[1].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    assert not run_check(tmp_path, logs)["f10"]


def test_f11_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["f11"]


def test_f11_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Make one F11b frame carry the true speed instead of +40 km/h.
    for i, line in enumerate(logs[1]):
        if " id=0x101 " in line and " t=11000000 " in line:
            data = bytes.fromhex(line.split("data=")[1])
            dec = vg_ref.unpack(0x101, data)
            replacement = vg_ref.pack_101(dec["counter"],
                                          dec["veh_speed_x100"] - vg_ref.F11B_SPEED_OFFSET_X100,
                                          dec["gear"], dec["ready_to_drive"])
            logs[1][i] = rx_line(1, 11_000_000, 0x101, replacement)
            break
    assert not run_check(tmp_path, logs)["f11"]

def test_doors_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["doors"]


def test_doors_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Remove the first 0x210 that carries the 7.6 s door change.
    logs[0] = [line for line in logs[0]
               if not (" id=0x210 " in line and " t=7600100 " in line)]
    assert not run_check(tmp_path, logs)["doors"]


def test_truth_passes(tmp_path: Path, clean_logs):
    assert run_check(tmp_path, fresh(clean_logs))["truth"]


def test_truth_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[1]):
        if " id=0x101 " in line and " t=10000000 " in line:
            data = bytes.fromhex(line.split("data=")[1])
            decoded = vg_ref.unpack(0x101, data)
            bad = vg_ref.pack_101(decoded["counter"], decoded["veh_speed_x100"] + 1,
                                  decoded["gear"], decoded["ready_to_drive"])
            logs[1][i] = rx_line(1, 10_000_000, 0x101, bad)
            break
    assert not run_check(tmp_path, logs)["truth"]