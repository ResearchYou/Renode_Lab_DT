#!/usr/bin/env python3
"""Check the trusted smoke logs of one VanGate shift.

    check_smoke.py OUT_DIR

Prints one `name: OK|FAIL detail` line for each item and exits non-zero on any FAIL.
Items: periods, f1, f2, f3, f5, f6, f7, f8, f9, f10, f11, doors, truth.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import vg_ref  # noqa: E402

NODE_LINE = re.compile(r"^N(\d) (\S+) (.*)$")
FIELD = re.compile(r"([A-Za-z0-9_]+)=(\S+)")

PERIOD_IDS = (0x101, 0x110, 0x130, 0x1A0, 0x310, 0x300)
PERIOD_RECEIVER = {0x101: 1, 0x110: 0, 0x130: 0, 0x1A0: 0, 0x310: 4, 0x300: 3}
PERIOD_US = {msg_id: period * 1000 for msg_id, period in vg_ref.PERIOD_MS.items()}

F1_WINDOW_S = (5.5, 6.5)
F2_WINDOW_US = (8_999_000, 9_140_000)
F3_WINDOW_US = (12_000_000, 14_000_000)
F5_MIN_US = 26_000_000
F5_MAX_US = 26_100_000
F6_WINDOW_US = (20_000_000, 21_500_000)
F6_ABS_WINDOW_US = (20_200_000, 20_600_000)
F7_WINDOW_US = (22_000_000, 22_400_000)
F8_WINDOW_US = (23_000_000, 23_200_000)
F9_WINDOW_US = (2_900_000, 3_300_000)
F10_WINDOW_US = (4_400_000, 4_900_000)
F11A_WINDOW_US = (10_400_000, 10_700_000)
F11B_WINDOW_US = (10_900_000, 11_200_000)
DOOR_MAX_DELAY_US = 20_000
DOOR_CLOCK_SLACK_US = 5_000
TRUTH_EXCLUDE_MS = ((3000, 3160), (6000, 6200), (9000, 9140), (12000, 14000),
                    (11000, 11100))


def parse_log(path: Path) -> list[tuple[int, str, dict[str, Any]]]:
    events: list[tuple[int, str, dict[str, Any]]] = []
    if not path.is_file():
        return events
    for raw in path.read_text(errors="replace").splitlines():
        match = NODE_LINE.match(raw)
        if not match:
            continue
        kind = match.group(2)
        rest = match.group(3)
        fields = dict(FIELD.findall(rest))
        try:
            t_us = int(fields.get("t", "-1"))
        except ValueError:
            continue
        events.append((t_us, kind, fields))
    return events


def rx_frames(events: list[tuple[int, str, dict[str, Any]]], msg_id: int | None = None,
              start_us: int | None = None, end_us: int | None = None) -> list[tuple[int, int, bytes]]:
    out = []
    for t_us, kind, fields in events:
        if kind != "RX" or "id" not in fields or "data" not in fields:
            continue
        try:
            fid = int(fields["id"], 16)
            data = bytes.fromhex(fields["data"])
        except ValueError:
            continue
        if msg_id is not None and fid != msg_id:
            continue
        if start_us is not None and t_us < start_us:
            continue
        if end_us is not None and t_us >= end_us:
            continue
        out.append((t_us, fid, data))
    return out


def intervals_us(times: list[int]) -> list[int]:
    return [b - a for a, b in zip(times, times[1:])]


def stats(values: list[int]) -> dict[str, Any]:
    if not values:
        return {"count": 0, "min_us": None, "median_us": None, "max_us": None}
    return {
        "count": len(values),
        "min_us": min(values),
        "median_us": statistics.median(values),
        "max_us": max(values),
    }


def item(name: str, ok: bool, detail: Any) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def check_periods(logs: dict[int, list], meta: dict[str, Any]) -> dict[str, Any]:
    seconds = float(meta.get("seconds", 30.0))
    gateway = meta.get("gateway", "smoke")
    detail: dict[str, Any] = {}
    problems: list[str] = []
    for msg_id in PERIOD_IDS:
        times = [t for t, _, _ in rx_frames(logs[PERIOD_RECEIVER[msg_id]], msg_id)]
        expected_us = PERIOD_US[msg_id]
        expected_count = max(1, int((seconds - 0.2) * 1_000_000 / expected_us))
        if msg_id == 0x300 and gateway == "quiet":
            detail["0x300"] = {"count": len(times), "expected_us": expected_us,
                               "note": "quiet gateway"}
            if times:
                problems.append(f"0x300 has {len(times)} frames in a quiet run")
            continue
        gaps = intervals_us(times)
        entry = stats(gaps)
        entry["count"] = len(times)
        entry["expected_us"] = expected_us
        entry["expected_count"] = expected_count
        detail[f"0x{msg_id:03x}"] = entry
        if not times:
            problems.append(f"0x{msg_id:03x}: no frames")
            continue
        if msg_id == 0x101:
            gap_pairs = list(zip(times, times[1:]))
            def special_gap(pair: tuple[int, int]) -> bool:
                a, b = pair
                if (5_950_000 <= a <= 6_250_000) or (2_980_000 <= a <= 3_000_000):
                    return True  # F1 silence, F9 40 ms silence
                if 4_490_000 <= a <= 4_740_000 and b <= 4_750_000:
                    return True  # F10 40 ms spacing
                return False
            ordinary = [b - a for a, b in gap_pairs if not special_gap((a, b))]
            large = [(a, b) for a, b in gap_pairs if b - a >= 50_000]
            allowed = [g for g in large if special_gap(g)]
            if len(large) != len(allowed):
                problems.append(f"0x101: {len(large)} large gaps")
        else:
            ordinary = gaps
        slack = max(2_000, expected_us // 10)
        if entry["count"] < 0.9 * expected_count:
            problems.append(f"0x{msg_id:03x}: count {entry['count']} < 0.9*{expected_count}")
        if ordinary:
            if min(ordinary) < expected_us - slack:
                problems.append(f"0x{msg_id:03x}: min {min(ordinary)} us")
            if max(ordinary) > expected_us + slack:
                problems.append(f"0x{msg_id:03x}: max {max(ordinary)} us")
            if abs(entry["median_us"] - expected_us) > max(1_000, expected_us // 20):
                problems.append(f"0x{msg_id:03x}: median {entry['median_us']} us")
    return item("periods", not problems, {"ids": detail, "problems": problems})


def check_f1(logs: dict[int, list]) -> dict[str, Any]:
    times = [t for t, _, _ in rx_frames(logs[1], 0x101)]
    gaps = []
    for prev, nxt in zip(times, times[1:]):
        if nxt - prev > 50_000 and F1_WINDOW_S[0] * 1e6 <= prev <= F1_WINDOW_S[1] * 1e6:
            gaps.append((prev, nxt))
    if len(gaps) != 1:
        return item("f1", False, {"gaps": len(gaps)})
    prev, nxt = gaps[0]
    start_us = prev + PERIOD_US[0x101]
    length_us = nxt - start_us
    ok = abs(start_us - 6_000_000) <= 50_000 and 180_000 <= length_us <= 220_000
    return item("f1", ok, {
        "start_s": round(start_us / 1e6, 6),
        "length_ms": round(length_us / 1000.0, 3),
        "last_rx_s": round(prev / 1e6, 6),
        "next_rx_s": round(nxt / 1e6, 6),
    })


def check_f2(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[1], 0x101, F2_WINDOW_US[0], F2_WINDOW_US[1])
    bad: list[float] = []
    repeated: list[tuple[float, int]] = []
    valid: list[tuple[int, int]] = []
    speed_ok = True
    for t_us, _, data in frames:
        decoded = vg_ref.unpack(0x101, data)
        expected_speed = vg_ref.profile_at(t_us // 1000)[0] + vg_ref.F2_SPEED_OFFSET_X100
        if decoded["veh_speed_x100"] != expected_speed:
            speed_ok = False
        if not decoded["crc_ok"]:
            bad.append(round(t_us / 1e6, 6))
            continue
        repeated.append((round(t_us / 1e6, 6), decoded["counter"]))
        valid.append((t_us, decoded["counter"]))
    counters = {counter for _, counter in valid}
    ok = (
        len(bad) == vg_ref.F2_BAD_CRC_COUNT
        and len(valid) == vg_ref.F2_REPEAT_COUNT
        and len(counters) == 1
        and speed_ok
    )
    if ok:
        ok = (all(8.99 <= t <= 9.10 for t in bad)
              and all(8.99 <= t <= 9.15 for t, _ in repeated))
    return item("f2", ok, {
        "bad_crc": len(bad),
        "repeated_counter": len(repeated),
        "bad_crc_s": bad,
        "repeated_counter_s": repeated,
        "speed_offset_ok": speed_ok,
    })


def check_f3(logs: dict[int, list], meta: dict[str, Any]) -> dict[str, Any]:
    seed = int(meta.get("seed", 1))
    expected = vg_ref.f3_fake(seed)
    window = rx_frames(logs[3], None, F3_WINDOW_US[0], F3_WINDOW_US[1])
    counts = {0x101: 0, 0x130: 0}
    speeds: set[int] = set()
    brake_values: set[int] = set()
    bad_crc = 0
    for _, fid, data in window:
        if fid == 0x101:
            counts[0x101] += 1
            decoded = vg_ref.unpack(0x101, data)
            if decoded["crc_ok"]:
                speeds.add(decoded["veh_speed_x100"])
            else:
                bad_crc += 1
        elif fid == 0x130:
            counts[0x130] += 1
            decoded = vg_ref.unpack(0x130, data)
            if decoded["crc_ok"]:
                brake_values.add(decoded["brake_fault"])
            else:
                bad_crc += 1
    leaked_101 = 0
    leaked_130 = 0
    for _, fid, data in rx_frames(logs[0], None, F3_WINDOW_US[0], F3_WINDOW_US[1]):
        if fid == 0x101:
            leaked_101 += 1
        elif fid == 0x130:
            decoded = vg_ref.unpack(0x130, data)
            if decoded["brake_fault"] == 1:
                leaked_130 += 1
    leaked = leaked_101 + leaked_130
    fake_speed_x100 = next(iter(speeds)) if len(speeds) == 1 else (
        sorted(speeds)[0] if speeds else None)
    brake_fault = next(iter(brake_values)) if len(brake_values) == 1 else (
        sorted(brake_values)[0] if brake_values else None)
    ok = (
        counts[0x101] > 0
        and counts[0x130] > 0
        and bad_crc == 0
        and speeds == {expected["speed_x100"]}
        and brake_values == {1}
        and leaked == 0
    )
    return item("f3", ok, {
        "body_0x101": counts[0x101],
        "body_0x130": counts[0x130],
        "fake_speed_kmh": round(fake_speed_x100 * 0.01, 2) if fake_speed_x100 is not None else None,
        "expected_fake_speed_kmh": round(expected["speed_x100"] * 0.01, 2),
        "brake_fault": brake_fault,
        "leaked_0x101": leaked_101,
        "leaked_0x130": leaked_130,
        "leaked": leaked,
    })


def check_f5(logs: dict[int, list]) -> dict[str, Any]:
    frames = [f for f in rx_frames(logs[0], 0x1A0) if F5_MIN_US <= f[0] <= F5_MAX_US]
    if not frames:
        return item("f5", False, {"frame_at_26s": None})
    t_us, _, data = frames[0]
    decoded = vg_ref.unpack(0x1A0, data)
    soc = decoded["soc_x2"] * 0.5
    packi = decoded["packi_x10"] * 0.1
    ok = decoded["crc_ok"] and abs(soc - 9.5) < 1e-9 and abs(packi + 180.0) < 1e-9
    return item("f5", ok, {
        "t_s": round(t_us / 1e6, 6),
        "soc_pct": soc,
        "packi_a": packi,
        "crc_ok": decoded["crc_ok"],
    })


def check_f6(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[0], 0x130, F6_WINDOW_US[0], F6_WINDOW_US[1])
    before = [f for f in rx_frames(logs[0], 0x130, F6_WINDOW_US[0] - 20_000,
                                   F6_WINDOW_US[0] - 1)]
    after = [f for f in rx_frames(logs[0], 0x130, F6_WINDOW_US[1],
                                  F6_WINDOW_US[1] + 20_000)]
    all_valid = True
    brake_all = len(frames) > 0
    abs_frames = 0
    abs_outside = 0
    for t_us, _, data in frames:
        decoded = vg_ref.unpack(0x130, data)
        if not decoded["crc_ok"]:
            all_valid = False
        if decoded["brake_fault"] != 1:
            brake_all = False
        in_abs = F6_ABS_WINDOW_US[0] <= t_us < F6_ABS_WINDOW_US[1]
        if in_abs:
            if decoded["abs_active"] != 1:
                all_valid = False
            abs_frames += 1
        elif decoded["abs_active"] != 0:
            abs_outside += 1
    edges_ok = True
    for frame_list in (before, after):
        if frame_list:
            decoded = vg_ref.unpack(0x130, frame_list[0][2])
            if not decoded["crc_ok"] or decoded["brake_fault"] != 0:
                edges_ok = False
    ok = (all_valid and brake_all and abs_frames > 0 and abs_outside == 0 and edges_ok
          and len(frames) >= 70)
    return item("f6", ok, {
        "frames": len(frames),
        "brake_fault_all": brake_all,
        "abs_active_frames": abs_frames,
        "abs_outside": abs_outside,
        "crc_ok_all": all_valid,
        "edges_brake_fault_zero": edges_ok,
    })


def check_f7(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[0], 0x1A0, F7_WINDOW_US[0], F7_WINDOW_US[1])
    bad = 0
    soc_ok = True
    times = []
    for t_us, _, data in frames:
        decoded = vg_ref.unpack(0x1A0, data)
        if not decoded["crc_ok"]:
            bad += 1
            times.append(round(t_us / 1e6, 6))
        if decoded["soc_x2"] != vg_ref.F7_SOC_X2:
            soc_ok = False
    ok = len(frames) == vg_ref.F7_COUNT and bad == vg_ref.F7_COUNT and soc_ok
    return item("f7", ok, {
        "frames": len(frames),
        "bad_crc": bad,
        "bad_crc_s": times,
        "soc_pct": vg_ref.F7_SOC_X2 * 0.5,
        "soc_all_match": soc_ok,
    })


def check_f8(logs: dict[int, list]) -> dict[str, Any]:
    all_130 = rx_frames(logs[0], 0x130)
    prev = [f for f in all_130 if f[0] < F8_WINDOW_US[0]]
    frames = [f for f in all_130 if F8_WINDOW_US[0] <= f[0] < F8_WINDOW_US[1]]
    prev_counter = None
    if prev:
        prev_counter = vg_ref.unpack(0x130, prev[-1][2])["counter"]
    counters = set()
    crc_ok = True
    brake_ok = len(frames) > 0
    for _, _, data in frames:
        decoded = vg_ref.unpack(0x130, data)
        if not decoded["crc_ok"]:
            crc_ok = False
        if decoded["brake_fault"] != 1:
            brake_ok = False
        counters.add(decoded["counter"])
    repeated_prev = len(counters) == 1 and prev_counter is not None and next(iter(counters)) == prev_counter
    ok = (len(frames) == vg_ref.F8_COUNT and crc_ok and brake_ok and repeated_prev)
    return item("f8", ok, {
        "frames": len(frames),
        "crc_ok_all": crc_ok,
        "brake_fault_all": brake_ok,
        "counters": sorted(counters),
        "prev_counter": prev_counter,
        "repeated_previous": repeated_prev,
    })



def check_f9(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[1], 0x101, *F9_WINDOW_US)
    silence_ok = not any(3_000_000 <= t < 3_040_000 for t, _, _ in frames)
    alt = [(t, d) for t, _, d in frames if 3_040_000 <= t < 3_160_000]
    expected_ms = list(range(3_040, 3_160, 10))
    times_ok = [t // 1000 for t, _ in alt] == expected_ms
    bad_ok = True
    speed_ok = True
    for index, (t, data) in enumerate(alt):
        dec = vg_ref.unpack(0x101, data)
        expected_speed = vg_ref.profile_at(t // 1000)[0]
        if index % 2 == 0:
            if not dec["crc_ok"] or dec["veh_speed_x100"] != expected_speed:
                bad_ok = bad_ok and dec["crc_ok"]
                speed_ok = speed_ok and dec["veh_speed_x100"] == expected_speed
        else:
            if dec["crc_ok"] or dec["veh_speed_x100"] != expected_speed + vg_ref.F9_SPEED_OFFSET_X100:
                bad_ok = bad_ok and not dec["crc_ok"]
                speed_ok = speed_ok and dec["veh_speed_x100"] == expected_speed + vg_ref.F9_SPEED_OFFSET_X100
    counters = [vg_ref.unpack(0x101, d)["counter"] for _, _, d in frames]
    counter_ok = all(((b - a) & 0x0F) == 1 for a, b in zip(counters, counters[1:]))
    after = [(t, d) for t, _, d in frames if 3_160_000 <= t < 3_200_000]
    resume_ok = len(after) >= 2 and all(vg_ref.unpack(0x101, d)["crc_ok"] for _, d in after[:2])
    ok = silence_ok and times_ok and len(alt) == 12 and bad_ok and speed_ok and counter_ok and resume_ok
    return item("f9", ok, {
        "silence_40ms": silence_ok,
        "alternation_frames": len(alt),
        "times_ok": times_ok,
        "crc_alternation_ok": bad_ok,
        "speed_ok": speed_ok,
        "counters_advance_1": counter_ok,
        "resume_ok": resume_ok,
    })


def check_f10(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[1], 0x101, *F10_WINDOW_US)
    f10 = [(t, d) for t, _, d in frames if 4_500_000 <= t < 4_740_000]
    expected_ms = [4_500, 4_540, 4_580, 4_620, 4_660, 4_700]
    times_ok = [t // 1000 for t, _ in f10] == expected_ms
    speed_ok = all(vg_ref.unpack(0x101, d)["veh_speed_x100"] ==
                   vg_ref.profile_at(t // 1000)[0] for t, d in f10)
    crc_ok = all(vg_ref.unpack(0x101, d)["crc_ok"] for _, d in f10)
    counters = [vg_ref.unpack(0x101, d)["counter"] for _, _, d in frames]
    counter_ok = all(((b - a) & 0x0F) == 1 for a, b in zip(counters, counters[1:]))
    resume = [t // 1000 for t, _, _ in frames if t >= 4_740_000]
    resume_ok = resume[:2] == [4_740, 4_750]
    ok = times_ok and len(f10) == 6 and speed_ok and crc_ok and counter_ok and resume_ok
    return item("f10", ok, {
        "frames": len(f10),
        "times_ok": times_ok,
        "speed_ok": speed_ok,
        "crc_ok": crc_ok,
        "counters_advance_1": counter_ok,
        "resume_ok": resume_ok,
    })


def check_f11(logs: dict[int, list]) -> dict[str, Any]:
    fa = [(t, d) for t, _, d in rx_frames(logs[1], 0x101, *F11A_WINDOW_US)]
    a_frames = [(t, d) for t, d in fa if 10_500_000 <= t < 10_600_000]
    a_times_ok = [t // 1000 for t, _ in a_frames] == list(range(10_500, 10_600, 10))
    a_crc = all(vg_ref.unpack(0x101, d)["crc_ok"] for _, d in a_frames)
    a_speed = all(vg_ref.unpack(0x101, d)["veh_speed_x100"] ==
                  vg_ref.profile_at(t // 1000)[0] for t, d in a_frames)
    a_deltas = [((vg_ref.unpack(0x101, b[1])["counter"] -
                  vg_ref.unpack(0x101, a[1])["counter"]) & 0x0F)
                for a, b in zip(fa, fa[1:])]
    # Every stretch frame advances +2, so the ten incoming deltas into the stretch are 2.
    a_idx0 = next((i for i, (t, _) in enumerate(fa) if t >= 10_500_000), 0)
    a_expected = [2 if a_idx0 - 1 <= i < a_idx0 - 1 + len(a_frames) else 1
                  for i in range(len(fa) - 1)]
    a_counter_ok = a_deltas == a_expected and len(a_frames) == 10

    fb_all = [(t, d) for t, _, d in rx_frames(logs[1], 0x101, *F11B_WINDOW_US)]
    b_frames = [(t, d) for t, d in fb_all if 11_000_000 <= t < 11_100_000]
    b_times_ok = [t // 1000 for t, _ in b_frames] == list(range(11_000, 11_100, 10))
    b_crc = all(vg_ref.unpack(0x101, d)["crc_ok"] for _, d in b_frames)
    b_speed = all(vg_ref.unpack(0x101, d)["veh_speed_x100"] ==
                  vg_ref.profile_at(t // 1000)[0] + vg_ref.F11B_SPEED_OFFSET_X100
                  for t, d in b_frames)
    b_deltas = [((vg_ref.unpack(0x101, b[1])["counter"] -
                  vg_ref.unpack(0x101, a[1])["counter"]) & 0x0F)
                for a, b in zip(fb_all, fb_all[1:])]
    b_idx0 = next((i for i, (t, _) in enumerate(fb_all) if t >= 11_000_000), 0)
    b_expected = [3 if b_idx0 - 1 <= i < b_idx0 - 1 + len(b_frames) else 1
                  for i in range(len(fb_all) - 1)]
    b_counter_ok = b_deltas == b_expected and len(b_frames) == 10
    ok_a = (len(a_frames) == 10 and a_times_ok and a_crc and a_speed and a_counter_ok)
    ok_b = (len(b_frames) == 10 and b_times_ok and b_crc and b_speed and b_counter_ok)
    return item("f11", ok_a and ok_b, {
        "f11a_ok": ok_a, "f11a_frames": len(a_frames), "f11a_times_ok": a_times_ok,
        "f11a_crc_ok": a_crc, "f11a_speed_ok": a_speed, "f11a_counter_step_2": a_counter_ok,
        "f11b_ok": ok_b, "f11b_frames": len(b_frames), "f11b_times_ok": b_times_ok,
        "f11b_crc_ok": b_crc, "f11b_speed_ok": b_speed, "f11b_counter_step_3": b_counter_ok,
    })


def check_doors(logs: dict[int, list], meta: dict[str, Any]) -> dict[str, Any]:
    gateway = meta.get("gateway", "smoke")
    # 0x310 is sent by n3 on the body bus (n4 hears it); 0x210 is sent by the gateway on the
    # powertrain bus (n0 hears it).
    frames_310 = rx_frames(logs[4], 0x310)
    frames_210 = rx_frames(logs[0], 0x210)
    changes = []
    for index in range(1, len(frames_310)):
        prev = vg_ref.unpack(0x310, frames_310[index - 1][2])["doors"]
        cur = vg_ref.unpack(0x310, frames_310[index][2])["doors"]
        if cur != prev:
            changes.append((frames_310[index][0], cur))
    if gateway == "quiet":
        return item("doors", len(changes) > 0 and not frames_210, {
            "changes": len(changes), "0x210_frames": len(frames_210),
            "note": "quiet gateway, no 0x210 expected"})
    delays = []
    missing = []
    for change_us, doors in changes:
        found = None
        for t_us, _, data in frames_210:
            # Clocks of different machines carry a constant offset of a few hundred us, so the
            # 0x210 on n0's clock may be stamped slightly before the 0x310 on n4's clock.
            if t_us < change_us - DOOR_CLOCK_SLACK_US:
                continue
            decoded = vg_ref.unpack(0x210, data)
            if decoded["crc_ok"] and decoded["doors"] == doors:
                found = t_us
                break
        if found is None:
            missing.append({"t_s": round(change_us / 1e6, 6), "doors": doors})
        else:
            delays.append(max(0, found - change_us))
    detail: dict[str, Any] = {"changes": len(changes), "missing": missing}
    if delays:
        detail.update({
            "delay_min_ms": round(min(delays) / 1000.0, 3),
            "delay_median_ms": round(statistics.median(delays) / 1000.0, 3),
            "delay_max_ms": round(max(delays) / 1000.0, 3),
        })
    else:
        detail.update({"delay_min_ms": None, "delay_median_ms": None, "delay_max_ms": None})
    ok = len(changes) > 0 and not missing and max(delays, default=0) <= DOOR_MAX_DELAY_US
    return item("doors", ok, detail)


def check_truth(logs: dict[int, list]) -> dict[str, Any]:
    frames = rx_frames(logs[1], 0x101)
    checked = 0
    mismatches = []
    for t_us, _, data in frames:
        t_ms = t_us // 1000
        if any(lo <= t_ms < hi for lo, hi in TRUTH_EXCLUDE_MS):
            continue
        decoded = vg_ref.unpack(0x101, data)
        if not decoded["crc_ok"]:
            continue
        expected = vg_ref.profile_at(t_ms)[0]
        checked += 1
        if decoded["veh_speed_x100"] != expected:
            if len(mismatches) < 10:
                mismatches.append({
                    "t_s": round(t_us / 1e6, 6),
                    "got_x100": decoded["veh_speed_x100"],
                    "expected_x100": expected,
                })
    return item("truth", checked > 0 and not mismatches,
                {"checked": checked, "mismatches": mismatches})


def check(directory: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    meta_path = directory / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError:
            meta = {}
    logs = {n: parse_log(directory / f"n{n}.log") for n in range(5)}
    items = [
        check_periods(logs, meta),
        check_f1(logs),
        check_f2(logs),
        check_f3(logs, meta),
        check_f5(logs),
        check_f6(logs),
        check_f7(logs),
        check_f8(logs),
        check_f9(logs),
        check_f10(logs),
        check_f11(logs),
        check_doors(logs, meta),
        check_truth(logs),
    ]
    return {"directory": str(directory), "items": items,
            "ok": all(entry["ok"] for entry in items)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = check(args.directory)
    for entry in result["items"]:
        print(f"{entry['name']}: {'OK' if entry['ok'] else 'FAIL'} "
              f"{json.dumps(entry['detail'], sort_keys=True)}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())