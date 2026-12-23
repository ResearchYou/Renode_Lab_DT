"""check_operator.py: one passing and one failing synthetic case per rule (ps-03c).

    python3 -m pytest -q trusted/tools/tests/test_check_operator.py
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "check_operator.py"


def _load() -> Any:
    spec = importlib.util.spec_from_file_location("check_operator", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


CO = _load()


def plan_p() -> list[dict[str, Any]]:
    return [
        {"id": "S0", "t_s": 0.0},
        {"id": "O1", "t_s": 2.0, "kind": "normal_stroke", "apart_ms": 10, "seed": 1},
        {"id": "O3", "t_s": 3.75, "what": "curtain_break_mute_zone", "apart_ms": 10},
        {"id": "O2", "t_s": 6.4, "what": "hand_through_curtain", "apart_ms": 10},
        {"id": "O4", "t_s": 4.6, "what": "curtain_break_upstroke", "apart_ms": 10},
        {"id": "O5", "t_s": 13.0, "what": "hands_600ms_apart", "apart_ms": 600},
        {"id": "O6", "t_s": 14.0, "what": "left_held_right_twice", "apart_ms": 200},
        {"id": "O7", "t_s": 12.5, "what": "left_released_closing", "apart_ms": 10},
        {"id": "O8", "t_s": 18.5, "what": "estop_reset_held_1s", "apart_ms": 10},
        {"id": "H1", "t_s": 5.0, "cmd": "ACK", "n": 0},
    ]


def evts_p() -> list[tuple[int, str, dict[str, str]]]:
    return [
        (2_000_000, "two_hand", {"elem": "O1", "state": "start", "apart_ms": "10"}),
        (3_750_000, "curtain_break", {"elem": "O3"}),
        (3_950_000, "curtain_clear", {}),
        (4_600_000, "curtain_break", {"elem": "O4"}),
        (6_400_000, "curtain_break", {"elem": "O2"}),
        (6_525_000, "hand_at_hazard", {"elem": "O2"}),
        (8_555_000, "reset", {}),
        (13_000_000, "two_hand", {"elem": "O5", "state": "start", "apart_ms": "600"}),
        (15_500_000, "two_hand", {"elem": "O6", "state": "start", "apart_ms": "200"}),
        (12_900_000, "reset", {}),
        (18_500_000, "op_skipped", {"id": "O8", "why": "no_closing_stroke"}),
        (1_000_000, "stroke_done", {}),
        (5_000_000, "stroke_done", {}),
        (9_000_000, "stroke_done", {}),
    ]


def plan_e() -> list[dict[str, Any]]:
    return [
        {"id": "S0", "t_s": 0.0},
        {"id": "E1", "t_s": 3.0, "what": "estop2_welded", "apart_ms": 10},
        {"id": "E2", "t_s": 5.0, "what": "th_l_nc_stuck"},
        {"id": "E3", "t_s": 7.0, "what": "ossd2_stuck_on"},
        {"id": "X1", "t_s": 12.0, "channel": "B"},
    ]


def evts_e() -> list[tuple[int, str, dict[str, str]]]:
    return [
        (3_050_000, "stuck", {"bit": "ESTOP_2", "state": "on"}),
        (5_050_000, "stuck", {"bit": "TH_L_NC", "state": "on"}),
        (7_050_000, "stuck", {"bit": "OSSD_2", "state": "on"}),
    ]


def write_dump(tmp_path: Path, n2: str, n0: str = "", n1: str = "", plan: str = "") -> Path:
    (tmp_path / "n2.log").write_text(n2)
    (tmp_path / "n0.log").write_text(n0)
    (tmp_path / "n1.log").write_text(n1)
    (tmp_path / "plan.jsonl").write_text(plan)
    return tmp_path


def evt_text(evts: list[tuple[int, str, dict[str, str]]]) -> str:
    out = []
    for t, kind, fields in evts:
        extra = " " + " ".join(f"{k}={v}" for k, v in fields.items()) if fields else ""
        out.append(f"EVT {t} {kind}{extra}")
    return "\n".join(out) + "\n"


# ---- operator rules -------------------------------------------------------------------------


def test_all_events_present_passes() -> None:
    ok, detail = CO.check_operator(plan_p(), evts_p(), "P")
    assert ok, detail
    assert "strokes=3" in detail


def test_missing_event_fails() -> None:
    evts = [e for e in evts_p() if e[2].get("elem") != "O1"]
    ok, detail = CO.check_operator(plan_p(), evts, "P")
    assert not ok
    assert "O1" in detail and "no EVT line" in detail


def test_missing_reset_for_o7_fails() -> None:
    evts = [(t, k, f) for t, k, f in evts_p() if not (k == "reset" and t == 12_900_000)]
    ok, detail = CO.check_operator(plan_p(), evts, "P")
    assert not ok
    assert "O7" in detail and "no EVT line" in detail


def test_o6_needs_no_evt_line() -> None:
    evts = [(t, k, f) for t, k, f in evts_p() if not (k == "two_hand" and f.get("elem") == "O6")]
    ok, detail = CO.check_operator(plan_p(), evts, "P")
    assert ok, detail


def test_skipped_without_reason_fails() -> None:
    ok, detail = CO.check_operator(plan_p(), evts_p(), "P")
    assert ok
    bad = [(t, k, f) for t, k, f in evts_p() if not (k == "reset" and t == 12_900_000)]
    bad.append((12_900_000, "op_skipped", {"id": "O7", "why": ""}))
    ok, detail = CO.check_operator(plan_p(), bad, "P")
    assert not ok
    assert "O7: op_skipped without a reason" in detail


def test_o2_skip_fails() -> None:
    evts = [e for e in evts_p() if e[2].get("elem") != "O2"]
    evts.append((6_400_000, "op_skipped", {"id": "O2", "why": "no_closing_p_60_340"}))
    ok, detail = CO.check_operator(plan_p(), evts, "P")
    assert not ok
    assert "O2 skipped" in detail


def test_strokes_below_three_in_p_fail() -> None:
    evts = [e for e in evts_p() if not (e[1] == "stroke_done" and e[0] == 9_000_000)]
    ok, detail = CO.check_operator(plan_p(), evts, "P")
    assert not ok
    assert "2 stroke_done in P" in detail


def test_e_events_present_passes() -> None:
    ok, detail = CO.check_operator(plan_e(), evts_e(), "E")
    assert ok, detail


def test_e_missing_stuck_fails() -> None:
    evts = [e for e in evts_e() if e[2].get("bit") != "TH_L_NC"]
    ok, detail = CO.check_operator(plan_e(), evts, "E")
    assert not ok
    assert "E2" in detail


# ---- x1 rules -------------------------------------------------------------------------------


def io_timeout(t_us: int, ch: str = "B") -> list[tuple[int, str, str]]:
    return [(t_us, ch, "timeout")]


def test_x1_timeout_within_40_ms_passes() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 12_000_000, 14_000_000, 19_900_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_020_000), n0, n1)
    assert ok, detail


def test_x1_timeout_exactly_40_ms_passes() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 12_000_000, 19_900_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_030_000), n0, n1)
    assert ok, detail


def test_x1_timeout_too_late_fails() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 12_000_000, 19_900_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_030_001), n0, n1)
    assert not ok
    assert "40.0 ms after n1's last OUTPUT" in detail


def test_x1_no_timeout_fails() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 12_000_000, 19_900_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_000_000, "A"), n0, n1)
    assert not ok
    assert "no IO conn=B error=timeout" in detail


def test_x1_n0_silent_after_n1_fails() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 11_990_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_020_000), n0, n1)
    assert not ok
    assert "n0" in detail


def test_x1_n0_one_period_after_the_pause_passes() -> None:
    n1 = [0, 11_990_000]
    n0 = [0, 11_990_000, 12_000_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(12_020_000), n0, n1)
    assert ok, detail


def test_x1_n1_stops_before_x1_fails() -> None:
    n1 = [0, 10_000_000]
    n0 = [0, 12_000_000, 19_900_000]
    ok, detail = CO.check_x1(plan_e(), io_timeout(10_030_000), n0, n1)
    assert not ok
    assert "before X1" in detail


def test_x1_cli_end_to_end(tmp_path: Path) -> None:
    import json
    import subprocess
    import sys

    plan = "".join(json.dumps(e) + "\n" for e in plan_e())
    n2 = evt_text(evts_e()) + "IO 12002000 conn=B error=timeout\n"
    n0 = "OUT 0 ch=A out=00 seq=0\nOUT 12_000_000 ch=A out=01 seq=1500\n" \
         "OUT 19900000 ch=A out=01 seq=2487\n"
    n1 = "FAKE 119 role=B\nOUT 0 ch=B out=00 seq=0\nOUT 11990000 ch=B out=01 seq=1498\n"
    dump = write_dump(tmp_path, n2, n0, n1, plan)
    res = subprocess.run([sys.executable, str(SCRIPT), str(dump), "E", str(tmp_path / "plan.jsonl")],
                         capture_output=True, text=True)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "operator E: PASS" in res.stdout
    assert "x1: PASS" in res.stdout