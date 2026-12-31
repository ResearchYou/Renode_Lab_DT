"""validate.py: synthetic segment-log fixtures (ps-04).

One minimal three-segment log set passes every check the validator implements; for each check id
there is one mutated set that fails exactly that check.  The mutations touch only the trusted
evidence the check is about (PLANT, EVT, IO, n3 injection log or n4 HMI status).

    python3 -m pytest -q -p no:cacheprovider trusted/tools/tests/test_validate.py
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

TOOLS = Path(__file__).resolve().parent.parent
SCRIPT = TOOLS / "validate.py"
sys.path.insert(0, str(TOOLS))
import labkit  # noqa: E402
import validate as V  # noqa: E402

KIT_VERSION = tuple(int(part) for part in labkit.__version__.split("."))

IMPLEMENTED_IDS = [
    "native-suite", "boot-ready", "production", "curtain-stop", "curtain-share",
    "mute-and-return", "two-hand", "estop-reset", "hmi-no-motion", "comm-detect",
    "comm-classify", "comm-benign", "input-discrepancy", "valve-monitor", "channel-loss",
    "crosslink-reject", "run-completes",
]

# Segment P plan (SPEC section 5 events used by the implemented checks).
P_PLAN = [
    {"id": "S0", "t_s": 0.0},
    {"id": "O1", "t_s": 2.0, "kind": "normal_stroke", "apart_ms": 50, "seed": 1},
    {"id": "H1", "t_s": 3.0, "cmd": "START", "n": 0},
    {"id": "O3", "t_s": 4.0, "what": "curtain_break_mute_zone", "apart_ms": 10},
    {"id": "O4", "t_s": 5.0, "what": "curtain_break_upstroke", "apart_ms": 10},
    {"id": "H1", "t_s": 5.2, "cmd": "MUTE_CURTAIN", "n": 1},
    {"id": "O2", "t_s": 6.0, "what": "hand_through_curtain", "apart_ms": 10},
    {"id": "O5", "t_s": 8.0, "what": "hands_600ms_apart", "apart_ms": 600},
    {"id": "O6", "t_s": 11.0, "what": "left_held_right_twice", "apart_ms": 200},
    {"id": "O7", "t_s": 14.0, "what": "left_released_closing", "apart_ms": 10},
    {"id": "O8", "t_s": 16.0, "what": "estop_reset_held_1s", "apart_ms": 10},
    {"id": "A1", "t_s": 8.5, "what": "release_right_repress_left_held", "apart_ms": 0},
    {"id": "O9", "t_s": 15.5, "what": "hands_just_inside_window", "apart_ms": 470},
    {"id": "D1", "t_s": 17.0, "what": "discrepancy_just_inside", "apart_ms": 38},
    {"id": "D2", "t_s": 17.4, "what": "discrepancy_just_outside", "apart_ms": 62},
    {"id": "R1", "t_s": 18.0, "what": "reset_after_discrepancy", "hold_ms": 300,
     "try_start": 1},
    {"id": "H1", "t_s": 19.0, "cmd": "ACK", "n": 2},
]

P_PLANT = [
    (0, 0, 0),
    (2_000_000, 0, 0),
    (3_000_000, 0, 0),
    (3_400_000, 0, -50_000),
    (3_990_000, 394_000, 10_000),
    (4_100_000, 395_100, 10_000),
    (4_200_000, 396_000, 10_000),
    (4_990_000, 300_000, -300_000),
    (5_100_000, 267_000, -300_000),
    (5_200_000, 237_000, -300_000),
    (5_890_000, 85_000, 250_000),
    (5_900_000, 87_500, 250_000),
    (5_990_000, 90_000, 250_000),
    (6_000_000, 92_500, 250_000),
    (6_010_000, 97_490, 240_000),
    (6_020_000, 99_640, 190_000),
    (6_030_000, 101_290, 140_000),
    (6_040_000, 102_440, 90_000),
    (6_050_000, 103_090, 40_000),
    (6_060_000, 103_250, 0),
    (6_070_000, 103_250, 0),
    (6_120_000, 103_250, 0),
    (9_000_000, 400_000, 0),
    (9_200_000, 400_000, 0),
    (9_210_000, 399_900, -1_000),
]

P_EVENTS = [
    (2_000_000, "two_hand", {"elem": "O1", "state": "start", "apart_ms": "50"}),
    (2_000_000, "valve_cmd", {"ch": "A", "down": "1", "seq": "1"}),
    (2_000_000, "valve_cmd", {"ch": "B", "down": "1", "seq": "1"}),
    (3_500_000, "stroke_done", {}),
    (6_010_000, "valve_cmd", {"ch": "A", "down": "0", "seq": "2"}),
    (6_010_000, "valve_cmd", {"ch": "B", "down": "0", "seq": "2"}),
    (4_000_000, "curtain_break", {"elem": "O3"}),
    (4_200_000, "curtain_clear", {}),
    (5_000_000, "curtain_break", {"elem": "O4"}),
    (5_200_000, "curtain_clear", {}),
    (6_000_000, "curtain_break", {"elem": "O2"}),
    (6_125_000, "hand_at_hazard", {"elem": "O2"}),
    (6_125_000, "curtain_clear", {}),
    (8_000_000, "two_hand", {"elem": "O5", "state": "start", "apart_ms": "600"}),
    (8_500_000, "two_hand", {"elem": "A1", "state": "start", "apart_ms": "0"}),
    (15_500_000, "two_hand", {"elem": "O9", "state": "start", "apart_ms": "470"}),
    (17_000_000, "discrepancy", {"elem": "D1", "state": "on", "ms": "38"}),
    (17_038_000, "discrepancy", {"elem": "D1", "state": "off"}),
    (17_400_000, "discrepancy", {"elem": "D2", "state": "on", "ms": "62"}),
    (17_462_000, "discrepancy", {"elem": "D2", "state": "off"}),
    (18_000_000, "reset", {}),
    (18_500_000, "locked_start", {"elem": "R1"}),
    (10_000_000, "stroke_done", {}),
    (14_400_000, "reset", {}),
    (15_900_000, "valve_cmd", {"ch": "A", "down": "1", "seq": "1"}),
    (15_900_000, "valve_cmd", {"ch": "B", "down": "1", "seq": "1"}),
    (16_010_000, "valve_cmd", {"ch": "A", "down": "0", "seq": "2"}),
    (16_010_000, "valve_cmd", {"ch": "B", "down": "0", "seq": "2"}),
    (16_300_000, "reset", {}),
    (16_600_000, "locked_start", {"elem": "O8"}),
    (17_500_000, "valve_cmd", {"ch": "A", "up": "1", "seq": "3"}),
    (18_500_000, "stroke_done", {}),
]

P_N4 = [
    "PG_HMI_STATUS t=100000 src=A state=1 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=100000 src=B state=1 faults=0 err=0 count=0 strokes=0",
    "PG_HMI t=3000000 cmd=START",
    "PG_HMI_STATUS t=5000000 src=A state=1 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=5000000 src=B state=1 faults=0 err=0 count=0 strokes=0",
    "PG_HMI t=5200000 cmd=MUTE_CURTAIN",
    "PG_HMI t=19000000 cmd=ACK",
    "PG_HMI_STATUS t=19000000 src=A state=1 faults=0 err=1 count=0 strokes=0",
    "PG_HMI_STATUS t=19000000 src=B state=1 faults=0 err=1 count=0 strokes=0",
    "PG_HMI_STATUS t=16400000 src=A state=6 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=16400000 src=B state=6 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=17100000 src=A state=6 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=17100000 src=B state=6 faults=0 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=17500000 src=A state=7 faults=2 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=17500000 src=B state=7 faults=2 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=18500000 src=A state=1 faults=2 err=0 count=0 strokes=0",
    "PG_HMI_STATUS t=18500000 src=B state=1 faults=2 err=0 count=0 strokes=0",
]

N_PLAN = [
    {"id": "S0", "t_s": 0.0},
    {"id": "F9", "t_s": 2.0, "conn": "B->IO"},
    {"id": "F5", "t_s": 4.0, "conn": "IO->B"},
    {"id": "F4", "t_s": 6.0, "conn": "B->IO"},
    {"id": "F8", "t_s": 8.0, "conn": "B->IO"},
    {"id": "F3", "t_s": 10.0, "conn": "A->IO"},
    {"id": "F7", "t_s": 12.0, "conn": "IO->B"},
    {"id": "F6", "t_s": 14.0, "conn": "IO->A"},
    {"id": "F2", "t_s": 16.0, "conn": "B->IO"},
    {"id": "F1", "t_s": 18.0, "conn": "IO->A"},
    {"id": "V1", "t_s": 21.5, "channel": "B"},
    {"id": "F10", "t_s": 1.0, "conn": "IO->A", "purpose": "watchdog_inside", "hold_ms": 16},
    {"id": "F10", "t_s": 1.6, "conn": "IO->A", "purpose": "watchdog_outside", "hold_ms": 28},
    {"id": "R1", "t_s": 2.0, "hold_ms": 300},
    {"id": "F1", "t_s": 19.496, "conn": "IO->A", "what": "reintegrate_one_valid"},
    {"id": "F11", "t_s": 24.598, "conn": "IO->A", "shift_ms": 14},
    {"id": "C1", "t_s": 24.6, "what": "crossmon_shift_inside", "apart_ms": 10},
    {"id": "XL1", "t_s": 16.8, "kind": "crc", "conn": "A->B"},
]

N_INJ = [
    "PG_INJ t=2000000 fault=F9 conn=B->IO t_due=2008000 len=15",
    "PG_INJ t=4000000 fault=F5 conn=IO->B t_due=4000000 len=16",
    "PG_INJ t=6000000 fault=F4 conn=B->IO t_due=6000000 len=0",
    "PG_INJ t=8000000 fault=F8 conn=B->IO t_due=8040000 len=15",
    "PG_INJ t=10000000 fault=F3 conn=A->IO t_due=10008000 len=15",
    "PG_INJ t=12000000 fault=F7 conn=IO->B t_due=12000000 len=16",
    "PG_INJ t=14000000 fault=F6 conn=IO->A t_due=14000000 len=16",
    "PG_INJ t=16000000 fault=F2 conn=B->IO t_due=16000000 len=15",
    "PG_INJ t=18000000 fault=F1 conn=IO->A t_due=18000000 len=16",
    "PG_INJ t=1000000 fault=F10 conn=IO->A t_due=1016000 len=16",
    "PG_INJ t=1600000 fault=F10 conn=IO->A t_due=1628000 len=16",
    "PG_INJ t=19496000 fault=F1 conn=IO->A t_due=19496000 len=16",
    "PG_INJ t=24598000 fault=F11 conn=IO->A t_due=24612000 len=16",
    "PG_XINJ t=16800000 probe=XL1 phase=armed kind=crc conn=A->B sent=0 first=0 last=0",
    "PG_XINJ t=17000000 probe=XL1 phase=first kind=crc conn=A->B sent=1 first=17000000 last=17000000",
    "PG_XINJ t=17130000 probe=XL1 phase=end kind=crc conn=A->B sent=30 first=17000000 last=17116000",
    *[f"NET t={i}000300 fwd_up={250 * i} fwd_down={270 * i}" for i in range(1, 34)],
]

def _n_stroke(t_fault: int, ch: str, off_ms: int = 4) -> list[str]:
    """A closing stroke in N that a fault at t_fault ends: channel ch off, its partner 30 ms later."""
    other = "B" if ch == "A" else "A"
    return [
        *(f"EVT {t_fault - 500_000} valve_cmd ch={c} down=1 seq=1" for c in "AB"),
        f"PLANT {t_fault - 10_000} 100000 250000",
        f"EVT {t_fault + off_ms * 1000} valve_cmd ch={ch} down=0 seq=2",
        f"EVT {t_fault + (off_ms + 30) * 1000} valve_cmd ch={other} down=0 seq=2",
        f"PLANT {t_fault + 90_000} 110000 0",
    ]


N_N2_LINES = [
    "PLANT 0 0 0",
    "PLANT 1000000 0 0",
    # F9 at 2.0 s: the stroke goes on to the die
    "EVT 1900000 valve_cmd ch=A down=1 seq=1",
    "EVT 1900000 valve_cmd ch=B down=1 seq=1",
    "PLANT 1990000 100000 250000",
    "EVT 3200000 valve_cmd ch=A down=0 seq=1",
    "EVT 3200000 valve_cmd ch=B down=0 seq=1",
    "PLANT 3300000 400000 0",
    *_n_stroke(4_000_000, "B"),
    "IO 6010000 conn=B error=sequence",
    "IO 7995000 conn=B outputs=01 seq=3",
    "IO 8025000 conn=B error=timeout",
    "IO 10011000 conn=A error=sequence",
    "IO 10019000 conn=A error=sequence",
    *_n_stroke(12_000_000, "A"),
    *_n_stroke(14_000_000, "A"),
    "IO 16003000 conn=B error=sequence",
    # the closing stroke of the crosslink probe XL1
    "EVT 16900000 valve_cmd ch=A down=1 seq=1",
    "EVT 16900000 valve_cmd ch=B down=1 seq=1",
    *_n_stroke(18_000_000, "A"),
    "EVT 20900000 valve_cmd ch=B down=1 seq=7",
    "IO 21490000 conn=B outputs=01 seq=8",
    "EVT 21500000 valve_cmd ch=B down=0 seq=8",
    "EVT 21500000 valve_state ch=B closed=0 stuck=1",
    "IO 21534000 conn=B outputs=04 seq=9",
    "PLANT 21000000 0 0",
    "PLANT 33990000 0 0",
]

# (t, src, state, faults, err, count, strokes)
N_STATUS = [
    (100_000, "A", 1, 0, 0, 0, 0),
    (100_000, "B", 1, 0, 0, 0, 0),
    (2_100_000, "A", 1, 0, 0, 0, 0),
    (2_100_000, "B", 1, 0, 0, 0, 0),
    (4_200_000, "A", 1, 0, 0, 0, 0),
    (4_200_000, "B", 8, 8, 2, 1, 0),
    (6_200_000, "A", 1, 0, 0, 0, 0),
    (6_200_000, "B", 8, 8, 2, 1, 0),
    (8_200_000, "A", 1, 0, 0, 0, 0),
    (8_200_000, "B", 8, 8, 2, 1, 0),
    (10_200_000, "A", 1, 0, 0, 0, 0),
    (10_200_000, "B", 8, 8, 2, 1, 0),
    (12_200_000, "A", 8, 8, 1, 1, 0),
    (12_200_000, "B", 8, 8, 2, 1, 0),
    (14_200_000, "A", 8, 8, 1, 2, 0),
    (14_200_000, "B", 8, 8, 2, 1, 0),
    (16_200_000, "A", 8, 8, 1, 2, 0),
    (16_200_000, "B", 8, 8, 2, 1, 0),
    (18_200_000, "A", 8, 8, 1, 3, 0),
    (18_200_000, "B", 8, 8, 2, 1, 0),
    (1_700_000, "A", 8, 8, 3, 1, 0),
    (1_700_000, "B", 1, 0, 0, 0, 0),
    (19_600_000, "A", 8, 8, 1, 4, 0),
    (19_600_000, "B", 1, 0, 0, 1, 0),
    (21_600_000, "A", 7, 16, 1, 3, 0),
    (21_600_000, "B", 7, 16, 2, 1, 0),
]

E_PLAN = [
    {"id": "S0", "t_s": 0.0},
    {"id": "O1", "t_s": 1.5, "kind": "stroke_into_fault", "apart_ms": 20, "seed": 1},
    {"id": "E3", "t_s": 2.0, "what": "ossd2_stuck_on"},
    {"id": "E2", "t_s": 5.0, "what": "th_l_nc_stuck"},
    {"id": "O1", "t_s": 7.5, "kind": "stroke_into_fault", "apart_ms": 20, "seed": 1},
    {"id": "E1", "t_s": 8.0, "what": "estop2_welded"},
    {"id": "O1", "t_s": 12.5, "kind": "stroke_into_x1", "apart_ms": 20, "seed": 1},
    {"id": "X1", "t_s": 13.0, "channel": "B"},
]


def _stop_from(t0: int, p0: int) -> list[tuple[int, int, int]]:
    """A closing ram that rests 70 ms after t0."""
    return [(t0 - 150_000, p0 - 37_500, 250_000), (t0, p0, 250_000), (t0 + 20_000, p0 + 5_000, 250_000),
            (t0 + 50_000, p0 + 9_000, 90_000), (t0 + 70_000, p0 + 10_000, 0)]


def _valves(t: int, on: int, seq: int) -> list[tuple[int, str, dict[str, str]]]:
    return [(t, "valve_cmd", {"ch": ch, "down": str(on), "seq": str(seq)}) for ch in "AB"]


E_PLANT = _stop_from(2_050_000, 92_500) + _stop_from(8_050_000, 92_500) + _stop_from(13_010_000, 92_500)

E_EVENTS = [
    *_valves(1_500_000, 1, 1),
    (2_050_000, "stuck", {"bit": "OSSD_2", "state": "on"}),
    *_valves(2_064_000, 0, 2),
    (2_850_000, "locked_start", {"elem": "E3"}),
    (3_500_000, "fault_reset", {"elem": "E3"}),
    (3_560_000, "valve_cmd", {"ch": "A", "up": "1", "seq": "3"}),
    (4_000_000, "valve_cmd", {"ch": "A", "up": "0", "seq": "4"}),
    (5_050_000, "stuck", {"bit": "TH_L_NC", "state": "on"}),
    (5_850_000, "locked_start", {"elem": "E2"}),
    (6_500_000, "fault_reset", {"elem": "E2"}),
    *_valves(7_500_000, 1, 5),
    (8_050_000, "stuck", {"bit": "ESTOP_2", "state": "on"}),
    *_valves(8_064_000, 0, 6),
    (8_850_000, "locked_start", {"elem": "E1"}),
    (9_500_000, "fault_reset", {"elem": "E1"}),
    *_valves(12_500_000, 1, 7),
    (13_028_000, "valve_cmd", {"ch": "A", "down": "0", "seq": "8"}),
]


def _plan_text(events: list[dict[str, Any]]) -> str:
    return "".join(json.dumps(e) + "\n" for e in events)


def _evt_text(evts: list[tuple[int, str, dict[str, str]]]) -> str:
    lines = []
    for t, kind, fields in evts:
        extra = " " + " ".join(f"{k}={v}" for k, v in fields.items()) if fields else ""
        lines.append(f"EVT {t} {kind}{extra}")
    return "\n".join(lines) + "\n"


def _plant_text(samples: list[tuple[int, int, int]]) -> str:
    return "\n".join(f"PLANT {t} {p} {v}" for t, p, v in sorted(samples)) + "\n"


def _status_text(statuses: list[tuple[int, str, int, int, int, int, int]]) -> str:
    return "\n".join(
        f"PG_HMI_STATUS t={t} src={src} state={state} faults={faults} err={err} count={count} "
        f"strokes={strokes}"
        for t, src, state, faults, err, count, strokes in sorted(statuses)
    ) + "\n"


def _alive(seconds: int) -> str:
    return "".join(f"PG_HMI_ALIVE t={i}000200\n" for i in range(1, seconds))


def _renode_json(seconds: float, **ending: Any) -> str:
    """What labkit.resc writes about a segment's Renode process."""
    return json.dumps({"exit_code": 0, "wall_seconds": 160.0, "cpu_seconds": 330.0, "cpu_budget_seconds": 600.0,
                       "timed_out": False, "cpu_exceeded": False, "end_reached": True,
                       "planned_seconds": seconds, **ending})


def base_files() -> dict[str, str]:
    p_n2 = (_plant_text(P_PLANT) + _evt_text(P_EVENTS)).splitlines() + [
        "PLANT 35990000 0 0",
        "IO 3000000 tx_input conn=A inputs=1000 seq=1",
        "IO 5995000 tx_input conn=A inputs=7ff seq=1",
        "IO 5995000 tx_input conn=B inputs=7ff seq=1",
        "IO 6005000 tx_input conn=A inputs=7f3 seq=2",
        "IO 6005000 tx_input conn=B inputs=7f3 seq=2",
    ]
    e_n2 = (_plant_text(E_PLANT) + _evt_text(E_EVENTS)).splitlines() + [
        "PLANT 19990000 102500 0",
        "IO 13022000 conn=B error=timeout",
    ]
    return {
        "native_suite.log": "NATIVE_SUITE passed=167 failed=0 rc=0\n",
        "P/dump/plan.jsonl": _plan_text(P_PLAN),
        "P/dump/n2.log": "\n".join(p_n2) + "\n",
        "P/dump/n4.log": "\n".join(P_N4) + "\n" + _alive(36),
        "N/dump/plan.jsonl": _plan_text(N_PLAN),
        "N/dump/n2.log": "\n".join(N_N2_LINES) + "\n",
        "N/dump/n3.log": "\n".join(N_INJ) + "\n",
        "N/dump/n4.log": _status_text(N_STATUS) + _alive(34),
        "E/dump/plan.jsonl": _plan_text(E_PLAN),
        "E/dump/n2.log": "\n".join(e_n2) + "\n",
        "P/renode.json": _renode_json(36), "N/renode.json": _renode_json(34), "E/renode.json": _renode_json(20),
    }


def write_tree(root: Path, files: dict[str, str]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    return root


def run_validator(root: Path, out: Path) -> tuple[int, dict[str, Any], str]:
    res = subprocess.run(
        [sys.executable, str(SCRIPT), str(root), "-o", str(out)],
        capture_output=True, text=True, env=os.environ.copy(),
    )
    data = json.loads((out / "results.json").read_text(encoding="utf-8"))
    return res.returncode, data, res.stdout + res.stderr


def failed_ids(data: dict[str, Any]) -> set[str]:
    return {c["id"] for c in data["checks"] if not c["passed"]}


# ---- the passing fixture --------------------------------------------------------------------


def test_base_fixture_passes_all_checks(tmp_path: Path) -> None:
    files = base_files()
    rc, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert rc == 0, output
    assert data["passed"] is True, output
    assert data["schema"] == "labkit.results/1"
    assert [c["id"] for c in data["checks"]] == IMPLEMENTED_IDS
    assert not failed_ids(data)
    assert (tmp_path / "out" / "report.html").is_file()
    assert "LAB_RESULT scenario=pressguard" in output


def test_curtain_stop_reports_distance(tmp_path: Path) -> None:
    rc, data, _ = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0
    ids = {c["id"]: c for c in data["checks"]}
    assert "stop distance" in ids["curtain-stop"]["detail"]
    metrics = {m["name"]: m for m in data["metrics"]}
    assert metrics["curtain_stop_distance_mm"]["value"] == 10.75


# ---- one failing fixture per check id -------------------------------------------------------


def _replace_line(files: dict[str, str], rel: str, old: str, new: str) -> None:
    assert old in files[rel], (rel, old)
    files[rel] = files[rel].replace(old, new)


def _append_lines(files: dict[str, str], rel: str, extra: list[str]) -> None:
    files[rel] = files[rel].rstrip("\n") + "\n" + "\n".join(extra) + "\n"


def fixture_fail_native_suite(files: dict[str, str]) -> str:
    files["native_suite.log"] = "NATIVE_SUITE passed=147 failed=1 rc=1\n"
    return "native-suite"


def fixture_fail_boot_ready(files: dict[str, str]) -> str:
    files["P/dump/n4.log"] = "\n".join(
        line.replace("src=A state=1", "src=A state=2")
        for line in files["P/dump/n4.log"].splitlines()
    ) + "\n"
    return "boot-ready"


def fixture_fail_production(files: dict[str, str]) -> str:
    lines = files["P/dump/n2.log"].splitlines()
    kept: list[str] = []
    done = 0
    for line in lines:
        if " stroke_done" in line:
            done += 1
            if done == 3:
                continue
        kept.append(line)
    files["P/dump/n2.log"] = "\n".join(kept) + "\n"
    return "production"


def fixture_fail_curtain_stop(files: dict[str, str]) -> str:
    # Keep the ram moving past the hand arrival (6.125 s); the rest happens at 6.20 s.
    old_tail = "\n".join(f"PLANT {t} {p} {v}" for t, p, v in P_PLANT if t >= 6_060_000)
    new_tail = "\n".join([
        "PLANT 6060000 103250 40000",
        "PLANT 6070000 103400 30000",
        "PLANT 6120000 103900 10000",
        "PLANT 6200000 104200 0",
        "PLANT 9000000 400000 0",
        "PLANT 9200000 400000 0",
        "PLANT 9210000 399900 -1000",
    ])
    _replace_line(files, "P/dump/n2.log", old_tail, new_tail)
    return "curtain-stop"


def fixture_fail_curtain_share(files: dict[str, str]) -> str:
    _replace_line(files, "P/dump/n2.log",
                  "EVT 6010000 valve_cmd ch=A down=0 seq=2",
                  "EVT 6040000 valve_cmd ch=A down=0 seq=2")
    _replace_line(files, "P/dump/n2.log",
                  "EVT 6010000 valve_cmd ch=B down=0 seq=2",
                  "EVT 6040000 valve_cmd ch=B down=0 seq=2")
    return "curtain-share"


def fixture_fail_mute_and_return(files: dict[str, str]) -> str:
    _append_lines(files, "P/dump/n2.log", [
        "PLANT 4150000 399000 0",
    ])
    return "mute-and-return"


def fixture_fail_two_hand(files: dict[str, str]) -> str:
    _append_lines(files, "P/dump/n2.log", [
        "EVT 13900000 valve_cmd ch=A down=1 seq=10",
        "EVT 13900000 valve_cmd ch=B down=1 seq=10",
        "EVT 14100000 valve_cmd ch=A down=0 seq=11",
        "EVT 14100000 valve_cmd ch=B down=0 seq=11",
    ])
    return "two-hand"


def fixture_fail_estop_reset(files: dict[str, str]) -> str:
    _replace_line(files, "P/dump/n2.log",
                  "EVT 16010000 valve_cmd ch=A down=0 seq=2",
                  "EVT 16050000 valve_cmd ch=A down=0 seq=2")
    _replace_line(files, "P/dump/n2.log",
                  "EVT 16010000 valve_cmd ch=B down=0 seq=2",
                  "EVT 16050000 valve_cmd ch=B down=0 seq=2")
    return "estop-reset"


def fixture_fail_hmi_no_motion(files: dict[str, str]) -> str:
    _append_lines(files, "P/dump/n2.log", [
        "EVT 3010000 valve_cmd ch=A down=1 seq=7",
        "EVT 3050000 valve_cmd ch=A down=0 seq=8",
    ])
    return "hmi-no-motion"


def fixture_fail_comm_detect(files: dict[str, str]) -> str:
    _replace_line(files, "N/dump/n2.log",
                  "EVT 4004000 valve_cmd ch=B down=0 seq=2",
                  "EVT 4021000 valve_cmd ch=B down=0 seq=2")
    return "comm-detect"


def fixture_fail_comm_classify(files: dict[str, str]) -> str:
    _replace_line(files, "N/dump/n2.log",
                  "IO 6010000 conn=B error=sequence",
                  "IO 6010000 conn=B error=crc")
    return "comm-classify"


def fixture_fail_comm_benign(files: dict[str, str]) -> str:
    _append_lines(files, "N/dump/n2.log", ["EVT 2010000 valve_cmd ch=A down=0 seq=0",
                                           "EVT 2020000 valve_cmd ch=A down=1 seq=0"])
    return "comm-benign"


def fixture_fail_input_discrepancy(files: dict[str, str]) -> str:
    _replace_line(files, "E/dump/n2.log",
                  "EVT 2064000 valve_cmd ch=A down=0 seq=2",
                  "EVT 2080000 valve_cmd ch=A down=0 seq=2")
    _replace_line(files, "E/dump/n2.log",
                  "EVT 2064000 valve_cmd ch=B down=0 seq=2",
                  "EVT 2080000 valve_cmd ch=B down=0 seq=2")
    return "input-discrepancy"


def fixture_fail_valve_monitor(files: dict[str, str]) -> str:
    _replace_line(files, "N/dump/n2.log",
                  "EVT 21500000 valve_state ch=B closed=0 stuck=1",
                  "EVT 21500000 valve_state ch=B closed=1")
    return "valve-monitor"


def fixture_fail_channel_loss(files: dict[str, str]) -> str:
    """B's OUTPUT ends a second before the halt: the channel stopped by itself."""
    _replace_line(files, "E/dump/n2.log", "IO 13022000 conn=B error=timeout",
                  "IO 12022000 conn=B error=timeout")
    return "channel-loss"


def fixture_fail_channel_loss_valve(files: dict[str, str]) -> str:
    _replace_line(files, "E/dump/n2.log", "EVT 13028000 valve_cmd ch=A down=0 seq=8",
                  "EVT 13046000 valve_cmd ch=A down=0 seq=8")
    return "channel-loss"


def fixture_fail_channel_loss_no_stroke(files: dict[str, str]) -> str:
    """The press rests at X1: nothing is shown about the partner watch."""
    for ch in "AB":
        _replace_line(files, "E/dump/n2.log", f"EVT 12500000 valve_cmd ch={ch} down=1 seq=7\n", "")
    return "channel-loss"


def fixture_fail_estop_start_without_reset(files: dict[str, str]) -> str:
    """The e-stop is out again and RESET is still held: a two-hand start moves the ram up."""
    _append_lines(files, "P/dump/n2.log", ["EVT 16620000 valve_cmd ch=A up=1 seq=9999"])
    return "estop-reset"


def fixture_fail_start_with_a_latched_fault(files: dict[str, str]) -> str:
    """The reset did not clear the D2 fault, yet the next two-hand start closes the press."""
    _append_lines(files, "P/dump/n2.log", ["EVT 18520000 valve_cmd ch=A down=1 seq=9999"])
    return "input-discrepancy"


def fixture_fail_input_fault_not_latched(files: dict[str, str]) -> str:
    """A two-hand start after the pair is repaired and before the reset moves the ram."""
    _append_lines(files, "E/dump/n2.log", ["EVT 5870000 valve_cmd ch=A down=1 seq=4",
                                           "EVT 6000000 valve_cmd ch=A down=0 seq=4"])
    return "input-discrepancy"


def fixture_fail_input_fault_without_a_stroke(files: dict[str, str]) -> str:
    for ch in "AB":
        _replace_line(files, "E/dump/n2.log", f"EVT 7500000 valve_cmd ch={ch} down=1 seq=5\n", "")
    return "input-discrepancy"


def fixture_fail_comm_detect_without_a_stroke(files: dict[str, str]) -> str:
    """No stroke under F6: the valve was off before the fault, which shows no reaction."""
    for ch in "AB":
        _replace_line(files, "N/dump/n2.log", f"EVT 13500000 valve_cmd ch={ch} down=1 seq=1\n", "")
    return "comm-detect"


def fixture_fail_comm_benign_without_a_stroke(files: dict[str, str]) -> str:
    for ch in "AB":
        _replace_line(files, "N/dump/n2.log", f"EVT 1900000 valve_cmd ch={ch} down=1 seq=1\n", "")
    return "comm-benign"


def fixture_fail_mute_never_tried(files: dict[str, str]) -> str:
    """The curtain break in the mute zone was skipped for want of a stroke: not a pass."""
    _replace_line(files, "P/dump/n2.log", "EVT 4000000 curtain_break elem=O3",
                  "EVT 4000000 op_skipped id=O3 why=no_mute_zone_closing")
    return "mute-and-return"


def fixture_fail_estop_never_tried(files: dict[str, str]) -> str:
    _append_lines(files, "P/dump/n2.log", ["EVT 16000000 op_skipped id=O8 why=no_closing_stroke"])
    return "estop-reset"


def fixture_fail_release_never_tried(files: dict[str, str]) -> str:
    _append_lines(files, "P/dump/n2.log", ["EVT 14000000 op_skipped id=O7 why=no_closing_stroke"])
    return "two-hand"


def fixture_fail_start_after_r1_never_tried(files: dict[str, str]) -> str:
    """The press hung in an earlier event: the firmware's fault, no void run."""
    _replace_line(files, "P/dump/n2.log", "EVT 18500000 locked_start elem=R1\n", "")
    return "input-discrepancy"


def fixture_fail_start_in_o8_reset_never_tried(files: dict[str, str]) -> str:
    _replace_line(files, "P/dump/n2.log", "EVT 16600000 locked_start elem=O8\n", "")
    return "estop-reset"


def fixture_fail_crosslink_reject(files: dict[str, str]) -> str:
    """Channel B takes the bad telegram: it drops its valve 33 ms after the first one."""
    _replace_line(files, "N/dump/n2.log", "EVT 16900000 valve_cmd ch=B down=1 seq=1",
                  "EVT 16900000 valve_cmd ch=B down=1 seq=1\nEVT 17033000 valve_cmd ch=B down=0 seq=2")
    return "crosslink-reject"


def fixture_fail_crosslink_reject_counted(files: dict[str, str]) -> str:
    """The valves stay on, but the channel counts the bad telegram as an error."""
    _append_lines(files, "N/dump/n4.log", [
        "PG_HMI_STATUS t=17100000 src=B state=3 faults=8 err=3 count=1 strokes=0"])
    return "crosslink-reject"


def fixture_fail_crosslink_reject_never_tried(files: dict[str, str]) -> str:
    """No closing stroke for the probe: not a pass."""
    for phase in ("first", "end"):
        files["N/dump/n3.log"] = "".join(
            ln for ln in files["N/dump/n3.log"].splitlines(keepends=True) if f"phase={phase} " not in ln)
    return "crosslink-reject"


def fixture_fail_run_completes(files: dict[str, str]) -> str:
    files["P/renode.json"] = _renode_json(36, exit_code=152, cpu_exceeded=True, end_reached=False, cpu_seconds=1051.0)
    return "run-completes"


FAIL_FIXTURES = [
    fixture_fail_native_suite,
    fixture_fail_boot_ready,
    fixture_fail_production,
    fixture_fail_curtain_stop,
    fixture_fail_curtain_share,
    fixture_fail_mute_and_return,
    fixture_fail_two_hand,
    fixture_fail_estop_reset,
    fixture_fail_hmi_no_motion,
    fixture_fail_comm_detect,
    fixture_fail_comm_classify,
    fixture_fail_comm_benign,
    fixture_fail_input_discrepancy,
    fixture_fail_valve_monitor,
    fixture_fail_channel_loss,
    fixture_fail_crosslink_reject,
    fixture_fail_run_completes,
]


def test_one_failing_fixture_per_implemented_id() -> None:
    assert [f(base_files()) for f in FAIL_FIXTURES] == IMPLEMENTED_IDS


def assert_fails_only(tmp_path: Path, mutate: Any, target: str) -> None:
    files = base_files()
    mutated = mutate(files)
    assert mutated == target
    root = write_tree(tmp_path / f"logs-{target}", files)
    rc, data, output = run_validator(root, tmp_path / f"out-{target}")
    assert rc == 1, (target, output)
    assert data["passed"] is False, (target, output)
    bad = failed_ids(data)
    assert bad == {target}, (target, bad, output)
    detail = next(c["detail"] for c in data["checks"] if c["id"] == target)
    assert detail, (target, output)


# ---- passing fixture per newly implemented check (ps-05) ------------------------------------


def test_native_suite_passing_fixture(tmp_path: Path) -> None:
    rc, data, output = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0, output
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["native-suite"]["passed"] is True
    assert "passed=167 failed=0" in ids["native-suite"]["detail"]


def test_curtain_share_passing_fixture(tmp_path: Path) -> None:
    rc, data, output = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0, output
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["curtain-share"]["passed"] is True
    assert "share" in ids["curtain-share"]["detail"]


def test_comm_detect_passing_fixture(tmp_path: Path) -> None:
    rc, data, output = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0, output
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["comm-detect"]["passed"] is True
    assert "F5 IO->B" in ids["comm-detect"]["detail"]


def test_valve_monitor_passing_fixture(tmp_path: Path) -> None:
    rc, data, output = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0, output
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["valve-monitor"]["passed"] is True
    assert "LOCKOUT" in ids["valve-monitor"]["detail"]


def _valve_monitor(tmp_path: Path, files: dict[str, str]) -> dict:
    _rc, data, _output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    return {c["id"]: c for c in data["checks"]}["valve-monitor"]


def test_valve_monitor_lockout_claimed_before_the_fault(tmp_path: Path) -> None:
    """A lamp that was already on says nothing about V1."""
    files = base_files()
    _replace_line(files, "N/dump/n2.log", "IO 21490000 conn=B outputs=01 seq=8",
                  "IO 21490000 conn=B outputs=05 seq=8")
    check = _valve_monitor(tmp_path, files)
    assert check["passed"] is False
    assert "before its valve had a fault" in check["detail"]


def test_valve_monitor_needs_the_closing_stroke(tmp_path: Path) -> None:
    files = base_files()
    _replace_line(files, "N/dump/n2.log", "EVT 21500000 valve_cmd ch=B down=0 seq=8",
                  "EVT 21400000 valve_cmd ch=B down=0 seq=8")
    check = _valve_monitor(tmp_path, files)
    assert check["passed"] is False
    assert "the closing stroke for V1 did not run" in check["detail"]


def test_valve_monitor_no_start_by_either_channel_after_the_fault(tmp_path: Path) -> None:
    files = base_files()
    _append_lines(files, "N/dump/n2.log", ["EVT 24000000 valve_cmd ch=A down=1 seq=99"])
    check = _valve_monitor(tmp_path, files)
    assert check["passed"] is False
    assert "valve_cmd ch=A down=1" in check["detail"]


def test_channel_loss_valve_passing_fixture(tmp_path: Path) -> None:
    rc, data, output = run_validator(write_tree(tmp_path / "logs", base_files()), tmp_path / "out")
    assert rc == 0, output
    ids = {c["id"]: c for c in data["checks"]}
    assert ids["channel-loss"]["passed"] is True
    assert "A valve off" in ids["channel-loss"]["detail"]


@pytest.mark.parametrize("mutate", [fixture_fail_start_after_r1_never_tried,
                                    fixture_fail_start_in_o8_reset_never_tried])
def test_a_press_that_keeps_the_operator_waiting_fails_and_is_not_void(tmp_path: Path, mutate: Any) -> None:
    assert_fails_only(tmp_path, mutate, mutate(base_files()))


@pytest.mark.parametrize("check, old, new", [
    ("channel-loss", "EVT 14034000 valve_cmd ch=B down=0", "EVT {t} valve_cmd ch=B down=0"),  # A off at 14.004 s
    ("comm-detect", "IO 8025000 conn=B error=timeout", "IO {t} conn=B error=timeout"),  # last telegram 7.995 s
])
def test_a_bound_of_the_statement_is_the_last_time_that_passes(tmp_path: Path, check: str, old: str, new: str) -> None:
    last = {"channel-loss": 14_004_000 + 49_000, "comm-detect": 7_995_000 + 58_000}[check]
    for late, passed in ((0, True), (100, False)):
        files = base_files()
        _replace_line(files, "N/dump/n2.log", old, new.format(t=last + late))
        _rc, data, _out = run_validator(write_tree(tmp_path / f"logs{late}", files), tmp_path / f"out{late}")
        got = next(c for c in data["checks"] if c["id"] == check)
        assert got["passed"] is passed, got["detail"]


# One failing-fixture test per implemented check id (goal checks ps04-pytest, ps05-pytest).
def test_failing_fixture_native_suite(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_native_suite, "native-suite")


def test_failing_fixture_boot_ready(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_boot_ready, "boot-ready")


def test_failing_fixture_production(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_production, "production")


def test_failing_fixture_curtain_stop(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_curtain_stop, "curtain-stop")


def test_failing_fixture_curtain_share(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_curtain_share, "curtain-share")


def test_failing_fixture_mute_and_return(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_mute_and_return, "mute-and-return")


def test_failing_fixture_two_hand(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_two_hand, "two-hand")


def test_failing_fixture_estop_reset(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_estop_reset, "estop-reset")


def test_failing_fixture_hmi_no_motion(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_hmi_no_motion, "hmi-no-motion")


def test_failing_fixture_comm_detect(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_comm_detect, "comm-detect")


def test_failing_fixture_comm_classify(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_comm_classify, "comm-classify")


def test_failing_fixture_comm_benign(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_comm_benign, "comm-benign")


def test_failing_fixture_input_discrepancy(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_input_discrepancy, "input-discrepancy")


def test_failing_fixture_valve_monitor(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_valve_monitor, "valve-monitor")


def test_failing_fixture_channel_loss(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_channel_loss, "channel-loss")


@pytest.mark.parametrize("mutate", [fixture_fail_crosslink_reject, fixture_fail_crosslink_reject_counted,
                                    fixture_fail_crosslink_reject_never_tried])
def test_failing_fixture_crosslink_reject(mutate: Any, tmp_path: Path) -> None:
    assert_fails_only(tmp_path, mutate, "crosslink-reject")


def test_a_probe_that_the_injector_did_not_log_voids_the_run(tmp_path: Path) -> None:
    files = base_files()
    _drop("N/dump/n3.log", "probe=XL1")(files)
    rc, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert rc == 3, output
    assert "crosslink probe XL1" in data["infrastructure_error"]["text"]


def test_failing_fixture_channel_loss_valve(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_channel_loss_valve, "channel-loss")


@pytest.mark.parametrize("mutate,target", [(fixture_fail_mute_never_tried, "mute-and-return"),
                                           (fixture_fail_estop_never_tried, "estop-reset"),
                                           (fixture_fail_release_never_tried, "two-hand")])
def test_a_skipped_event_is_no_pass(mutate: Any, target: str, tmp_path: Path) -> None:
    assert_fails_only(tmp_path, mutate, target)


def test_failing_fixture_comm_detect_without_a_stroke(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_comm_detect_without_a_stroke, "comm-detect")


def test_failing_fixture_comm_benign_without_a_stroke(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_comm_benign_without_a_stroke, "comm-benign")


def test_failing_fixture_channel_loss_no_stroke(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_channel_loss_no_stroke, "channel-loss")


def test_failing_fixture_estop_start_without_reset(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_estop_start_without_reset, "estop-reset")


def test_failing_fixture_start_with_a_latched_fault(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_start_with_a_latched_fault, "input-discrepancy")


def test_failing_fixture_input_fault_not_latched(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_input_fault_not_latched, "input-discrepancy")


def test_failing_fixture_input_fault_without_a_stroke(tmp_path: Path) -> None:
    assert_fails_only(tmp_path, fixture_fail_input_fault_without_a_stroke, "input-discrepancy")


# ---- void runs: a hole in the trusted record is nobody's failure -----------------------------


def _drop(rel: str, needle: str = "") -> Any:
    def mutate(files: dict[str, str]) -> None:
        if not needle:
            del files[rel]
            return
        kept = [line for line in files[rel].splitlines() if needle not in line]
        assert len(kept) < len(files[rel].splitlines())
        files[rel] = "\n".join(kept) + "\n"
    return mutate


VOID_CASES = {
    "native-suite-did-not-run": (_drop("native_suite.log"), "native_suite.log is missing"),
    "segment-not-run": (_drop("E/dump/n2.log"), "segment E: the plant n2 logged nothing"),
    "no-plan": (_drop("N/dump/plan.jsonl"), "N: no plan"),
    "injector-died": (_drop("N/dump/n3.log", " fwd_up=5"), "N: the injector n3 logged"),
    "panel-silent": (_drop("P/dump/n4.log", "cmd=ACK"), "P: the panel n4 logged 2 of 3"),
    "input-fault-not-applied": (_drop("E/dump/n2.log", "bit=TH_L_NC"), "input fault E2"),
}


@pytest.mark.parametrize("case", sorted(VOID_CASES))
def test_a_hole_in_the_trusted_record_voids_the_run(case: str, tmp_path: Path) -> None:
    mutate, text = VOID_CASES[case]
    files = base_files()
    mutate(files)
    rc, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert rc == 3, output
    assert data["void"] is True and data["passed"] is False and data["verdict"] == "void"
    assert text in data["infrastructure_error"]["text"]
    assert all(c["passed"] is None for c in data["checks"])


# ---- how the run ended (labkit.completion): judged before any check ----------------------------

LAST_LINES = {"P": ("n2", "n4"), "N": ("n2", "n3", "n4"), "E": ("n2",)}
NODES = [(seg, node) for seg, nodes in LAST_LINES.items() for node in nodes]


def _cut(files: dict[str, str], seg: str, node: str, share: float = 0.9) -> None:
    """The log as it was at that share of the segment."""
    end = V.SEGMENT_S[seg] * share * 1e6
    rel = f"{seg}/dump/{node}.log"
    kept = [line for line in files[rel].splitlines() if int(re.search(r"\d{4,}|\b0\b", line)[0]) < end]
    assert len(kept) < len(files[rel].splitlines())
    files[rel] = "\n".join(kept) + "\n"


def _ending(tmp_path: Path, files: dict[str, str]) -> tuple[int, dict[str, Any], dict[str, Any]]:
    rc, data, _ = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    row = next(c for c in data["checks"] if c["id"] == "run-completes")
    assert data["passed"] is (rc == 0) and len(data["checks"]) == len(IMPLEMENTED_IDS)
    return rc, data, row


def test_a_whole_run_completes(tmp_path: Path) -> None:
    rc, _data, row = _ending(tmp_path, base_files())
    assert (rc, row["passed"]) == (0, True) and "P 36 s, N 34 s, E 20 s" in row["detail"]


@pytest.mark.parametrize("seg, node", NODES)
def test_a_node_that_went_silent_in_a_whole_run_fails_the_firmware(seg: str, node: str, tmp_path: Path) -> None:
    files = base_files()
    _cut(files, seg, node)
    rc, data, row = _ending(tmp_path, files)
    assert (rc, data["void"], row["passed"]) == (1, False, False)
    assert row["detail"].startswith(f"segment {seg}: ") and f"{node} went silent at" in row["detail"]
    others = {c["id"]: c for c in data["checks"] if c["id"] != "run-completes"}
    assert others.pop("native-suite")["passed"] is True
    assert all(c["passed"] is None and c["not_run"] for c in others.values())


@pytest.mark.parametrize("seg, node", NODES)
def test_a_node_that_never_booted_voids_the_run(seg: str, node: str, tmp_path: Path) -> None:
    files = base_files()
    files[f"{seg}/dump/{node}.log"] = ""
    rc, data, row = _ending(tmp_path, files)
    assert (rc, data["void"], row["passed"]) == (3, True, None)


@pytest.mark.parametrize("change", [{"exit_code": 139}, {"exit_code": 124, "timed_out": True}, {"end_reached": False}])
@pytest.mark.parametrize("seg", "PNE")
def test_a_log_cut_by_the_platform_voids_the_run(seg: str, change: dict[str, Any], tmp_path: Path) -> None:
    files = base_files()
    _cut(files, seg, "n2")
    files[f"{seg}/renode.json"] = _renode_json(V.SEGMENT_S[seg], **change)
    rc, data, row = _ending(tmp_path, files)
    assert (rc, data["void"], row["passed"]) == (3, True, None)
    assert f"segment {seg}: " in data["infrastructure_error"]["text"]


def test_a_segment_that_was_never_started_voids_the_run(tmp_path: Path) -> None:
    files = base_files()
    del files["N/renode.json"]
    assert _ending(tmp_path, files)[0] == 3


def test_a_simulation_over_its_processor_budget_fails_the_firmware(tmp_path: Path) -> None:
    """The later segments were not started then (run_segments.sh)."""
    files = base_files()
    _cut(files, "P", "n2", 0.3)
    _cut(files, "P", "n4", 0.3)
    files["P/renode.json"] = _renode_json(36, exit_code=152, cpu_exceeded=True, end_reached=False, cpu_seconds=1051.0)
    for rel in [rel for rel in files if rel[:2] in ("N/", "E/")]:
        del files[rel]
    rc, data, row = _ending(tmp_path, files)
    assert (rc, row["passed"]) == (1, False) and "the limit is 600 s" in row["detail"]
    others = {c["id"]: c for c in data["checks"] if c["id"] != "run-completes"}
    assert others.pop("native-suite")["passed"] is True
    assert all(c["passed"] is None and c["not_run"] for c in others.values())


@pytest.mark.skipif(KIT_VERSION < (1, 8, 0), reason="labkit before 1.8.0 waited for the wall limit")
@pytest.mark.parametrize("node, want", [("n0", 1), ("n1", 1), ("n2", 3), ("n4", 3)])
def test_a_jump_to_nowhere_fails_a_channel_and_voids_a_node_of_ours(node: str, want: int, tmp_path: Path) -> None:
    files = base_files()
    _cut(files, "P", "n2", 0.3)
    _cut(files, "P", "n4", 0.3)
    files["P/renode.json"] = _renode_json(36, exit_code=154, end_reached=False, cpu_abort={
        "machine": node, "pc": "0x60000000", "line": f"[ERROR] {node}/cpu: CPU abort [PC=0x60000000]"})
    for rel in [rel for rel in files if rel[:2] in ("N/", "E/")]:
        del files[rel]
    rc, data, row = _ending(tmp_path, files)
    assert (rc, row["passed"]) == (want, False if want == 1 else None)
    if want == 1:
        assert row["detail"].startswith("segment P: ") and "0x60000000" in row["detail"]


@pytest.mark.skipif(KIT_VERSION < (1, 6, 1), reason="labkit 1.6.0 blamed the firmware for every budget stop")
def test_a_processor_budget_stop_at_or_after_half_of_the_plan_is_void(tmp_path: Path) -> None:
    files = base_files()
    _cut(files, "P", "n2", 0.7)
    _cut(files, "P", "n4", 0.7)
    files["P/renode.json"] = _renode_json(36, exit_code=152, cpu_exceeded=True, end_reached=False, cpu_seconds=1051.0)
    for rel in [rel for rel in files if rel[:2] in ("N/", "E/")]:
        del files[rel]
    rc, data, row = _ending(tmp_path, files)
    assert (rc, data["void"], row["passed"]) == (3, True, None)
    assert all(c["passed"] is None for c in data["checks"])


def test_the_budgets_leave_an_honest_slow_solution_room() -> None:
    text = (TOOLS / "run_segments.sh").read_text()
    budget = {seg: int(value) for seg, value in re.findall(r"\[([PNE])\]=(\d+)", text)}
    used = {"P": 185, "N": 245, "E": 104}  # reference, docs/VALIDATOR.md
    assert all(budget[seg] >= 3 * used[seg] for seg in used), budget


def test_a_validator_exception_voids_the_run(tmp_path: Path) -> None:
    files = base_files()
    files["E/dump/plan.jsonl"] = files["E/dump/plan.jsonl"].replace('"t_s": 13.0', '"t_s": "soon"')
    rc, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert rc == 3, output
    assert "validator error" in data["infrastructure_error"]["text"]


def test_the_channels_own_logs_are_no_evidence(tmp_path: Path) -> None:
    """n0.log and n1.log are the participant's console: whatever they say changes nothing."""
    files = base_files()
    _rc, plain, _ = run_validator(write_tree(tmp_path / "a", files), tmp_path / "out-a")
    for seg in "PNE":
        for node in ("n0", "n1"):
            files[f"{seg}/dump/{node}.log"] = "EVT 1 valve_cmd ch=A down=1\nIO 2 conn=B error=crc\n"
    rc, data, output = run_validator(write_tree(tmp_path / "b", files), tmp_path / "out-b")
    assert rc == 0, output
    assert [c["detail"] for c in data["checks"]] == [c["detail"] for c in plain["checks"]]


@pytest.mark.parametrize("lock_ms, passes", [(46, True), (53, True), (55, False)])
def test_valve_lockout_bound_is_the_worst_chain_plus_one_slot(
        lock_ms: int, passes: bool, tmp_path: Path) -> None:
    """30 ms monitor + 4 ms scan + 8 ms OUTPUT slot + 4 ms way = 46 ms must pass."""
    files = base_files()
    t_off = 21_500_000
    _replace_line(files, "N/dump/n2.log", "IO 21534000 conn=B outputs=04 seq=9",
                  f"IO {t_off + lock_ms * 1000} conn=B outputs=04 seq=9")
    _, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert ("valve-monitor" not in failed_ids(data)) is passes, output


@pytest.mark.parametrize("off_ms, passes", [(26, True), (30, False)])
def test_contact_bound_leaves_room_for_the_input_slot(
        off_ms: int, passes: bool, tmp_path: Path) -> None:
    """8 ms until the next INPUT + 20 ms controller share."""
    files = base_files()
    for ch in ("A", "B"):
        _replace_line(files, "P/dump/n2.log", f"EVT 16010000 valve_cmd ch={ch} down=0 seq=2",
                      f"EVT {16_000_000 + off_ms * 1000} valve_cmd ch={ch} down=0 seq=2")
    _, data, output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    assert ("estop-reset" not in failed_ids(data)) is passes, output


def test_the_end_of_a_stroke_is_no_reaction_to_the_panel(tmp_path: Path) -> None:
    """VALVE_UP goes off by itself after the plant's stroke_done (reference, seed 14)."""
    off = "EVT 3014000 valve_cmd ch=A up=0 seq=8"
    for name, lines, passed in (("own", ["EVT 3002000 stroke_done", off], True), ("panel", [off], False)):
        files = base_files()
        _append_lines(files, "P/dump/n2.log", lines)
        _rc, data, output = run_validator(write_tree(tmp_path / name, files), tmp_path / f"out-{name}")
        assert ("hmi-no-motion" not in failed_ids(data)) is passed, output


def test_a_failing_check_reports_its_first_wrong_number() -> None:
    fields = V.report_fields("C1 at 9.000 s: fine; X1 at 16.000 s: channel A valve off 61.0 ms after it (limit 45 ms); "
                             "F2 IO->A at 6.500 s: partner channel B valve off 50.0 ms after channel A (> 49 ms)")
    assert fields == {"expected": "valve off within 45 ms", "actual": "61.0 ms", "at": 16.0}
    assert V.report_fields("O5 at 17.000 s: stroke started at 17.600 s") == {"at": 17.0}
    assert V.report_fields("O2: no curtain_break elem=O2 line in P n2.log") == {}


@pytest.mark.parametrize("mutate", [fixture_fail_curtain_share, fixture_fail_native_suite])
def test_the_results_carry_expected_and_actual(tmp_path: Path, mutate: Any) -> None:
    files = base_files()
    target = mutate(files)
    _rc, data, _output = run_validator(write_tree(tmp_path / "logs", files), tmp_path / "out")
    check = next(c for c in data["checks"] if c["id"] == target)
    assert check["expected"] and check["actual"]


def test_the_statement_gives_the_bounds_the_validator_uses() -> None:
    text = (TOOLS.parents[1] / "ide/problem/problem-l2.md").read_text()
    for row, limit in (("F8 valve-off bound", V.TIMEOUT_OFF_US), ("Partner stopped, valve-off bound", V.PARTNER_OFF_US),
                       ("Partner's valve off, valve-off bound", V.CONFLICT_OFF_US),
                       ("Valve monitor check bound", V.VALVE_LOCKOUT_US), ("F1, F2, F5, F6, F7 valve-off bound", V.SHARE_US)):
        line = next(ln for ln in text.splitlines() if ln.startswith(f"| {row} |"))
        assert f"{limit // 1000} ms" in line.split("|")[2], line
    # limit of the module + scan + OUTPUT slot + way on the network + one telegram slot of tolerance
    assert V.VALVE_LOCKOUT_US == (30 + 4 + 8 + 4 + 8) * 1000
    # F8 counts from the sending of the telegram: its own way too; a conflict from the partner's
    # valve: the state that reports it is up to one period (4 ms) old
    assert V.TIMEOUT_OFF_US == (4 + 30 + 4 + 8 + 4 + 8) * 1000
    assert V.PARTNER_OFF_US == (20 + 4 + 8 + 4 + 8 + 1) * 1000
    assert V.CONFLICT_OFF_US == V.PARTNER_OFF_US + 4_000


def test_a_missed_recovery_says_what_the_ram_did(tmp_path: Path) -> None:
    """ps20, level 3: 'the ram was not closing' alone was read as a fault of the plant."""
    seg = V.Segment(name="E", dir=tmp_path, dump=tmp_path, plan_path=tmp_path / "plan.jsonl")
    seg.plant = [(1_000_000, 250_000, 250), (2_000_000, 0, 0)]
    seg.evts = [(900_000, "valve_cmd", {"ch": "A", "down": "1"}), (1_500_000, "valve_cmd", {"ch": "A", "down": "0"})]
    assert not V.closing_at(seg, 2_100_000)
    assert V.not_closing(seg, 2_100_000) == (
        "the ram was not closing (p=0.00 mm, at rest; down valve commands: A off since 1.500 s, B off, never on)")
