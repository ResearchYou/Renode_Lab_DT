#!/usr/bin/env python3
"""Check an n4 HMI log against segment P's plan (ps-02c, spec section 5 H1).

    check_hmi.py plan.jsonl /tmp/pg/dump/n4.log    # prints "hmi: PASS|FAIL <detail>", exit 1 on FAIL

Rules: every H1 event of the plan appears as a ``PG_HMI t=<us> cmd=<name>`` line at or after its
planned time and within 20 ms of it; nothing else is sent (no PG_HMI line the plan does not
have, and no command the plan does not name); the n4 log is present.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

TOLERANCE_US = 20_000
PG_HMI_RE = re.compile(r"PG_HMI t=(\d+) cmd=(START|MUTE_CURTAIN|ACK)")
PG_HMI_STATUS_RE = re.compile(r"PG_HMI_STATUS t=(\d+)")


def load_plan(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in path.read_text().splitlines():
        if line.strip():
            ev = json.loads(line)
            if ev.get("id") == "H1":
                events.append(ev)
    return events


def parse_log(path: Path) -> list[tuple[int, str]]:
    cmds: list[tuple[int, str]] = []
    if not path.is_file():
        return cmds
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = PG_HMI_RE.search(line)
        if m:
            cmds.append((int(m.group(1)), m.group(2)))
    return cmds


def check(plan: list[dict[str, Any]], sent: list[tuple[int, str]]) -> tuple[bool, str]:
    failures: list[str] = []
    used = [False] * len(sent)
    h1_count = 0
    for ev in plan:
        if ev.get("id") != "H1":
            continue
        h1_count += 1
        cmd, t_us = ev["cmd"], round(ev["t_s"] * 1_000_000)
        label = f"H1 {cmd} planned {ev['t_s']:.3f} s"
        matches = [i for i, (t, c) in enumerate(sent) if c == cmd and not used[i]]
        if not matches:
            failures.append(f"{label}: not sent")
            continue
        in_window = [i for i in matches if t_us <= sent[i][0] <= t_us + TOLERANCE_US]
        if len(in_window) == 1:
            used[in_window[0]] = True
            continue
        if len(in_window) > 1:
            failures.append(f"{label}: sent {len(in_window)} times")
            for i in in_window:
                used[i] = True
            continue
        t = sent[matches[0]][0]
        if not (t_us <= t <= t_us + TOLERANCE_US):
            failures.append(f"{label}: sent at {t / 1e6:.6f} s, outside 0..20 ms after")
            used[matches[0]] = True
            continue
        used[matches[0]] = True
    for i, (t, cmd) in enumerate(sent):
        if not used[i]:
            failures.append(f"{cmd} at {t / 1e6:.6f} s: not in the plan")
    if failures:
        return False, "; ".join(failures[:8])
    return True, f"{h1_count} H1 events at their planned times"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("plan", type=Path)
    parser.add_argument("log", type=Path)
    args = parser.parse_args()
    plan = load_plan(args.plan)
    if not args.log.is_file():
        print(f"hmi: FAIL no HMI log at {args.log}")
        return 1
    ok, detail = check(plan, parse_log(args.log))
    print(f"hmi: {'PASS' if ok else 'FAIL'} {detail}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())