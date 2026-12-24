#!/usr/bin/env python3
"""Print the D1-D4 evidence tables of vg02 from ~/lab-runs/vg02."""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))
import vg_ref  # noqa: E402

ITEMS = ("cluster-period", "signal-packing", "door-routing", "e2e-drop", "timeout",
         "firewall", "no-flood")
EXPECTED = {
    "no_crc": "e2e-drop", "no_counter": "e2e-drop",
    "no_dlc_crc_130_1a0": "e2e-drop", "no_timeout": "timeout",
    "timeout_never_clears": "timeout", "recover_after_one": "timeout",
    "timeout_50ms": "timeout", "forward_all": "firewall",
    "use_body_pt_ids": "firewall", "speed_little_endian": "signal-packing",
    "speed_truncated_div": "signal-packing", "packi_unsigned": "signal-packing",
    "battlow_on_rounded": "signal-packing", "brakewarn_never": "signal-packing",
    "period_60ms": "cluster-period", "counter_300_stuck": "cluster-period",
    "doors_30ms_late": "door-routing", "doors_no_counter": "door-routing",
    "echo_body": "no-flood",
}
ROOT = Path.home() / "lab-runs" / "vg02"


def result(tag: str):
    path = ROOT / tag / "output" / "out" / "check_gw.txt"
    if not path.is_file():
        return None, {}
    status = {}
    lines = {}
    for line in path.read_text(errors="replace").splitlines():
        if ":" not in line:
            continue
        name, rest = line.split(":", 1)
        name = name.strip()
        if name in ITEMS:
            status[name] = rest.strip().startswith("PASS")
            lines[name] = line
    return status, lines


def near_101(tag: str, lo: int, hi: int) -> list[int]:
    path = ROOT / tag / "output" / "out" / "n1.log"
    times = []
    for line in path.read_text(errors="replace").splitlines():
        if " RX " in line and " id=0x101 " in line:
            t = int(line.split("t=")[1].split()[0])
            if lo <= t <= hi:
                times.append(t)
    return times


def near_300(tag: str, lo: int, hi: int) -> list[int]:
    path = ROOT / tag / "output" / "out" / "n3.log"
    times = []
    for line in path.read_text(errors="replace").splitlines():
        if " RX " in line and " id=0x300 " in line:
            t = int(line.split("t=")[1].split()[0])
            if lo <= t <= hi:
                times.append(t)
    return times


def main() -> int:
    print("== D1")
    for tag, label in (("ref-p0", "phase=0 seed=1"), ("ref-p3000", "phase=3000 seed=1"),
                       ("ref-p7000", "phase=7000 seed=1"), ("ref-p13000", "phase=13000 seed=1"),
                       ("ref-p21000", "phase=21000 seed=1"), ("ref-p34000", "phase=34000 seed=1"),
                       ("ref-p49000", "phase=49000 seed=1"), ("ref-s2", "phase=0 seed=2"),
                       ("ref-s3", "phase=0 seed=3")):
        status, _ = result(tag)
        if status is None:
            print(f"{label}: MISSING")
            continue
        print(f"{label}: " + " ".join(
            f"{item}={'PASS' if status[item] else 'FAIL'}" for item in ITEMS))
    print("== D2")
    good = []
    bad = []
    for mut, expected in EXPECTED.items():
        status, lines = result(f"m-{mut}")
        if status is None:
            print(f"{mut}: MISSING")
            continue
        failed = [item for item in ITEMS if not status.get(item, True)]
        if expected in failed:
            good.append(mut)
        else:
            bad.append(mut)
        fline = lines.get(expected, "")
        print(f"{mut} expected={expected} failed={failed} line={fline[:220]}")
    print(f"D2_FAIL_NAMED={len(good)}/{len(EXPECTED)} NOT_FAILING={bad}")
    print("== D3")
    for mut in ("no_crc", "no_counter", "no_timeout", "recover_after_one", "timeout_50ms"):
        for phase in (13000, 34000):
            tag = f"d3-{mut}-p{phase}"
            status, lines = result(tag)
            if status is None:
                print(f"{mut} phase={phase}: MISSING")
                continue
            failed = [item for item in ITEMS if not status.get(item, True)]
            print(f"{mut} phase={phase}: failed={failed} expected={EXPECTED[mut]}")
            if not failed:
                print("  F1 inputs_101_us=", near_101(tag, 5_900_000, 6_400_000))
                print("  F1 times_300_us=", near_300(tag, 5_900_000, 6_400_000))
                print("  F2 inputs_101_us=", near_101(tag, 8_900_000, 9_300_000))
                print("  F2 times_300_us=", near_300(tag, 8_900_000, 9_300_000))
    print("== D4")
    status, lines = result("smoke-gw")
    if status:
        print("smoke failed=", [item for item in ITEMS if not status.get(item, False)])
        for item in ITEMS:
            if not status[item]:
                print(" ", lines[item][:220])
    print("== host")
    for log in ("c_tests.log", "gw_tests.log", "pytest.log"):
        p = ROOT / "host-final" / "output" / "out" / log
        if p.is_file():
            text = p.read_text(errors="replace").splitlines()
            hits = [line for line in text if "SUMMARY" in line or "passed" in line
                    or "VECTORS" in line]
            print(log, hits[-3:])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
