"""check_core.py: one passing and one failing synthetic excerpt per check (task qn-03a).

    python3 -m pytest -q tools/tests

The synthetic run uses truth origin 20 s and P at 36.8 s (S6); the F5 window is
sf 116..120 (23.2..24.2 s); beacons are skipped there.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_core.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_core", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    sys.modules["check_core"] = module
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CC = _load()
ORIGIN_MS = 20_000
P_S = {1: 36.0, 2: 36.5, 3: 37.0, 4: 37.2, 5: 40.0, 6: 36.7}
LAST_SF = 224
# the PICKs go out 2 ms into the station's slot in the superframe at or after the true P
P_PICK_US = {1: 180 * 200_000 + 20_200, 2: 182 * 200_000 + 40_200, 3: 185 * 200_000 + 60_200,
             4: 186 * 200_000 + 80_200, 5: 200 * 200_000 + 100_200, 6: 183 * 200_000 + 120_200}


def truth(**kw: Any) -> Any:
    return CC.Truth(origin_ms=ORIGIN_MS, p_s=dict(P_S), f4=True, f5=True)


def beacon(sf: int, ack: int = 0) -> str:
    return (f"N7 t={sf * 200_000} tx type=BEACON src=0 seq={sf & 0xFF} len=10 crc=ok slot=0 "
            f"off_us=0 air_us=10420 ack=0x{ack:02x} sf={sf}")


def hb(k: int, sf: int, hb_t: int | None = None, status: int = 0x03) -> str:
    t = sf * 200_000 + k * 20_000 + 2_000
    if hb_t is None:
        hb_t = t
    return (f"N7 t={t} rx type=HEARTBEAT src={k} seq={sf // 10} len=13 crc=ok slot={k} "
            f"off_us=2000 air_us=13546 hb_t={hb_t} status=0x{status:02x} rms_ug=1000")


def pick(k: int, t_us: int, seq: int | None = None, crc: str = "ok",
         pick_t_us: int | None = None) -> str:
    seq = k if seq is None else seq
    off = t_us - (t_us // 200_000) * 200_000 - k * 20_000
    pt = t_us if pick_t_us is None else pick_t_us
    return (f"N7 t={t_us} rx type=PICK src={k} seq={seq} len=13 crc={crc} slot={k} "
            f"off_us={off} air_us=13546 pick_t_us={pt} peak_ug10=0")


def pick_time(k: int) -> int:
    return P_PICK_US[k]


def good_lines() -> list[str]:
    lines: list[str] = []
    for sf in range(0, LAST_SF + 1):
        if sf not in range(115, 120):
            lines.append(beacon(sf))
    for k in range(1, 7):
        status = 0x03 if k != 5 else 0x02
        for sf in range(0, LAST_SF + 1, 10):
            lines.append(hb(k, sf, status=status))
    for k in P_S:
        if k not in (4, 5):
            lines.append(pick(k, P_PICK_US[k]))
    sf4 = pick_time(4) // 200_000
    pt = P_PICK_US[4]
    lines.append(pick(4, pick_time(4), crc="bad", seq=4, pick_t_us=pt))
    lines.append(pick(4, (sf4 + 1) * 200_000 + 4 * 20_000 + 2_000, seq=4, pick_t_us=pt))
    return lines


def run(lines: list[str], t: Any = None) -> dict[str, tuple[bool, str]]:
    frames = CC.parse_log_lines(lines)
    return {name: (ok, detail) for name, ok, detail in CC.run(frames, t or truth())}


def test_good_log_passes_all() -> None:
    res = run(good_lines())
    assert [name for name, _ in CC.CHECKS] == list(res)
    for name, (ok, detail) in res.items():
        assert ok, (name, detail)


def test_heartbeat_rate_fails_on_missing_heartbeat() -> None:
    lines = [ln for ln in good_lines() if hb(2, 10) not in ln]
    ok, detail = run(lines)["heartbeat-rate"]
    assert not ok, detail


def test_heartbeat_rate_fails_on_wrong_rate() -> None:
    # replace S1's heartbeat at sf 20 with one at sf 21: 200 ms after the one at sf 10
    lines = good_lines()
    lines = [ln for ln in lines if ln != hb(1, 20)]
    lines.append(hb(1, 22))
    ok, detail = run(lines)["heartbeat-rate"]
    assert not ok, detail


def test_sync_accuracy_fails_on_offset_heartbeat() -> None:
    lines = [hb(1, 10, hb_t=10 * 200_000 + 1 * 20_000 + 2_000 + 2_500)
             if ln == hb(1, 10) else ln for ln in good_lines()]
    ok, detail = run(lines)["sync-accuracy"]
    assert not ok, detail


def test_sync_accuracy_allows_3ms_in_f5() -> None:
    # the heartbeat at sf 120 (24.022 s) is the first after the 5 skipped beacons: the 3 ms
    # F5 tolerance applies to it
    lines = [hb(1, 120, hb_t=120 * 200_000 + 1 * 20_000 + 2_000 + 2_500)
             if ln == hb(1, 120) else ln for ln in good_lines()]
    ok, detail = run(lines)["sync-accuracy"]
    assert ok, detail
    # the same error at sf 140, outside F5, is over the 2 ms tolerance
    lines = [hb(1, 140, hb_t=140 * 200_000 + 1 * 20_000 + 2_000 + 2_500)
             if ln == hb(1, 140) else ln for ln in good_lines()]
    ok, _ = run(lines)["sync-accuracy"]
    assert not ok


def test_pick_accuracy_fails_on_late_pick() -> None:
    lines = [pick(1, P_PICK_US[1] + 150_000) if ln == pick(1, P_PICK_US[1]) else ln
             for ln in good_lines()]
    ok, detail = run(lines)["pick-accuracy"]
    assert not ok, detail


def test_no_false_pick_fails_on_early_pick() -> None:
    lines = good_lines() + [pick(3, 8_000_000 + 60_200)]
    ok, detail = run(lines)["no-false-pick"]
    assert not ok, detail


def test_no_false_pick_fails_on_s5_pick() -> None:
    lines = good_lines() + [pick(5, P_PICK_US[5])]
    ok, detail = run(lines)["no-false-pick"]
    assert not ok, detail


def test_sensor_health_fails_on_s5_reports_ok() -> None:
    lines = [hb(5, 0, status=0x03) if ln == hb(5, 0, status=0x02) else ln for ln in good_lines()]
    ok, detail = run(lines)["sensor-health"]
    assert not ok, detail


def test_sensor_health_fails_on_working_station_flat() -> None:
    lines = [hb(3, 0, status=0x02) if ln == hb(3, 0, status=0x03) else ln for ln in good_lines()]
    ok, detail = run(lines)["sensor-health"]
    assert not ok, detail


def test_retransmit_fails_when_no_retransmission() -> None:
    lines = good_lines()
    sf4 = pick_time(4) // 200_000
    pt = P_PICK_US[4]
    retx = pick(4, (sf4 + 1) * 200_000 + 4 * 20_000 + 2_000, seq=4, pick_t_us=pt)
    lines = [ln for ln in lines if ln != retx]
    ok, detail = run(lines)["retransmit"]
    assert not ok, detail


def test_retransmit_fails_when_first_pick_intact() -> None:
    lines = [pick(4, pick_time(4), seq=4, pick_t_us=P_PICK_US[4])
             if ln == pick(4, pick_time(4), crc="bad", seq=4, pick_t_us=P_PICK_US[4])
             else ln for ln in good_lines()]
    ok, detail = run(lines)["retransmit"]
    assert not ok, detail