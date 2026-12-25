#!/usr/bin/env python3
"""Check an n3 injection log against segment N's plan (ps-02b).

    check_inject.py plan.jsonl /tmp/pg/dump/n3.log    # prints "inject: PASS|FAIL <detail>", exit 1 on FAIL

Rules: every F event of the plan appears exactly once in the log with its fault and connection,
at or after its planned time and within 50 ms of it; no PG_INJ line the plan does not have;
fwd_up and fwd_down both grow every virtual second.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

TOLERANCE_US = 50_000
PG_INJ_RE = re.compile(
    r"PG_INJ t=(\d+) fault=(F\d+) conn=(IO->A|IO->B|A->IO|B->IO)"
)
NET_RE = re.compile(r"^NET t=\d+ fwd_up=(\d+) fwd_down=(\d+)$")


def load_plan(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in path.read_text().splitlines():
        if line.strip():
            ev = json.loads(line)
            if str(ev.get("id", "")).startswith("F") and "conn" in ev:
                events.append(ev)
    return events


def parse_log(path: Path) -> tuple[list[tuple[int, str, str]], list[tuple[int, int]]]:
    inj: list[tuple[int, str, str]] = []
    net: list[tuple[int, int]] = []
    if not path.is_file():
        return inj, net
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = PG_INJ_RE.search(line)
        if m:
            inj.append((int(m.group(1)), m.group(2), m.group(3)))
            continue
        start = line.rfind("NET ")
        m = NET_RE.match(line[start:]) if start >= 0 else None
        if m:
            net.append((int(m.group(1)), int(m.group(2))))
    return inj, net


def check(plan: list[dict[str, Any]], inj: list[tuple[int, str, str]], net: list[tuple[int, int]]) -> tuple[bool, str]:
    failures: list[str] = []
    used = [False] * len(inj)
    for ev in plan:
        if "conn" not in ev:
            continue
        fid, conn, t_us = ev["id"], ev["conn"], round(ev["t_s"] * 1_000_000)
        label = f"{fid} {conn} planned {ev['t_s']:.3f} s"
        matches = [i for i, (t, f, c) in enumerate(inj) if f == fid and c == conn and not used[i]]
        if not matches:
            failures.append(f"{label}: not injected")
            continue
        good = [i for i in matches if t_us <= inj[i][0] <= t_us + TOLERANCE_US]
        if fid not in ("F2", "F5", "F8", "F10"):
            # One report per trigger for the single-frame faults. The same fault may be planned
            # on another connection later, so take the first in the window.
            if len(good) > 1:
                failures.append(f"{label}: injected {len(good)} times")
                for i in good:
                    used[i] = True
                continue
            if fid == "F3" and not good:
                # F3 reports at the frame after the trigger, one period later (8 ms)
                late = [i for i in matches if t_us + 8000 <= inj[i][0] <= t_us + TOLERANCE_US]
                if late:
                    good = late[:1]
            if not good:
                t = inj[matches[0]][0]
                failures.append(f"{label}: injected at {t / 1e6:.6f} s, outside 0..50 ms after")
                used[matches[0]] = True
                continue
        if not good:
            failures.append(f"{label}: not injected")
            continue
        if fid not in ("F2", "F5", "F8", "F10"):
            i = good[0]
            used[i] = True
            continue
        # Multi-frame faults (F2 repeat, F5 insert, F8/F10 hold) report every frame;
        # the event's first frame is the earliest one at or after the trigger.
        after = [i for i in good if inj[i][0] >= t_us]
        if not after:
            failures.append(f"{label}: not injected")
            continue
        i = after[0]
        if i != good[0]:
            t_prev = inj[good[0]][0]
            failures.append(f"{label}: first report at {t_prev / 1e6:.6f} s, before the planned time")
        for j in good:
            used[j] = True
    for i, (t, f, c) in enumerate(inj):
        if not used[i]:
            failures.append(f"{f} {c} at {t / 1e6:.6f} s: not in the plan")
    for sec in range(len(net)):
        up, down = net[sec]
        prev_up = net[sec - 1][0] if sec > 0 else -1
        prev_down = net[sec - 1][1] if sec > 0 else -1
        if up <= prev_up or down <= prev_down:
            failures.append(f"fwd at second {sec + 1}: up={up} down={down} did not grow (previous {prev_up}, {prev_down})")
    if not net:
        failures.append("no NET fwd_up/fwd_down lines in the log")
    if failures:
        return False, "; ".join(failures[:8])
    return True, f"{len(plan)} F events at their planned times, {len(net)} NET lines growing"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plan", type=Path)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    plan = load_plan(args.plan)
    inj, net = parse_log(args.log)
    ok, detail = check(plan, inj, net)
    print(f"inject: {'PASS' if ok else 'FAIL'} {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())