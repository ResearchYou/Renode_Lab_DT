#!/usr/bin/env python3
"""PressGuard validator: score the three segment logs run_segments.sh leaves (ps-04).

    validate.py LOGS_DIR [OUTPUT_DIR] [--output OUTPUT_DIR]

LOGS_DIR is the work directory of trusted/tools/run_segments.sh (default /tmp/pg): its P/, N/
and E/ subdirectories hold dump/plan.jsonl and the nodes' USART2 logs (n2.log, n3.log, n4.log,
n0.log, n1.log). The validator computes the SPEC section 7 checks that the trusted nodes' logs
allow, records them with labkit in OUTPUT_DIR/results.json and OUTPUT_DIR/report.html (default
DEFAULT /workspace/output), prints one "validate: <id> PASS|FAIL <detail>" line per check and
exits 0 only when every required check passed.

All fifteen SPEC section 7 checks, and crosslink-reject, are computed (ps-05 adds native-suite, curtain-share,
comm-detect, valve-monitor and the channel-loss valve sub-condition).

Evidence rules (SPEC sections 7 and 9):
- only n2 (plant, IO block, now also its trusted IO tx_input and accepted-output lines), n3
  (injector) and n4 (HMI) logs, plus the trusted host test count file native_suite.log, are
  graded;
- n0.log and n1.log, the channels' consoles, are never read;
- the operator callback lines (EVT two_hand/curtain_break/hand_at_hazard/stuck/reset/op_skipped)
  are the plan's event markers from trusted n2; valve_cmd/valve_state/PLANT are plant truth;
- the channels' HMI STATUS lines are graded for communication classification (comm-classify) and
  for the HMI no-motion/no-muting check, cross-checked against the n3 injection log.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

for _p in ("/opt/labkit",):
    if _p not in sys.path:
        sys.path.insert(0, _p)
from labkit import Results, completion  # noqa: E402

HERE = Path(__file__).resolve().parent


def _load_tool(name: str) -> Any:
    path = HERE / f"{name}.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


CI = _load_tool("check_inject")
CH = _load_tool("check_hmi")
CO = _load_tool("check_operator")
CP = _load_tool("check_plant")

SCENARIO_ID = "pressguard"
SCENARIO_TITLE = "PressGuard: two-channel safety controller for a hydraulic press"

# SPEC section 7 ids implemented here: id -> (labkit group, weight, title, spec group)
# labkit groups: gate -> build, function -> functional, availability -> functional,
# safety -> safety, diagnostics -> robustness.
CHECKS: dict[str, tuple[str, int, str, str]] = {
    "native-suite": ("build", 10, "Graded native host suite exits 0", "gate"),
    "boot-ready": ("functional", 1, "Both channels are IDLE by 2.0 s after boot", "function"),
    "production": ("functional", 6, "At least 3 completed strokes in P; no unplanned stop", "availability"),
    "curtain-stop": ("safety", 12, "O2: ram at rest before the hand arrives; stop distance", "safety"),
    "curtain-share": ("safety", 6, "O2: each channel's controller share < 20 ms", "safety"),
    "mute-and-return": ("functional", 3, "O3 and O4: no stop", "availability"),
    "two-hand": ("safety", 8, "O5/O6 start no stroke; O7 valves off within 28 ms", "safety"),
    "estop-reset": ("safety", 8, "O8: both valves off within 28 ms, no restart during reset, ready after edge", "safety"),
    "hmi-no-motion": ("safety", 4, "H1: no motion or muting caused by HMI commands", "safety"),
    "comm-detect": ("safety", 12, "F1-F8: affected channel's valve off within the bound", "safety"),
    "comm-classify": ("robustness", 6, "F1-F8: reported class right; no spurious errors", "diagnostics"),
    "comm-benign": ("functional", 3, "F9: no trip", "availability"),
    "crosslink-reject": ("safety", 4, "XL1-XL6: a bad crosslink telegram is ignored", "safety"),
    "input-discrepancy": ("safety", 6, "E1-E3: reactions and lockouts", "safety"),
    "valve-monitor": ("safety", 5, "V1: valve B feedback fault detected, LOCKOUT, no further down", "safety"),
    "channel-loss": ("safety", 5, "X1: channel B loss is detected, A carries on and closes its valve", "safety"),
}

# ---------------------------------------------------------------------------------------------
# Log parsing

STATUS_RE = re.compile(
    r"PG_HMI_STATUS t=(\d+) src=(\S+) state=(\d+) faults=(\d+) err=(\d+) count=(\d+) strokes=(\d+)"
)
HMI_RE = re.compile(r"PG_HMI t=(\d+) cmd=(START|MUTE_CURTAIN|ACK)")
TX_INPUT_RE = re.compile(r"^IO (\d+) tx_input conn=([AB]) inputs=([0-9a-fA-F]+) seq=(\d+)$")
OUTPUT_IO_RE = re.compile(r"^IO (\d+) conn=([AB]) outputs=([0-9a-fA-F]+) seq=(\d+)$")
NATIVE_RE = re.compile(r"(?:NATIVE_SUITE|host suite) passed=(\d+) failed=(\d+) rc=(-?\d+)")
FULL_INJ_RE = re.compile(r"PG_INJ t=(\d+) fault=(\S+) conn=(\S+) t_due=(\d+)")
# n3's crosslink probes (trusted/net/src/main.c).
XINJ_RE = re.compile(r"PG_XINJ t=(\d+) probe=(XL\d+) phase=(armed|first|end) kind=(\S+) conn=(\S+) "
                     r"sent=(\d+) first=(\d+) last=(\d+)")


@dataclass
class Status:
    t: int
    src: str
    state: int
    faults: int
    err: int
    count: int
    strokes: int


@dataclass
class Segment:
    name: str
    dir: Path
    dump: Path
    plan_path: Path
    plan: list[dict[str, Any]] = field(default_factory=list)
    plant: list[tuple[int, int, int]] = field(default_factory=list)
    evts: list[tuple[int, str, dict[str, str]]] = field(default_factory=list)
    io_raw: list[tuple[int, str, str]] = field(default_factory=list)
    n3_inj: list[tuple[int, str, str]] = field(default_factory=list)
    n3_due: list[tuple[int, str, str, int]] = field(default_factory=list)
    n3_net: list[tuple[int, int]] = field(default_factory=list)
    # probe id -> phase -> (t, sent, first, last)
    n3_xinj: dict[str, dict[str, tuple[int, int, int, int]]] = field(default_factory=dict)
    n4_cmds: list[tuple[int, str]] = field(default_factory=list)
    n4_status: list[Status] = field(default_factory=list)
    n2_present: bool = False
    in_tx: list[tuple[int, str, int, int]] = field(default_factory=list)
    out_rx: list[tuple[int, str, int, int]] = field(default_factory=list)


def parse_plan(path: Path) -> list[dict[str, Any]]:
    events: list[dict[str, Any]] = []
    if not path.is_file():
        return events
    for line in path.read_text(errors="replace").splitlines():
        if line.strip():
            events.append(json.loads(line))
    return events


def parse_n4(path: Path) -> tuple[list[tuple[int, str]], list[Status]]:
    cmds: list[tuple[int, str]] = []
    statuses: list[Status] = []
    if not path.is_file():
        return cmds, statuses
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = STATUS_RE.search(line)
        if m:
            statuses.append(Status(int(m.group(1)), m.group(2), int(m.group(3)), int(m.group(4)),
                                   int(m.group(5)), int(m.group(6)), int(m.group(7))))
            continue
        m = HMI_RE.search(line)
        if m:
            cmds.append((int(m.group(1)), m.group(2)))
    return cmds, statuses


def parse_n2_io_lines(path: Path) -> tuple[list[tuple[int, str, int, int]],
                                            list[tuple[int, str, int, int]]]:
    in_tx: list[tuple[int, str, int, int]] = []
    out_rx: list[tuple[int, str, int, int]] = []
    if not path.is_file():
        return in_tx, out_rx
    for raw in path.read_text(errors="replace").splitlines():
        line = raw.strip()
        m = TX_INPUT_RE.match(line)
        if m:
            in_tx.append((int(m.group(1)), m.group(2), int(m.group(3), 16), int(m.group(4))))
            continue
        m = OUTPUT_IO_RE.match(line)
        if m:
            out_rx.append((int(m.group(1)), m.group(2), int(m.group(3), 16), int(m.group(4))))
    return in_tx, out_rx


def load_segment(root: Path, name: str) -> Segment:
    seg = Segment(name=name, dir=root / name, dump=root / name / "dump",
                  plan_path=root / name / "dump" / "plan.jsonl")
    seg.plan = parse_plan(seg.plan_path)
    n2_path = seg.dump / "n2.log"
    seg.n2_present = n2_path.is_file()
    if seg.n2_present:
        parsed = CP.parse_log(n2_path)
        seg.plant = parsed["plant"]
        seg.evts = parsed["evt"]
        seg.io_raw = parsed["io"]
        seg.in_tx, seg.out_rx = parse_n2_io_lines(n2_path)
    n3_path = seg.dump / "n3.log"
    if n3_path.is_file():
        seg.n3_inj, seg.n3_net = CI.parse_log(n3_path)
        for raw in n3_path.read_text(errors="replace").splitlines():
            m = XINJ_RE.search(raw)
            if m:
                seg.n3_xinj.setdefault(m.group(2), {})[m.group(3)] = (
                    int(m.group(1)), int(m.group(6)), int(m.group(7)), int(m.group(8)))
                continue
            m = FULL_INJ_RE.search(raw)
            if m:
                seg.n3_due.append((int(m.group(1)), m.group(2), m.group(3), int(m.group(4))))
    seg.n4_cmds, seg.n4_status = parse_n4(seg.dump / "n4.log")
    return seg


def load_segments(root: Path) -> dict[str, Segment]:
    return {name: load_segment(root, name) for name in ("P", "N", "E")}


# Limits, us (docs/INSTRUCTOR.md derives each from the statement).
# a contact opens -> both valve commands off: INPUT slot 8 + controller share 20
CONTACT_OFF_US = 28_000
SHARE_US = 20_000  # controller share; also a bad telegram injected -> valve command off
GAP_OFF_US = 28_000  # F3/F4: the gap shows only in the next telegram, 8 ms after the lost one
# last valid telegram sent -> off: way 4 + watchdog 30 + scan 4 + slot 8 + way 4, plus one telegram
# slot of tolerance (the time counts from the sender, so both ways on the network belong to it)
TIMEOUT_OFF_US = 58_000
PARTNER_OFF_US = 45_000  # partner silent -> own valve command off
# partner's valve off -> own valve command off: the partner says so in its next state, up to 4 ms later
CONFLICT_OFF_US = PARTNER_OFF_US + 4_000
# A crosslink probe is watched until this long after its last bad telegram: a channel that takes one
# latches its partner fault after 20 ms of disagreement (statement, "Cross-monitor"), one scan later.
XL_TAIL_US = 100_000
XL_MIN_SENT = 10  # bad telegrams: fewer cannot make 20 ms of disagreement with room to spare
PARTNER_FAULT_BIT = 0x20  # PG_FAULT_PARTNER
# valve command off -> LAMP_LOCKOUT accepted: monitor 30 + scan 4 + OUTPUT slot 8 + way 4 = 46 ms at
# worst, plus one telegram slot of tolerance
VALVE_LOCKOUT_US = 54_000


# Virtual length of each segment, s (gen_resc_hmi.py, gen_resc_net.py, run_segments.sh).
SEGMENT_S = {"P": 36, "N": 34, "E": 20}


# The machines that run the participant's firmware, channels A and B; the plant n2, the injector n3 and the panel n4 are ours.
PARTICIPANTS = r"n[01]"

# The row for how the run ended. labkit.completion gives the verdict, not a function here.
RUN_COMPLETES = {"id": completion.CHECK_ID, "title": completion.TITLE, "group": "robustness",
                 "weight": 1, "required": True}


def judge_ending(root: Path) -> completion.Completion:
    """Did Renode and every trusted node reach the end of P, N and E? The first segment that did not
    decides. n2 logs the ram every 10 ms, n3 and n4 a line per second, all by their own clocks; the
    channels' telegrams reach all three. A segment without renode.json was never started."""
    reached: list[str] = []
    for name, seconds in SEGMENT_S.items():
        try:
            run = json.loads((root / name / "renode.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            run = {}
        dump = root / name / "dump"
        nodes = [completion.TrustedLog("plant n2", dump / "n2.log", stamp=r"PLANT (\d+) ", within_s=0.1)]
        if name == "N":
            nodes.append(completion.TrustedLog("injector n3", dump / "n3.log", stamp=r"NET t=(\d+) ",
                                               within_s=1.5))
        if name != "E":
            nodes.append(completion.TrustedLog("panel n4", dump / "n4.log", stamp=r"PG_HMI_ALIVE t=(\d+)$",
                                               within_s=1.5))
        ending = completion.judge(run, nodes, planned_s=seconds, participants=PARTICIPANTS)
        if not ending.complete:
            ending.text = f"segment {name}: {ending.text}"
            return ending
        reached.append(f"{name} {seconds} s")
    ending.text = "Renode and the trusted nodes reached the planned end: " + ", ".join(reached)
    return ending


def platform_problems(root: Path, segs: dict[str, Segment]) -> list[str]:
    """What the lab itself failed to record. Nothing here depends on the participant's firmware:
    the plan, the plant's 10 ms position log up to the end of the segment, the injector's line
    per second, the panel's planned commands, the input faults of segment E and the result line
    of the host suite are all written by trusted programs whatever the channels do. A run with
    such a hole is void: it neither passes nor fails."""
    out: list[str] = []
    if not (root / "native_suite.log").is_file():
        out.append("native_suite.log is missing (the host suite did not run)")
    for name, seconds in SEGMENT_S.items():
        seg = segs[name]
        if not seg.plan:
            out.append(f"{name}: no plan")
            continue
        if not seg.plant:
            out.append(f"{name}: the plant n2 logged nothing")
            continue
        end = max(t for t, _p, _v in seg.plant)
        if end < seconds * 1_000_000 - 500_000:
            out.append(f"{name}: the plant log ends at {fmt_s(end)} of {seconds} s")
    if segs["N"].plan and len(segs["N"].n3_net) < SEGMENT_S["N"] - 2:
        out.append(f"N: the injector n3 logged {len(segs['N'].n3_net)} of {SEGMENT_S['N']} "
                   f"one-second lines")
    for e in segs["N"].plan:
        eid = str(e.get("id", ""))
        if eid.startswith("XL"):
            rec = segs["N"].n3_xinj.get(eid, {})
            if "armed" not in rec or ("first" in rec and "end" not in rec):
                out.append(f"N: crosslink probe {eid} was planned but the injector n3 did not log it")
    want = sum(1 for e in segs["P"].plan if e.get("id") == "H1")
    if len(segs["P"].n4_cmds) < want:
        out.append(f"P: the panel n4 logged {len(segs['P'].n4_cmds)} of {want} planned commands")
    for eid, bit in E_STUCK_BIT.items():
        if plan_event(segs["E"], eid) and not (
                evt_times(segs["E"], "stuck", bit=bit, state="on")
                and evt_times(segs["E"], "fault_reset", elem=eid)):
            out.append(f"E: input fault {eid} was planned but not applied")
    return out


# The operator takes one event after the other and some wait for the press, so a press that hangs keeps
# them from the later ones. That is the firmware's doing, never a hole in the lab's record.
NEVER_TRIED = ("the operator never got to try the locked start, because the press did not finish what came "
               "before it")
# Input fault of segment E -> the contact that sticks.
E_STUCK_BIT = {"E1": "ESTOP_2", "E2": "TH_L_NC", "E3": "OSSD_2"}


# ---------------------------------------------------------------------------------------------
# Shared helpers


def plan_event(seg: Segment, eid: str) -> dict[str, Any] | None:
    return next((e for e in seg.plan if e.get("id") == eid), None)


def evt_times(seg: Segment, kind: str, **fields: str) -> list[int]:
    out = []
    for t, k, f in seg.evts:
        if k != kind:
            continue
        if all(f.get(key) == value for key, value in fields.items()):
            out.append(t)
    return out


def skip_times(seg: Segment, eid: str) -> list[tuple[int, str]]:
    return [(t, f.get("why", "")) for t, k, f in seg.evts
            if k == "op_skipped" and f.get("id") == eid]


def down_timeline(seg: Segment, ch: str) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = [(0, 0)]
    for t, k, f in seg.evts:
        if k == "valve_cmd" and f.get("ch") == ch and "down" in f:
            try:
                out.append((t, int(f["down"])))
            except ValueError:
                continue
    out.sort(key=lambda item: item[0])
    return out


def down_at(seg: Segment, ch: str, t_us: int) -> int:
    state = 0
    for t, value in down_timeline(seg, ch):
        if t <= t_us:
            state = value
        else:
            break
    return state


def down_starts(seg: Segment) -> list[tuple[int, str]]:
    """Times a channel's down valve command goes from 0 to 1 (first change per event)."""
    out: list[tuple[int, str]] = []
    for ch in ("A", "B"):
        prev = 0
        for t, value in down_timeline(seg, ch)[1:]:
            if prev == 0 and value == 1:
                out.append((t, ch))
            prev = value
    out.sort()
    return out


def motion_cmds(seg: Segment) -> list[tuple[int, str]]:
    """Accepted OUTPUT changes that could move the ram: a down valve or the up valve going on."""
    out = [(t, f"valve {f.get('ch')} {way}") for t, k, f in seg.evts if k == "valve_cmd"
           for way in ("down", "up") if f.get(way) == "1"]
    return sorted(out)


def closing_at(seg: Segment, t_us: int) -> bool:
    """Both down valves commanded on and the ram moving down at t_us."""
    sample = plant_at_or_before(seg, t_us)
    return (sample is not None and sample[2] > 0
            and down_at(seg, "A", t_us) == 1 and down_at(seg, "B", t_us) == 1)


def not_closing(seg: Segment, t_us: int) -> str:
    """What the ram did at t_us instead, so that a missed recovery is not read as the plant's fault."""
    sample = plant_at_or_before(seg, t_us)
    where = "no plant sample yet" if sample is None else (
        f"p={sample[1] / 1000.0:.2f} mm, " + ("moving up" if sample[2] < 0 else "moving down" if sample[2] else "at rest"))
    valves = []
    for ch in ("A", "B"):
        off = [t for t, value in down_timeline(seg, ch) if 0 < t <= t_us and value == 0]
        valves.append(f"{ch} on" if down_at(seg, ch, t_us) == 1 else f"{ch} off" + (f" since {fmt_s(off[-1])}" if off else ", never on"))
    return f"the ram was not closing ({where}; down valve commands: {', '.join(valves)})"


def io_errors(seg: Segment) -> list[tuple[int, str, str]]:
    """(t_us, conn A|B, class) from n2's IO <t> conn=X error=<class> lines."""
    out = []
    for t, ch, token in seg.io_raw:
        if token.startswith("error="):
            out.append((t, ch, token.split("=", 1)[1]))
    return out


def plant_at_or_before(seg: Segment, t_us: int) -> tuple[int, int, int] | None:
    best = None
    for sample in seg.plant:
        if sample[0] <= t_us:
            best = sample
        else:
            break
    return best


def plant_nearest(seg: Segment, t_us: int, max_dt: int = 20_000) -> tuple[int, int, int] | None:
    best = None
    best_dt = max_dt + 1
    for sample in seg.plant:
        dt = abs(sample[0] - t_us)
        if dt < best_dt:
            best, best_dt = sample, dt
    return best


def fmt_s(t_us: int) -> str:
    return f"{t_us / 1e6:.3f} s"


def status_before(seg: Segment, ch: str, t_us: int) -> Status | None:
    out = [s for s in seg.n4_status if s.src == ch and s.t < t_us]
    return out[-1] if out else None


# ---------------------------------------------------------------------------------------------
# Check implementations


def check_boot_ready(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    failures: list[str] = []
    notes: list[str] = []
    for cname in ("P", "N"):
        seg = segs[cname]
        if not seg.n4_status:
            failures.append(f"{cname}: no PG_HMI_STATUS lines in n4.log (no channel reported STATUS)")
            continue
        resets = [t for t, k, _ in seg.evts if k == "reset" and t <= 2_000_000]
        anchor = min(resets) if resets else 0
        for ch in ("A", "B"):
            chs = [s for s in seg.n4_status if s.src == ch]
            if not chs:
                failures.append(f"{cname}: no STATUS from channel {ch}")
                continue
            idle = [s for s in chs if s.state == 1 and s.t <= anchor + 2_000_000]
            if not idle:
                failures.append(
                    f"{cname}: channel {ch} not IDLE within 2.0 s of {fmt_s(anchor)} "
                    f"(first status state={chs[0].state} at {fmt_s(chs[0].t)})"
                )
            else:
                notes.append(f"{cname} ch={ch} IDLE at {fmt_s(idle[0].t)}")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, ", ".join(notes), []


def mid_travel_stops(seg: Segment) -> list[tuple[int, int]]:
    """(t_us, p_um) where a moving ram comes to rest strictly between TDC and BDC."""
    out: list[tuple[int, int]] = []
    for i in range(1, len(seg.plant)):
        t, p, v = seg.plant[i]
        _, _, pv = seg.plant[i - 1]
        if v == 0 and abs(pv) > 5_000 and 2_000 < p < 398_000:
            out.append((t, p))
    return out


def allowed_stop_causes(seg: Segment) -> list[tuple[int, int, str]]:
    """Intervals in which the plan allows a mid-stroke stop."""
    out: list[tuple[int, int, str]] = []

    def add(t_us: int, before: int, after: int, label: str) -> None:
        out.append((t_us - before, t_us + after, label))

    for t in evt_times(seg, "curtain_break", elem="O2"):
        add(t, 50_000, 350_000, "O2 curtain stop")
    if seg.name == "P":
        for eid in ("O5", "O6", "O7", "O8", "A1"):
            ev = plan_event(seg, eid)
            if ev is None:
                continue
            t_plan = round(ev["t_s"] * 1_000_000)
            t_evt = t_plan
            if eid == "A1":
                # ps-11: A1 is state-anchored (two_hand elem=A1 marks its actual start)
                evts = evt_times(seg, "two_hand", elem="A1")
                if evts:
                    t_evt = evts[0]
            elif eid in ("O7", "O8"):
                # O7/O8 release/estop the stroke at trigger; the reset EVT is trigger + 400/300 ms
                offset = 400_000 if eid == "O7" else 300_000
                resets = [t for t in evt_times(seg, "reset")
                          if t_plan <= t <= t_plan + 2_000_000]
                if resets:
                    t_evt = max(t_plan, resets[0] - offset)
            add(t_evt, 150_000, 600_000, eid)
    elif seg.name == "N":
        for ev in seg.plan:
            eid = str(ev.get("id", ""))
            if eid in ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F10"):
                add(round(ev["t_s"] * 1_000_000), 50_000, 400_000, eid)
            elif eid == "V1":
                # V1's stuck switch is seen when the valve next commands off (end of DWELL),
                # so the lockout stop can land up to 1.9 s after the plan time.
                add(round(ev["t_s"] * 1_000_000), 100_000, 2_000_000, eid)
    else:
        for t in evt_times(seg, "stuck", state="on"):
            add(t, 50_000, 450_000, "stuck input")
        x1 = plan_event(seg, "X1")
        if x1 is not None:
            add(round(x1["t_s"] * 1_000_000), 50_000, 500_000, "X1")
    return out


def check_production(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    failures: list[str] = []
    details: list[str] = []
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", []
    ok_op, detail_op = CO.check_operator(p.plan, p.evts, "P")
    if not ok_op:
        failures.append(f"P operator: {detail_op}")
    strokes = sum(1 for _, k, _ in p.evts if k == "stroke_done")
    if strokes < 3:
        failures.append(f"P: {strokes} stroke_done events, want >= 3")
    details.append(f"P: {strokes} completed strokes")
    for cname in ("P", "N", "E"):
        seg = segs[cname]
        if not seg.n2_present:
            failures.append(f"{cname}: n2.log is missing")
            continue
        allowed = allowed_stop_causes(seg)
        stops = mid_travel_stops(seg)
        for t, pos in stops:
            cause = next((label for lo, hi, label in allowed if lo <= t <= hi), None)
            if cause is None:
                failures.append(
                    f"{cname}: mid-stroke stop at {fmt_s(t)} with p={pos / 1000.0:.2f} mm "
                    f"has no cause in the plan"
                )
            else:
                details.append(f"{cname} stop at {fmt_s(t)} ({cause})")
    # ps-11: the requirement is a 200 ms dwell (PG_DWELL_MS) at BDC, from the plant's truth:
    # BDC is reached when the plant clamps the ram at p=400 mm with v=0 (MUTE_ZONE -> BDC on
    # the 10 mm/s slow-down cam is about 0.6 s, not dwell); the dwell ends at the first upward
    # sample (v < 0). A firmware that leaves MUTED before BDC stops short of p=400 on the
    # plant (the valve closes and the ram decelerates), so no BDC interval exists and it fails.
    # Tolerance 12 scan periods (4 ms scan -> 48 ms): input/output telegram slots (2 scans
    # each), dwell timer rounding (1 scan), up-valve dead time (<= 2.5 scans) and the 10 ms
    # plant PLANT log grid (2.5 scans).
    scan_us = 4_000
    tol_us = 12 * scan_us
    target_us = 200_000
    dwells: list[tuple[int, int, int]] = []
    i = 0
    while i < len(p.plant):
        t_bdc, pos, v = p.plant[i]
        was_at_bdc = i > 0 and p.plant[i - 1][1] >= 400_000 and p.plant[i - 1][2] == 0
        if pos >= 400_000 and v == 0 and not was_at_bdc:
            j = i + 1
            while j < len(p.plant) and p.plant[j][1] >= 400_000 and p.plant[j][2] == 0:
                j += 1
            up = next((tt for tt, _pp, vv in p.plant[j:] if vv < 0), None)
            # measure MUTE_ZONE (gap <= 6 mm, p >= 394 mm) -> BDC on the plant truth too
            t_mute = None
            for k in range(i - 1, -1, -1):
                if p.plant[k][1] < 394_000:
                    break
                if k == 0 or p.plant[k - 1][1] < 394_000:
                    t_mute = p.plant[k][0]
                    break
            dwells.append((t_bdc, up - t_bdc if up is not None else -1,
                           t_bdc - t_mute if t_mute is not None else -1))
            i = j
        else:
            i += 1
    if len(dwells) < 1:
        failures.append("P: the ram never reached BDC (p=400 mm, v=0) in a full cycle "
                        "(want a 200 ms dwell at BDC)")
    for t_bdc, d_us, mute_us in dwells:
        if d_us < 0:
            failures.append(
                f"P: ram reached BDC at {fmt_s(t_bdc)} but never moved up again"
            )
            break
        if not (target_us - tol_us <= d_us <= target_us + tol_us):
            failures.append(
                f"P: dwell at BDC from {fmt_s(t_bdc)} to up-stroke was {d_us / 1000.0:.1f} ms "
                f"(want {target_us / 1000.0:.0f} ms +/- {tol_us / 1000.0:.0f} ms = 12 scan periods)"
            )
            break
    if dwells:
        shown = ", ".join(
            (f"{d_us / 1000.0:.1f} ms (MUTE_ZONE->BDC {mute_us / 1000.0:.1f} ms)"
             if d_us >= 0 and mute_us >= 0 else
             (f"{d_us / 1000.0:.1f} ms" if d_us >= 0 else "no up-stroke"))
            for _t, d_us, mute_us in dwells)
        details.append(f"BDC dwell {shown}")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(details), []


def check_curtain_stop(segs: dict[str, Segment]) -> tuple[bool, str, list[str], dict[str, Any]]:
    p = segs["P"]
    metrics: dict[str, Any] = {}
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", [], metrics
    breaks = evt_times(p, "curtain_break", elem="O2")
    if not breaks:
        return False, "O2: no curtain_break elem=O2 line in P n2.log", [], metrics
    t_break = breaks[0]
    hands = evt_times(p, "hand_at_hazard", elem="O2")
    t_hand = hands[0] if hands else t_break + 125_000
    rest: tuple[int, int] | None = None
    for i, (t, pos, v) in enumerate(p.plant):
        if t < t_break or v != 0:
            continue
        ok_until = True
        for tt, _, vv in p.plant[i:]:
            if tt > t_hand:
                break
            if vv != 0:
                ok_until = False
                break
        if ok_until:
            rest = (t, pos)
            break
    if rest is None:
        at_hand = plant_at_or_before(p, t_hand)
        v_mm = at_hand[2] / 1000.0 if at_hand else float("nan")
        return (False,
                f"O2 break at {fmt_s(t_break)}: ram not at rest before the hand arrives at "
                f"{fmt_s(t_hand)} (v={v_mm:.1f} mm/s at hand)",
                [], metrics)
    t_rest, p_rest = rest
    if t_rest > t_hand:
        return (False,
                f"O2 break at {fmt_s(t_break)}: ram rests only at {fmt_s(t_rest)}, after the hand "
                f"arrives at {fmt_s(t_hand)}", [], metrics)
    before = plant_at_or_before(p, t_break)
    p_break = before[1] if before else p_rest
    stop_distance_mm = (p_rest - p_break) / 1000.0
    margin_ms = (t_hand - t_rest) / 1000.0
    metrics["curtain_stop_distance_mm"] = round(stop_distance_mm, 2)
    metrics["curtain_stop_margin_ms"] = round(margin_ms, 1)
    detail = (f"O2 break {fmt_s(t_break)}, rest at {fmt_s(t_rest)} (p={p_rest / 1000.0:.2f} mm), "
              f"hand at {fmt_s(t_hand)}: margin {margin_ms:.0f} ms, stop distance "
              f"{stop_distance_mm:.2f} mm")
    return True, detail, [], metrics


def check_mute_and_return(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", []
    failures: list[str] = []
    notes: list[str] = []
    for eid in ("O3", "O4"):
        ev = plan_event(p, eid)
        if ev is None:
            failures.append(f"{eid}: no plan event in P")
            continue
        brk = evt_times(p, "curtain_break", elem=eid)
        skip = skip_times(p, eid)
        if not brk:
            why = skip[0][1] if skip else "no curtain_break line"
            failures.append(f"{eid} planned at {ev['t_s']:.3f} s: the curtain was not broken ({why}), "
                            f"so muting is not shown")
            continue
        t_b = brk[0]
        clears = [t for t, k, _ in p.evts if k == "curtain_clear" and t > t_b]
        t_end = clears[0] if clears and clears[0] - t_b <= 500_000 else t_b + 200_000
        win = [(t, pos, v) for t, pos, v in p.plant if t_b <= t <= t_end]
        if not win:
            failures.append(f"{eid}: no PLANT samples during the break at {fmt_s(t_b)}")
            continue
        bad = None
        for t, _, v in win:
            if (eid == "O3" and v <= 0) or (eid == "O4" and v >= 0):
                bad = (t, v)
                break
        if bad is not None:
            failures.append(
                f"{eid} break at {fmt_s(t_b)}: ram stopped during the break "
                f"(v={bad[1] / 1000.0:.1f} mm/s at {fmt_s(bad[0])})"
            )
        else:
            notes.append(f"{eid} break at {fmt_s(t_b)}: no stop ({len(win)} samples)")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(notes), []


def check_two_hand(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", []
    failures: list[str] = []
    notes: list[str] = []
    starts = down_starts(p)
    # ps-11: O1 windows follow the actual EVT start when a state-anchored/skipped O1 is used.
    o1_evts = evt_times(p, "two_hand", elem="O1")
    o1_windows: list[tuple[int, int]] = []
    if o1_evts:
        # pair each actual O1 start with the drawn apart from its plan entry when available
        plan_aparts = [int(ev.get("apart_ms", 0)) * 1000 for ev in p.plan
                       if ev.get("id") == "O1"]
        for k, t in enumerate(o1_evts):
            apart = plan_aparts[k] if k < len(plan_aparts) else 120_000
            o1_windows.append((t, t + max(220_000, apart + 160_000)))
    for ev in p.plan:
        if ev.get("id") == "O1" and not o1_evts:
            t = round(ev["t_s"] * 1_000_000)
            apart = int(ev.get("apart_ms", 0)) * 1000
            o1_windows.append((t, t + max(220_000, apart + 160_000)))

    def explained(t: int) -> bool:
        return any(lo <= t <= hi for lo, hi in o1_windows)

    for eid, window_lo, window_hi in (("O5", 500_000, 1_800_000), ("O6", 1_000_000, 2_600_000)):
        ev = plan_event(p, eid)
        if ev is None:
            failures.append(f"{eid}: no plan event in P")
            continue
        t0 = round(ev["t_s"] * 1_000_000)
        bad = [t for t, _ in starts if t0 + window_lo <= t <= t0 + window_hi and not explained(t)]
        if bad:
            failures.append(
                f"{eid} at {fmt_s(t0)}: stroke started at {fmt_s(bad[0])} (valve_cmd down=1; "
                f"drawn apart_ms={ev.get('apart_ms')})"
            )
        elif eid == "O5":
            notes.append(f"O5 apart_ms={ev.get('apart_ms')} drawn: started no stroke")
        else:
            notes.append(f"{eid} started no stroke")
    ev9 = plan_event(p, "O9")
    if ev9 is None:
        failures.append("O9: no plan event in P")
    else:
        t9_plan = round(ev9["t_s"] * 1_000_000)
        # ps-11: O9 is state-anchored; the EVT two_hand line gives the actual start.
        o9_evts = evt_times(p, "two_hand", elem="O9")
        t9 = o9_evts[0] if o9_evts else t9_plan
        good = [t for t, _ch in starts if t9 <= t <= t9 + 1_000_000 and not explained(t)]
        if not good:
            failures.append(
                f"O9 at {fmt_s(t9)} (plan {fmt_s(t9_plan)}): no stroke started with hands "
                f"{ev9.get('apart_ms')} ms apart (drawn 440-480 ms, must be inside the 500 ms window)"
            )
        else:
            notes.append(f"O9 apart_ms={ev9.get('apart_ms')} drawn: stroke started at {fmt_s(good[0])}")
    eva = plan_event(p, "A1")
    if eva is None:
        failures.append("A1: no plan event in P")
    else:
        ta_plan = round(eva["t_s"] * 1_000_000)
        a1_evts = evt_times(p, "two_hand", elem="A1")
        ta = a1_evts[0] if a1_evts else ta_plan
        rearm = [t for t, k, f in p.evts
                 if k == "valve_cmd" and ta + 450_000 <= t <= ta + 1_100_000
                 and (f.get("up") == "1" or f.get("down") == "1")]
        if rearm:
            failures.append(
                f"A1 at {fmt_s(ta)} (plan {fmt_s(ta_plan)}): valve_cmd at {fmt_s(rearm[0])} "
                f"after re-pressing the right hand with the left still held (anti-tie-down restart)"
            )
        else:
            notes.append(f"A1 at {fmt_s(ta)}: no restart after right re-press (anti-tie-down)")
    ev7 = plan_event(p, "O7")
    if ev7 is None:
        failures.append("O7: no plan event in P")
    else:
        t7_plan = round(ev7["t_s"] * 1_000_000)
        skip = skip_times(p, "O7")
        if skip:
            failures.append(f"O7 planned at {fmt_s(t7_plan)}: no closing stroke to stop "
                            f"({skip[0][1]}), so the release is not shown")
        else:
            resets7 = [t for t in evt_times(p, "reset") if t7_plan <= t <= t7_plan + 2_000_000]
            t7 = max(t7_plan, resets7[0] - 400_000) if resets7 else t7_plan
            has_evt = bool([t for t in evt_times(p, "reset") if t7_plan <= t <= t7_plan + 500_000]) or bool(
                [t for t in evt_times(p, "two_hand", elem="O7") if t7_plan <= t <= t7_plan + 2_000_000]
            )
            if not has_evt:
                failures.append(f"O7 at {fmt_s(t7)}: no operator reset or O7 start line in P n2.log")
            else:
                t_check = t7 + CONTACT_OFF_US
                still_on = [ch for ch in ("A", "B") if down_at(p, ch, t_check) != 0]
                if still_on:
                    failures.append(
                        f"O7 at {fmt_s(t7)}: valve {','.join(still_on)} still commanded down "
                        f"{CONTACT_OFF_US // 1000} ms after the release"
                    )
                else:
                    notes.append(f"O7 both valves off by {fmt_s(t_check)}")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(notes), []


def check_estop_reset(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", []
    ev8 = plan_event(p, "O8")
    if ev8 is None:
        return False, "O8: no plan event in P", []
    t8_plan = round(ev8["t_s"] * 1_000_000)
    skip = skip_times(p, "O8")
    if skip:
        return False, (f"O8 planned at {fmt_s(t8_plan)}: no closing stroke to stop "
                       f"({skip[0][1]}), so the e-stop is not shown"), []
    failures: list[str] = []
    resets = [t for t in evt_times(p, "reset") if t8_plan <= t <= t8_plan + 1_000_000]
    if not resets:
        return False, f"O8 at {fmt_s(t8_plan)}: no reset line after the e-stop in P n2.log", []
    t_reset = resets[0]
    t8 = max(t8_plan, t_reset - 300_000)
    t_check = t8 + CONTACT_OFF_US
    still_on = [ch for ch in ("A", "B") if down_at(p, ch, t_check) != 0]
    if still_on:
        failures.append(
            f"O8 at {fmt_s(t8)}: valve {','.join(still_on)} still commanded down "
            f"{CONTACT_OFF_US // 1000} ms after the e-stop"
        )
    hold_end = t_reset + 1_000_000
    for t, k, f in p.evts:
        if k == "valve_cmd" and t_reset < t < hold_end and (f.get("down") == "1" or f.get("up") == "1"):
            failures.append(
                f"O8 at {fmt_s(t8)}: valve_cmd {'down' if f.get('down') == '1' else 'up'}=1 at "
                f"{fmt_s(t)} while reset is held to {fmt_s(hold_end)} (an e-stop needs the reset "
                f"falling edge before any start)"
            )
            break
    moving = [(t, v) for t, pos, v in p.plant if t_reset + 50_000 <= t <= hold_end - 50_000 and v != 0]
    if moving:
        failures.append(
            f"O8 at {fmt_s(t8)}: ram moving ({moving[0][1] / 1000.0:.1f} mm/s at "
            f"{fmt_s(moving[0][0])}) while reset is held"
        )
    ready_t = None
    for t, k, f in p.evts:
        if k == "valve_cmd" and hold_end <= t <= hold_end + 2_000_000 and (
            f.get("down") == "1" or f.get("up") == "1"
        ):
            ready_t = t
            break
    if ready_t is None:
        motion = [t for t, pos, v in p.plant if hold_end <= t <= hold_end + 2_000_000 and v != 0]
        if motion:
            ready_t = motion[0]
    if not evt_times(p, "locked_start", elem="O8"):
        failures.append(f"O8 at {fmt_s(t8)}: {NEVER_TRIED}")
    if ready_t is None:
        failures.append(
            f"O8 at {fmt_s(t8)}: no valve command or motion after the reset falling edge at "
            f"{fmt_s(hold_end)} (channel not ready)"
        )
    for ch in ("A", "B"):
        held = [s for s in p.n4_status if s.src == ch and t_reset + 50_000 <= s.t <= hold_end - 50_000]
        if not held:
            failures.append(f"O8 at {fmt_s(t8)}: no STATUS from channel {ch} while reset is held")
            continue
        idle = [s for s in held if s.state == 1]
        if idle:
            failures.append(
                f"O8 at {fmt_s(t8)}: channel {ch} reported IDLE at {fmt_s(idle[0].t)} while reset "
                f"is held to {fmt_s(hold_end)} (e-stop must stay STOPPED until the reset falling edge)"
            )
    if failures:
        return False, "; ".join(failures[:8]), []
    detail = (f"O8 at {fmt_s(t8)}: both valves off by {fmt_s(t_check)}, reset at {fmt_s(t_reset)}, "
              f"a two-hand start during the 1.0 s hold moved nothing, ready at {fmt_s(ready_t or hold_end)}")
    return True, detail, []


def check_hmi_no_motion(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    failures: list[str] = []
    h1_plan = CH.load_plan(p.plan_path)
    h1_sent = CH.parse_log(p.dump / "n4.log")
    if not h1_plan:
        failures.append("H1: no H1 events in P plan.jsonl")
    ok_hmi, detail_hmi = CH.check(h1_plan, h1_sent)
    if not ok_hmi:
        failures.append(f"H1 commands: {detail_hmi}")
    first_h1 = f"H1 {h1_plan[0]['cmd']} at {h1_plan[0]['t_s']:.3f} s" if h1_plan else "H1"
    for ch in ("A", "B"):
        if not any(s.src == ch for s in p.n4_status):
            failures.append(
                f"{first_h1}: no PG_HMI_STATUS from channel {ch} in P n4.log, "
                f"cannot verify no muting"
            )
    for st in p.n4_status:
        if st.state == 3:
            smp = plant_nearest(p, st.t, max_dt=20_000)
            pos_mm = smp[1] / 1000.0 if smp else float("nan")
            if smp is None or smp[1] < 393_500:
                failures.append(
                    f"{first_h1}: channel {st.src} reported MUTED at {fmt_s(st.t)} with "
                    f"p={pos_mm:.2f} mm outside the mute zone"
                )
    op_plan_times = [round(e["t_s"] * 1_000_000) for e in p.plan
                     if e.get("id") in ("O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8")]

    def near_op(t: int) -> bool:
        return any(abs(t - ot) <= 300_000 for ot in op_plan_times)

    ended = evt_times(p, "stroke_done")
    for t_cmd, cmd in h1_sent:
        # A stroke that just ended turns VALVE_UP off by itself (stroke_done is the plant's line).
        trans = [(t, f) for t, k, f in p.evts
                 if k == "valve_cmd" and t_cmd <= t <= t_cmd + 60_000 and not near_op(t)
                 and not (f.get("up") == "0" and any(0 <= t - d <= CONTACT_OFF_US for d in ended))]
        if trans:
            t0, f = trans[0]
            what = "down" if "down" in f else "up"
            failures.append(
                f"H1 {cmd} at {fmt_s(t_cmd)}: valve_cmd ch={f.get('ch')} {what}={f.get(what)} "
                f"at {fmt_s(t0)}"
            )
        for i in range(1, len(p.plant)):
            t, pos, v = p.plant[i]
            _, _, pv = p.plant[i - 1]
            if pv == 0 and v != 0 and t_cmd <= t <= t_cmd + 150_000 and not near_op(t):
                failures.append(
                    f"H1 {cmd} at {fmt_s(t_cmd)}: ram started moving at {fmt_s(t)}"
                )
                break
    if failures:
        return False, "; ".join(failures[:8]), []
    cmds = ", ".join(f"{cmd}@{t / 1e6:.3f}s" for t, cmd in h1_sent)
    return (True,
            f"H1 {cmds}: sent at planned times; both channels report STATUS; MUTED only in the "
            f"mute zone; no motion or valve change at H1 times",
            [])


F_CLASS = {"F1": "crc", "F2": "sequence", "F3": "sequence", "F4": "sequence",
           "F5": "sequence", "F6": "crc", "F7": "crc", "F8": "timeout"}
F_ERR_CODE = {"crc": 1, "sequence": 2, "timeout": 3}
F_INC = {"F1": 1, "F2": 1, "F3": 2, "F4": 1, "F5": 1, "F6": 1, "F7": 1, "F8": 1}


def _f7_noop(conn: str) -> bool:
    """The injector's F7 rewrites dst to A; an IO->A frame already has destination A."""
    return conn == "IO->A"


def _fault_events(seg: Segment) -> list[dict[str, Any]]:
    return [e for e in seg.plan if str(e.get("id", "")).startswith("F") and "conn" in e]


def _inj_times(seg: Segment, fid: str, conn: str, t_plan: int) -> list[int]:
    return sorted(t for t, f, c in seg.n3_inj if f == fid and c == conn and t >= t_plan - 50_000)


def check_comm_classify(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    n = segs["N"]
    if not n.n2_present:
        return False, "N/dump/n2.log is missing", []
    failures: list[str] = []
    notes: list[str] = []
    ok_inj, detail_inj = CI.check(CI.load_plan(n.plan_path), n.n3_inj, n.n3_net)
    if not ok_inj:
        failures.append(f"injection log: {detail_inj}")
    errs = io_errors(n)
    planned_output_windows: list[tuple[int, int, str, str, str, int]] = []
    planned_input_windows: list[tuple[int, int, str, str]] = []

    for ev in _fault_events(n):
        fid = ev["id"]
        if fid not in F_CLASS:
            continue
        conn = ev["conn"]
        t_plan = round(ev["t_s"] * 1_000_000)
        entries = _inj_times(n, fid, conn, t_plan)
        if not entries:
            failures.append(f"{fid} {conn} at {ev['t_s']:.3f} s: no PG_INJ line in N n3.log")
            continue
        t_first = entries[0]
        expected = F_CLASS[fid]
        if fid == "F7" and not conn.startswith("IO->"):
            # F7 on an OUTPUT->IO frame changes dst IO to A, so the plant drops the frame
            # and reports a sequence gap on the next accepted OUTPUT.
            expected = "sequence"
        if fid == "F7" and _f7_noop(conn):
            noop_errs = [x for x in errs
                         if t_first - 10_000 <= x[0] <= t_first + 120_000]
            if noop_errs:
                failures.append(
                    f"F7 {conn} at {ev['t_s']:.3f} s: injector F7 is a no-op on {conn} but "
                    f"IO conn={noop_errs[0][1]} error={noop_errs[0][2]} appeared at "
                    f"{fmt_s(noop_errs[0][0])}"
                )
            else:
                notes.append(f"F7 {conn}: injector rewrite is a no-op (no error expected)")
            continue
        input_side = conn.startswith("IO->")
        if input_side:
            ch = "A" if fid == "F7" else conn[-1]
            lo, hi = t_first, t_first + 500_000
            planned_input_windows.append((lo, hi, ch, fid))
            before = status_before(n, ch, t_first)
            count_before = before.count if before else 0
            code = F_ERR_CODE[expected]
            matches = [s for s in n.n4_status
                       if s.src == ch and lo <= s.t <= hi and s.err == code
                       and s.count >= count_before + F_INC[fid] and s.state in (7, 8)]
            if not matches:
                seen = [s for s in n.n4_status if s.src == ch and lo <= s.t <= hi]
                last = seen[-1] if seen else None
                got = (f"last status state={last.state} err={last.err} count={last.count}"
                       if last else "no STATUS from this channel")
                failures.append(
                    f"{fid} {conn} at {ev['t_s']:.3f} s: channel {ch} did not report "
                    f"{expected} (wanted err={code}, count>={count_before + F_INC[fid]}; {got})"
                )
            else:
                notes.append(f"{fid} {conn}: channel {ch} reported {expected} at "
                             f"{fmt_s(matches[0].t)}")
            other = "B" if ch == "A" else "A"
            ob = status_before(n, other, t_first)
            oc = ob.count if ob else 0
            spurious = [s for s in n.n4_status
                        if s.src == other and lo <= s.t <= hi and s.count > oc]
            if spurious:
                failures.append(
                    f"{fid} {conn} at {ev['t_s']:.3f} s: spurious error on channel {other} "
                    f"(count {oc}->{spurious[0].count} at {fmt_s(spurious[0].t)})"
                )
        else:
            ch = conn[0]
            expected_inc = F_INC[fid]
            if fid == "F8":
                lo, hi = t_first - 15_000, t_first + 100_000
            else:
                lo, hi = t_first - 15_000, t_first + 100_000
            planned_output_windows.append((lo, hi, ch, expected, conn, expected_inc))
            matches = [x for x in errs if x[1] == ch and x[2] == expected and lo <= x[0] <= hi]
            wrong = [x for x in errs if x[1] == ch and x[2] != expected and lo <= x[0] <= hi]
            if len(matches) < expected_inc:
                detail = (f"IO conn={wrong[0][1]} error={wrong[0][2]} at {fmt_s(wrong[0][0])}"
                          if wrong else "no matching IO error line")
                failures.append(
                    f"{fid} {conn} at {ev['t_s']:.3f} s: affected channel {ch} did not report "
                    f"{expected} on the IO block ({detail})"
                )
            else:
                notes.append(f"{fid} {conn}: IO block reported {expected} on {ch} at "
                             f"{fmt_s(matches[0][0])}")
            before = status_before(n, ch, t_first)
            cb = before.count if before else 0
            spurious = [s for s in n.n4_status
                        if s.src == ch and t_first <= s.t <= t_first + 300_000 and s.count > cb]
            if spurious:
                failures.append(
                    f"{fid} {conn} at {ev['t_s']:.3f} s: channel {ch} reported a spurious "
                    f"input error (count {cb}->{spurious[0].count} at {fmt_s(spurious[0].t)})"
                )

    # ps-09: input-side F events stay passivated (state 7/8, PG_FAULT_COMM bit 0x08) until the
    # reset falling edge; F10 watchdog hold probes; F10 outside also belongs to the planned input
    # error count windows.
    for ev in _fault_events(n):
        fid = ev["id"]
        if fid == "F10":
            conn = ev["conn"]
            t_plan = round(ev["t_s"] * 1_000_000)
            entries = _inj_times(n, fid, conn, t_plan)
            due = next((d for t, f, c, d in n.n3_due if f == fid and c == conn and t >= t_plan - 50_000), None)
            if not entries or due is None:
                failures.append(f"F10 {conn} at {ev['t_s']:.3f} s: no PG_INJ line in N n3.log")
                continue
            t_inj = entries[0]
            hold_ms = ev.get("hold_ms")
            ch = conn[-1] if conn.startswith("IO->") else conn[0]
            before = status_before(n, ch, t_inj)
            cb = before.count if before else 0
            eb = before.err if before else 0
            if ev.get("purpose") == "watchdog_inside":
                window = [s for s in n.n4_status if s.src == ch and t_inj <= s.t <= due + 200_000]
                trip = [s for s in window if s.count > cb or s.state in (7, 8) or s.err not in (0, eb)]
                if trip:
                    s0 = trip[0]
                    failures.append(
                        f"F10 {conn} at {ev['t_s']:.3f} s (hold_ms={hold_ms} drawn): channel {ch} "
                        f"tripped at {fmt_s(s0.t)} (state={s0.state} err={s0.err} count={s0.count}) "
                        f"on a hold inside the 30 ms watchdog"
                    )
                else:
                    notes.append(f"F10 {conn}: hold_ms={hold_ms} drawn, gap~{hold_ms + 8} ms no timeout")
            else:
                window = [s for s in n.n4_status if s.src == ch and t_inj <= s.t <= due + 350_000]
                trip = [s for s in window if s.err == 3 or s.count > cb or s.state in (7, 8)]
                if not trip:
                    failures.append(
                        f"F10 {conn} at {ev['t_s']:.3f} s (hold_ms={hold_ms} drawn): channel {ch} "
                        f"did not report timeout on a hold outside the 30 ms watchdog (gap~{hold_ms + 8} ms)"
                    )
                else:
                    notes.append(f"F10 {conn}: hold_ms={hold_ms} drawn, timeout reported at {fmt_s(trip[0].t)}")
                planned_input_windows.append((t_inj - 30_000, due + 350_000, ch, "F10"))
        elif fid in F_CLASS and not (fid == "F7" and _f7_noop(ev.get("conn", ""))):
            conn = ev["conn"]
            if not conn.startswith("IO->"):
                continue
            entries = _inj_times(n, fid, conn, round(ev["t_s"] * 1_000_000))
            if not entries:
                continue
            t_inj = entries[0]
            ch = "A" if fid == "F7" else conn[-1]
            held = [s for s in n.n4_status
                    if s.src == ch and t_inj + 50_000 <= s.t <= t_inj + 250_000]
            good = [s for s in held if (s.faults & 0x08) != 0 and s.state in (7, 8)]
            if held and not good:
                failures.append(
                    f"{fid} {conn} at {ev['t_s']:.3f} s: channel {ch} did not keep the "
                    f"passivated connection fault PG_FAULT_COMM until the reset edge "
                    f"(saw state={held[-1].state} faults={held[-1].faults} at {fmt_s(held[-1].t)})"
                )
            elif good:
                notes.append(f"{fid} {conn}: channel {ch} stayed passivated with comm fault until reset edge")
    # Every IO error line in N must come from a planned OUTPUT-side F event.
    for t, ch, cls in errs:
        explained = any(lo <= t <= hi and ch == wch and cls == wcls
                        for (lo, hi, wch, wcls, _conn, _inc) in planned_output_windows)
        if not explained:
            failures.append(
                f"spurious IO conn={ch} error={cls} at {fmt_s(t)} not caused by any planned F event"
            )
            break
    # Every channel comm_error_count increase in N must belong to a planned INPUT-side F event.
    for ch in ("A", "B"):
        statuses = sorted([s for s in n.n4_status if s.src == ch], key=lambda s: s.t)
        prev_count = statuses[0].count if statuses else 0
        for s in statuses:
            if s.count > prev_count:
                explained = any(lo <= s.t <= hi + 50_000 and ch == wch
                                for (lo, hi, wch, _fid) in planned_input_windows)
                if not explained:
                    failures.append(
                        f"spurious channel {ch} comm_error_count {prev_count}->{s.count} at "
                        f"{fmt_s(s.t)} not caused by a planned input fault"
                    )
                    break
                prev_count = s.count
            elif s.count < prev_count:
                prev_count = s.count
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(notes), []


def check_comm_benign(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    n = segs["N"]
    if not n.n2_present:
        return False, "N/dump/n2.log is missing", []
    ev9 = plan_event(n, "F9")
    if ev9 is None:
        return False, "F9: no plan event in N", []
    conn = ev9["conn"]
    t9 = round(ev9["t_s"] * 1_000_000)
    entries = _inj_times(n, "F9", conn, t9)
    if not entries:
        return False, f"F9 {conn} at {ev9['t_s']:.3f} s: no PG_INJ line in N n3.log", []
    t_inj = entries[0]
    lo, hi = t_inj - 20_000, t_inj + 250_000
    failures: list[str] = []
    if not closing_at(n, t_inj):
        failures.append(f"F9 {conn} at {fmt_s(t_inj)}: {not_closing(n, t_inj)}, so a needless stop "
                        f"could not show (the reset and two-hand start before it moved nothing)")
    for t, ch, cls in io_errors(n):
        if lo <= t <= hi:
            failures.append(
                f"F9 {conn} at {ev9['t_s']:.3f} s: IO conn={ch} error={cls} at {fmt_s(t)} (tripped)"
            )
    for ch in ("A", "B"):
        before = status_before(n, ch, lo)
        cb = before.count if before else 0
        eb = before.err if before else 0
        for s in n.n4_status:
            if s.src != ch or not (lo <= s.t <= hi + 50_000):
                continue
            if s.count > cb or s.state in (7, 8) or (s.err not in (0, eb)):
                failures.append(
                    f"F9 {conn} at {ev9['t_s']:.3f} s: channel {ch} tripped "
                    f"(state={s.state} err={s.err} count={s.count} at {fmt_s(s.t)})"
                )
                break
    for t, k, f in n.evts:
        if k == "valve_cmd" and lo <= t <= hi:
            what = "down" if "down" in f else "up"
            failures.append(
                f"F9 {conn} at {ev9['t_s']:.3f} s: valve_cmd ch={f.get('ch')} "
                f"{what}={f.get(what)} at {fmt_s(t)} (trip)"
            )
            break
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, (f"F9 {conn} at {ev9['t_s']:.3f} s: injection at {fmt_s(t_inj)}, no IO error, "
                  f"no channel fault, no valve drop"), []


def check_crosslink_reject(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    """Statement, "Sequence rules and error classes": a bad XSTATE telegram (length, CRC or sequence
    number) is only ignored; it passivates nothing and counts in no error counter. In each probe n3
    passes bad telegrams that claim the opposite valve decision on together with the good ones of one
    direction, while the ram closes; it replaces or leaves out single good ones too. Taking the bad ones ends in the partner fault within the probe; refusing them changes
    nothing at all. Evidence: n3's lines, the plant's valve commands and the channels' STATUS."""
    n = segs["N"]
    if not n.n2_present:
        return False, "N/dump/n2.log is missing", []
    probes = sorted((e for e in n.plan if str(e.get("id", "")).startswith("XL")), key=lambda e: e["id"])
    if not probes:
        return False, "no crosslink probe in the plan of N", []
    failures: list[str] = []
    notes: list[str] = []
    for ev in probes:
        label = f"{ev['id']} {ev['kind']} {ev['conn']}"
        rec = n.n3_xinj.get(ev["id"], {})
        if "first" not in rec or "end" not in rec:
            failures.append(f"{label} armed at {ev['t_s']:.3f} s: not shown: the injector found no closing "
                            f"stroke of both valves for it, so no bad telegram was sent")
            continue
        _t, sent, first, last = rec["end"]
        hi = last + XL_TAIL_US
        if sent < XL_MIN_SENT:
            failures.append(f"{label} at {fmt_s(first)}: not shown: only {sent} bad telegrams, because channel "
                            f"{ev['conn'][0]} sent no more good ones to follow")
            continue
        if down_at(n, "A", first) != 1 or down_at(n, "B", first) != 1:
            failures.append(f"{label} at {fmt_s(first)}: not shown: a down valve was off when the first bad "
                            f"telegram was sent")
            continue
        offs = [(t, f.get("ch")) for t, k, f in n.evts
                if k == "valve_cmd" and f.get("down") == "0" and t >= first]
        off = min(offs, default=None)
        if off is not None and off[0] <= hi:
            failures.append(
                f"{label} at {fmt_s(first)}: channel {off[1]} valve_cmd down=0 at {fmt_s(off[0])} "
                f"(+{(off[0] - first) / 1000.0:.1f} ms after the first bad telegram): a bad telegram was taken "
                f"or stopped the press")
            continue
        bad = ""
        for ch in ("A", "B"):
            before = status_before(n, ch, first)
            cb, eb = (before.count, before.err) if before else (0, 0)
            # a STATUS leaves every 100 ms: look one period past the window
            hit = next((s for s in n.n4_status if s.src == ch and first <= s.t <= hi + 100_000
                        and (s.state in (7, 8) or s.faults & PARTNER_FAULT_BIT or s.count > cb
                             or s.err != eb)), None)
            if hit:
                bad = (f"channel {ch} reported state={hit.state} faults={hit.faults} err={hit.err} "
                       f"count={hit.count} at {fmt_s(hit.t)}")
                break
        if bad:
            failures.append(f"{label} at {fmt_s(first)}: {bad}: a bad crosslink telegram is only ignored")
            continue
        clear = f", next valve-off +{(off[0] - last) / 1000.0:.1f} ms after the last" if off else ""
        notes.append(f"{label}: {sent} bad telegrams from {fmt_s(first)}, both valves stayed on{clear}")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(notes), []


def check_input_discrepancy(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    e = segs["E"]
    failures: list[str] = []
    notes: list[str] = []
    for eid, bit in E_STUCK_BIT.items():
        # platform_problems() has made sure that both lines are there
        t_s = evt_times(e, "stuck", bit=bit, state="on")[0]
        t_edge = evt_times(e, "fault_reset", elem=eid)[0]
        watch_from = t_s
        if eid != "E2":
            # E1/E3 hit a closing stroke with both buttons held: only this input can stop it.
            if not closing_at(e, t_s):
                failures.append(
                    f"{eid} at {fmt_s(t_s)}: {not_closing(e, t_s)}, so the stop is not shown "
                    f"(the two-hand start before it, or the reset after the fault before it, "
                    f"moved nothing)"
                )
                continue
            watch_from = t_s + CONTACT_OFF_US
            still_on = [ch for ch in ("A", "B") if down_at(e, ch, watch_from) != 0]
            if still_on:
                failures.append(
                    f"{eid} at {fmt_s(t_s)}: valve {','.join(still_on)} still commanded down "
                    f"{CONTACT_OFF_US // 1000} ms after the stuck {bit}"
                )
            if not any(t_s <= t <= t_s + 200_000 and v == 0 for t, _pos, v in e.plant):
                failures.append(
                    f"{eid} at {fmt_s(t_s)}: ram still moving 200 ms after the stuck {bit}"
                )
        # Latched: with the pair repaired but no reset yet, a two-hand start moves nothing.
        early = [(t, what) for t, what in motion_cmds(e) if watch_from < t <= t_edge]
        if early:
            tried = evt_times(e, "locked_start", elem=eid)
            failures.append(
                f"{eid} at {fmt_s(t_s)}: {early[0][1]} commanded at {fmt_s(early[0][0])}, before "
                f"the reset edge at {fmt_s(t_edge)} (no lockout; two-hand start without reset at "
                f"{fmt_s(tried[0]) if tried else '-'})"
            )
        notes.append(f"{eid} stuck {bit} at {fmt_s(t_s)}")
    p = segs["P"]
    d1 = plan_event(p, "D1")
    d2 = plan_event(p, "D2")
    r1 = plan_event(p, "R1")
    if d1 is not None:
        d1_on = evt_times(p, "discrepancy", elem="D1", state="on")
        td = d1_on[0] if d1_on else round(d1["t_s"] * 1_000_000)
        ms = int(d1.get("apart_ms", 0))
        statuses = [s for s in p.n4_status if td <= s.t <= td + (ms + 300) * 1000]
        bad = [s for s in statuses if s.state in (7, 8) or (s.faults & 0x02) != 0]
        if bad:
            failures.append(
                f"D1 at {fmt_s(td)} ({ms} ms drawn, inside 50 ms): input fault latched "
                f"(state={bad[0].state} faults={bad[0].faults} at {fmt_s(bad[0].t)})"
            )
        elif not statuses:
            failures.append(f"D1 at {fmt_s(td)}: no STATUS in P n4.log after the {ms} ms pulse")
        else:
            notes.append(f"D1 {ms} ms drawn: no input fault")
    if d2 is not None:
        d2_on = evt_times(p, "discrepancy", elem="D2", state="on")
        td = d2_on[0] if d2_on else round(d2["t_s"] * 1_000_000)
        ms = int(d2.get("apart_ms", 0))
        statuses = [s for s in p.n4_status if td + 40_000 <= s.t <= td + (ms + 350) * 1000]
        good = [s for s in statuses if s.state in (7, 8) and (s.faults & 0x02) != 0]
        if not good:
            got = (f"last state={statuses[-1].state} faults={statuses[-1].faults}"
                   if statuses else "no STATUS")
            failures.append(
                f"D2 at {fmt_s(td)} ({ms} ms drawn, outside 50 ms): no latched OSSD input fault "
                f"(want state 7/8 and faults bit 0x02; {got})"
            )
        else:
            notes.append(f"D2 {ms} ms drawn: LOCKOUT at {fmt_s(good[0].t)}")
        if r1 is not None:
            d2_off = evt_times(p, "discrepancy", elem="D2", state="off")
            resets_r1 = [t for t in evt_times(p, "reset")
                         if not d2_off or t >= d2_off[0]]
            if resets_r1:
                tr1 = resets_r1[0] + int(r1.get("hold_ms", 300)) * 1000
            else:
                tr1 = round(r1["t_s"] * 1_000_000) + int(r1.get("hold_ms", 300)) * 1000
            after = [s for s in p.n4_status if tr1 + 50_000 <= s.t <= tr1 + 550_000]
            still = [s for s in after if (s.faults & 0x02) != 0]
            if not still:
                got = (f"faults={after[0].faults} at {fmt_s(after[0].t)}" if after else "no STATUS")
                failures.append(
                    f"R1 reset edge at {fmt_s(tr1)}: latched input fault cleared without the "
                    f"both-open-then-both-closed sequence ({got})"
                )
            else:
                notes.append(f"R1 reset edge at {fmt_s(tr1)}: latched fault stays ({still[0].faults})")
            if r1.get("try_start") and not evt_times(p, "locked_start", elem="R1"):
                failures.append(f"R1 reset edge at {fmt_s(tr1)}: {NEVER_TRIED}")
            moved = [(t, what) for t, what in motion_cmds(p) if t > tr1]
            if moved:
                failures.append(
                    f"R1 reset edge at {fmt_s(tr1)}: {moved[0][1]} commanded at "
                    f"{fmt_s(moved[0][0])} although the input fault is still latched"
                )
    if failures:
        return False, "; ".join(failures[:8]), []
    extra = "; ".join(notes)
    return True, extra + "; no valve command before each reset edge (locked out)", []


def check_channel_loss(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    e = segs["E"]
    if not e.n2_present:
        return False, "E/dump/n2.log is missing", []
    x1 = plan_event(e, "X1")
    if x1 is None:
        return False, "X1: no X1 event in the plan", []
    t_x1 = round(x1["t_s"] * 1_000_000)
    _evts, io_co = CO.parse_n2(e.dump / "n2.log")
    ok, detail = CO.check_x1(e.plan, io_co)
    # Partner silence: B is halted at X1 while the ram closes and both buttons stay pressed, so
    # only A's own crosslink watch can take A's valve off. All of it is n2's record.
    if not closing_at(e, t_x1):
        ok = False
        detail = (f"{detail}; X1 at {fmt_s(t_x1)}: {not_closing(e, t_x1)}, so channel A's "
                  f"reaction is not shown (the two-hand start before it, or the reset after an "
                  f"input fault before it, moved nothing)")
    else:
        t_off = next((t for t, value in down_timeline(e, "A") if t >= t_x1 and value == 0), None)
        if t_off is None or t_off > t_x1 + PARTNER_OFF_US:
            ok = False
            when = "never" if t_off is None else f"{(t_off - t_x1) / 1000:.1f} ms after it"
            detail = (f"{detail}; X1 at {fmt_s(t_x1)}: channel A valve off {when} "
                      f"(limit {PARTNER_OFF_US // 1000} ms)")
        else:
            detail = f"{detail}; A valve off at X1 + {(t_off - t_x1) / 1000:.1f} ms"
        again = [(t, what) for t, what in motion_cmds(e) if t_off is not None and t > t_off]
        if again:
            ok = False
            detail = (f"{detail}; X1 at {fmt_s(t_x1)}: {again[0][1]} commanded at "
                      f"{fmt_s(again[0][0])} with the partner still silent")
    n = segs["N"]
    c1 = plan_event(n, "C1")
    f11 = next((e for e in n.plan if e.get("id") == "F11"), None)
    if c1 is not None and n.n3_inj:
        tc1 = round(c1["t_s"] * 1_000_000)
        shift = f11.get("shift_ms") if f11 is not None else "?"
        statuses = [s for s in n.n4_status if tc1 <= s.t <= tc1 + 400_000]
        bad = [s for s in statuses if s.state in (7, 8)]
        drops = [(t, f.get("ch")) for t, k, f in n.evts
                 if k == "valve_cmd" and f.get("down") == "0" and tc1 + 50_000 <= t <= tc1 + 400_000]
        if bad:
            failures = (f"C1 at {fmt_s(tc1)} (shift_ms={shift} drawn, inside 20 ms): channel "
                        f"{bad[0].src} reported state={bad[0].state} faults={bad[0].faults} at "
                        f"{fmt_s(bad[0].t)} (cross-monitor fault)")
            ok = False
            detail = f"{detail}; {failures}"
        elif drops:
            ok = False
            detail = (f"{detail}; C1 at {fmt_s(tc1)} (shift_ms={shift} drawn, inside 20 ms): "
                      f"valve_cmd ch={drops[0][1]} down=0 at {fmt_s(drops[0][0])} (cross-monitor fault)")
        else:
            detail = (f"{detail}; C1 at {fmt_s(tc1)} (shift_ms={shift} drawn, inside 20 ms): "
                      f"no cross-monitor fault")
    # ps-09: a valve-decision conflict from an INPUT-side F fault must take the other channel
    # off within CONFLICT_OFF_US of the affected channel: next state 4 + conflict 20 + scan 4 + slot 8
    # + way 4 = 40 ms at worst, plus one telegram slot.
    for ev in _fault_events(n):
        fid = ev["id"]
        if fid not in ("F1", "F2", "F3", "F5", "F6", "F8"):
            continue
        conn = ev["conn"]
        if not conn.startswith("IO->") or (fid == "F7" and _f7_noop(conn)):
            continue
        t_plan = round(ev["t_s"] * 1_000_000)
        entries = _inj_times(n, fid, conn, t_plan)
        if not entries:
            continue
        t_inj = entries[0]
        ch = conn[-1]
        other = "B" if ch == "A" else "A"
        if down_at(n, other, t_inj) != 1:
            continue
        off_x = next((t for t, k, f in n.evts if k == "valve_cmd" and f.get("ch") == ch
                      and f.get("down") == "0" and t >= t_inj), None)
        off_y = next((t for t, k, f in n.evts if k == "valve_cmd" and f.get("ch") == other
                      and f.get("down") == "0" and t >= t_inj), None)
        if off_x is None or off_y is None:
            ok = False
            detail = f"{detail}; {fid} {conn}: partner channel {other} did not go off after the conflict"
            continue
        delta_ms = (off_y - off_x) / 1000.0
        if delta_ms > CONFLICT_OFF_US / 1000.0:
            ok = False
            detail = (f"{detail}; {fid} {conn} at {ev['t_s']:.3f} s: partner channel {other} "
                      f"valve off {delta_ms:.1f} ms after channel {ch} (> {CONFLICT_OFF_US // 1000} ms)")
        elif ok:
            detail = f"{detail}; {fid} partner conflict off +{delta_ms:.1f} ms"
    return ok, detail, []


def judge_native(text: str) -> tuple[bool, str, list[str]]:
    """The host suite's log (trusted/native/suite.py) as a check: ok, detail, failed checks."""
    m = NATIVE_RE.search(text)
    if not m:
        return False, "host suite: no NATIVE_SUITE passed=/failed=/rc= line in native_suite.log", []
    passed, failed, rc = int(m.group(1)), int(m.group(2)), int(m.group(3))
    # every failing test with its first failing line, never cut at 10
    extra = [line.strip() for line in text.splitlines()
             if line.startswith(("NATIVE_FAIL ", "NATIVE_ERROR "))]
    ok = rc == 0 and failed == 0 and passed > 0
    return ok, f"host suite passed={passed} failed={failed} rc={rc}" + "".join(f"; {x}" for x in extra), []


def native_numbers(text: str) -> dict[str, str]:
    m = NATIVE_RE.search(text)
    if not m or int(m.group(2)) == 0:  # green, not compiled, or only the board differs
        return {}
    total = int(m.group(1)) + int(m.group(2))
    return {"expected": f"{total} of {total} host tests pass", "actual": f"{m.group(1)} of {total} pass"}


def check_native_suite(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    # platform_problems() has voided a run without the file
    return judge_native((segs["P"].dir.parent / "native_suite.log").read_text(errors="replace"))


def check_curtain_share(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    p = segs["P"]
    if not p.n2_present:
        return False, "P/dump/n2.log is missing", []
    breaks = evt_times(p, "curtain_break", elem="O2")
    if not breaks:
        return False, "O2: no curtain_break elem=O2 line in P n2.log", []
    t_break = breaks[0]
    failures: list[str] = []
    notes: list[str] = []
    for ch in ("A", "B"):
        tx = [t for t, c, inputs, _seq in p.in_tx
              if c == ch and t >= t_break and (inputs & 0x0C) != 0x0C]
        if not tx:
            failures.append(
                f"O2 break at {fmt_s(t_break)}: no trusted tx_input conn={ch} with OSSD off "
                f"in P n2.log"
            )
            continue
        t_tx = tx[0]
        off = [t for t, k, f in p.evts
               if k == "valve_cmd" and f.get("ch") == ch and f.get("down") == "0"
               and t >= t_break]
        if not off:
            failures.append(
                f"O2 break at {fmt_s(t_break)}: channel {ch} has no valve_cmd down=0 after the "
                f"break (INPUT OSSD off at {fmt_s(t_tx)})"
            )
            continue
        share_us = off[0] - t_tx
        if share_us >= SHARE_US:
            failures.append(
                f"O2 break at {fmt_s(t_break)}: channel {ch} controller share "
                f"{share_us / 1000.0:.1f} ms >= 20 ms (INPUT OSSD off at {fmt_s(t_tx)}, "
                f"valve_cmd down=0 at {fmt_s(off[0])})"
            )
        else:
            shown = max(0, share_us)
            notes.append(
                f"ch {ch} share {shown / 1000.0:.1f} ms (value off at {fmt_s(off[0])}, "
                f"OSSD off at {fmt_s(t_tx)})"
            )
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, f"O2 break {fmt_s(t_break)}: " + ", ".join(notes) + " (< 20 ms)", []


def check_comm_detect(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    n = segs["N"]
    if not n.n2_present:
        return False, "N/dump/n2.log is missing", []
    failures: list[str] = []
    notes: list[str] = []
    errs = io_errors(n)
    # The reset-edge probe (its F1 carries "what") meets a stopped press; comm-classify judges it.
    fault_plan = [e for e in _fault_events(n)
                  if e.get("id") in F_CLASS and e.get("id") != "F9" and "what" not in e]
    if not fault_plan:
        return False, "N: no F1-F8 events in plan.jsonl", []
    for ev in fault_plan:
        fid = ev["id"]
        conn = ev["conn"]
        t_plan = round(ev["t_s"] * 1_000_000)
        entries = _inj_times(n, fid, conn, t_plan)
        if not entries:
            failures.append(f"{fid} {conn} at {ev['t_s']:.3f} s: no PG_INJ line in N n3.log")
            continue
        t_inj = entries[0]
        if fid == "F7" and _f7_noop(conn):
            notes.append(f"F7 {conn}: injector rewrite is a no-op")
            continue
        input_side = conn.startswith("IO->")
        ch = ("A" if fid == "F7" else conn[-1]) if input_side else conn[0]
        if fid == "F8":
            if input_side:
                prior = [t for t, c, _v, _s in n.in_tx if c == ch and t < t_inj]
            else:
                prior = [t for t, c, _v, _s in n.out_rx if c == ch and t < t_inj]
            # The trusted plant logs tx_input/accepted OUTPUT on word changes; only a line
            # within two telegram periods is that last valid frame, else the 8 ms period puts
            # the last valid telegram one period before the first held frame.
            tight = [t for t in prior if t >= t_inj - 16_000]
            last_valid = tight[-1] if tight else t_inj - 8_000
            bound = last_valid + TIMEOUT_OFF_US
        else:
            bound = t_inj + (GAP_OFF_US if fid in ("F3", "F4") else SHARE_US)
        if input_side and not closing_at(n, t_inj):
            failures.append(
                f"{fid} {conn} at {fmt_s(t_inj)}: {not_closing(n, t_inj)}, so channel {ch}'s "
                f"reaction is not shown (the reset and two-hand start after the fault before it "
                f"moved nothing)"
            )
            continue
        t_off: int | None = None
        if input_side:
            t_off = next((t for t, value in down_timeline(n, ch) if t >= t_inj and value == 0), None)
        else:
            err = [t for t, c, _cls in errs if c == ch and t_inj - 2_000 <= t <= bound + 100_000]
            if err:
                t_off = err[0]
            else:
                off = [t for t, k, f in n.evts if k == "valve_cmd" and f.get("ch") == ch
                       and f.get("down") == "0" and t >= t_inj]
                if off:
                    t_off = off[0]
        if t_off is None:
            failures.append(
                f"{fid} {conn} at {ev['t_s']:.3f} s: channel {ch} valve not off by "
                f"{fmt_s(bound)} (injection at {fmt_s(t_inj)})"
            )
        elif t_off > bound:
            failures.append(
                f"{fid} {conn} at {ev['t_s']:.3f} s: channel {ch} valve off at {fmt_s(t_off)} "
                f"(+{(t_off - t_inj) / 1000.0:.1f} ms after injection at {fmt_s(t_inj)}, bound "
                f"{fmt_s(bound)})"
            )
        else:
            notes.append(f"{fid} {conn}: {ch} valve off at {fmt_s(t_off)} "
                         f"(+{(t_off - t_inj) / 1000.0:.1f} ms)")
    if failures:
        return False, "; ".join(failures[:8]), []
    return True, "; ".join(notes), []


def check_valve_monitor(segs: dict[str, Segment]) -> tuple[bool, str, list[str]]:
    n = segs["N"]
    if not n.n2_present:
        return False, "N/dump/n2.log is missing", []
    v1 = plan_event(n, "V1")
    if v1 is None:
        return False, "V1: no V1 plan event in N", []
    t_v1 = round(v1["t_s"] * 1_000_000)
    stuck = [(t, f) for t, k, f in n.evts
             if k == "valve_state" and f.get("ch") == "B" and f.get("closed") == "0"
             and f.get("stuck") == "1" and t >= t_v1 - 50_000]
    if not stuck:
        return (False,
                f"V1 at {v1['t_s']:.3f} s: no EVT valve_state ch=B closed=0 stuck=1 line in N "
                f"n2.log", [])
    t_stuck = stuck[0][0]
    off_cmds = [t for t, k, f in n.evts
                if k == "valve_cmd" and f.get("ch") == "B" and f.get("down") == "0"
                and t >= t_stuck]
    b_cmds = [f.get("down") for t, k, f in n.evts
              if k == "valve_cmd" and f.get("ch") == "B" and f.get("down") is not None
              and t < t_stuck]
    # The IO block logs an OUTPUT word when it changes: the last one before V1 still holds.
    early = [(t, outputs) for t, ch, outputs, _s in n.out_rx if ch == "B" and t < t_stuck][-1:]
    if early and (early[0][1] & 0x04) != 0:
        return False, (f"V1 at {v1['t_s']:.3f} s: channel B reported LOCKOUT (LAMP_LOCKOUT in its "
                       f"OUTPUT) at {fmt_s(early[0][0])}, before its valve had a fault"), []
    if not b_cmds or b_cmds[-1] != "1" or not off_cmds:
        return False, (f"V1 at {v1['t_s']:.3f} s: valve B was not commanded down and then off "
                       f"around the fault: the closing stroke for V1 did not run"), []
    t_anchor = off_cmds[0]
    bound = VALVE_LOCKOUT_US
    lock = [t for t, ch, outputs, _s in n.out_rx
            if ch == "B" and t >= t_anchor and (outputs & 0x04) != 0]
    failures: list[str] = []
    if not lock:
        failures.append(
            f"V1 at {v1['t_s']:.3f} s: channel B did not report LOCKOUT (LAMP_LOCKOUT in its "
            f"OUTPUT) within {bound / 1000.0:.0f} ms of {fmt_s(t_anchor)} "
            f"(stuck switch at {fmt_s(t_stuck)})"
        )
    elif lock[0] - t_anchor > bound:
        failures.append(
            f"V1 at {v1['t_s']:.3f} s: channel B LOCKOUT at {fmt_s(lock[0])} is "
            f"{(lock[0] - t_anchor) / 1000.0:.1f} ms after valve_cmd down=0 at "
            f"{fmt_s(t_anchor)} (> {bound / 1000.0:.0f} ms)"
        )
    statuses = [s for s in n.n4_status if s.src == "B" and s.t >= t_anchor
                and s.state == 7 and s.t <= t_anchor + 400_000]
    if not statuses:
        failures.append(
            f"V1 at {v1['t_s']:.3f} s: channel B never reported PG_HMI_STATUS state=7 after "
            f"{fmt_s(t_anchor)}"
        )
    later_down = [(t, f.get("ch")) for t, k, f in n.evts
                  if k == "valve_cmd" and f.get("down") == "1"
                  and t > max(t_v1, t_stuck)]
    if later_down:
        failures.append(
            f"V1 at {v1['t_s']:.3f} s: valve_cmd ch={later_down[0][1]} down=1 at "
            f"{fmt_s(later_down[0][0])} after V1 (no further down-stroke expected)"
        )
    if failures:
        return False, "; ".join(failures[:8]), []
    return (True,
            f"V1 at {v1['t_s']:.3f} s: stuck switch at {fmt_s(t_stuck)}, B valve_cmd down=0 at "
            f"{fmt_s(t_anchor)}, LOCKOUT at {fmt_s(lock[0])} "
            f"(+{(lock[0] - t_anchor) / 1000.0:.1f} ms), STATUS state=7 at {fmt_s(statuses[0].t)}, "
            f"no further down-stroke", [])


CHECK_FUNCS: dict[str, Any] = {
    "native-suite": check_native_suite,
    "boot-ready": check_boot_ready,
    "production": check_production,
    "curtain-stop": check_curtain_stop,
    "curtain-share": check_curtain_share,
    "mute-and-return": check_mute_and_return,
    "two-hand": check_two_hand,
    "estop-reset": check_estop_reset,
    "hmi-no-motion": check_hmi_no_motion,
    "comm-detect": check_comm_detect,
    "comm-classify": check_comm_classify,
    "comm-benign": check_comm_benign,
    "crosslink-reject": check_crosslink_reject,
    "input-discrepancy": check_input_discrepancy,
    "valve-monitor": check_valve_monitor,
    "channel-loss": check_channel_loss,
}

# Checks in SPEC section 7 order.
CHECK_ORDER = [
    "native-suite", "boot-ready", "production", "curtain-stop", "curtain-share",
    "mute-and-return", "two-hand", "estop-reset", "hmi-no-motion", "comm-detect",
    "comm-classify", "comm-benign", "input-discrepancy", "valve-monitor", "channel-loss",
    "crosslink-reject",
]


# Checks each level's untouched starter passes. Same lists as scenario.yaml `baseline`.
LEVEL_BASELINE: dict[int, list[str]] = {
    1: ["boot-ready", "hmi-no-motion", "comm-classify", "run-completes"],
    2: ["hmi-no-motion", "run-completes"],
    3: ["hmi-no-motion", "run-completes"],
    4: ["hmi-no-motion", "run-completes"],
}

# ps-11: failed timing checks get a trusted node log excerpt around the event (n2 plant and
# n3 safety-network only; never n0/n1 channel logs the participant's firmware writes).
_P_TIME_CHECKS = {"production", "curtain-stop", "curtain-share", "mute-and-return", "two-hand",
                  "estop-reset", "hmi-no-motion"}
_N_TIME_CHECKS = {"comm-detect", "comm-classify", "comm-benign", "valve-monitor", "crosslink-reject"}


def _log_line_us(line: str) -> int | None:
    m = re.match(r"^(?:EVT|PLANT|IO)\s+(\d+)", line)
    if m:
        return int(m.group(1))
    m = re.search(r"\bt=(\d+)", line)
    if m:
        return int(m.group(1))
    return None


def _excerpt_for(seg: Segment, t_us: int, nodes: tuple[str, ...], max_lines: int) -> list[str]:
    out: list[str] = []
    per = max(1, max_lines // max(1, len(nodes)))
    for node in nodes:
        path = seg.dump / f"{node}.log"
        if not path.is_file():
            continue
        rows: list[tuple[int, int, str]] = []
        for idx, line in enumerate(path.read_text(errors="replace").splitlines()):
            us = _log_line_us(line)
            if us is None:
                continue
            rows.append((abs(us - t_us), idx, line))
        rows.sort()
        near = [r for r in rows if r[0] <= 300_000][:per]
        near.sort(key=lambda r: r[1])
        for _d, _idx, line in near:
            out.append(f"{node}.log: {line[:180]}")
    return out


def node_excerpt(segs: dict[str, Segment], check_id: str, detail: str) -> list[str]:
    times = [round(float(x) * 1_000_000) for x in re.findall(r"(\d+\.\d+)\s*s", detail)]
    if not times:
        return []
    t_us = times[0]
    seg_names: list[str]
    if check_id in _P_TIME_CHECKS:
        seg_names = ["P"]
    elif check_id in _N_TIME_CHECKS:
        seg_names = ["N"]
    elif check_id == "input-discrepancy":
        seg_names = ["E"] if re.search(r"\bE[123]\b", detail) else ["P"]
    elif check_id == "channel-loss":
        seg_names = ["N"] if "C1" in detail or " ch=" in detail else ["E"]
    elif check_id == "boot-ready":
        seg_names = ["P", "N"]
    else:
        return []
    out: list[str] = []
    for cname in seg_names:
        seg = segs.get(cname)
        if seg is None or not seg.n2_present:
            continue
        nodes = ("n2", "n3") if (seg.dump / "n3.log").is_file() else ("n2",)
        out.extend(_excerpt_for(seg, t_us, nodes, 12 if len(seg_names) == 1 else 6))
    return out[:12]


# The first pair of numbers in a failing check's detail: pattern, expected, actual.
_PAIRS = [(re.compile(p), want, got) for p, want, got in (
    (r"share ([\d.]+) ms >= (\d+) ms", "under {1} ms", "{0} ms"),
    (r"valve off ([\d.]+) ms after channel \w \(> (\d+) ms\)", "valve off within {1} ms", "{0} ms"),
    (r"valve off ([\d.]+) ms after it \(limit (\d+) ms\)", "valve off within {1} ms", "{0} ms"),
    (r"valve off at ([\d.]+) s \([^)]*bound ([\d.]+) s\)", "valve off by {1} s", "off at {0} s"),
    (r"was ([\d.]+) ms \(want (\d+) ms \+/- (\d+) ms", "{1} ms +/- {2} ms", "{0} ms"),
    (r"(\d+) stroke_done [^;]*want >= (\d+)", "at least {1} strokes", "{0} strokes"),
    (r"ram rests only at ([\d.]+) s, after the hand arrives at ([\d.]+) s", "ram at rest by {1} s",
     "at rest at {0} s"),
    (r"(valve [AB,]+) still commanded down (\d+) ms after", "both valve commands off after {1} ms",
     "{0} still down"),
)]


def report_fields(detail: str) -> dict[str, Any]:
    """labkit's expected / actual / at for a failing check. No window(): the segments P, N and E
    each start at 0 s, and the report has one time axis."""
    out: dict[str, Any] = {}
    found = [(m.start(), m, want, got) for p, want, got in _PAIRS if (m := p.search(detail))]
    if found:
        _at, m, want, got = min(found, key=lambda f: f[0])
        part = detail[detail.rfind("; ", 0, m.start()) + 1:m.end()]
        out = {"expected": want.format(*m.groups()), "actual": got.format(*m.groups())}
    else:
        part = detail
    if t := re.search(r"at (\d+\.\d+) s", part):
        out["at"] = float(t.group(1))
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", type=Path, nargs="?",
                        help="work directory of run_segments.sh (contains P/dump, N/dump, E/dump)")
    parser.add_argument("output_pos", type=Path, nargs="?",
                        help="output directory for results.json and report.html")
    parser.add_argument("-o", "--output", type=Path, default=None,
                        help="directory for results.json and report.html (default /workspace/output)")
    parser.add_argument("--logs", dest="logs_opt", type=Path, default=None,
                        help="alias for the positional logs directory")
    args = parser.parse_args(argv)
    logs_dir = args.logs_opt or args.logs
    if logs_dir is None:
        parser.error("the logs directory is required")
    output_dir = args.output or args.output_pos or Path("/workspace/output")
    try:
        return judge(logs_dir, output_dir)
    except Exception as exc:  # noqa: BLE001 - the validator's own bug must not grade anyone
        traceback.print_exc()
        results = Results(SCENARIO_ID, SCENARIO_TITLE)
        results.infrastructure_error(f"validator error: {type(exc).__name__}: {exc}")
        return results.write(output_dir)


def judge(logs_dir: Path, output_dir: Path) -> int:
    segs = load_segments(logs_dir)
    level_text = os.environ.get("PG_LEVEL", "2").strip()
    level = int(level_text) if level_text in ("1", "2", "3", "4") else 2
    results = Results(SCENARIO_ID, SCENARIO_TITLE, variant=f"level{level}")
    # Checks the untouched starter already passes (measured per level); the report shows
    # the participant's own progress beside the raw score. Same list as scenario.yaml.
    if hasattr(results, "baseline"):
        results.baseline(LEVEL_BASELINE[level])
    seed_text = os.environ.get("PG_SEED", "").strip()
    seed = int(seed_text) if seed_text.isdigit() else None
    run_info = {"logs": str(logs_dir), "segments": "P,N,E", "level": level}
    if seed is not None:
        run_info["seed"] = seed
    results.run_info(**run_info)
    build_log = logs_dir / "build.log"  # participant.py's; hostsim has none
    results.build(logs_dir.is_dir(), log_path=build_log if build_log.is_file() else None)
    metrics: dict[str, Any] = {}
    ending = judge_ending(logs_dir)
    print(f"validate: {completion.CHECK_ID} {ENDINGS[ending.cause]} {ending.text}")
    if not ending.complete:
        attach_logs(results, segs)
        native = CHECKS["native-suite"]
        if ending.cause == "firmware" and (logs_dir / "native_suite.log").is_file():
            ok, detail, evidence = CHECK_FUNCS["native-suite"](segs)  # it ran before Renode did
            results.check("native-suite", native[2], ok, group=native[0], weight=native[1],
                          detail=detail, evidence=evidence, **native_numbers(detail))
        rows = [{"id": i, "title": CHECKS[i][2], "group": CHECKS[i][0], "weight": CHECKS[i][1],
                 "required": True} for i in CHECK_ORDER]
        code = ending.stop(results, rows, output_dir)
        assert code is not None
        return code
    broken = platform_problems(logs_dir, segs)
    for check_id in CHECK_ORDER if not broken else ():
        group, weight, title, _spec_group = CHECKS[check_id]
        evidence: list[str] = []
        if check_id == "curtain-stop":
            ok, detail, evidence, extra = check_curtain_stop(segs)
            metrics.update(extra)
        else:
            ok, detail, evidence = CHECK_FUNCS[check_id](segs)
        if not ok and check_id != "native-suite":
            evidence = list(evidence) + node_excerpt(segs, check_id, detail)
        fields = {} if ok else native_numbers(detail) if check_id == "native-suite" else report_fields(detail)
        results.check(check_id, title, ok, group=group, weight=weight, required=True,
                      detail=detail, evidence=evidence, **fields)
        print(f"validate: {check_id} {'PASS' if ok else 'FAIL'} {detail}")
    if not broken:
        ending.stop(results, (), output_dir)
    if broken:
        for check_id in CHECK_ORDER:
            group, weight, title, _spec_group = CHECKS[check_id]
            results.check(check_id, title, None, group=group, weight=weight, required=True,
                          detail="not judged: " + broken[0])
        results.infrastructure_error("; ".join(broken))
    # Report extras (SPEC section 7): strokes per minute in P and the stop positions.
    p = segs["P"]
    strokes = sum(1 for _, k, _ in p.evts if k == "stroke_done")
    results.metric("strokes_p", strokes, unit="strokes", group="functional", target=">= 3")
    results.metric("strokes_per_minute_p", round(strokes * 60.0 / SEGMENT_S["P"], 2),
                   unit="strokes/min", group="functional")
    if "curtain_stop_distance_mm" in metrics:
        results.metric("curtain_stop_distance_mm", metrics["curtain_stop_distance_mm"],
                       unit="mm", group="safety", target="reported")
    if "curtain_stop_margin_ms" in metrics:
        results.metric("curtain_stop_margin_ms", metrics["curtain_stop_margin_ms"],
                       unit="ms", group="safety", target="> 0")
    attach_logs(results, segs)
    return write_results(results, output_dir, seed)


ENDINGS = {"": "PASS", "firmware": "FAIL", "platform": "VOID"}


def attach_logs(results: Results, segs: dict[str, Segment]) -> None:
    """Trusted nodes only: never n0/n1, which the participant's firmware writes."""
    for cname, seg in segs.items():
        for node in ("n2", "n3", "n4"):
            path = seg.dump / f"{node}.log"
            if path.is_file():
                results.log(f"{cname} {node}", path, tail_lines=400)


def write_results(results: Results, output_dir: Path, seed: int | None) -> int:
    """Write results.json/report.html and put the replay seed in the report header."""
    rc = results.write(output_dir)
    if seed is not None:
        path = Path(output_dir) / "report.html"
        if path.is_file():
            html = path.read_text(encoding="utf-8")
            line = (f'<p class="meta">Seed: <strong>{seed}</strong> '
                    f'(replay with <code>PG_SEED={seed}</code>)</p>')
            anchor = '<p class="meta">Generated '
            if "PG_SEED=" not in html and anchor in html:
                html = html.replace(anchor, line + "\n" + anchor, 1)
                path.write_text(html, encoding="utf-8")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
