#!/usr/bin/env python3
"""check_gw.py against small hand-made logs: clean passes every item, one broken case per
item, and one case per decision band (0.5 ms before a 0x300: old and new accepted; 3 ms
before: only the new one)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TOOLS.parent / "common"))

import check_gw  # noqa: E402
import vg_ref  # noqa: E402

SEED = 1
SECONDS = 30.0
END_US = int(SECONDS * 1_000_000)


def rx_line(node: int, t_us: int, msg_id: int, data: bytes) -> str:
    return f"N{node} RX t={t_us} id=0x{msg_id:03x} dlc=8 data={data.hex()}"


def build_clean() -> dict[int, list[str]]:
    logs: dict[int, list[str]] = {0: [], 1: [], 3: [], 4: []}
    pt_events: list[tuple[int, int, int, bytes]] = []

    def add_pt(node: int, t_us: int, msg_id: int, data: bytes, dlc: int = 8) -> None:
        logs[node].append(rx_line(node, t_us, msg_id, data))
        pt_events.append((t_us, msg_id, dlc, data))

    # n1 receives n0's 0x101 (F1, F2).
    counter101 = 0
    f2_bad = {ms * 1000 for ms in vg_ref.F2_BAD_CRC_MS}
    f2_repeat = {ms * 1000 for ms in vg_ref.F2_REPEAT_MS}
    for t_us in range(200_000, END_US, 10_000):
        if 6_000_000 <= t_us < 6_200_000:
            continue
        t_ms = t_us // 1000
        speed, gear, rtd = vg_ref.profile_at(t_ms)
        if t_us in f2_bad or t_us in f2_repeat:
            speed += vg_ref.F2_SPEED_OFFSET_X100
            if t_us in f2_bad or t_us == min(f2_repeat):
                counter101 = (counter101 + 1) & 15
            data = bytearray(vg_ref.pack_101(counter101, speed, gear, rtd))
            if t_us in f2_bad:
                data[7] ^= 0xFF
            add_pt(1, t_us, 0x101, bytes(data))
        else:
            counter101 = (counter101 + 1) & 15
            add_pt(1, t_us, 0x101, vg_ref.pack_101(counter101, speed, gear, rtd))

    # n0 receives n1's 0x130 (F6, F8) and 0x1A0 (SoC, PackI, F5, F7).
    c130 = 0
    for t_us in range(200_000, END_US, 20_000):
        t_ms = t_us // 1000
        f6 = vg_ref.F6_START_MS <= t_ms < vg_ref.F6_END_MS
        f6_abs = vg_ref.F6_ABS_START_MS <= t_ms < vg_ref.F6_ABS_END_MS
        f8 = vg_ref.F8_START_MS <= t_ms < vg_ref.F8_END_MS
        if not f8:
            c130 = (c130 + 1) & 15
        add_pt(0, t_us, 0x130, vg_ref.pack_130(c130, 1 if (f6 or f8) else 0,
                                                1 if f6_abs else 0))
    c1a0 = 0
    for t_us in range(200_000, END_US, 100_000):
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
        add_pt(0, t_us, 0x1A0, bytes(data))

    # n4 receives n3's 0x310; record each door change.
    door_changes = []
    prev_doors = None
    for t_us in range(200_000, END_US, 100_000):
        doors = vg_ref.doors_at(t_us // 1000)
        logs[4].append(rx_line(4, t_us, 0x310, vg_ref.pack_310(doors)))
        if prev_doors is not None and doors != prev_doors:
            door_changes.append((t_us, doors))
        prev_doors = doors
    # n3 receives the F3 dongle flood on the body bus.
    fake = vg_ref.f3_fake(SEED)
    c_f101 = c_f130 = 0
    for t_us in range(vg_ref.F3_START_MS * 1000, vg_ref.F3_END_MS * 1000, 1000):
        c_f101 = (c_f101 + 1) & 15
        c_f130 = (c_f130 + 1) & 15
        logs[3].append(rx_line(3, t_us, 0x101, vg_ref.pack_101(
            c_f101, fake["speed_x100"], fake["gear"], fake["rtd"])))
        logs[3].append(rx_line(3, t_us, 0x130, vg_ref.pack_130(
            c_f130, fake["brake_fault"], fake["abs_active"])))

    # Gateway outputs: the reference model on the PT frames at 50 ms ticks, and 0x210
    # every 100 ms plus immediately on each door change.
    model = vg_ref.GatewayModel()
    tick_events = [(t_us, "B", msg) for t_us, msg, dlc, data in pt_events]
    for t3 in range(50_000, END_US, 50_000):
        tick_events.append((t3, "B", None))
    tick_events.sort(key=lambda item: (item[0], 0 if item[2] is not None else 1))
    out300 = []
    c300 = 0
    events_by_t = {}
    for t_us, msg, dlc, data in pt_events:
        events_by_t.setdefault(t_us, []).append((msg, dlc, data))
    b_times = set(t3 for t3 in range(50_000, END_US, 50_000))
    all_times = sorted(set(events_by_t) | b_times)
    for t_us in all_times:
        for msg, dlc, data in events_by_t.get(t_us, []):
            model.on_pt(msg, dlc, t_us, data)
        if t_us in b_times:
            out, _timed_out = model.build(t_us)
            c300 = (c300 + 1) & 15
            data300 = vg_ref.pack_300(c300, out["disp_speed_x10"], out["soc_pct"],
                                      out["speed_valid"], out["brake_warn"],
                                      out["batt_low"], out["pack_power_kw"])
            out300.append((t_us, data300))
    for t_us, data in out300:
        logs[3].append(rx_line(3, t_us, 0x300, data))
        logs[4].append(rx_line(4, t_us, 0x300, data))

    # 0x210 frames on PT: every 100 ms plus one immediate frame per door change.
    door_events = []
    for t_us in range(100_000, END_US, 100_000):
        door_events.append((t_us, vg_ref.doors_at(t_us // 1000)))
    for t_us, doors in door_changes:
        door_events.append((t_us + 100, doors))
    door_events.sort()
    c210 = 0
    for t_us, doors in door_events:
        c210 = (c210 + 1) & 15
        data = vg_ref.pack_210(c210, doors)
        logs[0].append(rx_line(0, t_us, 0x210, data))
        logs[1].append(rx_line(1, t_us, 0x210, data))
    for n in logs:
        logs[n].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    return logs


@pytest.fixture(scope="module")
def clean_logs() -> dict[int, list[str]]:
    return build_clean()


def fresh(clean_logs: dict[int, list[str]]) -> dict[int, list[str]]:
    return {n: list(lines) for n, lines in clean_logs.items()}


def run_check(tmp_path: Path, logs: dict[int, list[str]]) -> tuple[dict[str, bool], dict]:
    directory = tmp_path / "run"
    directory.mkdir(exist_ok=True)
    for n in range(5):
        (directory / f"n{n}.log").write_text(
            "N2 RX t=0 id=0x300 dlc=8 data=0000000000000000\n"
            if n == 2 else "\n".join(logs.get(n, [])) + "\n")
    (directory / "meta.json").write_text(json.dumps(
        {"seed": SEED, "seconds": SECONDS, "gateway": "gw"}))
    result = check_gw.check(directory)
    return {entry["name"]: entry["ok"] for entry in result["items"]}, result


def replace_frame(logs: dict[int, list[str]], node: int, msg_id: int, t_us: int,
                  new_data: bytes) -> None:
    prefix = f"N{node} RX t={t_us} id=0x{msg_id:03x} "
    for i, line in enumerate(logs[node]):
        if line.startswith(prefix):
            logs[node][i] = rx_line(node, t_us, msg_id, new_data)
            return
    raise AssertionError(f"frame {prefix} not found")


def get_frame(logs: dict[int, list[str]], node: int, msg_id: int, t_us: int) -> bytes:
    prefix = f"N{node} RX t={t_us} id=0x{msg_id:03x} "
    for line in logs[node]:
        if line.startswith(prefix):
            return bytes.fromhex(line.split("data=")[1])
    raise AssertionError(f"frame {prefix} not found")


def test_all_items_pass(tmp_path: Path, clean_logs):
    items, result = run_check(tmp_path, fresh(clean_logs))
    assert all(items.values()), result


def test_cluster_period_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    data = get_frame(logs, 3, 0x300, 10_000_000)
    dec = vg_ref.unpack(0x300, data)
    bad = vg_ref.pack_300((dec["counter"] + 5) & 15, dec["disp_speed_x10"], dec["soc_pct"],
                          dec["speed_valid"], dec["brake_warn"], dec["batt_low"],
                          dec["pack_power_kw"])
    replace_frame(logs, 3, 0x300, 10_000_000, bad)
    replace_frame(logs, 4, 0x300, 10_000_000, bad)
    items, _ = run_check(tmp_path, logs)
    assert not items["cluster-period"]


def test_signal_packing_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    data = get_frame(logs, 3, 0x300, 10_000_000)
    dec = vg_ref.unpack(0x300, data)
    bad = vg_ref.pack_300(dec["counter"], dec["disp_speed_x10"], dec["soc_pct"],
                          dec["speed_valid"], 1 - dec["brake_warn"], dec["batt_low"],
                          dec["pack_power_kw"])
    replace_frame(logs, 3, 0x300, 10_000_000, bad)
    replace_frame(logs, 4, 0x300, 10_000_000, bad)
    items, _ = run_check(tmp_path, logs)
    assert not items["signal-packing"]


def test_door_routing_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for node in (0, 1):
        for i, line in enumerate(logs[node]):
            if " id=0x210 " in line:
                t_us = int(line.split("t=")[1].split()[0])
                data = bytes.fromhex(line.split("data=")[1])
                dec = vg_ref.unpack(0x210, data)
                logs[node][i] = rx_line(node, t_us, 0x210,
                                        vg_ref.pack_210(3, dec["doors"]))
    items, _ = run_check(tmp_path, logs)
    assert not items["door-routing"]


def test_e2e_drop_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # The first 0x300 inside F2 uses the +40 km/h speed with SpeedValid = 1.
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 9_000_000 <= t_us <= 9_140_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], 650, dec["soc_pct"], 1,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["e2e-drop"]


def test_timeout_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 6_020_000 < t_us < 6_150_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], 0, dec["soc_pct"], 1,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["timeout"]


def test_firewall_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    fake = vg_ref.f3_fake(SEED)
    logs[0].append(rx_line(0, 12_500_000, 0x101, vg_ref.pack_101(
        1, fake["speed_x100"], fake["gear"], fake["rtd"])))
    logs[0].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    items, _ = run_check(tmp_path, logs)
    assert not items["firewall"]


def test_no_flood_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # A duplicate 0x310 on the body bus (gateway echo).
    for line in logs[4]:
        if " id=0x310 " in line and " t=5000000 " in line:
            data = line.split("data=")[1]
            logs[4].append(f"N4 RX t=5001000 id=0x310 dlc=8 data={data}")
            break
    logs[4].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    items, _ = run_check(tmp_path, logs)
    assert not items["no-flood"]


def band_logs(input_t_us: int, out_brake_warn: int) -> dict[int, list[str]]:
    """Small log with one BrakeFault transition at input_t_us and a 0x300 at 1.0 s."""
    logs: dict[int, list[str]] = {0: [], 1: [], 3: [], 4: []}
    counter101 = 0
    for t_us in range(200_000, 1_300_000, 10_000):
        counter101 = (counter101 + 1) & 15
        logs[1].append(rx_line(1, t_us, 0x101, vg_ref.pack_101(counter101, 0, 0, 0)))
    c130 = 0
    times = sorted(set(list(range(200_000, 1_300_000, 20_000)) + [input_t_us]))
    for t_us in times:
        c130 = (c130 + 1) & 15
        brake = 1 if t_us >= input_t_us else 0
        logs[0].append(rx_line(0, t_us, 0x130, vg_ref.pack_130(c130, brake, 0)))
    # 0x300 frames: 0.5, 0.75, 1.0 (the tested one), 1.25 s.
    c300 = 0
    for t3, brake in ((500_000, 0), (750_000, 0), (1_000_000, out_brake_warn),
                      (1_250_000, 1)):
        c300 = (c300 + 1) & 15
        data = vg_ref.pack_300(c300, 0, 0, 1, brake, 1, 0)
        logs[3].append(rx_line(3, t3, 0x300, data))
    return logs


def test_band_0_5ms_before_both_values_pass(tmp_path: Path):
    for out_warn in (0, 1):
        logs = band_logs(999_500, out_warn)
        items, _ = run_check(tmp_path, logs)
        assert items["signal-packing"], out_warn


def test_band_3ms_before_only_new_value_passes(tmp_path: Path):
    logs_old = band_logs(997_000, 0)
    items_old, _ = run_check(tmp_path, logs_old)
    assert not items_old["signal-packing"]
    logs_new = band_logs(997_000, 1)
    items_new, _ = run_check(tmp_path, logs_new)
    assert items_new["signal-packing"]
