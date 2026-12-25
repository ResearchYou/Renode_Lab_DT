"""tools/margins.py reads the validator's details; docs/margins.json fits the limits in force."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
import margins  # noqa: E402

DETAILS = {
    "boot-ready": "P ch=A IDLE at 0.100 s, P ch=B IDLE at 0.105 s",
    "production": "P: 7 completed strokes; BDC dwell 220.0 ms (MUTE_ZONE->BDC 600.0 ms), 190.0 ms (MUTE_ZONE->BDC 600.0 ms)",
    "curtain-stop": "O2 break 7.621 s, rest at 7.710 s (p=143.25 mm), hand at 7.746 s: margin 36 ms",
    "curtain-share": "ch A share 7.0 ms (value off at 7.640 s), ch B share 9.0 ms (value off",
    "comm-detect": "F6 IO->B: B valve off at 3.801 s (+9.0 ms); F8 IO->B: B valve off at 9.633 s (+33.0 ms); "
                   "F4 IO->B: B valve off at 11.553 s (+17.0 ms)",
    "valve-monitor": "B valve_cmd down=0 at 26.881 s, LOCKOUT at 26.921 s (+40.0 ms), STATUS state=7 at 27.000 s",
    "channel-loss": "A valve off at X1 + 29.0 ms; F6 partner conflict off +32.0 ms; F2 partner conflict off +31.0 ms",
    "crosslink-reject": "XL1 crc A->B: 30 bad telegrams from 3.318 s, both valves stayed on, "
                        "next valve-off +337.0 ms after the last",
}


def test_every_number_of_the_details_is_read_once() -> None:
    found = sorted((quantity, value) for _check, quantity, value in margins.from_details(DETAILS))
    assert found == sorted([
        ("IDLE after power-on", 0.1), ("IDLE after power-on", 0.105), ("completed strokes in P", 7.0),
        ("dwell at BDC, distance from 200 ms", 20.0), ("dwell at BDC, distance from 200 ms", 10.0),
        ("break to rest without the 73 ms of curtain and ram", 16.0),
        ("controller share", 7.0), ("controller share", 9.0), ("bad telegram to valve off", 9.0),
        ("last valid telegram to valve off", 41.0), ("lost telegram to valve off", 17.0),
        ("valve off to LAMP_LOCKOUT", 40.0), ("valve off to STATUS state 7", 119.0),
        ("partner stopped to valve off", 29.0), ("partner's valve off to valve off", 32.0),
        ("partner's valve off to valve off", 31.0), ("bad telegrams in a probe", 30.0),
        ("last bad telegram to the next valve-off", 337.0)])


def test_the_written_margins_are_of_the_limits_in_force() -> None:
    data = json.loads((ROOT / "docs/margins.json").read_text())
    assert {(r["check"], r["quantity"]): (r["unit"], r["sense"], r["limit"]) for r in data["margins"]} == {
        key: tuple(value) for key, value in margins.LIMITS.items()}
    assert all(row["margin"] >= 0.25 for row in data["margins"])
    judged = {row["check"] for row in data["margins"]} | set(data["not_numeric"])
    assert judged == {*margins.V.CHECKS, "run-completes"}, "every check has a margin or says that it has no number"
