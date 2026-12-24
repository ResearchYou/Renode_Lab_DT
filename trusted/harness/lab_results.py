#!/usr/bin/env python3
"""VanGate validator: write /workspace/output/results.json and report.html (labkit format).

    lab_results.py --out-dir /workspace/output --logs /tmp/vg/dump --level 2 \
        --seed N --phase-us N [--build-failed REASON] [--build-log PATH] \
        [--host-tests-ok yes|no] [--host-tests-detail TEXT] [--host-tests-log PATH]
        [--renode-exit N] [--renode-wall S] [--peak-rss-mb M]

Checks are the thirteen ids of SPEC section 6 (level 2) or the twelve that have something
to judge at level 1 (uds-security is absent there). The eleven cluster checks wrap
trusted/tools/check_gw.py; the wrapper adds the positive requirement that the gateway
actually sent the frames a silent firmware would otherwise pass vacuously.
"""
from __future__ import annotations

import argparse
import bisect
import contextlib
import json
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, "/opt/labkit")
from labkit import Results  # noqa: E402

HERE = Path(__file__).resolve().parent
HARNESS = HERE.parent
TOOLS = HARNESS / "tools"
COMMON = HARNESS / "common"
for p in (str(TOOLS), str(COMMON)):
    if p not in sys.path:
        sys.path.insert(0, p)

import check_gw  # noqa: E402
import vg_ref  # noqa: E402
import vg_uds_ref  # noqa: E402

# The image build draws the per-variant key constant into this header; use the same
# constant for the expected-key calculations of the validator.
_const_path = HARNESS / "include" / "gw_seedkey_const.h"
KEY_CONST_SOURCE = "header default (host test)"
if _const_path.is_file():
    _m = re.search(r"0x([0-9A-Fa-f]+)", _const_path.read_text())
    if _m:
        vg_uds_ref.KEY_CONST = int(_m.group(1), 16) & 0xFFFFFFFF
        KEY_CONST_SOURCE = "/workspace/harness/include/gw_seedkey_const.h"

SCENARIO_ID = "vangate"
SCENARIO_TITLE = "VanGate: CAN body gateway for an electric delivery van"

# id -> (group, weight, title). SPEC section 6 calls uds-session/uds-read "diagnostics";
# labkit's schema has no diagnostics group, so they are in `functional`.
CHECKS: dict[str, tuple[str, int, str]] = {
    "build": ("build", 1, "The gateway firmware builds"),
    "native-tests": ("build", 1, "Trusted host tests of packing, CRC, counter and timeout pass"),
    "cluster-period": ("timing", 2, "0x300 every 50 ms +- 5 ms with the counter stepping by one"),
    "signal-packing": ("functional", 3, "Cluster fields match the latest valid PT frames"),
    "door-routing": ("functional", 2, "Door changes reach 0x210 within 20 ms with valid CRC/counter"),
    "e2e-drop": ("robustness", 2, "Bad-CRC, repeated-counter and jumped frames are dropped"),
    "timeout": ("robustness", 2, "SpeedValid drops after 30 ms and recovers after two good frames"),
    "firewall": ("security", 3, "Nothing from the body bus reaches pt; fake values are ignored"),
    "uds-session": ("functional", 1, "0x10 session control and S3 timeout"),
    "uds-read": ("functional", 2, "0x22 reads: VIN multi-frame, software version, drop counters"),
    "uds-security": ("security", 3, "Seed/key, attempt limit, lockout and unlocked 0x2E"),
    "uds-timing": ("timing", 1, "First UDS response within P2 = 50 ms, or 0x78 first"),
    "no-flood": ("efficiency", 1, "The gateway sends only the frames it should"),
}
LEVEL1_IDS = ["build", "native-tests", "cluster-period", "signal-packing", "door-routing",
              "e2e-drop", "timeout", "firewall", "uds-session", "uds-read", "uds-timing",
              "no-flood"]
LEVEL2_IDS = ["build", "native-tests", "cluster-period", "signal-packing", "door-routing",
              "e2e-drop", "timeout", "firewall", "uds-session", "uds-read", "uds-security",
              "uds-timing", "no-flood"]
# Measured on the untouched starter at both levels; keep in step with scenario.yaml.
STARTER_BASELINE: dict[int, list[str]] = {
    1: ["build", "cluster-period", "firewall"],
    2: ["build"],
}


def add_check(results: Results, cid: str, passed: bool, detail: str,
              evidence: list[str] | None = None, hint: str = "", title: str | None = None) -> None:
    group, weight, default_title = CHECKS[cid]
    title = title or default_title
    with contextlib.redirect_stdout(sys.stderr):
        results.check(cid, title, passed, group=group, weight=weight, detail=detail,
                      evidence=evidence or [], hint=hint)


def item_to_line(it: dict[str, Any]) -> str:
    detail = it.get("detail") or {}
    text = json.dumps(detail, sort_keys=True, default=str)
    return f"{it['name']}: {'PASS' if it['ok'] else 'FAIL'} {text}"


def positive_e2e(logs: dict[int, list]) -> str | None:
    frames = [f for f in check_gw.rx_frames(logs[3], 0x300)]
    for name, (lo, hi) in (("F2", check_gw.F2_WINDOW_US), ("F7", check_gw.F7_WINDOW_US),
                           ("F8", check_gw.F8_WINDOW_US),
                           ("F11b", check_gw.F11B_WINDOW_US)):
        if not any(lo <= f[0] <= hi for f in frames):
            return f"no 0x300 frame in the {name} window"
    # Routing must be alive too: during F2 a good 0x300 must carry a valid speed, not
    # just avoid the bad value with a constant zero frame.
    f2_ok = False
    for t_us, _, data, _ in frames:
        if check_gw.F2_WINDOW_US[0] <= t_us <= check_gw.F2_WINDOW_US[1]:
            dec = vg_ref.unpack(0x300, data)
            if dec["speed_valid"] == 1 and dec["disp_speed_x10"] > 0:
                f2_ok = True
                break
    if not f2_ok:
        return "no F2 0x300 frame shows a valid truth speed"
    return None


def positive_firewall(logs: dict[int, list]) -> str | None:
    frames = [f for f in check_gw.rx_frames(logs[3], 0x300)
              if check_gw.F3_WINDOW_US[0] <= f[0] <= check_gw.F3_WINDOW_US[1]]
    if len(frames) < 2:
        return f"{len(frames)} 0x300 frames in the F3 window, expected at least 2"
    return None


def positive_no_flood(logs: dict[int, list]) -> str | None:
    f300 = check_gw.rx_frames(logs[3], 0x300)
    f210 = check_gw.rx_frames(logs[0], 0x210)
    if len(f300) < 500:
        return f"only {len(f300)} 0x300 frames from n3, expected at least 500"
    if len(f210) < 200:
        return f"only {len(f210)} 0x210 frames from n0, expected at least 200"
    return None


def make_positive_fail(name: str, reason: str, t_us: int = 0,
                       accepted: Any = None, inputs: list | None = None) -> dict[str, Any]:
    return {"name": name, "ok": False, "detail": {
        "t_s": round(t_us / 1e6, 6), "seen": reason,
        "accepted": accepted if accepted is not None else "gateway must send the frames",
        "inputs": inputs or []}}


def level1_uds_session(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    frames = check_gw.parse_uds_frames(logs)
    problem = check_gw.body_view_problem(logs, frames)
    if problem:
        return check_gw.item("uds-session", False,
                             check_gw.make_fail(0, problem, "n3 view matches n4", []))
    session = check_gw.find_uds_request(exchanges, 0x10, sub=0x03)
    if session is None or session["resp"] != b"\x50\x03":
        return check_gw.item("uds-session", False, check_gw.make_fail(
            session["req_t"] if session else 0,
            session["resp"].hex() if session and session["resp"] else None,
            "50 03", []))
    return check_gw.item("uds-session", True,
                         {"session_extended": "50 03", "level": 1})


def level1_uds_read(logs: dict[int, list], exchanges: list[dict[str, Any]]) -> dict[str, Any]:
    frames = check_gw.parse_uds_frames(logs)
    problem = check_gw.body_view_problem(logs, frames)
    if problem:
        return check_gw.item("uds-read", False,
                             check_gw.make_fail(0, problem, "n3 view matches n4", []))
    sw_ex = check_gw.find_uds_request(exchanges, 0x22, did=vg_uds_ref.DID_SW)
    expected_sw = bytes([0x62, 0xF1, 0x95]) + vg_uds_ref.SW_VERSION.encode()
    if sw_ex is None or sw_ex["resp"] != expected_sw:
        return check_gw.item("uds-read", False, check_gw.make_fail(
            sw_ex["req_t"] if sw_ex else 0,
            {"response": sw_ex["resp"].hex() if sw_ex and sw_ex["resp"] else None},
            {"response": expected_sw.hex()}, []))
    if sw_ex["errors"]:
        return check_gw.item("uds-read", False, check_gw.make_fail(
            sw_ex["req_t"], {"protocol_errors": sw_ex["errors"]}, "valid ISO-TP", []))
    unknown = check_gw.find_uds_request(exchanges, 0x22, did=0x1234)
    if unknown is None or unknown["resp"] != b"\x7f\x22\x31":
        return check_gw.item("uds-read", False, check_gw.make_fail(
            unknown["req_t"] if unknown else 0,
            {"response": unknown["resp"].hex() if unknown and unknown["resp"] else None},
            {"response": "7f2231"}, []))
    return check_gw.item("uds-read", True,
                         {"f195": sw_ex["resp"].hex(),
                          "unknown_did": unknown["resp"].hex(), "level": 1})


def adjust_level1(item: dict[str, Any]) -> dict[str, Any]:
    return item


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


def add_report_extras(results: Results, out_dir: Path, logs_dir: Path, level: int,
                      seed: int, phase_us: int, seed_line: str) -> None:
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
    results.event(0.0, "seedkey",
                  "seed/key constant source: " + KEY_CONST_SOURCE +
                  " (root-owned 0644 /workspace/harness/include/gw_seedkey_const.h; "
                  "the run copies it into the build include/ and the trusted node reads the "
                  "matching /workspace/harness/common/gw_seedkey_const.h)")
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
    (out_dir / "seed_phase.txt").write_text(seed_line + "\n")
    results.log("seed and phase", out_dir / "seed_phase.txt")
    results.run_info(seed=seed, phase_us=phase_us, level=level,
                     virtual_seconds=30.0,
                     key_const_source=KEY_CONST_SOURCE,
                     checks_ids=LEVEL1_IDS if level == 1 else LEVEL2_IDS)
    for name, path in (("n0 VCU log (graded)", logs_dir / "n0.log"),
                       ("n1 BMS+ABS log (graded)", logs_dir / "n1.log"),
                       ("n2 gateway console (not graded)", logs_dir / "n2.log"),
                       ("n3 body log (graded)", logs_dir / "n3.log"),
                       ("n4 tester log (graded)", logs_dir / "n4.log")):
        results.log(name, path)
    for name in ("build.log", "host_tests.log", "renode.err"):
        if (out_dir / name).is_file():
            results.log(name, out_dir / name)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--logs", type=Path, required=True)
    parser.add_argument("--level", type=int, choices=(1, 2), required=True)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--phase-us", type=int, default=0)
    parser.add_argument("--seed-line", default="")
    parser.add_argument("--build-failed", default="")
    parser.add_argument("--build-log", type=Path, default=None)
    parser.add_argument("--host-tests-ok", choices=("yes", "no", "na"), default="no")
    parser.add_argument("--host-tests-detail", default="")
    parser.add_argument("--host-tests-log", type=Path, default=None)
    parser.add_argument("--renode-exit", type=int, default=0)
    parser.add_argument("--renode-wall", type=float, default=None)
    parser.add_argument("--peak-rss-mb", type=float, default=None)
    args = parser.parse_args()

    args.out_dir.mkdir(parents=True, exist_ok=True)
    seed_line = args.seed_line or (
        f"VG04 level={args.level} seed={args.seed} phase_us={args.phase_us} "
        f"replay: VG_SEED={args.seed} GW_PHASE_US={args.phase_us} "
        f"bash /workspace/scripts/entrypoint.sh")
    ids = LEVEL1_IDS if args.level == 1 else LEVEL2_IDS
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=f"level{args.level}")
    results.baseline(STARTER_BASELINE[args.level])
    results.run_info(level=args.level, seed=args.seed, phase_us=args.phase_us,
                     virtual_seconds=30.0, renode_exit=args.renode_exit)
    if args.renode_wall is not None:
        results.run_info(renode_wall_s=round(args.renode_wall, 3))
    if args.peak_rss_mb is not None:
        results.run_info(peak_rss_mb=round(args.peak_rss_mb, 1))

    build_ok = not args.build_failed
    build_log = args.build_log if args.build_log and args.build_log.is_file() else None
    results.build(build_ok, log_path=build_log)
    if not build_ok:
        add_check(results, "build", False, args.build_failed,
                  evidence=[args.build_failed])
        for cid in ids:
            if cid == "build":
                continue
            add_check(results, cid, False, "not run: build failed")
        results.run_info(build_error=args.build_failed)
        results.event(0.0, "run", seed_line)
        (args.out_dir / "seed_phase.txt").write_text(seed_line + "\n")
        results.log("seed and phase", args.out_dir / "seed_phase.txt")
        if build_log is not None:
            results.log("build.log", build_log)
        with contextlib.redirect_stdout(sys.stderr):
            return results.write(args.out_dir)

    add_check(results, "build", True, "gateway Zephyr ELF built")
    host_ok = args.host_tests_ok == "yes"
    host_detail = args.host_tests_detail or (
        "trusted host suite passed at level " + str(args.level) if host_ok
        else "trusted host suite failed at level " + str(args.level))
    add_check(results, "native-tests", host_ok, host_detail)
    if args.host_tests_log and args.host_tests_log.is_file():
        (args.out_dir / "host_tests.log").write_text(
            args.host_tests_log.read_text(errors="replace"))
    if build_log is not None:
        (args.out_dir / "build.log").write_text(build_log.read_text(errors="replace"))

    logs = {n: check_gw.parse_log(args.logs / f"n{n}.log") for n in (0, 1, 3, 4)}
    have_logs = any(logs[n] for n in (0, 1, 3, 4))
    if not have_logs:
        for cid in ids:
            if cid in ("build", "native-tests"):
                continue
            add_check(results, cid, False, f"not run: no evidence logs (Renode exit "
                      f"{args.renode_exit})")
        add_report_extras(results, args.out_dir, args.logs, args.level, args.seed,
                          args.phase_us, seed_line)
        with contextlib.redirect_stdout(sys.stderr):
            return results.write(args.out_dir)

    max_time = max((max(ev[0] for ev in logs[n]) for n in (0, 1, 3, 4) if logs[n]),
                   default=0)
    timeline = check_gw.Timeline(logs, max_time)
    exchanges = check_gw.build_uds_transcript(check_gw.parse_uds_frames(logs))
    items: dict[str, dict[str, Any]] = {}
    items["cluster-period"] = check_gw.check_cluster_period(logs)
    items["signal-packing"] = check_gw.check_signal_packing(logs, timeline)
    items["door-routing"] = check_gw.check_door_routing(logs)
    e2e = check_gw.check_e2e_drop(logs, timeline)
    if e2e["ok"]:
        reason = positive_e2e(logs)
        if reason:
            e2e = make_positive_fail("e2e-drop", reason, 0,
                                     accepted="valid 0x300 frames in every fault window")
    items["e2e-drop"] = e2e
    items["timeout"] = check_gw.check_timeout(logs, timeline)
    fw = check_gw.check_firewall(logs, timeline, {"seed": args.seed})
    if fw["ok"]:
        reason = positive_firewall(logs)
        if reason:
            fw = make_positive_fail("firewall", reason, 0,
                                    accepted="at least 2 0x300 frames during F3")
    items["firewall"] = fw
    nf = check_gw.check_no_flood(logs)
    if nf["ok"]:
        reason = positive_no_flood(logs)
        if reason:
            nf = make_positive_fail("no-flood", reason, 0,
                                    accepted=">= 500 0x300 and >= 200 0x210 frames")
    items["no-flood"] = nf
    if args.level == 1:
        items["uds-session"] = level1_uds_session(logs, exchanges)
        items["uds-read"] = level1_uds_read(logs, exchanges)
        items["uds-timing"] = check_gw.check_uds_timing(logs, exchanges)
        if len(exchanges) < 3:
            items["uds-timing"] = check_gw.item(
                "uds-timing", False,
                check_gw.make_fail(0, {"requests": len(exchanges)},
                                   {"requests": 3}, []))
    else:
        items["uds-session"] = check_gw.check_uds_session(logs, exchanges)
        items["uds-read"] = check_gw.check_uds_read(logs, exchanges)
        items["uds-security"] = check_gw.check_uds_security(logs, exchanges)
        items["uds-timing"] = check_gw.check_uds_timing(logs, exchanges)
        if len(exchanges) < 16:
            items["uds-timing"] = check_gw.item(
                "uds-timing", False,
                check_gw.make_fail(0, {"requests": len(exchanges)},
                                   {"requests": 16}, []))

    for cid in ids:
        if cid in ("build", "native-tests"):
            continue
        it = items[cid]
        detail = json.dumps(it["detail"], sort_keys=True, default=str)
        evidence = [f"{cid} -> {detail}"]
        title = None
        if args.level == 1 and cid == "uds-session":
            title = "0x10 session control (single-frame level-1 UDS)"
        elif args.level == 1 and cid == "uds-read":
            title = "0x22 F195 read of the software version (single-frame level-1 UDS)"
        add_check(results, cid, bool(it["ok"]), detail, evidence=evidence, title=title)
        print(item_to_line(it))

    add_report_extras(results, args.out_dir, args.logs, args.level, args.seed,
                      args.phase_us, seed_line)
    with contextlib.redirect_stdout(sys.stderr):
        return results.write(args.out_dir)


if __name__ == "__main__":
    raise SystemExit(main())
