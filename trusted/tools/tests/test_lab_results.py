#!/usr/bin/env python3
"""lab_results.py validator helpers: level gating, positive checks, drops and faults."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
TOOLS = TESTS.parent
TRUSTED = TOOLS.parent
sys.path.insert(0, str(TRUSTED / "harness"))
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(TRUSTED / "common"))

import check_gw  # noqa: E402
import lab_results as lr  # noqa: E402
import vg_time  # noqa: E402
import vg_ref  # noqa: E402
import vg_uds_ref  # noqa: E402


def rx_event(t_us: int, msg_id: int, data: bytes) -> tuple[int, str, dict]:
    return (t_us, "RX", {"id": f"0x{msg_id:03x}", "dlc": "8", "data": data.hex()})


def cluster_frame(counter: int = 1, speed_x10: int = 520, speed_valid: int = 1,
                  brake_warn: int = 0, batt_low: int = 0) -> bytes:
    return vg_ref.pack_300(counter, speed_x10, 64, speed_valid, brake_warn, batt_low, 12)


def logs_with_300(times: list[int], **kw) -> dict[int, list]:
    return {3: [rx_event(t, 0x300, cluster_frame(**kw)) for t in times]}


def test_level1_has_twelve_ids_without_uds_security():
    assert len(lr.LEVEL1_IDS) == 12
    assert "uds-security" not in lr.LEVEL1_IDS
    assert "uds-security" in lr.LEVEL2_IDS
    assert set(lr.LEVEL1_IDS) | {"uds-security"} == set(lr.LEVEL2_IDS)


def test_check_weights_and_groups():
    assert sum(lr.CHECKS[c][1] for c in lr.LEVEL1_IDS) == 21
    assert sum(lr.CHECKS[c][1] for c in lr.LEVEL2_IDS) == 24
    assert all(c in lr.CHECKS for c in lr.LEVEL2_IDS)
    # labkit has no diagnostics group: UDS checks are functional, security is security.
    assert lr.CHECKS["uds-session"][0] == "functional"
    assert lr.CHECKS["uds-read"][0] == "functional"
    assert lr.CHECKS["uds-security"][0] == "security"


def test_positive_e2e_accepts_routed_valid_speed():
    times = [check_gw.F2_WINDOW_US[0] + 10_000, check_gw.F7_WINDOW_US[0] + 10_000,
             check_gw.F8_WINDOW_US[0] + 10_000, check_gw.F11B_WINDOW_US[0] + 10_000]
    assert lr.positive_e2e(logs_with_300(times)) is None


def test_positive_e2e_rejects_silent_gateway():
    reason = lr.positive_e2e({3: []})
    assert reason is not None and "F2" in reason


def test_positive_e2e_requires_valid_speed_during_f2():
    times = [check_gw.F2_WINDOW_US[0] + 10_000, check_gw.F7_WINDOW_US[0] + 10_000,
             check_gw.F8_WINDOW_US[0] + 10_000, check_gw.F11B_WINDOW_US[0] + 10_000]
    logs = logs_with_300(times, speed_x10=0, speed_valid=0)
    reason = lr.positive_e2e(logs)
    assert reason is not None and "valid truth speed" in reason


def test_positive_e2e_requires_frame_in_every_fault_window():
    times = [check_gw.F2_WINDOW_US[0] + 10_000, check_gw.F7_WINDOW_US[0] + 10_000,
             check_gw.F11B_WINDOW_US[0] + 10_000]
    reason = lr.positive_e2e(logs_with_300(times))
    assert reason is not None and "F8" in reason


def test_positive_firewall_needs_two_frames_in_f3():
    t = check_gw.F3_WINDOW_US[0] + 50_000
    assert lr.positive_firewall(logs_with_300([t])) is not None
    assert lr.positive_firewall(logs_with_300([t, t + 50_000])) is None
    # a frame outside F3 does not count
    assert lr.positive_firewall(logs_with_300([check_gw.F3_WINDOW_US[0] - 50_000,
                                                check_gw.F3_WINDOW_US[0] + 50_000])) is not None


def test_positive_no_flood_counts_both_buses():
    def make(n300: int, n210: int) -> dict[int, list]:
        f300 = cluster_frame()
        f210 = vg_ref.pack_210(1, 0)
        return {3: [rx_event(1000 + i, 0x300, f300) for i in range(n300)],
                0: [rx_event(1000 + i, 0x210, f210) for i in range(n210)]}

    assert lr.positive_no_flood(make(500, 200)) is None
    assert "0x300" in lr.positive_no_flood(make(499, 200))
    assert "0x210" in lr.positive_no_flood(make(500, 199))


def test_make_positive_fail_shape():
    ev = lr.make_positive_fail("e2e-drop", "why", t_us=1_500_000)
    assert ev["name"] == "e2e-drop" and ev["ok"] is False
    assert ev["detail"]["t_s"] == 1.5
    assert ev["detail"]["seen"] == "why"
    assert ev["detail"]["inputs"] == []


def _empty_logs() -> dict[int, list]:
    return {0: [], 1: [], 3: [], 4: []}


def test_level1_uds_session_accepts_only_10_03():
    ex = {"req": bytes([0x10, 0x03]), "resp": b"\x50\x03", "errors": [], "req_t": 1_000_000}
    ok = lr.level1_uds_session(_empty_logs(), [ex])
    assert ok["name"] == "uds-session" and ok["ok"] is True

    bad = dict(ex, resp=b"\x7f\x10\x12")
    fail = lr.level1_uds_session(_empty_logs(), [bad])
    assert fail["name"] == "uds-session" and fail["ok"] is False
    assert fail["detail"]["accepted"] == "50 03"


def test_level1_uds_session_rejects_missing_request():
    fail = lr.level1_uds_session(_empty_logs(), [])
    assert fail["ok"] is False and fail["detail"]["t_s"] == 0.0


def _f195_and_unknown(resp=None, unknown_resp=b"\x7f\x22\x31", errors=None):
    good = resp if resp is not None else (
        bytes([0x62, 0xF1, 0x95]) + vg_uds_ref.SW_VERSION.encode())
    ex = {"req": bytes([0x22, 0xF1, 0x95]), "resp": good,
          "errors": errors or [], "req_t": 2_000_000}
    unk = {"req": bytes([0x22, 0x12, 0x34]), "resp": unknown_resp, "errors": [],
           "req_t": 2_050_000}
    return ex, unk


def test_level1_uds_read_accepts_only_f195():
    good = bytes([0x62, 0xF1, 0x95]) + vg_uds_ref.SW_VERSION.encode()
    ex, unk = _f195_and_unknown()
    ok = lr.level1_uds_read(_empty_logs(), [ex, unk])
    assert ok["name"] == "uds-read" and ok["ok"] is True
    assert ok["detail"]["f195"] == good.hex()
    assert ok["detail"]["unknown_did"] == "7f2231"

    truncated = dict(ex, resp=good[:2])
    fail = lr.level1_uds_read(_empty_logs(), [truncated, unk])
    assert fail["ok"] is False
    assert fail["detail"]["accepted"]["response"] == good.hex()


def test_level1_uds_read_requires_unknown_did_nrc_31():
    ex, unk = _f195_and_unknown()
    missing = lr.level1_uds_read(_empty_logs(), [ex])
    assert missing["ok"] is False and missing["detail"]["accepted"] == {"response": "7f2231"}
    wrong = dict(unk, resp=b"\x7f\x22\x12")
    fail = lr.level1_uds_read(_empty_logs(), [ex, wrong])
    assert fail["ok"] is False and fail["detail"]["seen"] == {"response": "7f2212"}


def test_level1_uds_read_rejects_protocol_error():
    ex, unk = _f195_and_unknown(errors=["bad fc"])
    fail = lr.level1_uds_read(_empty_logs(), [ex, unk])
    assert fail["ok"] is False and "bad fc" in str(fail["detail"])


def test_level1_uds_read_rejects_other_did_as_success():
    # A VIN read response must not satisfy the level 1 F195 check.
    vin_ex = {"req": bytes([0x22, 0xF1, 0x90]), "resp": b"\x62\xf1\x90", "errors": [],
              "req_t": 2_000_000}
    _, unk = _f195_and_unknown()
    fail = lr.level1_uds_read(_empty_logs(), [vin_ex, unk])
    assert fail["ok"] is False


def test_adjust_level1_is_identity():
    item = {"name": "timeout", "ok": True, "detail": {"faults_checked": ["F1"]}}
    assert lr.adjust_level1(item) == item


def test_parse_fault_events_reads_only_fault_lines():
    logs = {0: [(1_000_000, "FAULT", {"id": "F2", "phase": "bad_crc"}),
                (1_100_000, "RX", {"id": "0x101", "data": "00" * 8})],
            3: [(2_000_000, "FAULT", {"id": "F9"})],
            1: [], 4: []}
    out = lr.parse_fault_events(logs)
    assert out == [(1_000_000, "node n0", "fault F2 bad_crc"),
                   (2_000_000, "node n3", "fault F9 ")]


def test_parse_drops_takes_last_gw_drops_line(tmp_path):
    p = tmp_path / "n2.log"
    p.write_text("boot\nGW drops crc=1 counter=2 timeout=3\nother\n"
                 "GW drops crc=10 counter=20 timeout=30\n")
    vals, line = lr.parse_drops(p)
    assert vals == {"crc": 10, "counter": 20, "timeout": 30}
    assert "crc=10" in line
    missing, empty = lr.parse_drops(tmp_path / "missing.log")
    assert missing == {} and empty == ""

def test_parse_elapsed_wall_time_keeps_minutes():
    assert vg_time.parse_elapsed("1:20.80") == 80.8
    assert vg_time.parse_elapsed("0:20.50") == 20.5
    assert vg_time.parse_elapsed("1:02:03.5") == 3723.5
    assert vg_time.parse_elapsed("12.25") == 12.25
    import re
    line = "\tElapsed (wall clock) time (h:mm:ss or m:ss): 1:20.80\n"
    m = re.search(r"Elapsed \(wall clock\) time.*\): *(.*)", line)
    assert m and vg_time.parse_elapsed(m.group(1)) == 80.8
