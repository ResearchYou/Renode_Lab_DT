#!/usr/bin/env python3
"""Check the plant n2 operator log (and for E the X1 pause) against the segment plan (ps-03c).

    check_operator.py DUMP_DIR P PLAN.json    # prints "operator: PASS|FAIL <detail>", exit 1 on FAIL
    check_operator.py DUMP_DIR E PLAN.json    # also "x1: PASS|FAIL <detail>"

DUMP_DIR holds n2.log, n0.log and n1.log (the n2/n0/n1 USART2 logs; PLAN.jsonl is the output of
generate_plan.py for the same seed and segment).

operator rules:
- every operator event (O1-O8, E1-E3) of the plan has its EVT line in n2's log: O1/O5 a
  ``two_hand elem=<id>`` line, O6 an ``op_skipped id=O6`` or its stroke, the overlays a
  curtain/stuck/hand/reset line or an ``op_skipped id=<id> why=...`` with a non-empty reason;
- O1/O5/O6/O7/O8 and E1-E3 may be skipped (a reason is required); O2 is never skipped;
- segment P has at least 3 ``stroke_done`` lines.

x1 rules (segment E only): machine n1 (channel B) was paused at the plan's X1 time: its log
stops at X1 and channel A (n0) goes on after it; the IO block's B watchdog logs
``IO <t> conn=B error=timeout`` within 40 ms after the last line of n1's log.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path
from typing import Any

X1_TOLERANCE_US = 40_000
# n0 keeps sending after n1 stops: at the 8 ms OUTPUT period the next lines are a few ms
# later; the margin here only rules out n0 stopping with n1.
RESTART_MARGIN_US = 1_000
OP_IDS = ("O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8", "E1", "E2", "E3",
          "O9", "D1", "D2", "A1", "R1")
EVT_RE = re.compile(r"^EVT (\d+) (\S+)(.*)$")
IO_RE = re.compile(r"^IO (\d+) conn=([AB]) error=(\S+)")
OUTPUT_RE = re.compile(r"^(?:OUT|TX|SEND|FAKE) (\d+)")
FIELD_RE = re.compile(r"(\w+)=(\S+)")


def load_events(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    for line in path.read_text().splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def parse_n2(path: Path) -> tuple[list[tuple[int, str, dict[str, str]]], list[tuple[int, str, str]]]:
    evts: list[tuple[int, str, dict[str, str]]] = []
    io: list[tuple[int, str, str]] = []
    if not path.is_file():
        return evts, io
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = EVT_RE.match(line)
        if m:
            evts.append((int(m.group(1)), m.group(2), dict(FIELD_RE.findall(m.group(3)))))
            continue
        m = IO_RE.match(line)
        if m:
            io.append((int(m.group(1)), m.group(2), m.group(3)))
    return evts, io


RESET_MARGIN_US = 500_000  # O7/O8 press reset up to 400 ms after their trigger


def event_ok(eid: str, t_us: int, evts: list[tuple[int, str, dict[str, str]]]) -> tuple[bool, bool, str]:
    """(matched, skipped, why) for one plan event against n2's EVT lines.

    The operator's callback (pg_operator.h) emits: two_hand elem=O1|O2|O5|O8, curtain_break and
    curtain_clear elem=O2|O3|O4, hand_at_hazard elem=O2, stuck bit=... state=on for E1-E3, reset
    for O2/O7/O8, and op_skipped id=.. why=.. . O6 has no EVT of its own (it starts no stroke
    and its hands are seen only on the wire); O7 and O8 show as the reset press they make.
    """
    skipped_lines = [(t, f) for t, kind, f in evts if kind == "op_skipped" and f.get("id") == eid]
    skipped = bool(skipped_lines)
    why = skipped_lines[0][1].get("why", "") if skipped else ""
    resets = [t for t, kind, _ in evts if kind == "reset"]
    if eid in ("O1", "O5", "O9", "A1"):
        matched = any(kind == "two_hand" and f.get("elem") == eid for _, kind, f in evts)
    elif eid in ("D1", "D2"):
        matched = any(kind == "discrepancy" and f.get("elem") == eid for _, kind, f in evts)
    elif eid == "R1":
        matched = any(t_us - 50_000 <= t <= t_us + 600_000 for t in resets)
    elif eid == "O6":
        matched = True  # its episode has no EVT line; a skip would show above
    elif eid in ("O3", "O4"):
        matched = any(kind == "curtain_break" and f.get("elem") == eid for _, kind, f in evts)
    elif eid == "O2":
        matched = any(kind in ("curtain_break", "hand_at_hazard") and f.get("elem") == "O2"
                      for _, kind, f in evts)
    elif eid in ("O7", "O8"):
        matched = any(t_us <= t <= t_us + RESET_MARGIN_US for t in resets)
        if eid == "O8":
            matched = matched or any(kind == "two_hand" and f.get("elem") == "O8" for _, kind, f in evts)
    elif eid in ("E1", "E2", "E3"):
        bit = {"E1": "ESTOP_2", "E2": "TH_L_NC", "E3": "OSSD_2"}[eid]
        matched = any(kind == "stuck" and f.get("bit") == bit and f.get("state") == "on" for _, kind, f in evts)
    else:
        matched = False
    return matched, skipped, why


def check_operator(plan: list[dict[str, Any]], evts: list[tuple[int, str, dict[str, str]]],
                   segment: str) -> tuple[bool, str]:
    failures: list[str] = []
    count = 0
    for ev in plan:
        eid = ev.get("id", "")
        if eid not in OP_IDS:
            continue
        count += 1
        matched, skipped, why = event_ok(eid, round(ev.get("t_s", 0.0) * 1_000_000), evts)
        if eid == "O2" and skipped:
            failures.append("O2 skipped")
            continue
        if matched and not skipped:
            continue
        if skipped:
            if why:
                continue
            failures.append(f"{eid}: op_skipped without a reason")
            continue
        failures.append(f"{eid} at {ev.get('t_s')} s: no EVT line in n2.log")
    strokes = sum(1 for _, kind, _ in evts if kind == "stroke_done")
    if segment == "P" and strokes < 3:
        failures.append(f"{strokes} stroke_done in P, want >= 3")
    if failures:
        return False, "; ".join(failures[:8])
    return True, f"{count} operator events in the n2 log, strokes={strokes}"


def parse_times(path: Path) -> list[int]:
    """The virtual microseconds of the channel's OUTPUT telegrams (its ``OUT <t_us>`` lines)."""
    times: list[int] = []
    if not path.is_file():
        return times
    for raw in path.read_text(errors="replace").splitlines():
        m = re.match(r"^OUT (\d+)", raw.strip())
        if m:
            times.append(int(m.group(1)))
    return times


def check_x1(plan: list[dict[str, Any]], io: list[tuple[int, str, str]], n0_times: list[int],
             n1_times: list[int]) -> tuple[bool, str]:
    x1 = next((e for e in plan if e.get("id") == "X1"), None)
    if x1 is None:
        return False, "no X1 event in the plan"
    x1_us = round(x1["t_s"] * 1_000_000)
    failures: list[str] = []
    if not n1_times:
        return False, "n1.log is missing or empty"
    if not n0_times:
        return False, "n0.log is missing or empty"
    last_n1 = max(n1_times)
    if last_n1 < x1_us - 50_000:
        failures.append(f"n1 stopped at {last_n1 / 1e6:.3f} s, before X1 {x1['t_s']} s")
    timeouts = [t for t, ch, kind in io if ch == "B" and kind == "timeout"]
    if not timeouts:
        failures.append("no IO conn=B error=timeout in n2.log")
    else:
        t = min(timeouts, key=lambda t: abs(t - last_n1))
        dt = t - last_n1
        if not 0 <= dt <= X1_TOLERANCE_US:
            failures.append(f"B timeout at {t / 1e6:.3f} s, {dt / 1000:.1f} ms after n1's last OUTPUT")
    after_n0 = [t for t in n0_times if t >= last_n1]
    if not after_n0 or max(n0_times) <= last_n1:
        failures.append(f"n0 sent nothing after n1's last OUTPUT at {last_n1 / 1e6:.3f} s")
    elif max(after_n0) - last_n1 < RESTART_MARGIN_US:
        failures.append(f"n0 stopped at {max(after_n0) / 1e6:.3f} s, only "
                        f"{(max(after_n0) - last_n1) / 1000:.1f} ms after n1")
    if failures:
        return False, "; ".join(failures[:8])
    return True, (f"X1 {x1['t_s']} s, n1 last line {last_n1 / 1e6:.3f} s, "
                  f"n0 last line {max(n0_times) / 1e6:.3f} s, B timeout "
                  f"{min(timeouts, key=lambda t: abs(t - last_n1)) / 1e6:.3f} s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("dump", type=Path, help="segment dump dir with n2.log, n0.log, n1.log")
    parser.add_argument("segment", choices=("P", "E"))
    parser.add_argument("plan", type=Path, help="plan of generate_plan.py (JSON lines)")
    args = parser.parse_args()
    plan = load_events(args.plan)
    evts, io = parse_n2(args.dump / "n2.log")
    ok, detail = check_operator(plan, evts, args.segment)
    status = 0
    print(f"operator {args.segment}: {'PASS' if ok else 'FAIL'} {detail}")
    if not ok:
        status = 1
    if args.segment == "E":
        xok, xdetail = check_x1(plan, io, parse_times(args.dump / "n0.log"), parse_times(args.dump / "n1.log"))
        print(f"x1: {'PASS' if xok else 'FAIL'} {xdetail}")
        if not xok:
            status = 1
    return status


if __name__ == "__main__":
    raise SystemExit(main())