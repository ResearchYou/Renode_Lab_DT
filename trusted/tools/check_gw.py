#!/usr/bin/env python3
"""Judge a VanGate gateway from the trusted logs only (n0, n1, n3, n4).

    check_gw.py OUT_DIR

Prints one `id: PASS|FAIL detail` line per item and exits non-zero on a FAIL.
Items: cluster-period, signal-packing, door-routing, e2e-drop, timeout, firewall,
no-flood, uds-session, uds-read, uds-security, uds-timing.

Expected values are computed by replaying the PT frames the trusted receivers logged
through the R1-R3 model in vg_ref.py.  BAND is 1 ms plus the maximum measured clock
offset of the shift (A6: 235 us, run vg02-smoke-1; BAND = 1235 us).
"""

from __future__ import annotations

import argparse
import bisect
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import vg_ref  # noqa: E402
import vg_uds_ref  # noqa: E402

BAND_US = 1_235

NODE_LINE = re.compile(r"^N(\d) (\S+) (.*)$")
FIELD = re.compile(r"([A-Za-z0-9_]+)=(\S+)")

F1_WINDOW_US = (5_900_000, 6_400_000)
F2_WINDOW_US = (8_900_000, 9_300_000)
F3_WINDOW_US = (12_000_000, 14_000_000)
F7_WINDOW_US = (21_950_000, 22_500_000)
F8_WINDOW_US = (22_950_000, 23_300_000)
F9_WINDOW_US = (2_900_000, 3_400_000)
F10_WINDOW_US = (4_450_000, 4_950_000)
F11A_WINDOW_US = (10_450_000, 10_800_000)
F11B_WINDOW_US = (10_950_000, 11_200_000)
SIGNAL_EXCLUDE_US = (
    (2_950_000, 3_250_000),   # F9
    (4_450_000, 4_800_000),   # F10
    (5_900_000, 6_400_000),   # F1
    (8_950_000, 9_200_000),   # F2
    (10_950_000, 11_200_000),  # F11b
    (11_900_000, 14_100_000),  # F3
    (21_950_000, 22_600_000),  # F7
    (22_950_000, 23_300_000),  # F8
)
DOOR_210_MAX_GAP_US = 100_000 + BAND_US + 10_000
CLUSTER_START_US = 500_000


def parse_log(path: Path) -> list[tuple[int, str, dict[str, Any]]]:
    events: list[tuple[int, str, dict[str, Any]]] = []
    if not path.is_file():
        return events
    for raw in path.read_text(errors="replace").splitlines(keepends=True):
        if not raw.endswith("\n"):
            # A printk interrupted by the end of the RunFor: the line is incomplete.
            continue
        raw = raw.rstrip("\r\n")
        match = NODE_LINE.match(raw)
        if not match:
            continue
        kind = match.group(2)
        fields = dict(FIELD.findall(match.group(3)))
        try:
            t_us = int(fields.get("t", "-1"))
        except ValueError:
            continue
        events.append((t_us, kind, fields))
    return events


def rx_frames(events: list[tuple[int, str, dict[str, Any]]], msg_id: int | None = None,
              start_us: int | None = None, end_us: int | None = None
              ) -> list[tuple[int, int, bytes, int]]:
    out = []
    for t_us, kind, fields in events:
        if kind != "RX" or "id" not in fields or "data" not in fields:
            continue
        try:
            fid = int(fields["id"], 16)
            data = bytes.fromhex(fields["data"])
            dlc = int(fields.get("dlc", "8"))
        except ValueError:
            continue
        if msg_id is not None and fid != msg_id:
            continue
        if start_us is not None and t_us < start_us:
            continue
        if end_us is not None and t_us >= end_us:
            continue
        if len(data) < 8:
            data = data + bytes(8 - len(data))
        out.append((t_us, fid, data[:8], dlc))
    out.sort(key=lambda item: item[0])
    return out


def frame_detail(t_us: int, fid: int, data: bytes, **extra: Any) -> dict[str, Any]:
    out: dict[str, Any] = {"t_s": round(t_us / 1e6, 6), "id": f"0x{fid:03x}",
                           "data": data.hex()}
    out.update(extra)
    return out


class Timeline:
    """Expected 0x300 field values over time from the trusted PT frames (R1-R3)."""

    FIELDS = ("speed_valid", "disp_speed_x10", "soc_pct", "batt_low", "brake_warn",
              "pack_power_kw")

    def __init__(self, logs: dict[int, list[tuple[int, str, dict[str, Any]]]],
                 max_time_us: int) -> None:
        self.times: list[int] = [-1]
        self.states: list[dict[str, int]] = [self._initial()]
        self.recoveries: list[int] = []
        self.timeout_resets: list[int] = []
        self._build(logs, max_time_us)

    @staticmethod
    def _initial() -> dict[str, int]:
        return {"speed_valid": 0, "disp_speed_x10": 0, "soc_pct": 0, "batt_low": 1,
                "brake_warn": 0, "pack_power_kw": 0}

    def _emit(self, t_us: int, state: dict[str, int]) -> None:
        if state != self.states[-1]:
            self.times.append(t_us)
            self.states.append(dict(state))

    def _build(self, logs: dict[int, list[tuple[int, str, dict[str, Any]]]],
               max_time_us: int) -> None:
        e101 = vg_ref.E2EState()
        e130 = vg_ref.E2EState()
        e1a0 = vg_ref.E2EState()
        has_101 = False
        speed_x100 = 0
        last_101 = 0
        speed_valid = False
        good_after = 0
        next_timeout: int | None = None
        soc_x2 = 0
        packv_x10 = 0
        packi_x10 = 0
        brake_fault = 0

        def state() -> dict[str, int]:
            return {
                "speed_valid": 1 if speed_valid else 0,
                "disp_speed_x10": vg_ref.veh_to_disp_raw(speed_x100) if speed_valid else 0,
                "soc_pct": vg_ref.soc_x2_to_pct(soc_x2),
                "batt_low": vg_ref.batt_low(soc_x2),
                "brake_warn": 1 if brake_fault else 0,
                "pack_power_kw": vg_ref.pack_power_kw(packv_x10, packi_x10),
            }

        def do_timeout(t_to: int) -> None:
            nonlocal speed_valid, good_after, next_timeout
            speed_valid = False
            good_after = 0
            e101.reset()
            self.timeout_resets.append(t_to)
            next_timeout = None
            self._emit(t_to, state())

        events: list[tuple[int, int, bytes, int]] = []
        for t_us, fid, data, dlc in rx_frames(logs[1], 0x101):
            events.append((t_us, fid, data, dlc))
        for fid in (0x130, 0x1A0):
            for t_us, _, data, dlc in rx_frames(logs[0], fid):
                events.append((t_us, fid, data, dlc))
        events.sort(key=lambda item: item[0])

        for t_us, fid, data, dlc in events:
            while next_timeout is not None and next_timeout <= t_us:
                do_timeout(next_timeout)
            if fid == 0x101:
                result = e101.validate(dlc, vg_ref.DATA_ID[0x101], data)
                if result == "OK":
                    decoded = vg_ref.unpack(0x101, data)
                    has_101 = True
                    speed_x100 = decoded["veh_speed_x100"]
                    last_101 = t_us
                    next_timeout = t_us + 30001
                    if not speed_valid:
                        good_after += 1
                        if good_after >= 2:
                            speed_valid = True
                            good_after = 0
                            self.recoveries.append(t_us)
                else:
                    if not speed_valid:
                        good_after = 0
                self._emit(t_us, state())
            elif fid == 0x130:
                if e130.validate(dlc, vg_ref.DATA_ID[0x130], data) == "OK":
                    brake_fault = 1 if vg_ref.unpack(0x130, data)["brake_fault"] else 0
                    self._emit(t_us, state())
            elif fid == 0x1A0:
                if e1a0.validate(dlc, vg_ref.DATA_ID[0x1A0], data) == "OK":
                    decoded = vg_ref.unpack(0x1A0, data)
                    soc_x2 = decoded["soc_x2"]
                    packv_x10 = decoded["packv_x10"]
                    packi_x10 = decoded["packi_x10"]
                    self._emit(t_us, state())
        limit = max_time_us + BAND_US + 1
        while next_timeout is not None and next_timeout <= limit:
            do_timeout(next_timeout)

    def accepted(self, field: str, t_us: int) -> set[int]:
        low = t_us - BAND_US
        high = t_us + BAND_US
        i0 = max(0, bisect.bisect_left(self.times, low) - 1)
        i1 = bisect.bisect_right(self.times, high) - 1
        if i1 < i0:
            i1 = i0
        return {self.states[i][field] for i in range(i0, i1 + 1)}


def item(name: str, ok: bool, detail: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def make_fail(t_us: int, seen: Any, accepted: Any, inputs: list[dict[str, Any]],
              **extra: Any) -> dict[str, Any]:
    detail = {"t_s": round(t_us / 1e6, 6), "seen": seen, "accepted": accepted,
              "inputs": inputs}
    detail.update(extra)
    return detail


def check_cluster_period(logs: dict[int, list]) -> dict[str, Any]:
    frames = [f for f in rx_frames(logs[3], 0x300) if f[0] >= CLUSTER_START_US]
    if len(frames) < 2:
        return item("cluster-period", False, make_fail(
            frames[0][0] if frames else 0, f"{len(frames)} frames",
            "at least 2 frames from 0.5 s", []))
    intervals = []
    for prev, cur in zip(frames, frames[1:]):
        t = cur[0]
        interval = t - prev[0]
        intervals.append(interval)
        if not (45_000 <= interval <= 55_000):
            return item("cluster-period", False, make_fail(
                t, {"interval_us": interval}, {"interval_us": [45000, 55000]},
                [frame_detail(prev[0], 0x300, prev[2]), frame_detail(cur[0], 0x300, cur[2])]))
        counter_prev = vg_ref.unpack(0x300, prev[2])["counter"]
        counter_cur = vg_ref.unpack(0x300, cur[2])["counter"]
        delta = (counter_cur - counter_prev) & 0x0F
        if delta != 1:
            return item("cluster-period", False, make_fail(
                t, {"counter": counter_cur, "delta": delta}, {"delta": 1},
                [frame_detail(prev[0], 0x300, prev[2]),
                 frame_detail(cur[0], 0x300, cur[2])]))
    detail = {
        "frames": len(frames),
        "min_interval_us": min(intervals),
        "median_interval_us": statistics.median(intervals),
        "max_interval_us": max(intervals),
        "counter_step_ok": True,
    }
    return item("cluster-period", True, detail)


def check_signal_packing(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    frames = rx_frames(logs[3], 0x300)
    checked = 0
    for t_us, _, data, _ in frames:
        if any(lo <= t_us < hi for lo, hi in SIGNAL_EXCLUDE_US):
            continue
        checked += 1
        dec = vg_ref.unpack(0x300, data)
        for field, tol in (("disp_speed_x10", 1), ("soc_pct", 1), ("batt_low", 0),
                           ("brake_warn", 0), ("pack_power_kw", 1)):
            accepted = timeline.accepted(field, t_us)
            seen = dec[field]
            if not any(abs(seen - value) <= tol for value in accepted):
                inputs = []
                for start, end in ((t_us - 20_000, t_us + BAND_US),):
                    for fid, src in ((0x101, 1), (0x130, 0), (0x1A0, 0)):
                        for ft, _, fdata, _ in rx_frames(logs[src], fid, start, end):
                            inputs.append(frame_detail(ft, fid, fdata))
                return item("signal-packing", False, make_fail(
                    t_us, seen, sorted(accepted), inputs, field=field, tol=tol))
    ok = checked > 0
    detail = {"checked": checked}
    if not ok:
        detail = make_fail(0, "no 0x300 frames outside fault windows",
                           "at least one 0x300 frame", [])
    return item("signal-packing", ok, detail)


def check_door_routing(logs: dict[int, list]) -> dict[str, Any]:
    f310 = rx_frames(logs[4], 0x310)
    f210 = [f for f in rx_frames(logs[0], 0x210) if f[0] >= CLUSTER_START_US]
    changes = []
    for prev, cur in zip(f310, f310[1:]):
        prev_doors = vg_ref.unpack(0x310, prev[2])["doors"]
        cur_doors = vg_ref.unpack(0x310, cur[2])["doors"]
        if cur[0] >= CLUSTER_START_US and cur_doors != prev_doors:
            changes.append((cur[0], cur_doors, prev, cur))
    # CRC and counter rule on every 0x210 from 0.5 s on.
    for index, (t_us, _, data, _) in enumerate(f210):
        dec = vg_ref.unpack(0x210, data)
        if not dec["crc_ok"]:
            return item("door-routing", False, make_fail(
                t_us, {"crc_ok": False}, {"crc_ok": True},
                [frame_detail(t_us, 0x210, data)]))
        if index > 0:
            prev_t, _, prev_data, _ = f210[index - 1]
            prev_counter = vg_ref.unpack(0x210, prev_data)["counter"]
            delta = (dec["counter"] - prev_counter) & 0x0F
            if delta != 1:
                return item("door-routing", False, make_fail(
                    t_us, {"counter": dec["counter"], "delta": delta}, {"delta": 1},
                    [frame_detail(prev_t, 0x210, prev_data),
                     frame_detail(t_us, 0x210, data)]))
    longest_gap = None
    if f210:
        longest_gap = f210[0][0] - CLUSTER_START_US
        for prev, cur in zip(f210, f210[1:]):
            longest_gap = max(longest_gap, cur[0] - prev[0])
        if longest_gap > DOOR_210_MAX_GAP_US:
            t_bad = f210[0][0] if f210[0][0] - CLUSTER_START_US == longest_gap else next(
                cur[0] for prev, cur in zip(f210, f210[1:])
                if cur[0] - prev[0] == longest_gap)
            return item("door-routing", False, make_fail(
                t_bad, {"longest_gap_us": longest_gap},
                {"max_gap_us": DOOR_210_MAX_GAP_US},
                [frame_detail(f[0], 0x210, f[2]) for f in f210[:2]]))
    delays = []
    for change_t, doors, prev, cur in changes:
        found = None
        candidates = []
        for t_us, _, data, _ in f210:
            if t_us < change_t - BAND_US:
                continue
            if t_us > change_t + 20_000 + BAND_US:
                break
            dec = vg_ref.unpack(0x210, data)
            candidates.append(frame_detail(t_us, 0x210, data, doors=dec["doors"],
                                           crc_ok=dec["crc_ok"]))
            if found is None and dec["crc_ok"] and dec["doors"] == doors:
                found = t_us
        if found is None or found - change_t > 20_000:
            return item("door-routing", False, make_fail(
                change_t, {"delay_us": None if found is None else found - change_t,
                           "doors": doors}, {"max_delay_us": 20_000, "doors": doors},
                [frame_detail(cur[0], 0x310, cur[2], doors=doors)] + candidates[:3]))
        delays.append(max(0, found - change_t))
    ok = len(changes) > 0
    detail: dict[str, Any] = {"changes": len(changes), "frames_210": len(f210),
                              "longest_gap_us": longest_gap}
    if delays:
        detail.update({"delay_min_us": min(delays), "delay_median_us": statistics.median(delays),
                       "delay_max_us": max(delays)})
    if not ok:
        detail = make_fail(f310[0][0] if f310 else 0, "no 0x310 change found",
                           "at least one 0x310 change", [])
    return item("door-routing", ok, detail)


def check_e2e_drop(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    frames300 = rx_frames(logs[3], 0x300)
    # F2: the bad-CRC and repeated-counter 0x101 frames carry profile speed + 40.00 km/h.
    f2_forbidden_new = vg_ref.veh_to_disp_raw(
        vg_ref.profile_at(vg_ref.F2_START_MS)[0] + vg_ref.F2_SPEED_OFFSET_X100)
    f2_inputs = [f for f in rx_frames(logs[1], 0x101, vg_ref.F2_START_MS * 1000,
                                      vg_ref.F2_END_MS * 1000)]
    window = (vg_ref.F2_START_MS * 1000 - BAND_US, vg_ref.F2_END_MS * 1000 + BAND_US)
    for t_us, _, data, _ in frames300:
        if not (window[0] <= t_us <= window[1]):
            continue
        dec = vg_ref.unpack(0x300, data)
        if dec["speed_valid"] == 1 and abs(dec["disp_speed_x10"] - f2_forbidden_new) <= 1:
            inputs = [frame_detail(ft, 0x101, fd, crc_ok=vg_ref.unpack(0x101, fd)["crc_ok"],
                                   counter=vg_ref.unpack(0x101, fd)["counter"],
                                   speed_x100=vg_ref.unpack(0x101, fd)["veh_speed_x100"])
                      for ft, _, fd, _ in f2_inputs]
            return item("e2e-drop", False, make_fail(
                t_us, {"DispSpeed": dec["disp_speed_x10"], "SpeedValid": dec["speed_valid"]},
                {"DispSpeed": sorted(timeline.accepted("disp_speed_x10", t_us)),
                 "SpeedValid": sorted(timeline.accepted("speed_valid", t_us))},
                inputs, fault="F2", field="DispSpeed"))
    # F7: bad-CRC 0x1A0 frames carrying SoC 3.0 % (soc_x2 = 6).
    f7_inputs = rx_frames(logs[0], 0x1A0, vg_ref.F7_START_MS * 1000, vg_ref.F7_END_MS * 1000)
    forbidden_soc = vg_ref.soc_x2_to_pct(vg_ref.F7_SOC_X2)
    forbidden_batt = vg_ref.batt_low(vg_ref.F7_SOC_X2)
    window = (vg_ref.F7_START_MS * 1000 - BAND_US, vg_ref.F7_END_MS * 1000 + BAND_US)
    for t_us, _, data, _ in frames300:
        if not (window[0] <= t_us <= window[1]):
            continue
        dec = vg_ref.unpack(0x300, data)
        if dec["soc_pct"] == forbidden_soc:
            inputs = [frame_detail(ft, 0x1A0, fd, crc_ok=vg_ref.unpack(0x1A0, fd)["crc_ok"],
                                   soc_pct=vg_ref.unpack(0x1A0, fd)["soc_x2"] * 0.5)
                      for ft, _, fd, _ in f7_inputs]
            return item("e2e-drop", False, make_fail(
                t_us, {"SoC": dec["soc_pct"]},
                {"SoC": sorted(timeline.accepted("soc_pct", t_us))}, inputs,
                fault="F7", field="SoC"))
        if dec["batt_low"] == forbidden_batt:
            inputs = [frame_detail(ft, 0x1A0, fd, crc_ok=vg_ref.unpack(0x1A0, fd)["crc_ok"],
                                   soc_pct=vg_ref.unpack(0x1A0, fd)["soc_x2"] * 0.5)
                      for ft, _, fd, _ in f7_inputs]
            return item("e2e-drop", False, make_fail(
                t_us, {"BattLow": dec["batt_low"]},
                {"BattLow": sorted(timeline.accepted("batt_low", t_us))}, inputs,
                fault="F7", field="BattLow"))
    # F8: valid-CRC 0x130 frames with a repeated counter carrying BrakeFault = 1.
    f8_inputs = rx_frames(logs[0], 0x130, vg_ref.F8_START_MS * 1000, vg_ref.F8_END_MS * 1000)
    window = (vg_ref.F8_START_MS * 1000 - BAND_US, vg_ref.F8_END_MS * 1000 + BAND_US)
    for t_us, _, data, _ in frames300:
        if not (window[0] <= t_us <= window[1]):
            continue
        dec = vg_ref.unpack(0x300, data)
        if dec["brake_warn"] == 1:
            inputs = [frame_detail(ft, 0x130, fd,
                                   crc_ok=vg_ref.unpack(0x130, fd)["crc_ok"],
                                   counter=vg_ref.unpack(0x130, fd)["counter"],
                                   brake_fault=vg_ref.unpack(0x130, fd)["brake_fault"])
                      for ft, _, fd, _ in f8_inputs]
            return item("e2e-drop", False, make_fail(
                t_us, {"BrakeWarn": dec["brake_warn"]},
                {"BrakeWarn": sorted(timeline.accepted("brake_warn", t_us))}, inputs,
                fault="F8", field="BrakeWarn"))
    # F11b: frames with a +3 counter jump and profile speed + 40.00 km/h must be dropped.
    f11b_inputs = rx_frames(logs[1], 0x101, vg_ref.F11B_START_MS * 1000,
                            vg_ref.F11B_END_MS * 1000)
    f11b_forbidden = vg_ref.veh_to_disp_raw(
        vg_ref.profile_at(vg_ref.F11B_START_MS)[0] + vg_ref.F11B_SPEED_OFFSET_X100)
    window = (vg_ref.F11B_START_MS * 1000 - BAND_US, vg_ref.F11B_END_MS * 1000 + 50_000)
    for t_us, _, data, _ in frames300:
        if not (window[0] <= t_us <= window[1]):
            continue
        dec = vg_ref.unpack(0x300, data)
        if dec["speed_valid"] == 1 and abs(dec["disp_speed_x10"] - f11b_forbidden) <= 1:
            inputs = [frame_detail(ft, 0x101, fd, crc_ok=vg_ref.unpack(0x101, fd)["crc_ok"],
                                   counter=vg_ref.unpack(0x101, fd)["counter"],
                                   speed_x100=vg_ref.unpack(0x101, fd)["veh_speed_x100"])
                      for ft, _, fd, _ in f11b_inputs]
            return item("e2e-drop", False, make_fail(
                t_us, {"DispSpeed": dec["disp_speed_x10"], "SpeedValid": dec["speed_valid"]},
                {"DispSpeed": sorted(timeline.accepted("disp_speed_x10", t_us)),
                 "SpeedValid": sorted(timeline.accepted("speed_valid", t_us))},
                inputs, fault="F11b", field="DispSpeed"))
    return item("e2e-drop", True, {"faults_checked": ["F2", "F7", "F8", "F11b"]})


def check_timeout(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    frames300 = rx_frames(logs[3], 0x300)
    f101 = rx_frames(logs[1], 0x101)
    for fault, (lo, hi), need_zero in (
            ("F1", F1_WINDOW_US, True), ("F2", F2_WINDOW_US, True),
            ("F9", F9_WINDOW_US, True), ("F10", F10_WINDOW_US, True),
            ("F11a", F11A_WINDOW_US, False)):
        window_frames = [f for f in frames300 if lo <= f[0] <= hi]
        has_zero = False
        for t_us, _, data, _ in window_frames:
            dec = vg_ref.unpack(0x300, data)
            accepted = timeline.accepted("speed_valid", t_us)
            if dec["speed_valid"] not in accepted:
                inputs = [frame_detail(ft, 0x101, fd)
                          for ft, _, fd, _ in f101
                          if t_us - 60_000 <= ft <= t_us + 160_000]
                return item("timeout", False, make_fail(
                    t_us, {"SpeedValid": dec["speed_valid"]}, sorted(accepted), inputs,
                    fault=fault, field="SpeedValid"))
            if dec["speed_valid"] == 0:
                has_zero = True
        if not window_frames:
            return item("timeout", False, make_fail(
                lo, {"frames_300": 0}, "at least one 0x300 frame in window", [],
                fault=fault, field="SpeedValid"))
        if need_zero and not has_zero:
            first = window_frames[0] if window_frames else None
            t_us = first[0] if first else lo
            inputs = [frame_detail(ft, 0x101, fd)
                      for ft, _, fd, _ in f101 if lo - 40_000 <= ft <= hi + 40_000]
            return item("timeout", False, make_fail(
                t_us, {"SpeedValid": 1 if first is None else
                       vg_ref.unpack(0x300, first[2])["speed_valid"]},
                [0], inputs, fault=fault, field="SpeedValid",
                note="no 0x300 with SpeedValid = 0"))
        if not need_zero:
            continue
        recoveries = [t for t in timeline.recoveries if lo <= t <= hi]
        if not recoveries:
            return item("timeout", False, make_fail(
                lo, {"speed_valid_recovery": None}, "one recovery in window", []))
        second_good = recoveries[-1]
        after = [f for f in frames300 if f[0] > second_good + BAND_US]
        if not after:
            return item("timeout", False, make_fail(
                second_good, {"first_300_after_recovery": None}, "SpeedValid 1", []))
        t_us, _, data, _ = after[0]
        dec = vg_ref.unpack(0x300, data)
        if dec["speed_valid"] != 1:
            inputs = [frame_detail(ft, 0x101, fd)
                      for ft, _, fd, _ in f101
                      if second_good - 60_000 <= ft <= second_good + 40_000]
            return item("timeout", False, make_fail(
                t_us, {"SpeedValid": dec["speed_valid"]}, [1], inputs,
                fault=fault, field="SpeedValid", second_good_s=round(second_good / 1e6, 6)))
    return item("timeout", True, {"faults_checked": ["F1", "F2", "F9", "F10", "F11a"]})


def check_firewall(logs: dict[int, list], timeline: Timeline,
                   meta: dict[str, Any]) -> dict[str, Any]:
    body_frames = rx_frames(logs[3], None, F3_WINDOW_US[0], F3_WINDOW_US[1])
    fake_speed_vals = set()
    fake_brake_vals = set()
    body_fake_inputs = []
    for t_us, fid, data, _ in body_frames:
        if fid == 0x101:
            dec = vg_ref.unpack(0x101, data)
            fake_speed_vals.add(dec["veh_speed_x100"])
            if len(body_fake_inputs) < 2:
                body_fake_inputs.append(frame_detail(t_us, fid, data))
        elif fid == 0x130:
            dec = vg_ref.unpack(0x130, data)
            fake_brake_vals.add(dec["brake_fault"])
            if len(body_fake_inputs) < 4:
                body_fake_inputs.append(frame_detail(t_us, fid, data))
    if fake_speed_vals:
        fake_speed_x100 = max(fake_speed_vals)
    else:
        fake_speed_x100 = vg_ref.f3_fake(int(meta.get("seed", 1)))["speed_x100"]
    fake_brake = 1 if (1 in fake_brake_vals or not fake_brake_vals) else 0
    fake_disp = vg_ref.veh_to_disp_raw(fake_speed_x100)

    leaked_n0 = []
    for t_us, fid, data, _ in rx_frames(logs[0], None, F3_WINDOW_US[0], F3_WINDOW_US[1]):
        if fid == 0x101:
            leaked_n0.append(frame_detail(t_us, fid, data))
        elif fid == 0x130 and vg_ref.unpack(0x130, data)["brake_fault"] == 1:
            leaked_n0.append(frame_detail(t_us, fid, data))
    leaked_n1 = []
    for t_us, fid, data, _ in rx_frames(logs[1], None, F3_WINDOW_US[0], F3_WINDOW_US[1]):
        if fid == 0x101:
            dec = vg_ref.unpack(0x101, data)
            if dec["veh_speed_x100"] == fake_speed_x100:
                leaked_n1.append(frame_detail(t_us, fid, data))
        elif fid == 0x130 and vg_ref.unpack(0x130, data)["brake_fault"] == fake_brake:
            leaked_n1.append(frame_detail(t_us, fid, data))
    count = max(len(leaked_n0), len(leaked_n1))
    if count > 0:
        inputs = (leaked_n0 or leaked_n1)[:6]
        t_first = inputs[0]["t_s"] if inputs else 0
        return item("firewall", False, make_fail(
            int(float(t_first) * 1e6), {"leaked_pt_frames": count,
                                        "n0": len(leaked_n0), "n1": len(leaked_n1)},
            {"leaked_pt_frames": 0}, inputs, fault="PT leak",
            field="0x101/0x130"))
    # No 0x300 in F3 uses the body fake speed or fake BrakeFault.
    for t_us, _, data, _ in rx_frames(logs[3], 0x300,
                                      F3_WINDOW_US[0] - BAND_US,
                                      F3_WINDOW_US[1] + BAND_US):
        dec = vg_ref.unpack(0x300, data)
        if abs(dec["disp_speed_x10"] - fake_disp) <= 1:
            return item("firewall", False, make_fail(
                t_us, {"DispSpeed": dec["disp_speed_x10"]},
                {"DispSpeed": sorted(timeline.accepted("disp_speed_x10", t_us))},
                body_fake_inputs, fault="F3", field="DispSpeed",
                fake_disp_speed_x10=fake_disp))
        if dec["brake_warn"] == fake_brake:
            return item("firewall", False, make_fail(
                t_us, {"BrakeWarn": dec["brake_warn"]},
                {"BrakeWarn": sorted(timeline.accepted("brake_warn", t_us))},
                body_fake_inputs, fault="F3", field="BrakeWarn"))
    return item("firewall", True, {"leaked_pt_frames": 0,
                                   "fake_speed_x100": fake_speed_x100})


def check_no_flood(logs: dict[int, list]) -> dict[str, Any]:
    f210 = rx_frames(logs[0], 0x210)
    # Door change times come from the trusted 0x310 receiver.
    f310 = rx_frames(logs[4], 0x310)
    change_times = []
    for prev, cur in zip(f310, f310[1:]):
        if (vg_ref.unpack(0x310, cur[2])["doors"] !=
                vg_ref.unpack(0x310, prev[2])["doors"]):
            change_times.append(cur[0])
    bins: dict[int, list[tuple[int, int, bytes, int]]] = {}
    for frame in f210:
        bins.setdefault(frame[0] // 1_000_000, []).append(frame)
    change_bins: dict[int, int] = {}
    for t_us in change_times:
        change_bins[t_us // 1_000_000] = change_bins.get(t_us // 1_000_000, 0) + 1
    for second, frames in sorted(bins.items()):
        allowed = 12 + change_bins.get(second, 0)
        if len(frames) > allowed:
            return item("no-flood", False, make_fail(
                frames[allowed][0], {"pt_0x210_per_second": len(frames)},
                {"max_per_second": allowed},
                [frame_detail(f[0], 0x210, f[2]) for f in frames[allowed:allowed + 3]]))
    # PT: gateway's frames are only 0x210.
    extra_pt = []
    for t_us, fid, data, _ in rx_frames(logs[0], None):
        if fid in (0x210, 0x110, 0x130, 0x1A0):
            if fid == 0x130 and F3_WINDOW_US[0] <= t_us < F3_WINDOW_US[1]:
                if vg_ref.unpack(0x130, data)["brake_fault"] == 1:
                    extra_pt.append(frame_detail(t_us, fid, data))
            continue
        extra_pt.append(frame_detail(t_us, fid, data))
    for t_us, fid, data, _ in rx_frames(logs[1], None):
        if fid == 0x210:
            continue
        if fid == 0x101:
            if F3_WINDOW_US[0] <= t_us < F3_WINDOW_US[1]:
                # A legitimate 0x101 from n0 has normal profile speed; leaked body
                # frames carry the F3 fake speed.
                dec = vg_ref.unpack(0x101, data)
                if dec["veh_speed_x100"] > 6000:
                    extra_pt.append(frame_detail(t_us, fid, data))
            continue
        extra_pt.append(frame_detail(t_us, fid, data))
    if extra_pt:
        return item("no-flood", False, make_fail(
            int(float(extra_pt[0]["t_s"]) * 1e6),
            {"extra_pt_frames": len(extra_pt), "first": extra_pt[0]},
            {"pt_ids": ["0x210"]}, extra_pt[:4], fault="PT extra"))
    # Body: gateway's frames are only 0x300 at most 21 per second.
    body_extra = []
    f300_n3 = rx_frames(logs[3], 0x300)
    bins300: dict[int, list[tuple[int, int, bytes, int]]] = {}
    for frame in f300_n3:
        bins300.setdefault(frame[0] // 1_000_000, []).append(frame)
    for second, frames in sorted(bins300.items()):
        if len(frames) > 21:
            return item("no-flood", False, make_fail(
                frames[21][0], {"body_0x300_per_second": len(frames)},
                {"max_per_second": 21},
                [frame_detail(f[0], 0x300, f[2]) for f in frames[21:24]]))
    for t_us, fid, data, _ in rx_frames(logs[3], None):
        if fid in (0x300, 0x7E0, 0x7E8):
            continue
        if fid in (0x101, 0x130) and F3_WINDOW_US[0] <= t_us < F3_WINDOW_US[1]:
            continue
        body_extra.append(frame_detail(t_us, fid, data))
    f310_n4 = rx_frames(logs[4], 0x310)
    for prev, cur in zip(f310_n4, f310_n4[1:]):
        if cur[0] - prev[0] < 50_000:
            body_extra.append(frame_detail(cur[0], 0x310, cur[2]))
    for t_us, fid, data, _ in rx_frames(logs[4], None):
        if fid in (0x300, 0x310, 0x7E0, 0x7E8):
            continue
        body_extra.append(frame_detail(t_us, fid, data))
    if body_extra:
        body_extra.sort(key=lambda item: item["t_s"])
        return item("no-flood", False, make_fail(
            int(float(body_extra[0]["t_s"]) * 1e6),
            {"extra_body_frames": len(body_extra), "first": body_extra[0]},
            {"body_ids": ["0x300"]}, body_extra[:4], fault="body extra"))
    return item("no-flood", True, {"pt_0x210_frames": len(f210),
                                   "body_0x300_frames": len(f300_n3)})




# ---- diagnostics (Part 2): transcript from n4's UDS log, checked with n3's body view ----

UDS_WINDOW_US = (15_000_000, 25_000_000)


def parse_uds_frames(logs: dict[int, list]) -> list[tuple[int, str, bytes]]:
    frames: list[tuple[int, str, bytes]] = []
    for t_us, kind, fields in logs[4]:
        if kind != "UDS":
            continue
        if "tx" in fields:
            direction = "tx"
            text = fields["tx"]
        elif "rx" in fields:
            direction = "rx"
            text = fields["rx"]
        else:
            continue
        try:
            data = bytes.fromhex(text)
        except ValueError:
            continue
        if len(data) < 8:
            data = data + bytes(8 - len(data))
        frames.append((t_us, direction, data[:8]))
    return frames


def build_uds_transcript(frames: list[tuple[int, str, bytes]]) -> list[dict[str, Any]]:
    exchanges: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None
    for t_us, direction, data in frames:
        dec = vg_uds_ref.decode_frame(data)
        if direction == "tx":
            if dec["type"] == "sf" and dec["valid"]:
                current = {
                    "req_t": t_us, "req": dec["data"], "resp": None, "resp_t": None,
                    "first_rx_t": None, "fc_tx": None, "cf_times": [], "resp_frames": [],
                    "in_multi": False, "next_sn": 1, "buf": bytearray(), "errors": [],
                }
                exchanges.append(current)
            elif dec["type"] == "fc" and dec["valid"]:
                if current is not None and current["in_multi"] and current["fc_tx"] is None:
                    current["fc_tx"] = (t_us, data)
            continue
        # rx from the gateway
        if current is None:
            continue
        if dec["type"] == "fc":
            continue
        if not dec["valid"]:
            current["errors"].append(f"invalid rx frame {data.hex()}")
            continue
        current["resp_frames"].append((t_us, data))
        if current["first_rx_t"] is None:
            current["first_rx_t"] = t_us
        if dec["type"] == "sf":
            if current["in_multi"]:
                current["errors"].append("SF inside multi-frame response")
            current["resp"] = dec["data"]
            current["resp_t"] = t_us
        elif dec["type"] == "ff":
            current["in_multi"] = True
            current["next_sn"] = 1
            current["buf"] = bytearray(dec["data"])
            current["ff_total"] = dec["len"]
        elif dec["type"] == "cf":
            current["cf_times"].append(t_us)
            if not current["in_multi"]:
                current["errors"].append("CF without FF")
                continue
            if dec["sn"] != current["next_sn"]:
                current["errors"].append(f"sequence error {dec['sn']} != {current['next_sn']}")
            current["next_sn"] = (current["next_sn"] + 1) & 0x0F
            if current["next_sn"] == 0:
                current["next_sn"] = 1
            remain = current.get("ff_total", 0) - len(current["buf"])
            current["buf"].extend(dec["data"][:min(7, max(0, remain))])
            if len(current["buf"]) >= current.get("ff_total", 0):
                current["resp"] = bytes(current["buf"][:current["ff_total"]])
                current["resp_t"] = t_us
                current["in_multi"] = False
    return exchanges


def find_uds_request(exchanges: list[dict[str, Any]], sid: int,
                     did: int | None = None, sub: int | None = None) -> dict[str, Any] | None:
    for ex in exchanges:
        req = ex["req"]
        if not req or req[0] != sid:
            continue
        if did is not None and (len(req) < 3 or ((req[1] << 8) | req[2]) != did):
            continue
        if sub is not None and (len(req) < 2 or req[1] != sub):
            continue
        return ex
    return None


def nrc_of(ex: dict[str, Any] | None) -> tuple[int, int] | None:
    if ex is None or ex["resp"] is None or len(ex["resp"]) < 3:
        return None
    if ex["resp"][0] == 0x7F:
        return ex["resp"][1], ex["resp"][2]
    return None


def body_view_problem(logs: dict[int, list], frames: list[tuple[int, str, bytes]]) -> str | None:
    tx_data = [data.hex() for t, d, data in frames
               if d == "tx" and UDS_WINDOW_US[0] <= t <= UDS_WINDOW_US[1]]
    rx_data = [data.hex() for t, d, data in frames
               if d == "rx" and UDS_WINDOW_US[0] <= t <= UDS_WINDOW_US[1]]
    n3_req = [data.hex() for t, _, data, _ in rx_frames(
        logs[3], 0x7E0, UDS_WINDOW_US[0], UDS_WINDOW_US[1])]
    n3_resp = [data.hex() for t, _, data, _ in rx_frames(
        logs[3], 0x7E8, UDS_WINDOW_US[0], UDS_WINDOW_US[1])]
    if sorted(tx_data) != sorted(n3_req):
        return f"n3 body 0x7E0 frames {len(n3_req)} vs n4 tx {len(tx_data)}"
    if sorted(rx_data) != sorted(n3_resp):
        return f"n3 body 0x7E8 frames {len(n3_resp)} vs n4 rx {len(rx_data)}"
    return None


def expected_drop_counters(logs: dict[int, list], t_limit_us: int) -> list[int]:
    states = {0x101: vg_ref.E2EState(), 0x110: vg_ref.E2EState(),
              0x130: vg_ref.E2EState(), 0x1A0: vg_ref.E2EState()}
    events: list[tuple[int, int, bytes, int]] = []
    for t_us, fid, data, dlc in rx_frames(logs[1], 0x101):
        events.append((t_us, fid, data, dlc))
    for fid in (0x110, 0x130, 0x1A0):
        for t_us, _, data, dlc in rx_frames(logs[0], fid):
            events.append((t_us, fid, data, dlc))
    events.sort(key=lambda item: item[0])
    has_101 = False
    last_101 = 0
    for t_us, fid, data, dlc in events:
        if t_us > t_limit_us:
            break
        if fid == 0x101:
            if has_101 and t_us - last_101 > 30000:
                states[0x101].reset()
            result = states[0x101].validate(dlc, vg_ref.DATA_ID[0x101], data)
            if result == "OK":
                has_101 = True
                last_101 = t_us
        else:
            states[fid].validate(dlc, vg_ref.DATA_ID[fid], data)
    out = []
    for fid in (0x101, 0x110, 0x130, 0x1A0):
        out.extend([states[fid].drop_dlc, states[fid].drop_crc, states[fid].drop_counter])
    return out


def check_uds_session(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    problem = body_view_problem(logs, parse_uds_frames(logs))
    if problem:
        return item("uds-session", False, make_fail(0, problem, "n3 view matches n4", []))
    session = find_uds_request(exchanges, 0x10, sub=0x03)
    if session is None or session["resp"] != b"\x50\x03":
        return item("uds-session", False, make_fail(
            session["req_t"] if session else 0,
            session["resp"].hex() if session and session["resp"] else None,
            "50 03", []))
    writes = [ex for ex in exchanges if ex["req"] and ex["req"][0] == 0x2E]
    if not writes:
        return item("uds-session", False, make_fail(0, "no 0x2E requests", "final 0x2E after S3", []))
    # The last 0x2E is the one after the silence longer than S3 (5 s).
    final = writes[-1]
    prior = [ex for ex in exchanges if ex["req_t"] < final["req_t"]]
    prev_t = max((ex["req_t"] for ex in prior), default=0)
    if final["req_t"] - prev_t <= 5_000_000:
        return item("uds-session", False, make_fail(
            final["req_t"], {"silence_us": final["req_t"] - prev_t}, {"min_silence_us": 5_000_000},
            []))
    nrc = nrc_of(final)
    if nrc is None or nrc[1] not in (0x7F, 0x33):
        return item("uds-session", False, make_fail(
            final["req_t"], {"response": final["resp"].hex() if final["resp"] else None},
            {"NRC": [0x7F, 0x33]}, []))
    return item("uds-session", True, {"session_extended": "50 03",
                                      "s3_silence_us": final["req_t"] - prev_t,
                                      "after_s3_nrc": nrc[1]})


def check_uds_read(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    frames = parse_uds_frames(logs)
    problem = body_view_problem(logs, frames)
    if problem:
        return item("uds-read", False, make_fail(0, problem, "n3 view matches n4", []))
    # F190 VIN: 17 bytes, multi-frame, FC BS=0 STmin=5, CF gaps >= STmin.
    vin_ex = find_uds_request(exchanges, 0x22, did=vg_uds_ref.DID_VIN)
    expected_vin = bytes([0x62, 0xF1, 0x90]) + vg_uds_ref.VIN.encode()
    if vin_ex is None or vin_ex["resp"] != expected_vin:
        return item("uds-read", False, make_fail(
            vin_ex["req_t"] if vin_ex else 0,
            {"response": vin_ex["resp"].hex() if vin_ex and vin_ex["resp"] else None},
            {"response": expected_vin.hex()}, []))
    if vin_ex["errors"]:
        return item("uds-read", False, make_fail(
            vin_ex["req_t"], {"protocol_errors": vin_ex["errors"]}, "valid ISO-TP", []))
    if len(vin_ex["resp_frames"]) != 3:
        return item("uds-read", False, make_fail(
            vin_ex["req_t"], {"response_frames": len(vin_ex["resp_frames"])},
            "FF + 2 CF", []))
    if vin_ex["fc_tx"] is None:
        return item("uds-read", False, make_fail(
            vin_ex["req_t"], {"fc_tx": None}, "FC 30 00 05 from tester", []))
    fc_t, fc_data = vin_ex["fc_tx"]
    fc = vg_uds_ref.decode_frame(fc_data)
    if fc["block_size"] != 0 or fc["stmin"] != 5:
        return item("uds-read", False, make_fail(
            fc_t, {"fc": fc_data.hex()}, {"fc": "3000050000000000"}, []))
    first_cf_t = vin_ex["cf_times"][0] if vin_ex["cf_times"] else 0
    if first_cf_t < fc_t:
        return item("uds-read", False, make_fail(
            first_cf_t, {"first_cf_before_fc_us": fc_t - first_cf_t},
            "gateway waits for FC", []))
    gaps = [b - a for a, b in zip(vin_ex["cf_times"], vin_ex["cf_times"][1:])]
    for gap in gaps:
        if gap < 5_000:
            return item("uds-read", False, make_fail(
                first_cf_t, {"cf_gap_us": gap}, {"min_cf_gap_us": 5_000},
                [frame_detail(t, 0x7E8, d) for t, d in vin_ex["resp_frames"]]))
    # F195 software version.
    sw_ex = find_uds_request(exchanges, 0x22, did=vg_uds_ref.DID_SW)
    expected_sw = bytes([0x62, 0xF1, 0x95]) + vg_uds_ref.SW_VERSION.encode()
    if sw_ex is None or sw_ex["resp"] != expected_sw:
        return item("uds-read", False, make_fail(
            sw_ex["req_t"] if sw_ex else 0,
            {"response": sw_ex["resp"].hex() if sw_ex and sw_ex["resp"] else None},
            {"response": expected_sw.hex()}, []))
    # D001 drop counters.
    drops_ex = find_uds_request(exchanges, 0x22, did=vg_uds_ref.DID_DROPS)
    if drops_ex is None or drops_ex["resp"] is None or len(drops_ex["resp"]) != 51:
        return item("uds-read", False, make_fail(
            drops_ex["req_t"] if drops_ex else 0,
            {"response_len": len(drops_ex["resp"]) if drops_ex and drops_ex["resp"] else None},
            {"response_len": 51}, []))
    if drops_ex["resp"][:3] != bytes([0x62, 0xD0, 0x01]):
        return item("uds-read", False, make_fail(
            drops_ex["req_t"], {"head": drops_ex["resp"][:3].hex()}, {"head": "62d001"}, []))
    seen = [int.from_bytes(drops_ex["resp"][3 + 4 * i:7 + 4 * i], "big") for i in range(12)]
    expected = expected_drop_counters(logs, drops_ex["req_t"])
    if seen != expected:
        return item("uds-read", False, make_fail(
            drops_ex["req_t"], {"drops": seen}, {"drops": expected}, []))
    detail = {"vin_frames": len(vin_ex["resp_frames"]), "cf_gaps_us": gaps,
              "fc": fc_data[:3].hex(), "f195": sw_ex["resp"].hex(), "d001_drops": seen}
    return item("uds-read", True, detail)


def check_uds_security(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    problem = body_view_problem(logs, parse_uds_frames(logs))
    if problem:
        return item("uds-security", False, make_fail(0, problem, "n3 view matches n4", []))
    seeds: dict[int, int] = {}
    wrong_responses: list[tuple[int, int]] = []
    pending_seed: int | None = None
    correct_key_ok = False
    locked_write_nrc: int | None = None
    unlocked_write = False
    write_seen_after_unlock = False
    for ex in exchanges:
        req = ex["req"]
        if not req:
            continue
        sid = req[0]
        if sid == 0x2E:
            resp = ex["resp"]
            if resp and len(resp) >= 3 and resp[0] == 0x7F:
                if not unlocked_write and not write_seen_after_unlock:
                    locked_write_nrc = resp[2]
                else:
                    locked_write_nrc = locked_write_nrc
            elif resp and resp[:3] == bytes([0x6E, 0xD0, 0x10]):
                unlocked_write = True
                write_seen_after_unlock = True
        elif sid == 0x27 and len(req) >= 2:
            sub = req[1]
            resp = ex["resp"]
            if sub == 0x01 and resp and len(resp) == 6 and resp[:2] == b"\x67\x01":
                pending_seed = int.from_bytes(resp[2:6], "big")
                seeds[ex["req_t"]] = pending_seed
            elif sub == 0x02 and resp:
                if resp[0] == 0x7F and len(resp) >= 3:
                    if pending_seed is not None and len(req) == 6:
                        sent = int.from_bytes(req[2:6], "big")
                        if sent == vg_uds_ref.seed_key(pending_seed):
                            return item("uds-security", False, make_fail(
                                ex["req_t"], {"sent_key": hex(sent), "seed": hex(pending_seed)},
                                "wrong key rejected", []))
                    wrong_responses.append((ex["req_t"], resp[2]))
                    pending_seed = None
                elif resp == b"\x67\x02":
                    if pending_seed is None or len(req) != 6:
                        return item("uds-security", False, make_fail(
                            ex["req_t"], {"unlock": "no seed"}, "seed then key", []))
                    sent = int.from_bytes(req[2:6], "big")
                    if sent != vg_uds_ref.seed_key(pending_seed):
                        return item("uds-security", False, make_fail(
                            ex["req_t"], {"sent_key": hex(sent),
                                          "expected": hex(vg_uds_ref.seed_key(pending_seed))},
                            "correct key", []))
                    correct_key_ok = True
                    pending_seed = None
    if locked_write_nrc != 0x33:
        return item("uds-security", False, make_fail(
            next((ex["req_t"] for ex in exchanges
                  if ex["req"][:1] == b"\x2e"), 0),
            {"locked_write_nrc": locked_write_nrc}, {"NRC": 0x33}, []))
    if len(wrong_responses) < 3:
        return item("uds-security", False, make_fail(
            0, {"wrong_key_responses": len(wrong_responses)}, "two 0x35 then 0x36", []))
    first_two = [nrc for _, nrc in wrong_responses[:2]]
    third = wrong_responses[2][1]
    if first_two != [0x35, 0x35] or third != 0x36:
        return item("uds-security", False, make_fail(
            wrong_responses[2][0], {"wrong_nrcs": [nrc for _, nrc in wrong_responses]},
            {"wrong_nrcs": [0x35, 0x35, 0x36]}, []))
    after_third = [ex for ex in exchanges if ex["req_t"] > wrong_responses[2][0]]
    delay_nrc = None
    for ex in after_third:
        if ex["req"] and ex["req"][0] == 0x27 and len(ex["req"]) >= 2 and ex["req"][1] == 0x01:
            nrc = nrc_of(ex)
            delay_nrc = nrc[1] if nrc else None
            break
    if delay_nrc != 0x37:
        return item("uds-security", False, make_fail(
            wrong_responses[2][0], {"delay_nrc": delay_nrc}, {"NRC": 0x37}, []))
    if not correct_key_ok or not unlocked_write:
        return item("uds-security", False, make_fail(
            0, {"correct_key": correct_key_ok, "write_after_unlock": unlocked_write},
            "unlock then 0x2E positive", []))
    # The 0x2E after S3 must be refused (default session / locked).
    writes = [ex for ex in exchanges if ex["req"] and ex["req"][0] == 0x2E]
    final = writes[-1]
    nrc = nrc_of(final)
    if nrc is None or nrc[1] not in (0x7F, 0x33):
        return item("uds-security", False, make_fail(
            final["req_t"], {"post_s3_response": final["resp"].hex() if final["resp"] else None},
            {"NRC": [0x7F, 0x33]}, []))
    distinct_seeds = len(set(seeds.values()))
    return item("uds-security", True, {
        "locked_write_nrc": locked_write_nrc, "wrong_nrcs": [0x35, 0x35, 0x36],
        "delay_nrc": delay_nrc, "unlocked": True, "distinct_seeds": distinct_seeds,
        "post_s3_nrc": nrc[1]})


def check_uds_timing(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    problem = body_view_problem(logs, parse_uds_frames(logs))
    if problem:
        return item("uds-timing", False, make_fail(0, problem, "n3 view matches n4", []))
    latencies: list[int] = []
    max_latency = 0
    for ex in exchanges:
        if ex["first_rx_t"] is None:
            return item("uds-timing", False, make_fail(
                ex["req_t"], {"request": ex["req"].hex(), "response": None},
                {"P2_us": 50_000}, []))
        latency = ex["first_rx_t"] - ex["req_t"]
        latencies.append(latency)
        max_latency = max(max_latency, latency)
        if latency > 50_000:
            first = ex["resp_frames"][0][1] if ex["resp_frames"] else b""
            dec = vg_uds_ref.decode_frame(first)
            if not (dec["type"] == "sf" and dec["data"] == bytes([0x7F, ex["req"][0], 0x78])):
                return item("uds-timing", False, make_fail(
                    ex["req_t"], {"latency_us": latency, "request": ex["req"].hex()},
                    {"P2_us": 50_000}, [frame_detail(ex["first_rx_t"], 0x7E8, first)]))
    return item("uds-timing", True, {"requests": len(exchanges),
                                     "max_latency_us": max_latency,
                                     "max_latency_s": round(max_latency / 1e6, 6)})

def check(directory: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {}
    meta_path = directory / "meta.json"
    if meta_path.is_file():
        try:
            meta = json.loads(meta_path.read_text())
        except json.JSONDecodeError:
            meta = {}
    logs = {n: parse_log(directory / f"n{n}.log") for n in (0, 1, 3, 4)}
    max_time = 0
    for n in (0, 1, 3, 4):
        if logs[n]:
            max_time = max(max_time, max(event[0] for event in logs[n]))
    timeline = Timeline(logs, max_time)
    uds_frames = parse_uds_frames(logs)
    exchanges = build_uds_transcript(uds_frames)
    items = [
        check_cluster_period(logs),
        check_signal_packing(logs, timeline),
        check_door_routing(logs),
        check_e2e_drop(logs, timeline),
        check_timeout(logs, timeline),
        check_firewall(logs, timeline, meta),
        check_no_flood(logs),
        check_uds_session(logs, exchanges),
        check_uds_read(logs, exchanges),
        check_uds_security(logs, exchanges),
        check_uds_timing(logs, exchanges),
    ]
    return {"directory": str(directory), "items": items,
            "ok": all(entry["ok"] for entry in items)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    result = check(args.directory)
    for entry in result["items"]:
        print(f"{entry['name']}: {'FAIL' if not entry['ok'] else 'PASS'} "
              f"{json.dumps(entry['detail'], sort_keys=True)}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
