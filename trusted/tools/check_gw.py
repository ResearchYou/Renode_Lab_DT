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

NODE_LINE = re.compile(r"^(?:N(\d)|TAP) (\S+) (.*)$")
FIELD = re.compile(r"([A-Za-z0-9_]+)=(\S+)")

# A wrong value taken from a bad frame may stay on the cluster until the next good frame of
# that message: 100 ms for 0x1A0, plus one 0x300 period.
FAULT_TAIL_US = 150_000
E2E_FAULTS = ("F2", "F7", "F8", "F9", "F11b", "F13")
CLUSTER_MIN_GAP_US, CLUSTER_MAX_GAP_US = 45_000, 55_000
MIN_300_FRAMES = 500
MIN_210_FRAMES = 190  # 29.5 s with no gap over 150 ms
FS_WAIT, FS_OVERFLOW = 1, 2  # flow status of ISO 15765-2
STMIN_SLACK_US = 200  # two quanta of 100 us: the frames are stamped by the receiver
DOOR_210_MAX_GAP_US = 150_000  # from here on a receiver calls the door state lost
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


def fault_windows(logs: dict[int, list]) -> dict[str, tuple[int, int]]:
    """Start and end of each fault as the trusted nodes logged them (the times are drawn)."""
    found: dict[str, list[int]] = {}
    for node in (0, 1, 3, 4):
        for t_us, kind, fields in logs.get(node, []):
            if kind == "FAULT" and "id" in fields:
                found.setdefault(fields["id"], []).append(t_us)
    return {fid: (min(ts), max(ts)) for fid, ts in found.items()}


def run_end_us(logs: dict[int, list]) -> int:
    """The last time the body controller logged a frame of its own."""
    return max((t for t, kind, _ in logs.get(3, []) if kind == "TX"), default=0)


def wrong_field(logs: dict[int, list], timeline: Timeline, t_us: int, data: bytes,
                fields: tuple[str, ...]) -> dict[str, Any] | None:
    """The first of `fields` of one 0x300 frame that differs from every value the rules allow
    within BAND_US of its time. DispSpeed is compared when SpeedValid itself is right."""
    dec = vg_ref.unpack(0x300, data)
    for field in fields:
        accepted = timeline.accepted(field, t_us)
        if field == "disp_speed_x10" and dec["speed_valid"] not in timeline.accepted("speed_valid", t_us):
            continue
        if dec[field] not in accepted:
            inputs = [frame_detail(ft, fid, fdata)
                      for fid, src in ((0x101, 1), (0x130, 0), (0x1A0, 0))
                      for ft, _, fdata, _ in rx_frames(logs[src], fid, t_us - 60_000, t_us + BAND_US)]
            return make_fail(t_us, dec[field], sorted(accepted), inputs[-8:], field=field)
    return None


VALUES = ("disp_speed_x10", "soc_pct", "batt_low", "brake_warn", "pack_power_kw")


def check_cluster_period(logs: dict[int, list]) -> dict[str, Any]:
    frames = [f for f in rx_frames(logs[3], 0x300) if f[0] >= CLUSTER_START_US]
    end = run_end_us(logs)
    if len(frames) < 2:
        return item("cluster-period", False, make_fail(
            frames[0][0] if frames else 0, f"{len(frames)} frames",
            "0x300 every 50 ms from 0.5 s to the end", []))
    if frames[0][0] - CLUSTER_START_US > CLUSTER_MAX_GAP_US:
        return item("cluster-period", False, make_fail(
            frames[0][0], {"first_frame_us": frames[0][0]}, {"first_frame_us": 555_000}, []))
    intervals = []
    for prev, cur in zip(frames, frames[1:]):
        interval = cur[0] - prev[0]
        intervals.append(interval)
        pair = [frame_detail(prev[0], 0x300, prev[2]), frame_detail(cur[0], 0x300, cur[2])]
        if not CLUSTER_MIN_GAP_US <= interval <= CLUSTER_MAX_GAP_US:
            return item("cluster-period", False, make_fail(
                cur[0], {"interval_us": interval}, {"interval_us": [CLUSTER_MIN_GAP_US, CLUSTER_MAX_GAP_US]}, pair))
        delta = (vg_ref.unpack(0x300, cur[2])["counter"] - vg_ref.unpack(0x300, prev[2])["counter"]) & 0x0F
        if delta != 1:
            return item("cluster-period", False, make_fail(
                cur[0], {"counter_step": delta}, {"counter_step": 1}, pair))
    if end - frames[-1][0] > CLUSTER_MAX_GAP_US:
        return item("cluster-period", False, make_fail(
            frames[-1][0], {"last_frame_us": frames[-1][0]}, {"last_frame_us_at_least": end - CLUSTER_MAX_GAP_US},
            [], note="0x300 stopped before the end of the shift"))
    return item("cluster-period", True, {
        "frames": len(frames), "min_interval_us": min(intervals),
        "median_interval_us": statistics.median(intervals), "max_interval_us": max(intervals)})


def check_signal_packing(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    windows = fault_windows(logs)
    skip = [(windows[f][0], windows[f][1] + FAULT_TAIL_US) for f in (*E2E_FAULTS, "F3") if f in windows]
    checked = shown = 0
    for t_us, _, data, _ in rx_frames(logs[3], 0x300):
        if t_us < CLUSTER_START_US or any(lo <= t_us <= hi for lo, hi in skip):
            continue
        checked += 1
        shown += vg_ref.unpack(0x300, data)["speed_valid"]
        fail = wrong_field(logs, timeline, t_us, data, VALUES)
        if fail:
            return item("signal-packing", False, fail)
    if checked < MIN_300_FRAMES // 2 or not shown:
        return item("signal-packing", False, make_fail(
            0, {"frames_0x300": checked, "with_SpeedValid": shown},
            "0x300 frames with a valid speed outside the fault windows", []))
    return item("signal-packing", True, {"checked": checked})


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
        tail = run_end_us(logs) - f210[-1][0]
        if tail > DOOR_210_MAX_GAP_US:
            return item("door-routing", False, make_fail(
                f210[-1][0], {"silent_for_us": tail}, {"max_gap_us": DOOR_210_MAX_GAP_US}, [],
                note="0x210 stopped before the end of the shift"))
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
    """During and shortly after frames that must be dropped, 0x300 shows the last accepted values."""
    windows = fault_windows(logs)
    frames = rx_frames(logs[3], 0x300)
    for fault in E2E_FAULTS:
        if fault not in windows:
            raise ValueError(f"the trusted logs do not name fault {fault}")
        lo, hi = windows[fault][0], windows[fault][1] + FAULT_TAIL_US
        seen = valid = 0
        for t_us, _, data, _ in frames:
            if not lo <= t_us <= hi:
                continue
            seen += 1
            valid += vg_ref.unpack(0x300, data)["speed_valid"]
            fail = wrong_field(logs, timeline, t_us, data, VALUES)
            if fail:
                return item("e2e-drop", False, {**fail, "fault": fault})
        if not seen or not valid:
            return item("e2e-drop", False, make_fail(
                lo, {"frames_0x300": seen, "with_SpeedValid": valid},
                "0x300 frames that show the last accepted speed", [], fault=fault))
    return item("e2e-drop", True, {"faults_checked": list(E2E_FAULTS)})


def check_timeout(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    """SpeedValid of every 0x300 from 0.5 s on."""
    frames = [f for f in rx_frames(logs[3], 0x300) if f[0] >= CLUSTER_START_US]
    windows = fault_windows(logs)
    zeros = 0
    for t_us, _, data, _ in frames:
        fail = wrong_field(logs, timeline, t_us, data, ("speed_valid",))
        if fail:
            near = [f for f, (lo, hi) in windows.items() if lo <= t_us <= hi + FAULT_TAIL_US]
            return item("timeout", False, {**fail, "fault": near})
        zeros += 1 - vg_ref.unpack(0x300, data)["speed_valid"]
    if len(frames) < MIN_300_FRAMES or not 0 < zeros < len(frames):
        return item("timeout", False, make_fail(
            0, {"frames_0x300": len(frames), "with_SpeedValid_0": zeros},
            {"frames_0x300_at_least": MIN_300_FRAMES}, []))
    return item("timeout", True, {"frames": len(frames), "with_SpeedValid_0": zeros})


def check_firewall(logs: dict[int, list], timeline: Timeline) -> dict[str, Any]:
    leaked = [f for f in rx_frames(logs["pt"], None) if f[1] != 0x210]
    if leaked:
        return item("firewall", False, make_fail(
            leaked[0][0], {"frames_on_pt_other_than_0x210": len(leaked)}, 0,
            [frame_detail(t, fid, data) for t, fid, data, _ in leaked[:4]]))
    if "F3" not in fault_windows(logs):
        raise ValueError("the trusted logs do not name fault F3")
    lo, hi = fault_windows(logs)["F3"]
    seen = 0
    for t_us, _, data, _ in rx_frames(logs[3], 0x300, lo, hi):
        seen += 1
        fail = wrong_field(logs, timeline, t_us, data, VALUES)
        if fail:
            return item("firewall", False, {**fail, "fault": "F3"})
    if seen < 25:
        return item("firewall", False, make_fail(
            lo, {"frames_0x300_during_flood": seen}, {"at_least": 25}, [], fault="F3"))
    return item("firewall", True, {"frames_on_pt_other_than_0x210": 0, "frames_0x300_during_flood": seen})


def check_no_flood(logs: dict[int, list]) -> dict[str, Any]:
    """What the gateway's two controllers sent, from the taps in the CAN model: every id."""
    f310 = rx_frames(logs[4], 0x310)
    changes = sum(vg_ref.unpack(0x310, a[2])["doors"] != vg_ref.unpack(0x310, b[2])["doors"]
                  for a, b in zip(f310, f310[1:]))
    requests = sum(1 for _, direction, _ in parse_uds_frames(logs) if direction == "tx")
    for bus, allowed in (("pt", (0x210,)), ("body", (0x300, 0x7E8))):
        frames = rx_frames(logs[bus], None)
        extra = [f for f in frames if f[1] not in allowed or f[3] != 8]
        if extra:
            return item("no-flood", False, make_fail(
                extra[0][0], {"extra_frames": len(extra), "bus": bus},
                {"ids": [f"0x{i:03x}" for i in allowed], "dlc": 8},
                [frame_detail(t, fid, data, dlc=dlc) for t, fid, data, dlc in extra[:4]]))
    n210, n300, n7e8 = (len(rx_frames(logs[bus], fid)) for bus, fid in
                        (("pt", 0x210), ("body", 0x300), ("body", 0x7E8)))
    seconds = run_end_us(logs) / 1e6
    limits = {"0x210": (MIN_210_FRAMES, int(seconds * 10) + 10 + changes),
              "0x300": (MIN_300_FRAMES, run_end_us(logs) // CLUSTER_MIN_GAP_US + 2),  # rule 2 allows a frame every 45 ms
              "0x7e8": (0, 10 * requests)}
    for fid, count in (("0x210", n210), ("0x300", n300), ("0x7e8", n7e8)):
        low, high = limits[fid]
        if not low <= count <= high:
            return item("no-flood", False, make_fail(
                0, {"id": fid, "frames": count}, {"frames": [low, high]}, []))
    return item("no-flood", True, {"0x210": n210, "0x300": n300, "0x7e8": n7e8})


# ---- diagnostics (Part 2): transcript from n4's UDS log, checked with n3's body view ----

UDS_WINDOW_US = (14_300_000, 29_800_000)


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
                    "first_rx_t": None, "fcs": [], "cf_times": [], "resp_frames": [],
                    "in_multi": False, "next_sn": 1, "buf": bytearray(), "errors": [],
                }
                exchanges.append(current)
            elif dec["type"] == "fc" and dec["valid"]:
                if current is not None and current["in_multi"]:
                    current["fcs"].append((t_us, dec["block_size"], vg_uds_ref.stmin_us(dec["stmin"]), dec["fs"]))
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
            remain = current.get("ff_total", 0) - len(current["buf"])
            current["buf"].extend(dec["data"][:min(7, max(0, remain))])
            if len(current["buf"]) >= current.get("ff_total", 0):
                current["resp"] = bytes(current["buf"][:current["ff_total"]])
                current["resp_t"] = t_us
                current["in_multi"] = False
    return exchanges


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


def multi_frame_problem(ex: dict[str, Any]) -> tuple[dict[str, Any], Any] | None:
    """(seen, accepted) for the first breach of the tester's flow control, or None."""
    if ex["errors"]:
        return {"protocol_errors": ex["errors"]}, "ISO-TP frames in sequence"
    cfs, fcs = ex["cf_times"], ex["fcs"]
    if not cfs and not fcs:
        return None
    sent = 0
    for index, (fc_t, block, stmin_us, status) in enumerate(fcs):
        if status == FS_WAIT:
            continue
        if status == FS_OVERFLOW:
            break
        take = block if block else len(cfs)
        chunk = cfs[sent:sent + take]
        if chunk and chunk[0] < fc_t:
            return ({"consecutive_frame_before_flow_control_us": fc_t - chunk[0]},
                    f"wait for flow control {index + 1}, at most {block or 'any number of'} frames per block")
        for a, b in zip(chunk, chunk[1:]):
            if b - a < stmin_us - STMIN_SLACK_US:
                return {"gap_us": b - a}, {"STmin_us": stmin_us}
        sent += len(chunk)
    if sent < len(cfs):
        return {"consecutive_frames": len(cfs)}, {"allowed_by_flow_control": sent}
    return None


def judge_uds(logs: dict[int, list], exchanges: list[dict[str, Any]], gateway_seed: int) -> list[dict[str, Any]]:
    """Every exchange with the response the rules give for the same requests at the same times."""
    server = vg_uds_ref.UdsServer(gateway_seed)
    out = []
    for ex in exchanges:
        t = ex["req_t"]
        drops = expected_drop_counters(logs, t) if ex["req"][:3] == b"\x22\xd0\x01" else None
        want = server.handle(t, ex["req"], drops)
        problem = None
        if any(status == FS_OVERFLOW for *_, status in ex["fcs"]):  # the first frame was right and nothing followed
            if ex["cf_times"] or ex["buf"] != want[:6] or ex["ff_total"] != len(want):
                problem = ({"first_frame": bytes(ex["buf"]).hex(), "consecutive_frames": len(ex["cf_times"])},
                           {"first_frame": want[:6].hex(), "consecutive_frames": 0, "after": "flow control with status 2"})
        elif ex["resp"] != want:
            problem = {"response": ex["resp"].hex() if ex["resp"] else None}, {"response": want.hex()}
            if drops is not None and ex["resp"] and len(ex["resp"]) == len(want):
                seen = [int.from_bytes(ex["resp"][3 + 4 * i:7 + 4 * i], "big") for i in range(12)]
                problem = {"drops": seen}, {"drops": drops}
        out.append({"ex": ex, "problem": problem or multi_frame_problem(ex)})
    return out


def uds_item(name: str, logs: dict[int, list], judged: list[dict[str, Any]], select: Any) -> dict[str, Any]:
    problem = body_view_problem(logs, parse_uds_frames(logs))
    if problem:
        return item(name, False, make_fail(0, problem, "n3 and n4 see the same frames", []))
    chosen = [entry for entry in judged if select(entry["ex"])]
    if not chosen:
        raise ValueError(f"the tester sent no request for {name}")
    for entry in chosen:
        if entry["problem"]:
            seen, accepted = entry["problem"]
            return item(name, False, make_fail(entry["ex"]["req_t"], seen, accepted, [],
                                               request=entry["ex"]["req"].hex()))
    return item(name, True, {"requests": [entry["ex"]["req"].hex() for entry in chosen]})


def uds_items(logs: dict[int, list], exchanges: list[dict[str, Any]], gateway_seed: int,
              level: int) -> list[dict[str, Any]]:
    judged = judge_uds(logs, exchanges, gateway_seed)
    s3 = [b["req_t"] for a, b in zip(exchanges, exchanges[1:])
          if b["req"][0] == 0x2E and b["req_t"] - a["req_t"] > 4_000_000]
    items = [
        uds_item("uds-session", logs, judged, lambda ex: ex["req"][0] in (0x10, 0x14) or ex["req_t"] in s3),
        uds_item("uds-read", logs, judged, lambda ex: ex["req"][0] == 0x22),
    ]
    if level >= 3:
        items.append(uds_item("uds-security", logs, judged, lambda ex: ex["req"][0] in (0x27, 0x2E)))
    items.append(check_uds_timing(logs, exchanges))
    return items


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


def load_logs(directory: Path) -> dict[Any, list]:
    """n0, n1, n3 and n4: the trusted nodes. "pt" and "body": taps on the gateway's controllers."""
    logs: dict[Any, list] = {n: parse_log(directory / f"n{n}.log") for n in (0, 1, 3, 4)}
    for bus in ("pt", "body"):
        path = directory / f"gw_{bus}.log"
        if not path.is_file():
            raise ValueError(f"no tap of the gateway's {bus} controller: {path.name}")
        logs[bus] = []
        for t, _, fields in parse_log(path):
            if fields.get("ext") != "0" or fields.get("rtr") != "0":
                fields["id"] = hex(0x80000000 | int(fields["id"], 16))  # not a data frame of an 11-bit id
            logs[bus].append((t, "RX", fields))
    return logs


def check(directory: Path, level: int | None = None) -> dict[str, Any]:
    meta = json.loads((directory / "meta.json").read_text())
    level = meta["level"] if level is None else level
    logs = load_logs(directory)
    timeline = Timeline(logs, max(event[0] for n in (0, 1, 3, 4) for event in logs[n]))
    exchanges = build_uds_transcript(parse_uds_frames(logs))
    items = [
        check_cluster_period(logs),
        check_signal_packing(logs, timeline),
        check_door_routing(logs),
        check_e2e_drop(logs, timeline),
        check_timeout(logs, timeline),
        check_firewall(logs, timeline),
        check_no_flood(logs),
        *uds_items(logs, exchanges, meta["gateway_seed"], level),
    ]
    return {"directory": str(directory), "items": items, "ok": all(entry["ok"] for entry in items)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--level", type=int)
    args = parser.parse_args()
    result = check(args.directory, args.level)
    for entry in result["items"]:
        print(f"{entry['name']}: {'PASS' if entry['ok'] else 'FAIL'} "
              f"{json.dumps(entry['detail'], sort_keys=True)}")
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
