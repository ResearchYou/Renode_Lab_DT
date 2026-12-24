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
import vg_uds_ref  # noqa: E402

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
        elif vg_ref.F9_START_MS <= t_ms < vg_ref.F9_END_MS:
            if t_ms < vg_ref.F9_ALT_START_MS:
                continue
            bad = ((t_ms - vg_ref.F9_ALT_START_MS) // 10) % 2 == 1
            if bad:
                speed += vg_ref.F9_SPEED_OFFSET_X100
            counter101 = (counter101 + 1) & 15
            data = bytearray(vg_ref.pack_101(counter101, speed, gear, rtd))
            if bad:
                data[7] ^= 0xFF
            add_pt(1, t_us, 0x101, bytes(data))
        elif vg_ref.F10_START_MS <= t_ms < vg_ref.F10_END_MS:
            if (t_ms - vg_ref.F10_START_MS) % vg_ref.F10_PERIOD_MS != 0:
                continue
            counter101 = (counter101 + 1) & 15
            add_pt(1, t_us, 0x101, vg_ref.pack_101(counter101, speed, gear, rtd))
        elif vg_ref.F11A_START_MS <= t_ms < vg_ref.F11A_END_MS:
            counter101 = (counter101 + 2) & 15
            add_pt(1, t_us, 0x101, vg_ref.pack_101(counter101, speed, gear, rtd))
        elif vg_ref.F11B_START_MS <= t_ms < vg_ref.F11B_END_MS:
            speed += vg_ref.F11B_SPEED_OFFSET_X100
            counter101 = (counter101 + 3) & 15
            add_pt(1, t_us, 0x101, vg_ref.pack_101(counter101, speed, gear, rtd))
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
    append_uds_clean(logs)
    for n in logs:
        logs[n].sort(key=lambda line: int(line.split("t=")[1].split()[0]))
    return logs


def uds_line(node: int, t_us: int, direction: str, data: bytes) -> str:
    return f"N{node} UDS t={t_us} {direction}={data.hex()}"


def append_uds_clean(logs: dict[int, list[str]]) -> None:
    """A clean diagnostic transcript as the reference tester/gateway produce it."""
    server = vg_uds_ref.UdsServer(SEED)
    t = 16_000_000

    def exchange(t0: int, req: bytes, *, wrong_key: bool = False,
                 drops: list[int] | None = None) -> tuple[int, bytes]:
        nonlocal t
        tx_frame = vg_uds_ref.encode_sf(req)
        logs[4].append(uds_line(4, t0, "tx", tx_frame))
        logs[3].append(rx_line(3, t0, 0x7E0, tx_frame))
        resp = server.handle(t0 + 1000, req, drops)
        rx_t = t0 + 1000
        if len(resp) <= 7:
            frame = vg_uds_ref.encode_sf(resp)
            logs[4].append(uds_line(4, rx_t, "rx", frame))
            logs[3].append(rx_line(3, rx_t, 0x7E8, frame))
            logs[4].append(rx_line(4, rx_t, 0x7E8, frame))
            t = rx_t
            return rx_t, resp
        frames = vg_uds_ref.segment(resp)
        logs[4].append(uds_line(4, rx_t, "rx", frames[0]))
        logs[3].append(rx_line(3, rx_t, 0x7E8, frames[0]))
        logs[4].append(rx_line(4, rx_t, 0x7E8, frames[0]))
        fc_t = rx_t + 1000
        fc = vg_uds_ref.encode_fc(0, 5)
        logs[4].append(uds_line(4, fc_t, "tx", fc))
        logs[3].append(rx_line(3, fc_t, 0x7E0, fc))
        cf_t = fc_t + 1000
        for frame in frames[1:]:
            logs[4].append(uds_line(4, cf_t, "rx", frame))
            logs[3].append(rx_line(3, cf_t, 0x7E8, frame))
            logs[4].append(rx_line(4, cf_t, 0x7E8, frame))
            cf_t += 5000
        t = cf_t
        return rx_t, resp

    # session + reads + locked write
    exchange(t, bytes([0x10, 0x03]))
    t += 20_000
    exchange(t, bytes([0x22, 0xF1, 0x90]))
    t += 20_000
    exchange(t, bytes([0x22, 0xF1, 0x95]))
    t += 20_000
    exchange(t, bytes([0x2E, 0xD0, 0x10, 0x00, 0x05]))
    t += 20_000
    # three wrong keys
    for _ in range(3):
        _, seed_resp = exchange(t, bytes([0x27, 0x01]))
        seed = int.from_bytes(seed_resp[2:6], "big")
        t += 10_000
        key = vg_uds_ref.seed_key(seed) ^ 0xA5A5A5A5
        _, resp = exchange(t, bytes([0x27, 0x02]) + key.to_bytes(4, "big"))
        t += 10_000
    # 0x37 during delay
    exchange(t, bytes([0x27, 0x01]))
    t += 2_100_000
    _, seed_resp = exchange(t, bytes([0x27, 0x01]))
    seed = int.from_bytes(seed_resp[2:6], "big")
    t += 10_000
    exchange(t, bytes([0x27, 0x02]) + vg_uds_ref.seed_key(seed).to_bytes(4, "big"))
    t += 20_000
    exchange(t, bytes([0x2E, 0xD0, 0x10, 0x00, 0x05]))
    t += 20_000
    def parse_lines(lines: list[str]):
        out = []
        for line in lines:
            m = check_gw.NODE_LINE.match(line)
            if not m:
                continue
            fields = dict(check_gw.FIELD.findall(m.group(3)))
            out.append((int(fields.get("t", "-1")), m.group(2), fields))
        return out
    drops = check_gw.expected_drop_counters({0: parse_lines(logs[0]), 1: parse_lines(logs[1])}, t)
    exchange(t, bytes([0x22, 0xD0, 0x01]), drops=drops)
    t += 5_200_000
    exchange(t, bytes([0x2E, 0xD0, 0x10, 0x00, 0x07]))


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



def test_timeout_f9_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 3_040_000 <= t_us <= 3_150_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], dec["disp_speed_x10"], dec["soc_pct"], 1,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["timeout"]


def test_timeout_f10_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 4_540_000 <= t_us <= 4_720_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], dec["disp_speed_x10"], dec["soc_pct"], 1,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["timeout"]


def test_timeout_f11a_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 10_500_000 <= t_us <= 10_650_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], 0, dec["soc_pct"], 0,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["timeout"]


def test_e2e_drop_f11_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for line in logs[3]:
        if " id=0x300 " in line:
            t_us = int(line.split("t=")[1].split()[0])
            if 11_000_000 <= t_us <= 11_090_000:
                dec = vg_ref.unpack(0x300, bytes.fromhex(line.split("data=")[1]))
                bad = vg_ref.pack_300(dec["counter"], 900, dec["soc_pct"], 1,
                                      dec["brake_warn"], dec["batt_low"], dec["pack_power_kw"])
                replace_frame(logs, 3, 0x300, t_us, bad)
                break
    items, _ = run_check(tmp_path, logs)
    assert not items["e2e-drop"]


def test_door_gap_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Drop all periodic 0x210 frames between 1.0 and 1.3 s: a gap > 100 ms + BAND + 10 ms.
    for node in (0, 1):
        logs[node] = [line for line in logs[node]
                      if not (" id=0x210 " in line and
                              1_000_000 <= int(line.split("t=")[1].split()[0]) <= 1_300_000)]
    items, _ = run_check(tmp_path, logs)
    assert not items["door-routing"]



def test_uds_session_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[4]):
        if " UDS " in line and "tx=02" in line and "1003" not in line:
            pass
    # Make the post-S3 0x2E succeed instead of being refused.
    for i, line in enumerate(logs[4]):
        if " UDS " in line and " tx=052ed0100007" in line:
            logs[4][i] = "N4 UDS t=24000000 tx=022ed0100007"
        if " UDS " in line and " rx=03" in line:
            t = int(line.split("t=")[1].split()[0])
            if t > 23_000_000:
                logs[4][i] = uds_line(4, t, "rx", vg_uds_ref.encode_sf(bytes([0x6E, 0xD0, 0x10])))
    items, _ = run_check(tmp_path, logs)
    assert not items["uds-session"]


def test_uds_read_fails_vin(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[4]):
        if " UDS " in line and " rx=101462f190574741" in line:
            # FF of the 20-byte VIN response: shorten the length field to 19.
            t = int(line.split("t=")[1].split()[0])
            data = bytearray(bytes.fromhex(line.split("rx=")[1].strip()))
            data[1] = 19
            logs[4][i] = uds_line(4, t, "rx", bytes(data))
            break
    items, _ = run_check(tmp_path, logs)
    assert not items["uds-read"]


def test_uds_security_fails_locked_nrc(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    for i, line in enumerate(logs[4]):
        if " UDS " in line and " rx=037f2e33" in line:
            t = int(line.split("t=")[1].split()[0])
            logs[4][i] = uds_line(4, t, "rx", vg_uds_ref.encode_sf(bytes([0x7F, 0x2E, 0x31])))
            break
    items, _ = run_check(tmp_path, logs)
    assert not items["uds-security"]


def test_uds_timing_fails(tmp_path: Path, clean_logs):
    logs = fresh(clean_logs)
    # Move the F195 response 60 ms after its request.
    for i, line in enumerate(logs[4]):
        if " UDS " in line and " rx=0762f19556473033" in line:
            logs[4][i] = uds_line(4, int(line.split("t=")[1].split()[0]) + 60_000,
                                  "rx", bytes.fromhex("0762f19556473033"))
            break
    items, _ = run_check(tmp_path, logs)
    assert not items["uds-timing"]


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
