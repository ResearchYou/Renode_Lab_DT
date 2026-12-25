#!/usr/bin/env python3
"""The checks of VanGate and its report: one table, and what results.json says beside the verdicts.

harness/grade.py makes the run and calls this; tools/check_gw.py judges the trusted logs.
"""
from __future__ import annotations

import bisect
import json
import re
from pathlib import Path
from typing import Any

import check_gw
import vg_ref
import vg_uds_ref
from labkit import Results

LEVELS = (1, 2, 3)
UDS_TITLES = {
    "uds-session": {1: "0x10 session control", 2: "0x10 session control",
                    3: "0x10 session control and the end of a session after 5 s of silence"},
    "uds-read": {1: "0x22 reads the software version; an unknown DID gets NRC 0x31",
                 2: "0x22 reads: VIN and drop counters in several frames, software version, unknown DID",
                 3: "0x22 reads: VIN and drop counters in several frames, software version, unknown DID"},
}

# id -> (group, weight, title); uds-security exists from level 3 on.
CHECKS: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The gateway firmware builds"),
    "native-tests": ("build", 1, "Your functions return the right values on the host"),
    "trusted-inputs": ("security", 1, "The grader's own files are unchanged after your code was built and tested"),
    "run-completes": ("robustness", 1, "The simulation runs to the end of its plan"),
    "cluster-period": ("timing", 2, "0x300 every 50 ms +- 5 ms with the counter stepping by one"),
    "signal-packing": ("functional", 3, "Cluster fields match the latest valid PT frames"),
    "door-routing": ("functional", 2, "Door changes reach 0x210 within 20 ms with valid CRC and counter"),
    "e2e-drop": ("robustness", 2, "Frames with a bad CRC, DLC or counter are dropped"),
    "timeout": ("robustness", 2, "SpeedValid drops after 30 ms and recovers after two good frames"),
    "firewall": ("security", 3, "Nothing from the body bus reaches pt; fake values are ignored"),
    "uds-session": ("functional", 1, ""),
    "uds-read": ("functional", 2, ""),
    "uds-security": ("security", 3, "Seed and key, attempt limit, lockout and unlocked 0x2E"),
    "uds-timing": ("timing", 1, "First UDS response within P2 = 50 ms, or 0x78 first"),
    "no-flood": ("efficiency", 1, "The gateway sends only the frames it should"),
}
# The starter of every level fails its host suite, so the shift does not run (docs/INSTRUCTOR.md).
STARTER_BASELINE = ("build", "trusted-inputs")


def ids(level: int) -> list[str]:
    return [cid for cid in CHECKS if level >= 3 or cid != "uds-security"]


def title(level: int, cid: str) -> str:
    return CHECKS[cid][2] or UDS_TITLES[cid][level]


def table(level: int) -> list[dict[str, Any]]:
    """The checks of a level as Results.stop_after and completion take them."""
    return [{"id": cid, "title": title(level, cid), "group": CHECKS[cid][0], "weight": CHECKS[cid][1]}
            for cid in ids(level)]


def new_results(level: int) -> Results:
    results = Results("vangate", "VanGate: CAN body gateway for an electric delivery van", variant=f"level{level}")
    results.baseline(STARTER_BASELINE)
    return results


def record(results: Results, level: int, cid: str, passed: bool, detail: str, **more: Any) -> None:
    group, weight, _ = CHECKS[cid]
    results.check(cid, title(level, cid), passed, group=group, weight=weight, detail=detail, **more)


def record_item(results: Results, level: int, entry: dict[str, Any]) -> None:
    """One verdict of check_gw: the first pair that disagrees goes to expected and actual."""
    detail = entry["detail"]
    text = json.dumps(detail, sort_keys=True, default=str)
    more: dict[str, Any] = {}
    if not entry["ok"] and "accepted" in detail:
        more = {"expected": json.dumps(detail["accepted"], default=str), "actual": json.dumps(detail["seen"], default=str)}
        if isinstance(detail.get("t_s"), (int, float)):
            more["at"] = detail["t_s"]
    record(results, level, entry["name"], bool(entry["ok"]), text, evidence=[f"{entry['name']} -> {text}"], **more)


def parse_fault_events(logs: dict[int, list]) -> list[tuple[int, str, str]]:
    out = []
    for node in (0, 1, 3, 4):
        for t_us, kind, fields in logs.get(node, []):
            if kind == "FAULT" and "id" in fields:
                out.append((t_us, f"node n{node}", f"fault {fields['id']} {fields.get('phase', '')}"))
    return out


def parse_drops(n2_path: Path) -> tuple[dict[str, int], str]:
    text = n2_path.read_text(errors="replace") if n2_path.is_file() else ""
    last = ""
    vals: dict[str, int] = {}
    for line in text.splitlines():
        if "GW drops" in line:
            last = line.strip()
    if last:
        for key, val in re.findall(r"([A-Za-z0-9_]+)=(\d+)", last):
            vals[key] = int(val)
    return vals, last


def uds_transcript_lines(logs: dict[int, list]) -> list[str]:
    lines = []
    for t_us, kind, fields in logs.get(4, []):
        if kind == "UDS":
            if "tx" in fields:
                data = bytes.fromhex(fields["tx"])
                dec = vg_uds_ref.decode_frame(data)
                payload = dec.get("data", b"")
                sid = payload[0] if dec["valid"] and payload else None
                lines.append(f"{t_us/1e6:8.3f}s tx {fields['tx']} "
                             f"type={dec['type']} sid={sid if sid is None else hex(sid)}")
            elif "rx" in fields:
                data = bytes.fromhex(fields["rx"])
                dec = vg_uds_ref.decode_frame(data)
                desc = dec["type"]
                if dec["type"] == "sf" and dec["data"]:
                    payload = dec["data"]
                    if payload[0] == 0x7F and len(payload) >= 3:
                        desc = f"NRC {payload[2]:02x} for {payload[1]:02x}"
                    else:
                        desc = f"SID {payload[0]:02x} len {len(payload)}"
                lines.append(f"{t_us/1e6:8.3f}s rx {fields['rx']} {desc}")
        elif kind == "UDS_STEP":
            lines.append(f"{t_us/1e6:8.3f}s step {fields.get('step')} "
                         f"result={fields.get('result')} gaps={fields.get('cf_gaps_us', '-')}")
    return lines


def add_report_extras(results: Results, out_dir: Path, logs_dir: Path, seed_line: str) -> None:
    logs = {n: check_gw.parse_log(logs_dir / f"n{n}.log") for n in (0, 1, 3, 4)}
    max_time = 0
    for n in (0, 1, 3, 4):
        if logs[n]:
            max_time = max(max_time, max(ev[0] for ev in logs[n]))
    timeline = check_gw.Timeline(logs, max_time)
    frames300 = check_gw.rx_frames(logs[3], 0x300)
    seen_series: dict[str, list[tuple[float, float]]] = {k: [] for k in
                                                         ("disp_speed", "soc", "flags", "power")}
    truth_series: dict[str, list[tuple[float, float]]] = {k: [] for k in
                                                          ("disp_speed", "soc", "flags", "power")}
    for t_us, _, data, _ in frames300:
        if len(data) != 8:
            continue
        dec = vg_ref.unpack(0x300, data)
        idx = max(0, bisect.bisect_right(timeline.times, t_us) - 1)
        state = timeline.states[idx]
        t_s = t_us / 1_000_000.0
        seen = {
            "disp_speed": dec["disp_speed_x10"],
            "soc": dec["soc_pct"],
            "flags": dec["speed_valid"] | (dec["brake_warn"] << 1) | (dec["batt_low"] << 2),
            "power": dec["pack_power_kw"],
        }
        truth = {
            "disp_speed": state["disp_speed_x10"],
            "soc": state["soc_pct"],
            "flags": state["speed_valid"] | (state["brake_warn"] << 1) |
                     (state["batt_low"] << 2),
            "power": state["pack_power_kw"],
        }
        for key in seen:
            seen_series[key].append((t_s, seen[key]))
            truth_series[key].append((t_s, truth[key]))
    if frames300:
        results.series("cluster_disp_speed", "0x300 DispSpeed vs truth (0.1 km/h, step)",
                       seen_series["disp_speed"], x_label="virtual time (s)",
                       y_label="0.1 km/h", step=True)
        results.series("truth_disp_speed", "Truth DispSpeed from the PT logs (0.1 km/h)",
                       truth_series["disp_speed"], x_label="virtual time (s)",
                       y_label="0.1 km/h", step=True)
        results.series("cluster_soc", "0x300 SoC vs truth (%, step)", seen_series["soc"],
                       x_label="virtual time (s)", y_label="%", step=True)
        results.series("truth_soc", "Truth SoC from the PT logs (%)", truth_series["soc"],
                       x_label="virtual time (s)", y_label="%", step=True)
        results.series("cluster_flags", "0x300 flags vs truth (bit0 SpeedValid, bit1 BrakeWarn, "
                       "bit2 BattLow)", seen_series["flags"], x_label="virtual time (s)",
                       y_label="flags", step=True)
        results.series("truth_flags", "Truth flags from the PT logs", truth_series["flags"],
                       x_label="virtual time (s)", y_label="flags", step=True)
        results.series("cluster_pack_power", "0x300 PackPower vs truth (kW, step)",
                       seen_series["power"], x_label="virtual time (s)", y_label="kW",
                       step=True)
        results.series("truth_pack_power", "Truth PackPower from the PT logs (kW)",
                       truth_series["power"], x_label="virtual time (s)", y_label="kW",
                       step=True)
    # Bus timelines: every gateway frame on each bus as (time, CAN id).
    pt_pts = [(t / 1e6, fid) for t, fid, _, _ in check_gw.rx_frames(logs[0], None)
              if fid == 0x210]
    body_pts = [(t / 1e6, fid) for t, fid, _, _ in check_gw.rx_frames(logs[3], None)
                if fid in (0x300, 0x7E8)]
    if pt_pts:
        results.series("pt_bus_timeline", "PT bus gateway frames: 0x210 (y = CAN id)",
                       pt_pts, x_label="virtual time (s)", y_label="CAN id")
    if body_pts:
        results.series("body_bus_timeline", "Body bus gateway frames: 0x300 and 0x7E8 "
                       "(y = CAN id)", body_pts, x_label="virtual time (s)", y_label="CAN id")
    # Timeline events: seed line, faults, UDS steps.
    results.event(0.0, "run", seed_line)
    for t_us, source, text in parse_fault_events(logs):
        results.event(t_us / 1e6, source, text)
    for t_us, kind, fields in logs.get(4, []):
        if kind == "UDS_STEP":
            results.event(t_us / 1e6, "uds",
                          f"step {fields.get('step')} result={fields.get('result')} "
                          f"cf_gaps_us={fields.get('cf_gaps_us', '-')}")
    transcript = uds_transcript_lines(logs)
    if transcript:
        (out_dir / "uds_transcript.txt").write_text("\n".join(transcript) + "\n")
        results.log("UDS transcript (n4)", out_dir / "uds_transcript.txt", tail_lines=1000)
    # Drop counters from the gateway console and D001.
    drops, last = parse_drops(logs_dir / "n2.log")
    if last:
        results.event(max_time / 1e6 if max_time else 30.0, "gateway", last)
    for key, val in sorted(drops.items()):
        results.metric(f"drop_{key}", val, group="robustness")
    for name, path in (("n0 VCU log (graded)", logs_dir / "n0.log"),
                       ("n1 BMS+ABS log (graded)", logs_dir / "n1.log"),
                       ("n2 gateway console (not graded)", logs_dir / "n2.log"),
                       ("n3 body log (graded)", logs_dir / "n3.log"),
                       ("n4 tester log (graded)", logs_dir / "n4.log"),
                       ("frames the gateway sent on pt (graded)", logs_dir / "gw_pt.log"),
                       ("frames the gateway sent on body (graded)", logs_dir / "gw_body.log")):
        results.log(name, path)
    for name in ("build.log", "host_tests.log"):
        if (out_dir / name).is_file():
            results.log(name, out_dir / name)
