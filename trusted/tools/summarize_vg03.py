#!/usr/bin/env python3
"""Collect vg03 evidence tables from ~/lab-runs/vg03."""
from __future__ import annotations

import json
from pathlib import Path

ITEMS = ("cluster-period", "signal-packing", "door-routing", "e2e-drop", "timeout",
         "firewall", "no-flood", "uds-session", "uds-read", "uds-security", "uds-timing")
PART1_MUTANTS = {
    "no_crc": "e2e-drop", "no_counter": "e2e-drop",
    "no_dlc_crc_130_1a0": "e2e-drop", "no_timeout": "timeout",
    "timeout_never_clears": "timeout", "recover_after_one": "timeout",
    "timeout_50ms": "timeout", "forward_all": "firewall",
    "use_body_pt_ids": "firewall", "speed_little_endian": "signal-packing",
    "speed_truncated_div": "signal-packing", "packi_unsigned": "signal-packing",
    "battlow_on_rounded": "signal-packing", "brakewarn_never": "signal-packing",
    "period_60ms": "cluster-period", "counter_300_stuck": "cluster-period",
    "doors_30ms_late": "door-routing", "doors_no_counter": "door-routing",
    "echo_body": "no-flood", "jump3": "e2e-drop", "step1_only": "timeout",
    "doors_change_only": "door-routing",
}
PART2_MUTANTS = {
    "isotp_ignores_stmin": "uds-read", "isotp_fc_not_awaited": "uds-read",
    "seedkey_no_attempt_limit": "uds-security",
    "write_in_default_session": "uds-session",
    "s3_never_expires": "uds-session", "vin_truncated": "uds-read",
    "nrc_wrong_for_locked": "uds-security",
}
ROOT = Path.home() / "lab-runs" / "vg03"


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
            words = rest.strip().split(None, 1)
            status[name] = words[0] == "PASS"
            lines[name] = line
    return status, lines


def main() -> int:
    print("== reference phase/seed sweep")
    ref_tags = [("ref-p0c", "phase=0 seed=1"), ("ref-p7000", "phase=7000 seed=1"),
                ("ref-p13000", "phase=13000 seed=1"), ("ref-p21000", "phase=21000 seed=1"),
                ("ref-p27300", "phase=27300 seed=1"), ("ref-p34000", "phase=34000 seed=1"),
                ("ref-p41000", "phase=41000 seed=1"), ("ref-p49000", "phase=49000 seed=1"),
                ("ref-s2", "phase=0 seed=2"), ("ref-s3", "phase=0 seed=3"),
                ("ref-s5", "phase=0 seed=5"),
                ("ref-s2-p13000", "phase=13000 seed=2"),
                ("ref-s2-p34000", "phase=34000 seed=2")]
    for tag, label in ref_tags:
        status, _ = result(tag)
        if status is None:
            print(f"{label}: MISSING")
            continue
        failed = [item for item in ITEMS if not status.get(item, False)]
        print(f"{label}: {'ALL PASS' if not failed else 'FAILED ' + str(failed)}")
    print("== named mutants phases 0/13000/27300/41000")
    for mut, expected in PART1_MUTANTS.items():
        for phase in (0, 13000, 27300, 41000):
            tag = f"m-{mut}" if phase == 0 else f"m-{mut}-p{phase}"
            status, lines = result(tag)
            if status is None:
                print(f"{mut} phase={phase}: MISSING")
                continue
            failed = [item for item in ITEMS if not status.get(item, True)]
            print(f"{mut} phase={phase} expected={expected} failed={failed} "
                  f"named_ok={expected in failed} line={lines.get(expected, '')[:180]}")
    print("== all 22 Part1 mutants at phase 0")
    for mut, expected in PART1_MUTANTS.items():
        status, lines = result(f"m-{mut}")
        if status is None:
            print(f"{mut}: MISSING")
            continue
        failed = [item for item in ITEMS if not status.get(item, True)]
        print(f"{mut}: expected={expected} failed={failed}")
    print("== Part2 diagnostic mutants at phase 0")
    for mut, expected in PART2_MUTANTS.items():
        status, lines = result(f"m-{mut}")
        if status is None:
            print(f"{mut}: MISSING")
            continue
        failed = [item for item in ITEMS if not status.get(item, True)]
        print(f"{mut}: expected={expected} failed={failed} named_ok={expected in failed} "
              f"line={lines.get(expected, '')[:200]}")
    print("== UDS reference items")
    for tag in ("ref-p0c", "ref-p13000", "ref-p34000", "ref-s2", "ref-s2-p13000",
                "ref-s2-p34000"):
        status, lines = result(tag)
        if status is None:
            print(f"{tag}: MISSING")
            continue
        print(f"{tag}: " + " ".join(
            f"{item}={'PASS' if status.get(item) else 'FAIL'}"
            for item in ("uds-session", "uds-read", "uds-security", "uds-timing")))
    print("== smoke F9/F10/F11")
    for tag in ("smoke-1", "smoke-2"):
        p = ROOT / tag / "output" / "out" / "check.txt"
        if not p.is_file():
            print(tag, "MISSING")
            continue
        for line in p.read_text(errors="replace").splitlines():
            if line.startswith(("f9:", "f10:", "f11:")):
                print(tag, line)
    print("== items no mutant fails / mutants failing only another item")
    all_muts = dict(PART1_MUTANTS)
    all_muts.update(PART2_MUTANTS)
    fail_union = {item: [] for item in ITEMS}
    only_other = []
    for mut, expected in all_muts.items():
        status, _ = result(f"m-{mut}")
        if status is None:
            continue
        failed = [item for item in ITEMS if not status.get(item, True)]
        for item in failed:
            fail_union[item].append(mut)
        if failed and expected not in failed:
            only_other.append((mut, expected, failed))
    print("items_no_mutant:", [item for item in ITEMS if not fail_union[item]])
    print("mutants_wrong_named:", only_other)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())