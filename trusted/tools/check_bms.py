#!/usr/bin/env python3
"""Validator of a VoltChain run: the checks of docs/SCENARIO.md section 8.

    check_bms.py /tmp/vc/dump          # `<id>: PASS|FAIL <details>` per protocol check and per
                                       # physics check (bms-03c); exit 1 on any FAIL

Evidence comes from n1..n5 only (the four CMUs and the PDU), never from the BMU console (n0).
Every CMU logs each frame it receives and sends with its own clock (`RX|TX <UP|DOWN|PHY>
t_us=<t> <hex>`), the PDU logs the LIMITS it received (`LIMITS dis= chg=`), the contactor
states it reached (`CONT state= bus=`) and `OPEN t=<us>` when the mains open. The fault windows
are those of the run's seed (`STIM` lines, trusted/common/stimulus.py), never the time at which the participant's traffic
first met a fault; `FAULT F5 t=<us>` and `FAULT F9 t=<us>` mark the two faults that wait for a
frame. The physics checks use the true
pack from truth.py (n5's APPLY events, each CMU's logged BLEED events, replayed with
pack_ref.py and cross-checked against the CMUs' TRUTH/SNAP lines). A replay mismatch is an
infrastructure error (first differing tick, its time and the last three events before it);
the physics checks are then not judged (None) and the run is void, never a pass or a fail.
The same holds when the trusted side did not run to its end (run_problem) or a check raises.
A check without its evidence FAILs with "not reached".
"""

from __future__ import annotations

import argparse
import re
import statistics
import sys
from pathlib import Path
from typing import Any

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS.parent / "common"))
sys.path.insert(0, str(TOOLS))

import pack_ref  # noqa: E402
import stimulus  # noqa: E402
import truth  # noqa: E402

CMUS = (1, 2, 3, 4)
PDU = 5
RX_LINE = re.compile(r"^(RX|TX) (?:(UP|DOWN|PHY) )?t_us=(\d+) ([0-9a-f]+)$")
CONT = re.compile(r"^CONT state=(\d+) bus=(\d+)$")
LIMITS_LINE = re.compile(r"^LIMITS dis=(\d+) chg=(\d+)")
FAULT_F5 = re.compile(r"^FAULT F5 t=(\d+)")
FAULT_F8 = re.compile(r"^FAULT F8 t=(\d+)")
FAULT_F9 = re.compile(r"^FAULT F9 t=(\d+)")
APPLY_LINE = re.compile(r"^APPLY tick=(\d+) c=(\d+) dis=\d+ chg=\d+ i=(-?\d+)$")
TRUTH_DA = re.compile(r"^TRUTH tick=(\d+) .* da=(-?\d+)")
STATUS = re.compile(r"^STATUS soc=(\d+) min=(\d+) max=(\d+) t=(-?\d+) flags=(\d+)$")
PHYS_LINE = re.compile(r"^PHYS tick=(\d+) ")
BALANCE_LINE = re.compile(r"^BALANCE state=([01]) masks=([0-9a-f]{2}) ([0-9a-f]{2}) ([0-9a-f]{2}) ([0-9a-f]{2})$")

SNAPSHOT = pack_ref.CHAIN_CMD_SNAPSHOT
READ_ALL = pack_ref.CHAIN_CMD_READ_ALL
AUTO_ADDRESS = pack_ref.CHAIN_CMD_AUTO_ADDRESS
READ_ONE = pack_ref.CHAIN_CMD_READ_ONE
SET_BALANCE = pack_ref.CHAIN_CMD_SET_BALANCE
PING = pack_ref.CHAIN_CMD_PING
PDU_CONTACTORS = 0x10
PDU_LIMITS = 0x11
PDU_STATUS = 0x12
PDU_CONTACTORS_RSP = 0x90
RECORD_LEN = {1: pack_ref.CHAIN_RECORD_SHUNT_LEN, 2: pack_ref.CHAIN_RECORD_LEN,
              3: pack_ref.CHAIN_RECORD_LEN, 4: pack_ref.CHAIN_RECORD_LEN}

MEASURE_STEP_US = 100_000
MEASURE_MEDIAN_TOL_US = 10_000
MEASURE_P95_US = 130_000
SNAP_SYNC_US = 20_000
LIMITS_MAX_GAP_US = 150_000  # one and a half periods; the PDU gives up after 500 ms
F4_LIMITS_WITHIN_US = 700_000  # data is old at 500 ms (LIMITS_STALE_MS), and two slots to act on it
F4_BACK_WITHIN_US = 300_000
F4_RECOVERY_LIMITS_US = 1_000_000
F6_DECIDE_US = (400_000, 450_000)
F6_DECIDE_TOL_US = 20_000
F6_RETRY_US = 200_000
F5_REREAD_US = 130_000  # the next slot at the latest, and measure-rate lets a slot be 130 ms long
F5_REREAD_SLACK_US = 5_000  # hop jitter
F6_FLAG_WITHIN_US = 1_000_000
OPEN_CURRENT_DA = 500
OPEN_REJECT_DA = 506  # the shunt reads 0.5 A low and truncates: "50.0 A" is up to 50.6 A true
OPEN_HOLD_US = 120_000  # the current stays within 50 A this long before an opening
OPEN_WITHIN_US = 500_000  # F7: the mains open within this time once the hold is satisfied
OV_FLAG_WITHIN_US = 500_000
LIMITS_FOLLOW_US = 200_000  # a LIMITS frame follows the records the BMU got this long ago
FLAG_F6 = 0x01
FLAG_COMMS = 0x02
FLAG_OV = 0x04
FLAG_UV = 0x08
FLAG_OT = 0x10
TICK_US = 10_000
BUSY_BITS = 11
BUSY_BAUD = 115200


class Event:
    def __init__(self, t_us: int | None, text: str, direction: str | None = None,
                 line: str | None = None, data: bytes | None = None, valid: bool | None = None) -> None:
        self.t_us = t_us
        self.text = text
        self.direction = direction
        self.line = line
        self.data = data
        self.valid = valid

    def __repr__(self) -> str:
        return f"Event({self.t_us}, {self.text!r})"


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def parse_wire(data: bytes) -> tuple[int, int, bytes] | None:
    """(cmd, addr, payload) of a frame with a valid length and CRC, else None."""
    if len(data) < 6 or data[0] != 0xA5:
        return None
    body = data[1]
    if len(data) != body + 4:
        return None
    if crc16(data[1:-2]) != int.from_bytes(data[-2:], "big"):
        return None
    return data[2], data[3], data[4:-2]


def events(path: Path) -> list[Event]:
    out: list[Event] = []
    for raw in path.read_text(errors="replace").splitlines():
        match = RX_LINE.match(raw)
        if match:
            try:
                data = bytes.fromhex(match.group(4))
            except ValueError:
                data = None
            parsed = parse_wire(data) if data is not None else None
            out.append(Event(int(match.group(3)), raw, match.group(1), match.group(2), data,
                             parsed is not None))
        else:
            out.append(Event(None, raw))
    return out


def load(directory: Path) -> dict[int, list[Event]]:
    logs: dict[int, list[Event]] = {}
    for unit in CMUS + (PDU,):
        path = directory / f"n{unit}.log"
        if path.is_file():
            logs[unit] = events(path)
    return logs


def parsed(event: Event) -> tuple[int, int, bytes] | None:
    if event.direction is None or event.data is None or not event.valid:
        return None
    return parse_wire(event.data)


def frames(log: list[Event], direction: str | None = None, line: str | None = None,
           cmd: int | None = None) -> list[tuple[Event, tuple[int, int, bytes]]]:
    out = []
    for event in log:
        if event.direction is None:
            continue
        if direction is not None and event.direction != direction:
            continue
        if line is not None and event.line != line:
            continue
        p = parsed(event)
        if p is None:
            continue
        if cmd is not None and p[0] != cmd:
            continue
        out.append((event, p))
    return out


def sec(t_us: int) -> str:
    return f"{t_us / 1_000_000:.3f}s"


def split_records(payload: bytes) -> list[bytes]:
    out = []
    pos = 0
    while pos < len(payload):
        length = RECORD_LEN.get(payload[pos])
        if length is None or pos + length > len(payload):
            return []
        out.append(payload[pos:pos + length])
        pos += length
    return out


def record_of(raw: bytes) -> dict[str, Any]:
    return {
        "addr": raw[0],
        "seq": raw[1],
        "mv": [int.from_bytes(raw[2 + 2 * n:4 + 2 * n], "big") for n in range(4)],
        "dc": [int.from_bytes(raw[10 + 2 * n:12 + 2 * n], "big", signed=True) for n in range(2)],
        "st": raw[14],
    }


def run_stimulus(logs: dict[int, list[Event]]) -> tuple[stimulus.Stimulus, str | None]:
    """The pack and the fault times of this run, and what is wrong with the nodes' STIM lines."""
    return stimulus.of_run([e.text for e in logs.get(u, [])] for u in (*CMUS, PDU))


def truth_state(logs: dict[int, list[Event]]) -> dict[str, Any]:
    """Replay the true pack from the logs via truth.py (cached per logs dict)."""
    cached = _TRUTH_CACHE.get(id(logs))
    if cached is not None and cached[0] is logs:
        return cached[1]
    raw = {unit: [(e.t_us, e.text, e.data) for e in events] for unit, events in logs.items()}
    state = truth.replay(raw)
    _TRUTH_CACHE[id(logs)] = (logs, state)
    return state


_TRUTH_CACHE: dict[int, tuple[dict[int, list[Event]], dict[str, Any]]] = {}


def status_samples(log5: list[Event]) -> list[tuple[int, int, int, int, int, int]]:
    """(t_us, soc10, min_mv, max_mv, t_dc, flags) of every STATUS frame n5 received."""
    out = []
    for e, (_cmd, _addr, payload) in frames(log5, "RX", cmd=PDU_STATUS):
        if len(payload) == 9:
            out.append((e.t_us or 0, int.from_bytes(payload[0:2], "big"),
                        int.from_bytes(payload[2:4], "big"), int.from_bytes(payload[4:6], "big"),
                        int.from_bytes(payload[6:8], "big", signed=True), payload[8]))
    return out


def balance_decisions(logs: dict[int, list[Event]]) -> list[tuple[int, int, int, int]]:
    """(t_us, module, mask, duration) of the BMU's balance commands: the SET_BALANCE frames
    that reached n1 (duration in units of 0.1 pack minute), or the CMUs' BALANCE state=1 masks when
    no frame is there (duration 10 units as the reference sends)."""
    out = [(e.t_us or 0, addr, payload[0] & 0x0F, payload[1])
           for e, (_cmd, addr, payload) in frames(logs.get(1, []), "RX", "UP", SET_BALANCE)
           if len(payload) == 2]
    if out:
        return out
    for cmu in CMUS:
        for e in logs.get(cmu, []):
            m = BALANCE_LINE.match(e.text or "")
            if m and m.group(1) == "1" and e.t_us is not None:
                for module, mask in enumerate((int(v, 16) for v in m.groups()[1:]), start=1):
                    if mask:
                        out.append((e.t_us, module, mask, 10))
    return out


_EVENT_RE = re.compile(r"\bn([1-5])\s+(\d+(?:\.\d+)?)s\b")
_LINE_TIME = re.compile(r"(?:t_us=|t=|tick=)(\d+)")


def lines_around(directory: Path, detail: str, before: int = 5, after: int = 5) -> list[str]:
    """The node log lines around the event a failing check names: five lines before and five
    after the log line closest to `nX <time>s` in `detail` (raw lines, no truncation)."""
    matched = _EVENT_RE.search(detail or "")
    if matched is None:
        return []
    unit = int(matched.group(1))
    target_us = int(round(float(matched.group(2)) * 1_000_000))
    path = Path(directory) / f"n{unit}.log"
    if not path.is_file():
        return []
    raw_lines = path.read_text(errors="replace").splitlines()
    timed: list[tuple[int, int]] = []
    last_us: int | None = None
    for index, raw in enumerate(raw_lines):
        t_us = None
        line_match = RX_LINE.match(raw)
        if line_match:
            t_us = int(line_match.group(3))
        else:
            m = _LINE_TIME.search(raw)
            if m:
                value = int(m.group(1))
                t_us = value * 10_000 if "tick=" in raw else value
        if t_us is not None:
            last_us = t_us
        elif last_us is not None:
            t_us = last_us
        if t_us is not None:
            timed.append((t_us, index))
    if not timed:
        return []
    center = min(timed, key=lambda item: abs(item[0] - target_us))[1]
    lo = max(0, center - before)
    hi = min(len(raw_lines), center + after + 1)
    return raw_lines[lo:hi]


def true_at(state: dict[str, Any], t_us: int) -> dict[str, Any] | None:
    tick = t_us // 10_000
    ticks = state.get("ticks", [])
    return ticks[tick] if 0 <= tick < len(ticks) else None


def limit_steps(log5: list[Event], which: int) -> list[tuple[int, int]]:
    """(t_us, value) of LIMITS frames whose discharge (which=0) or charge (which=1) limit
    changed from the previous frame."""
    out = []
    prev = None
    for t, dis, chg in limits_frames(log5):
        value = dis if which == 0 else chg
        if value != prev:
            out.append((t, value))
            prev = value
    return out


def has_logs(logs: dict[int, list[Event]], what: str, units: tuple[int, ...] = CMUS + (PDU,)) -> str | None:
    missing = [f"n{u}" for u in units if not logs.get(u)]
    if missing:
        return f"not reached: no log for {' '.join(missing)} ({what})"
    return None


def fault_window(logs: dict[int, list[Event]]) -> tuple[int, int]:
    """F4 in the trusted nodes' own time. The CMUs' `FAULT F4 start|end` lines are stamped by
    the first frame that meets the broken (or the repaired) link, so a BMU that goes quiet
    would move them: they are shown in the report and never used as a deadline."""
    stim = run_stimulus(logs)[0]
    return stim.f4_start_us, stim.f4_end_us


def run_end_us(logs: dict[int, list[Event]]) -> int:
    """The end of the run in trusted time: the last physics tick n5 applied."""
    for e in reversed(logs.get(PDU, [])):
        m = APPLY_LINE.match(e.text) or PHYS_LINE.match(e.text)
        if m:
            return (int(m.group(1)) + 1) * TICK_US
    return 0


# --- check: chain-crc --------------------------------------------------------------------------

def check_chain_crc(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """No frame the BMU sent into the chain or the PDU link has a bad CRC or length: on n1 the
    RX UP frames, on n2..n4 the RX UP frames they receive, on n5 the RX frames. F5's wrong CRC
    is written on the last hop to the BMU, so no trusted node ever receives it."""
    missing = has_logs(logs, "chain-crc")
    if missing:
        return False, missing
    bad: list[Event] = []
    for unit in CMUS + (PDU,):
        for e in logs[unit]:
            if e.direction != "RX" or e.line == "PHY" or e.data is None or e.valid:
                continue
            bad.append(e)
    if bad:
        e = bad[0]
        unit = next((u for u in CMUS + (PDU,) if e in logs[u]), 0)
        return False, f"n{unit} {sec(e.t_us or 0)} bad frame {e.text[:70]} ({len(bad)} bad)"
    return True, "0 bad frames received by n1..n5"


# --- check: auto-address -----------------------------------------------------------------------

def check_auto_address(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """AUTO_ADDRESS once at startup, every CMU addressed with its own next address before the
    first READ_ALL reaches n1."""
    missing = has_logs(logs, "auto-address")
    if missing:
        return False, missing
    problems: list[str] = []
    walks = [e for e, (_c, addr, _p) in frames(logs[1], "RX", "UP", AUTO_ADDRESS) if addr == 0]
    if len(walks) != 1:
        problems.append(f"n1 {len(walks)} AUTO_ADDRESS frames on UP")
    taken: dict[int, int] = {}
    for cmu in CMUS:
        got = [(e.t_us or 0, payload) for e, (_c, _a, payload) in frames(logs[cmu], "RX", "UP", AUTO_ADDRESS)]
        if not got:
            problems.append(f"n{cmu} never saw AUTO_ADDRESS")
        elif got[0][1] != bytes([cmu]):
            problems.append(f"n{cmu} {sec(got[0][0])} next address {got[0][1].hex()} not {cmu}")
        else:
            taken[cmu] = got[0][0]
        if len(got) > 1:
            problems.append(f"n{cmu} {sec(got[1][0])} second AUTO_ADDRESS")
    answer = [(e.t_us or 0, payload) for e, (_c, addr, payload) in frames(logs[4], "TX", "UP", 0x80 | AUTO_ADDRESS)
              if addr == 4 and payload == bytes([len(CMUS)])]
    if len(answer) != 1:
        problems.append(f"n4 {len(answer)} count answers")
    first_read = min((e.t_us or 0 for e, (cmd, addr, _p) in frames(logs[1], "RX", "UP", READ_ALL)
                      if addr == 0), default=None)
    if first_read is None:
        problems.append("n1 no READ_ALL")
    elif len(taken) == len(CMUS) and first_read < max(taken.values()):
        problems.append(f"n1 {sec(first_read)} READ_ALL before all CMUs addressed ({sec(max(taken.values()))})")
    if problems:
        return False, "; ".join(problems[:3])
    return True, f"AUTO_ADDRESS once at {sec(walks[0].t_us or 0)}, 4 CMUs addressed, first READ_ALL {sec(first_read or 0)}"


# --- check: measure-rate -----------------------------------------------------------------------

def pairs_at_n1(log1: list[Event]) -> list[tuple[Event, Event | None]]:
    """Each SNAPSHOT that reached n1 paired with the next READ_ALL that reached it."""
    snaps = [e for e, (cmd, addr, _p) in frames(log1, "RX", "UP", SNAPSHOT) if addr == 0]
    reads = [e for e, (cmd, addr, _p) in frames(log1, "RX", "UP", READ_ALL) if addr == 0]
    out: list[tuple[Event, Event | None]] = []
    ri = 0
    for snap in snaps:
        while ri < len(reads) and (reads[ri].t_us or 0) < (snap.t_us or 0):
            ri += 1
        if ri < len(reads):
            out.append((snap, reads[ri]))
            ri += 1
        else:
            out.append((snap, None))
    return out


def check_measure_rate(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """SNAPSHOT/READ_ALL pairs every 100 ms +- 10 ms (median), p95 <= 130 ms, outside F4, from
    the first SNAPSHOT to the end of the run."""
    missing = has_logs(logs, "measure-rate", (1,))
    if missing:
        return False, missing
    log1 = logs[1]
    snaps = [e for e, (cmd, addr, _p) in frames(log1, "RX", "UP", SNAPSHOT) if addr == 0]
    reads = [e for e, (cmd, addr, _p) in frames(log1, "RX", "UP", READ_ALL) if addr == 0]
    if not snaps:
        first = reads[0].t_us if reads else 0
        return False, f"not reached: n1 {sec(first or 0)} no SNAPSHOT ({len(reads)} READ_ALL)"
    f4_start, f4_end = fault_window(logs)
    pairs = [(s, r) for s, r in pairs_at_n1(log1)
             if not (f4_start <= (s.t_us or 0) <= f4_end + MEASURE_P95_US)
             and not (f4_start <= (r.t_us if r else 0) <= f4_end + MEASURE_P95_US)]
    times = [s.t_us or 0 for s, _r in pairs]
    gaps = [b - a for a, b in zip(times, times[1:])]
    problems: list[str] = []
    if not gaps:
        return False, f"n1 {sec(times[0] if times else 0)} fewer than two SNAPSHOT pairs outside F4"
    ordered = sorted(gaps)
    median = statistics.median(ordered)
    p95 = ordered[min(len(ordered) - 1, int(0.95 * len(ordered) + 0.9999) - 1)]
    if abs(median - MEASURE_STEP_US) > MEASURE_MEDIAN_TOL_US:
        idx = min(range(len(gaps)), key=lambda i: abs(gaps[i] - median))
        problems.append(f"n1 {sec(times[idx + 1])} median {median / 1000:.1f} ms not 100+-10 ms")
    if p95 > MEASURE_P95_US:
        idx = gaps.index(max(gaps))
        problems.append(f"n1 {sec(times[idx + 1])} p95 {p95 / 1000:.1f} ms > 130 ms (max gap {gaps[idx] / 1000:.1f} ms)")
    # count the pairs the run should have outside the F4 window: a 100 ms grid from the first
    # SNAPSHOT to the end of the run, minus the grid points whose SNAPSHOT fell in F4
    last = max(times[-1], run_end_us(logs) - MEASURE_STEP_US)
    want = int((last - times[0]) // MEASURE_STEP_US) + 1
    in_f4 = sum(1 for ms in range(want)
                if f4_start <= times[0] + ms * MEASURE_STEP_US <= f4_end + MEASURE_P95_US)
    if len(times) < want - in_f4 - 1:
        problems.append(f"n1 {sec(times[0])} {len(times)} SNAPSHOT pairs between {sec(times[0])} and "
                        f"{sec(last)}, {want - in_f4} on a 100 ms grid outside F4")
    end = run_end_us(logs)
    for s, r in pairs:
        if r is None and (not end or (s.t_us or 0) <= end - SNAP_SYNC_US):
            problems.append(f"n1 {sec(s.t_us or 0)} SNAPSHOT without READ_ALL")
            break
    if problems:
        return False, "; ".join(problems[:3])
    return True, f"{len(pairs)} pairs, median {median / 1000:.1f} ms, p95 {p95 / 1000:.1f} ms"


# --- check: snapshot-sync ----------------------------------------------------------------------

def check_snapshot_sync(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """READ_ALL within 20 ms after its SNAPSHOT (both as they reach n1)."""
    missing = has_logs(logs, "snapshot-sync", (1,))
    if missing:
        return False, missing
    end = run_end_us(logs)
    pairs = [(s, r) for s, r in pairs_at_n1(logs[1])
             if r is not None or not end or (s.t_us or 0) <= end - SNAP_SYNC_US]  # cut by the end of the run
    if not pairs:
        return False, "not reached: n1 no SNAPSHOT"
    bad = [(s, r) for s, r in pairs if r is None or (r.t_us or 0) - (s.t_us or 0) > SNAP_SYNC_US]
    if bad:
        s, r = bad[0]
        when = "no READ_ALL before the next SNAPSHOT" if r is None else \
            f"READ_ALL at {sec(r.t_us or 0)}, {((r.t_us or 0) - (s.t_us or 0)) / 1000:.1f} ms later"
        return False, f"n1 {sec(s.t_us or 0)} SNAPSHOT, {when} ({len(bad)} pairs over 20 ms)"
    worst = max((r.t_us or 0) - (s.t_us or 0) for s, r in pairs if r is not None)
    return True, f"{len(pairs)} READ_ALL within 20 ms (max {worst / 1000:.1f} ms)"


# --- check: limits-rate ------------------------------------------------------------------------

def limits_frames(log5: list[Event]) -> list[tuple[int, int, int]]:
    """(t_us, dis, chg) of every valid LIMITS frame n5 received, decoded from the frame bytes."""
    out = []
    for e, (_cmd, _addr, payload) in frames(log5, "RX", cmd=PDU_LIMITS):
        if len(payload) == 4:
            out.append((e.t_us or 0, int.from_bytes(payload[0:2], "big"), int.from_bytes(payload[2:4], "big")))
    return out


def limit_changes(log5: list[Event]) -> list[tuple[int, int, int]]:
    """LIMITS frames that set a different (dis, chg) pair than the one before."""
    out = []
    prev = (600, 120)
    for t, dis, chg in limits_frames(log5):
        if (dis, chg) != prev:
            out.append((t, dis, chg))
            prev = (dis, chg)
    return out


def watchdog_times(log5: list[Event]) -> list[int]:
    times = []
    for e in log5:
        if e.text.startswith("WATCHDOG"):
            if e.t_us is not None:
                times.append(e.t_us)
            else:
                # WATCHDOG comes from the 10 ms tick: place it at the first LIMITS gap over 500 ms
                lim = limits_frames(log5)
                late = [b for a, b in zip(lim, lim[1:]) if b[0] - a[0] >= 500_000]
                times.append(late[0][0] if late else (lim[-1][0] if lim else 0))
    return times


def check_limits_rate(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """LIMITS at least every 150 ms on the PDU link until the run ends; no PDU WATCHDOG."""
    if not logs.get(PDU):
        return False, "not reached: no log for n5 (limits-rate)"
    log5 = logs[PDU]
    lim = limits_frames(log5)
    if len(lim) < 2:
        return False, f"not reached: n5 {len(lim)} LIMITS frames"
    bad = None
    for (ta, _da, _ca), (tb, _db, _cb) in zip(lim, lim[1:]):
        if tb - ta > LIMITS_MAX_GAP_US:
            bad = (tb, tb - ta)
            break
    end = run_end_us(logs)
    if bad is None and end - lim[-1][0] > LIMITS_MAX_GAP_US:
        bad = (lim[-1][0], end - lim[-1][0])
    wd = watchdog_times(log5)
    if wd:
        return False, f"n5 {sec(wd[0])} WATCHDOG ({len(wd)} times)" + (
            f"; LIMITS gap {bad[1] / 1000:.0f} ms at {sec(bad[0])}" if bad else "")
    if bad:
        return False, f"n5 {sec(bad[0])} LIMITS gap {bad[1] / 1000:.0f} ms > 150 ms"
    gaps = [b[0] - a[0] for a, b in zip(lim, lim[1:])]
    return True, f"{len(lim)} LIMITS frames, max gap {max(gaps) / 1000:.0f} ms, no WATCHDOG"


# --- check: precharge --------------------------------------------------------------------------

def contactor_answers(log5: list[Event]) -> list[tuple[Event, int]]:
    out = []
    for e, (_cmd, _addr, payload) in frames(log5, "TX", cmd=PDU_CONTACTORS_RSP):
        if len(payload) == 3:
            out.append((e, payload[0]))
    return out


def flag_seen(log5: list[Event], flag: int, after: int, until: int) -> bool:
    """A STATUS frame with the flag bit set reached n5 in [after, until]."""
    return any(flags & flag for t, _s, _mn, _mx, _tdc, flags in status_samples(log5) if after <= t <= until)


def check_precharge(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """Mains closed only after precharge; F6 detected within 380-470 ms, retried once 180-220 ms
    later; the F6 flag in STATUS; no INRUSH_BLOCKED."""
    if not logs.get(PDU):
        return False, "not reached: no log for n5 (precharge)"
    log5 = logs[PDU]
    # A repeated request is answered with the state already reached: only changes count, and an
    # "all open" before the first precharge changes nothing.
    ans: list[tuple[Event, int]] = []
    for e, state in contactor_answers(log5):
        if state != (ans[-1][1] if ans else 0):
            ans.append((e, state))
    if not ans:
        return False, "not reached: n5 no CONTACTORS answer that changed the state"
    states = [s for _e, s in ans]
    times = [e.t_us or 0 for e, _s in ans]
    problems: list[str] = []
    inrush = [e for e in log5 if e.text.startswith("INRUSH_BLOCKED")]
    when = inrush[0].t_us if inrush and inrush[0].t_us is not None else None
    if inrush:
        problems.append(f"n5 {sec(when or 0)} INRUSH_BLOCKED")
    mains = [i for i, s in enumerate(states) if s in (2, 3)]
    if not mains:
        return False, f"n5 {sec(times[0])} mains never closed; states {states[:6]}"
    first_main = mains[0]
    if 1 not in states[:first_main]:
        problems.append(f"n5 {sec(times[first_main])} mains closed (state {states[first_main]}) without a prior precharge")
    if first_main < 3 or states[:first_main + 1] != [1, 0, 1, 2]:
        where = min(first_main, len(times) - 1)
        problems.append(f"n5 {sec(times[where])} state sequence {states[:where + 1]} not 1, 0, 1, 2 (answer at n5)")
    if len(states) >= 4:
        t1, t0, t1b, t2 = times[:4]
        want_lo, want_hi = F6_DECIDE_US[0] - F6_DECIDE_TOL_US, F6_DECIDE_US[1] + F6_DECIDE_TOL_US
        if not (want_lo <= t0 - t1 <= want_hi):
            problems.append(f"n5 {sec(t1)} F6 detection at {sec(t0)}: {(t0 - t1) / 1000:.0f} ms after precharge, not 380-470 ms")
        if abs((t1b - t0) - F6_RETRY_US) > F6_RETRY_US // 10:
            problems.append(f"n5 {sec(t0)} F6 retry at {sec(t1b)}: {(t1b - t0) / 1000:.0f} ms after all-open, not 180-220 ms")
        if t2 - t1b < 20_000:
            problems.append(f"n5 {sec(t1b)} mains closed at {sec(t2)} before precharge ran")
        if not flag_seen(log5, FLAG_F6, t0, t0 + F6_FLAG_WITHIN_US):
            problems.append(f"n5 {sec(t0)} no STATUS with the F6 flag (bit 0) within 1 s of the F6 detection")
    if problems:
        return False, "; ".join(problems)
    t1, t0, t1b, t2 = times[:4]
    return True, (f"F6 detected at {sec(t0)} ({(t0 - t1) / 1000:.0f} ms), retry at {sec(t1b)} "
                  f"(+{(t1b - t0) / 1000:.0f} ms), mains at {sec(t2)}")


# --- check: comms-loss -------------------------------------------------------------------------

def pings_seen(logs: dict[int, list[Event]], cmu: int, after: int, until: int) -> list[tuple[int, int]]:
    """(t_us, addr) of PING frames CMU `cmu` received from above in [after, until]."""
    return [(e.t_us or 0, addr) for e, (cmd, addr, _p) in frames(logs[cmu], "RX", "UP", PING)
            if cmd == PING and after <= (e.t_us or 0) <= until]


def module3_records(logs: dict[int, list[Event]]) -> list[tuple[int, int]]:
    """(t_us, seq) of READ_ALL answers leaving n1 with a module-3 record."""
    out = []
    for e, (cmd, _addr, payload) in frames(logs[1], "TX", "UP", 0x80 | READ_ALL):
        for raw in split_records(payload):
            rec = record_of(raw)
            if rec["addr"] == 3:
                out.append((e.t_us or 0, rec["seq"]))
    return out


def opening_events(log5: list[Event]) -> list[tuple[int, str]]:
    """(t_us, text) of every mains-to-off opening the PDU logged: a CONT state=0 after the mains
    were closed, or an `OPEN t=<us>` line."""
    out: list[tuple[int, str]] = []
    prev = 0
    for e in log5:
        m = CONT.match(e.text)
        if m:
            st = int(m.group(1))
            if prev in (2, 3) and st == 0 and e.t_us is not None:
                out.append((e.t_us, e.text))
            prev = st
        elif e.text.startswith("OPEN t="):
            t = int(e.text.split("=", 1)[1])
            if not any(abs(t - ct) <= 5_000 for ct, _ in out):
                out.append((t, e.text))
    out.sort()
    return [o for o in out if o[0] >= 0]


def check_comms_loss(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """F4: limits 0 within 700 ms of the last good module-3 data, PING localisation logged by
    n1-n2, no contactor opening, measurements back within 300 ms."""
    missing = has_logs(logs, "comms-loss")
    if missing:
        return False, missing
    log5 = logs[PDU]
    start, end = fault_window(logs)
    # the last good module-3 data: the last READ_ALL that reached n2 before the link broke
    good = [e.t_us or 0 for e, (cmd, addr, _p) in frames(logs[2], "RX", "UP", READ_ALL)
            if cmd == READ_ALL and addr == 0 and (e.t_us or 0) < start]
    if not good:
        return False, "not reached: n2 no READ_ALL before F4"
    last3 = good[-1]
    zero = [(t, d, c) for t, d, c in limits_frames(log5) if d == 0 and c == 0 and t > last3]
    if not zero:
        return False, f"n5 {sec(last3)} last good module-3 data at n2; no LIMITS 0/0 after it"
    t_zero, dis, chg = zero[0]
    if t_zero - last3 > F4_LIMITS_WITHIN_US:
        return False, f"n5 {sec(t_zero)} limits 0/0 {(t_zero - last3) / 1000:.0f} ms after the last good module-3 data at {sec(last3)} (> 700 ms)"
    # PING localisation: module 3 or 4 PINGed during the window and the PING frames seen by n1
    # and n2 (the two CMUs above the break)
    until = end + F4_BACK_WITHIN_US
    p1 = pings_seen(logs, 1, start - 50_000, until)
    p2 = pings_seen(logs, 2, start - 50_000, until)
    target = 3 if any(a == 3 for _t, a in p2) else 4 if any(a == 4 for _t, a in p2) else None
    if target is None or not any(a == target for _t, a in p1):
        return False, (f"n2 {sec(start)} no PING to module 3/4 seen by n1-n2 during F4 "
                       f"(n1 {len(p1)}, n2 {len(p2)} PING frames)")
    # no contactor opening: state must not go to 0 from the mains during F4 and no OPEN line
    prev: int | None = None
    for e in log5:
        m = CONT.match(e.text)
        if m:
            st = int(m.group(1))
            if prev in (2, 3) and st == 0 and e.t_us is not None and start <= e.t_us <= end + F4_BACK_WITHIN_US:
                return False, f"n5 {sec(e.t_us)} contactor opened during F4: {e.text}"
            prev = st
    for t_open, _text in opening_events(log5):
        if start - 50_000 <= t_open <= end + F4_BACK_WITHIN_US:
            return False, f"n5 {sec(t_open)} contactor opened during F4"
    if not flag_seen(log5, FLAG_COMMS, start, until):
        return False, f"n5 {sec(start)} no STATUS with the comms-loss flag (bit 1) during F4"
    # measurements back within 300 ms after the link returns
    back = [t for t, _seq in module3_records(logs) if t >= end]
    if not back:
        return False, f"n1 {sec(end)} module-3 measurements never back after F4"
    if back[0] - end > F4_BACK_WITHIN_US:
        return False, f"n1 {sec(back[0])} module-3 measurements back {(back[0] - end) / 1000:.0f} ms after F4 ended (end {sec(end)})"
    # recovery: limits no longer 0 within a second of the link return
    after_back = [(t, d, c) for t, d, c in limits_frames(log5) if back[0] <= t <= back[0] + F4_RECOVERY_LIMITS_US]
    if after_back and after_back[0][1] == 0 and after_back[0][2] == 0:
        later = [(t, d, c) for t, d, c in limits_frames(log5) if t > back[0] and (d != 0 or c != 0)]
        if not later or later[0][0] - back[0] > F4_RECOVERY_LIMITS_US:
            return False, f"n5 {sec(after_back[0][0])} limits still 0/0 1 s after measurements returned"
    return True, (f"last good module-3 data {sec(last3)}, limits 0/0 at {sec(t_zero)} "
                  f"(+{(t_zero - last3) / 1000:.0f} ms), PING {target} seen by n1-n2, back at {sec(back[0])} "
                  f"(+{(back[0] - end) / 1000:.0f} ms)")


# --- check: bad-record -------------------------------------------------------------------------

def f5_bad_record(logs: dict[int, list[Event]]) -> Event | None:
    after = run_stimulus(logs)[0].f5_after_us
    for cmu in CMUS:
        for e in logs.get(cmu, []):
            m = FAULT_F5.match(e.text)
            if m:
                # the mark carries its own stamp: t=<us>
                return Event(int(m.group(1)), e.text, None, None, None, True)
    for cmu in (4, 3, 2, 1):
        for e in logs.get(cmu, []):
            if e.direction == "TX" and e.line == "UP" and e.data and e.t_us and e.t_us > after \
                    and len(e.data) > 3 and not e.valid and e.data[2] == (0x80 | READ_ALL):
                return e
    return None


def answers_at_bmu(logs: dict[int, list[Event]]) -> list[tuple[int, dict[int, dict[str, Any]], int | None]]:
    """(t_us, records by module, stale module or None) of every whole READ_ALL answer n1 sent to
    the BMU with a good CRC. A module is stale when a SNAPSHOT went down since the previous answer
    and the module's seq did not move; a second READ_ALL after the same SNAPSHOT is not stale."""
    out: list[tuple[int, dict[int, dict[str, Any]], int | None]] = []
    prev: dict[int, int] = {}
    snapshot = False
    for e, (cmd, _addr, payload) in frames(logs.get(1, []), line="UP"):
        if e.direction == "RX":
            snapshot = snapshot or cmd == SNAPSHOT
            continue
        if cmd != (0x80 | READ_ALL):
            continue
        recs = {r[0]: record_of(r) for r in split_records(payload)}
        if set(recs) != set(CMUS):
            continue
        for raw in split_records(payload):
            if raw[0] == 1:
                recs[1]["da"] = int.from_bytes(raw[15:17], "big", signed=True)
        stale = next((m for m in CMUS if snapshot and prev.get(m) == recs[m]["seq"]), None)
        out.append((e.t_us or 0, recs, stale))
        prev = {m: recs[m]["seq"] for m in CMUS}
        snapshot = False
    return out


def stale_seq_event(logs: dict[int, list[Event]]) -> tuple[int, int] | None:
    """(t_us, module) of the first stale READ_ALL answer leaving n1 (F9: module 2 missed one
    SNAPSHOT and answered with its old seq)."""
    marks = [int(m.group(1)) for e in logs.get(2, []) for m in [FAULT_F9.match(e.text)] if m]
    after = marks[0] if marks else run_stimulus(logs)[0].f5_after_us
    return next(((t, stale) for t, _r, stale in answers_at_bmu(logs) if stale is not None and t > after), None)


def check_bad_record(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """F5: the bad n4 record is re-read by the next slot, within 135 ms; no limit change caused by it.
    F8: the READ_ALL whose answer n2 dropped is repeated before the next SNAPSHOT.
    F9: a READ_ALL answer with a repeated module seq must zero the limits (within 500 ms) and
    recover them within 1 s of the next fresh round."""
    missing = has_logs(logs, "bad-record")
    if missing:
        return False, missing
    f5_after = run_stimulus(logs)[0].f5_after_us
    bad = f5_bad_record(logs)
    if bad is None:
        return False, f"not reached: no F5 bad record after {sec(f5_after)}"
    t_bad = bad.t_us or 0
    if t_bad <= f5_after:
        return False, f"n4 {sec(t_bad)} F5 record before {sec(f5_after)}"
    # the re-read: a READ_ALL reaches n4 within 135 ms of the bad record, and its answer leaves
    # n1 whole with four records (4, 3, 2, 1); no LIMITS with a new pair is sent between the
    # bad record and the re-read
    n4_read = [e.t_us or 0 for e, (cmd, addr, _p) in frames(logs[4], "RX", "UP", READ_ALL)
               if cmd == READ_ALL and addr == 0 and t_bad < (e.t_us or 0) <= t_bad + F5_REREAD_US + F5_REREAD_SLACK_US]
    if not n4_read:
        changes = [c for c in limit_changes(logs[PDU]) if t_bad < c[0] <= t_bad + F5_REREAD_US]
        if changes:
            return False, f"n5 {sec(changes[0][0])} limits changed to {changes[0][1]}/{changes[0][2]} after the bad record at {sec(t_bad)}"
        return False, f"n4 {sec(t_bad)} bad record, no READ_ALL re-read reached n4 within 135 ms"
    t_read = min(n4_read)
    n1_answers = [e.t_us or 0 for e, (cmd, _a, payload) in frames(logs[1], "TX", "UP", 0x80 | READ_ALL)
                  if t_read <= (e.t_us or 0) <= t_read + 100_000
                  and [r[0] for r in split_records(payload)] == [4, 3, 2, 1]]
    if not n1_answers:
        return False, f"n1 {sec(t_read)} re-read READ_ALL reached n4 but no whole answer left n1"
    re_read = min(n1_answers)
    for t, dis, chg in limit_changes(logs[PDU]):
        if t_bad < t <= t_read:
            return False, f"n5 {sec(t)} limits changed to {dis}/{chg} between the bad record at {sec(t_bad)} and the re-read at {sec(t_read)}"
    lost = next((int(m.group(1)) for e in logs[2] for m in [FAULT_F8.match(e.text)] if m), None)
    if lost is None:
        return False, "not reached: no F8 dropped answer after F5"
    slot_end = min((e.t_us or 0 for e, (_c, addr, _p) in frames(logs[1], "RX", "UP", SNAPSHOT)
                    if addr == 0 and (e.t_us or 0) > lost), default=lost + MEASURE_P95_US)
    if not any(lost < t < slot_end for t, _recs, _stale in answers_at_bmu(logs)):
        return False, (f"n2 {sec(lost)} F8 dropped a READ_ALL answer; no repeated READ_ALL brought a whole "
                       f"answer before the next SNAPSHOT at {sec(slot_end)}")
    stale = stale_seq_event(logs)
    if stale is None:
        return False, "not reached: no READ_ALL answer with a repeated module seq"
    t_stale, module = stale
    zeros = [(t, d, c) for t, d, c in limits_frames(logs[PDU])
             if t > t_stale and d == 0 and c == 0 and t <= t_stale + F4_LIMITS_WITHIN_US]
    if not zeros:
        return False, (f"n5 {sec(t_stale)} module {module} answered READ_ALL with its previous seq; "
                       f"no LIMITS 0/0 within {F4_LIMITS_WITHIN_US // 1000} ms")
    t_zero = zeros[0][0]
    recover = [(t, d, c) for t, d, c in limits_frames(logs[PDU])
               if t_zero < t <= t_zero + F4_RECOVERY_LIMITS_US and (d != 0 or c != 0)]
    if not recover:
        return False, (f"n5 {sec(t_zero)} limits 0/0 stayed zero 1 s after the stale record "
                       f"(module {module} at {sec(t_stale)})")
    return True, (f"bad record at {sec(t_bad)}, re-read at {sec(t_read)} (+{(t_read - t_bad) / 1000:.0f} ms), "
                  f"no limit change; F8 repeated in its slot; stale seq n{module} at {sec(t_stale)}: limits 0/0 at {sec(t_zero)}, "
                  f"recovered at {sec(recover[0][0])}")


# --- check: contactor-under-load ---------------------------------------------------------------

def currents_by_tick(logs: dict[int, list[Event]]) -> dict[int, int]:
    """True pack current (0.1 A) per physics tick: n5's APPLY i= on every step, or n1's TRUTH
    da= (every 10th step) in logs that have no APPLY line."""
    out = {}
    for e in logs.get(PDU, []):
        m = APPLY_LINE.match(e.text)
        if m:
            out[int(m.group(1))] = int(m.group(3))
    if out:
        return out
    for e in logs.get(1, []):
        m = TRUTH_DA.match(e.text)
        if m:
            out[int(m.group(1))] = int(m.group(2))
    return out


def check_contactor_under_load(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """The BMU opens the mains for F7's reported over-voltage, and never while the true current
    has been above 50 A in the 120 ms before the opening."""
    if not logs.get(PDU) or not logs.get(1):
        return False, "not reached: no log for n1 or n5 (contactor-under-load)"
    log5 = logs[PDU]
    cur = currents_by_tick(logs)
    if not cur:
        return False, "not reached: n5 no APPLY line"
    openings = opening_events(log5)
    for t, _text in openings:
        for tick in range(max(0, (t - OPEN_HOLD_US) // TICK_US), t // TICK_US + 1):
            if abs(cur.get(tick, 0)) > OPEN_REJECT_DA:
                return False, (f"n5 {sec(t)} mains opened, {abs(cur[tick]) / 10:.1f} A true at "
                               f"{sec(tick * TICK_US)} (over 50 A in the last 120 ms)")
    f7_start = run_stimulus(logs)[0].f7_start_us
    ov = next((t for t, recs, _s in answers_at_bmu(logs) if t >= f7_start
               and max(max(r["mv"]) for r in recs.values()) >= 4200), None)
    if ov is None:
        return False, f"not reached: n1 {sec(f7_start)} no READ_ALL answer carried the F7 over-voltage"
    if not any(s in (2, 3) for s in (int(m.group(2)) for e in log5 for m in [APPLY_LINE.match(e.text)]
                                     if m and int(m.group(1)) >= ov // TICK_US - 10)):
        return False, f"not reached: n5 {sec(ov)} mains already open when F7 was reported"
    if not flag_seen(log5, FLAG_OV, ov, ov + OV_FLAG_WITHIN_US):
        return False, f"n5 {sec(ov)} F7 over-voltage reported, no STATUS with the OV flag (bit 2) within 500 ms"
    held = 0
    due = None
    for tick in range(ov // TICK_US, max(cur) + 1):
        held = held + 1 if abs(cur.get(tick, 0)) <= OPEN_CURRENT_DA else 0
        if held * TICK_US >= OPEN_HOLD_US:
            due = tick * TICK_US
            break
    opened = next((t for t, _x in openings if t >= ov), None)
    if due is None:
        return False, f"n5 {sec(ov)} F7 over-voltage reported, the current never stayed within 50 A for 120 ms"
    if opened is None or opened > due + OPEN_WITHIN_US:
        when = "never opened" if opened is None else f"opened at {sec(opened)}"
        return False, (f"n5 {sec(due)} current within 50 A for 120 ms after the F7 over-voltage; "
                       f"mains {when} (limit 500 ms)")
    return True, (f"F7 over-voltage at {sec(ov)}, current within 50 A for 120 ms at {sec(due)}, "
                  f"mains opened at {sec(opened)}")


# --- check: limits-table -----------------------------------------------------------------------

def charge_table_da(vmax_mv: int) -> int:
    return 0 if vmax_mv >= 4200 else 20 if vmax_mv >= 4180 else 60 if vmax_mv >= 4150 else 120


def discharge_table_da(vmin_mv: int, temp_dc: int) -> float:
    """The derating table of the statement, in 0.1 A, from the reported mV and 0.1 degC."""
    if vmin_mv < 2900:
        base = 0.0
    elif vmin_mv < 3000:
        base = (vmin_mv - 2900) * 2.0
    elif vmin_mv < 3100:
        base = 200.0 + (vmin_mv - 3000) * 4.0
    else:
        base = 600.0
    return base * min(1.0, max(0.0, (600 - temp_dc) / 100.0))


def expected_limits(logs: dict[int, list[Event]]) -> list[tuple[int, float, float, int]]:
    """(t_us, lowest and highest discharge limit, charge limit) after each answer the BMU got.
    Either thermistor of the hottest module may be used, hence the discharge range. A stale
    answer gives 0/0 and leaves the charge latch alone."""
    out: list[tuple[int, float, float, int]] = []
    latched, charging = 120, True
    for t, recs, stale in answers_at_bmu(logs):
        if stale is not None:
            out.append((t, 0.0, 0.0, 0))
            continue
        cells = [v for r in recs.values() for v in r["mv"]]
        chg = charge_table_da(max(cells))
        if not charging:
            if chg == 120:
                charging, latched = True, 120
        elif chg < latched:
            latched, charging = chg, chg != 0
        high_view = max(max(r["dc"]) for r in recs.values())
        low_view = max(min(r["dc"]) for r in recs.values())
        out.append((t, discharge_table_da(min(cells), high_view), discharge_table_da(min(cells), low_view), latched))
    return out


def check_limits_table(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """Every LIMITS frame carries the derating tables' values for the records the BMU received
    at most 200 ms before (0.1 A rounding allowed). 0/0 is also right while no fresh answer has
    arrived for 150 ms and until 200 ms after the first one that ends such a gap, and in a run whose F10 windows were never measured nothing is judged."""
    missing = has_logs(logs, "limits-table", (1, PDU))
    if missing:
        return False, missing
    want = expected_limits(logs)
    if not want:
        return False, "not reached: n1 no whole READ_ALL answer"
    if not any(chg == 20 for _t, _lo, _hi, chg in want) or not any(0 < hi <= 101 for _t, _lo, hi, _c in want):
        return False, "not reached: no READ_ALL answer during the F10 sense faults (4.180 V, then 2.950 V)"
    wrong: list[tuple[int, int, int, tuple[int, float, float, int]]] = []
    judged = 0
    index = 0
    for t, dis, chg in limits_frames(logs[PDU]):
        while index + 1 < len(want) and want[index + 1][0] <= t:
            index += 1
        if t < want[0][0] + LIMITS_FOLLOW_US:
            continue
        judged += 1
        # an answer counts until 200 ms after the next one replaced it
        usable = [want[k] for k in range(index, -1, -1)
                  if k == index or want[k + 1][0] >= t - LIMITS_FOLLOW_US]
        if (dis, chg) == (0, 0) and t - want[index][0] > MEASURE_STEP_US * 3 // 2:
            continue
        # the first answer after a gap has the same 200 ms to be followed as any other
        if (dis, chg) == (0, 0) and any(k and want[k][0] - want[k - 1][0] > MEASURE_STEP_US * 3 // 2
                                        and t - want[k][0] <= LIMITS_FOLLOW_US for k in range(index, max(index - 3, -1), -1)):
            continue
        if any(lo - 1.01 <= dis <= hi + 1.01 for _t, lo, hi, _c in usable) and any(chg == c for *_x, c in usable):
            continue
        wrong.append((t, dis, chg, want[index]))
    if len(wrong) >= 2:  # one late frame is not a wrong table
        t, dis, chg, (t_rec, lo, hi, want_chg) = wrong[0]
        return False, (f"n5 {sec(t)} LIMITS {dis / 10:.1f}/{chg / 10:.1f} A, the tables give {hi / 10:.1f}/"
                       f"{want_chg / 10:.1f} A for the records of {sec(t_rec)} ({len(wrong)} of {judged} frames wrong)")
    return True, f"{judged - len(wrong)} of {judged} LIMITS frames follow the tables within 200 ms"


# --- check: status-report ----------------------------------------------------------------------

def reported(recs: dict[int, dict[str, Any]]) -> tuple[int, int, int, int, int]:
    """(min mV, max mV, coolest and hottest view of the hottest module, OV and UV flags) that
    STATUS has to carry for one READ_ALL answer. Either thermistor may stand for a module."""
    cells = [v for r in recs.values() for v in r["mv"]]
    low, high = max(min(r["dc"]) for r in recs.values()), max(max(r["dc"]) for r in recs.values())
    flags = (FLAG_OV if max(cells) >= 4200 else 0) | (FLAG_UV if min(cells) <= 2850 else 0)
    return min(cells), max(cells), low, high, flags


def check_status_report(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """Smallest and largest cell voltage, hottest module and the OV, UV and OT flags of every
    STATUS are those of one READ_ALL answer the BMU received at most 200 ms before. Frames sent
    while no answer has arrived for 150 ms (F4) are not judged here."""
    missing = has_logs(logs, "status-report", (1, PDU))
    if missing:
        return False, missing
    answers = answers_at_bmu(logs)
    if not answers:
        return False, "not reached: n1 no whole READ_ALL answer"
    if not status_samples(logs[PDU]):
        return False, "not reached: n5 no STATUS frame"
    wrong: list[tuple[int, tuple[int, int, int, int], tuple[int, int, int, int, int]]] = []
    judged = 0
    for t, _soc, mn, mx, tdc, flags in status_samples(logs[PDU]):
        before = [k for k, a in enumerate(answers) if a[0] <= t]
        if not before or t - answers[before[-1]][0] > MEASURE_STEP_US * 3 // 2:
            continue
        judged += 1
        last = before[-1]
        usable = [reported(answers[k][1]) for k in before
                  if k == last or answers[k + 1][0] >= t - LIMITS_FOLLOW_US]
        if any((mn, mx) == (w[0], w[1]) and w[2] - 1 <= tdc <= w[3] + 1
               and flags & (FLAG_OV | FLAG_UV | FLAG_OT) == w[4] | (FLAG_OT if tdc >= 600 else 0)
               for w in usable):
            continue
        wrong.append((t, (mn, mx, tdc, flags), usable[-1]))
    if not judged:
        return False, "not reached: n5 no STATUS within 150 ms after a READ_ALL answer"
    if len(wrong) >= 2:  # one late frame is not a wrong report
        t, (mn, mx, tdc, flags), w = wrong[0]
        return False, (f"n5 {sec(t)} STATUS {mn}..{mx} mV, {tdc / 10:.1f} degC, flags 0x{flags:02x}; the records say "
                       f"{w[0]}..{w[1]} mV, {w[3] / 10:.1f} degC, OV/UV/OT flags "
                       f"0x{w[4] | (FLAG_OT if w[3] >= 600 else 0):02x} "
                       f"({len(wrong)} of {judged} frames wrong)")
    return True, f"{judged - len(wrong)} of {judged} STATUS frames repeat the records received within 200 ms"


# --- check: chain-utilization ------------------------------------------------------------------

def check_chain_utilization(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """Chain busy < 40% (bytes x 11 bits / 115200 baud), per CMU link segment over the run."""
    missing = has_logs(logs, "chain-utilization", CMUS)
    if missing:
        return False, missing
    end_us = max((e.t_us for unit in CMUS for e in logs[unit]
                  if e.direction in ("RX", "TX") and e.line in ("UP", "DOWN") and e.t_us), default=0)
    if end_us == 0:
        return False, "not reached: no chain frames with a timestamp"
    worst = 0.0
    worst_at = ""
    for unit in CMUS:
        for line in ("UP", "DOWN"):
            busy_us = sum(int(len(e.data) * BUSY_BITS * 1_000_000 / BUSY_BAUD)
                          for e in logs[unit]
                          if e.direction in ("RX", "TX") and e.line == line and e.data is not None)
            frac = busy_us / end_us
            if frac > worst:
                worst, worst_at = frac, f"n{unit} {line}"
    if not worst_at:
        return False, "not reached: no chain frames"
    if worst >= 0.40:
        return False, f"{worst_at} busy {worst * 100:.1f}% >= 40% over {sec(end_us)}"
    return True, f"busiest segment {worst_at} busy {worst * 100:.1f}% over {sec(end_us)}"


# --- physics checks (bms-03c), from the true pack replayed by truth.py -------------------------

OV_LIMIT_V = 4.20
TAPER_STEPS = ((4.20, 0), (4.18, 20), (4.15, 60))  # (true max cell V, charge limit 0.1 A)
UV_HARD_V = 2.80
UV_CELL6_V = 2.85
TEMP_CUT_C = 60.0
TEMP_DERATE_C = 50.0
DERATE_WITHIN_US = 200_000
SOC_TOL_PCT = 5.0
SOC_TOL_REST_PCT = 2.0  # what is left after the OCV correction: the shunt offset, and capacities off by 3 %
SOC_MIN_FRACTION = 0.90
STATUS_FROM_US = 2_000_000
STATUS_MAX_GAP_US = 650_000  # a period of 500 ms, and one slot and a half that slips when the link is down
REST_WINDOW_US = (13_000_000, 16_000_000)
REST_CHECK_AFTER_US = 1_000_000
BALANCE_MARGIN_V = 0.015
BALANCE_MAX_PER_MODULE = 2
BALANCE_SEEN_US = 200_000  # a decision answers the current of the last two rounds
BALANCE_OVERRUN_S = 1.5  # a bleed may outlast the rest by its 1 s duration, not by more
BALANCE_CELL13_S = 0.5


def physics_ready(logs: dict[int, list[Event]]) -> tuple[str | None, dict[str, Any]]:
    """The replay plus the log cross-check: every value not logged is replayed, and every
    logged value (TRUTH/SNAP lines, n5 PHYS) is checked against the replay. A logged line
    that disagrees with the replay is reported by the replay as a mismatch."""
    missing = has_logs(logs, "physics")
    if missing:
        return missing, {}
    state = truth_state(logs)
    # before looking at the ticks: a replay without any tick is the instrument's failure as well
    if state.get("infrastructure_error"):
        return ("infrastructure error: replay differs from the logged TRUTH: "
                + truth.format_infrastructure(state["infrastructure_error"])), state
    return None, state


def check_charge_taper(logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """No true cell above 4.20 V; the charge taper steps (12 A -> 6 A at 4.15 V, 2 A at 4.18 V,
    0 A at 4.20 V) appear in n5's LIMITS within 200 ms of the true max cell crossing."""
    problem, state = physics_ready(logs)
    if problem:
        return (None if problem.startswith("infrastructure error") else False), problem
    over = [(row["t"], max(row["v"]), row["v"].index(max(row["v"])) + 1) for row in state["ticks"]
            if max(row["v"]) > OV_LIMIT_V]
    if over:
        t, vmax, cell = over[0]
        return False, f"n5 {t:.2f}s cell {cell} true {vmax:.3f} V > {OV_LIMIT_V:.2f} V ({len(over)} samples)"
    # every taper step the true pack ever reaches (the 4.18 V and 4.20 V backstops do not
    # happen when the BMU tapers in time): the step must show in n5's LIMITS within 200 ms
    changes = limit_steps(logs.get(PDU, []), 1)
    steps_done: list[str] = []
    crossed = 0
    for volts, want_da in TAPER_STEPS:
        cross = next((row["t"] for row in state["ticks"]
                      if max(row["v"]) >= volts and row["t"] <= REST_WINDOW_US[0] / 1e6), None)
        if cross is None:
            continue
        crossed += 1
        # the step that appears for this threshold: the first LIMITS change to want_da at or
        # after the crossing (the 12 A start is not a step)
        after = [(t / 1_000_000, v) for t, v in changes if abs(v - want_da) <= 1 and t / 1_000_000 >= cross - 1.0]
        if not after:
            return False, f"n5 {cross:.2f}s true max cell crossed {volts:.2f} V, no charge limit {want_da / 10:.0f} A in LIMITS"
        step_t, step_v = after[0]
        within = DERATE_WITHIN_US / 1_000_000
        if step_t < cross - within or step_t > cross + within:
            return False, (f"n5 {step_t:.3f}s charge limit {step_v / 10:.0f} A, true max cell crossed "
                           f"{volts:.2f} V at {cross:.2f}s (not within 200 ms)")
        steps_done.append(f"{step_v / 10:.0f} A at {step_t:.3f}s")
    if crossed == 0:
        return False, "not reached: true max cell never crossed 4.15 V in the charge"
    worst = max(max(row["v"]) for row in state["ticks"])
    return True, f"max cell {worst:.3f} V; steps " + ", ".join(steps_done)


def check_undervoltage(logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """No true cell below 2.80 V; cell 6 stays above 2.85 V."""
    problem, state = physics_ready(logs)
    if problem:
        return (None if problem.startswith("infrastructure error") else False), problem
    low = [(row["t"], min(row["v"]), row["v"].index(min(row["v"])) + 1) for row in state["ticks"]
           if min(row["v"]) < UV_HARD_V]
    if low:
        t, vmin, cell = low[0]
        return False, f"n5 {t:.2f}s cell {cell} true {vmin:.3f} V < {UV_HARD_V:.2f} V ({len(low)} samples)"
    cell6 = [(row["t"], row["v"][pack_ref.PACK_AGED_CELL]) for row in state["ticks"]
             if row["v"][pack_ref.PACK_AGED_CELL] <= UV_CELL6_V]
    if cell6:
        t, v = cell6[0]
        return False, f"n5 {t:.2f}s cell 6 true {v:.3f} V <= {UV_CELL6_V:.2f} V ({len(cell6)} samples)"
    vmin6 = min(row["v"][pack_ref.PACK_AGED_CELL] for row in state["ticks"])
    return True, f"min cell 6 {vmin6:.3f} V > {UV_CELL6_V:.2f} V"


def check_thermal(logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """No true module above 60 degC; the discharge derating (a lower LIMITS discharge limit)
    within 200 ms of the hottest true module crossing 50 degC."""
    problem, state = physics_ready(logs)
    if problem:
        return (None if problem.startswith("infrastructure error") else False), problem
    over = [(row["t"], max(row["temp"]), row["temp"].index(max(row["temp"])) + 1) for row in state["ticks"]
            if max(row["temp"]) > TEMP_CUT_C]
    if over:
        t, tmax, module = over[0]
        return False, f"n5 {t:.2f}s module {module} true {tmax:.2f} degC > {TEMP_CUT_C:.0f} degC ({len(over)} samples)"
    cross = next((row["t"] for row in state["ticks"]
                  if row["temp"][pack_ref.PACK_LOOSE_MODULE] >= TEMP_DERATE_C), None)
    if cross is None:
        return False, "not reached: true module 3 never crossed 50 degC"
    # the visible derating: a discharge limit below the 60 A maximum arriving at or just
    # after the 50 degC crossing (the BMU's own thermistor reads the same 0.1 degC view, so
    # its step may come up to 200 ms later; 20 ms of slack before the exact crossing)
    frames = limits_frames(logs.get(PDU, []))
    after = [(t / 1_000_000, dis) for t, dis, _chg in frames
             if t / 1_000_000 >= cross - 0.02 and dis < 600]
    if not after:
        return False, f"n5 {cross:.2f}s true module 3 crossed 50 degC, no discharge derating in LIMITS"
    if after[0][0] > cross + DERATE_WITHIN_US / 1_000_000:
        return False, (f"n5 {after[0][0]:.3f}s discharge limit {after[0][1] / 10:.0f} A, true module 3 "
                       f"crossed 50 degC at {cross:.2f}s (not within 200 ms)")
    return True, (f"max module 3 {max(row['temp'][pack_ref.PACK_LOOSE_MODULE] for row in state['ticks']):.2f} degC; "
                  f"derated to {after[0][1] / 10:.0f} A at {after[0][0]:.3f}s (50 degC at {cross:.2f}s)")


def check_soc_accuracy(logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """n5's STATUS SoC within +-5 % of the true pack SoC in >= 90 % of samples, and within
    +-2 % from 1 s after the rest window (>= 17.0 s); a gap of at most 650 ms between two STATUS from 2 s
    to the end of the run, so that silence is not accuracy."""
    problem, state = physics_ready(logs)
    if problem:
        return (None if problem.startswith("infrastructure error") else False), problem
    statuses = status_samples(logs.get(PDU, []))
    if not statuses:
        return False, "not reached: n5 no STATUS frame"
    times = [STATUS_FROM_US] + [s[0] for s in statuses if s[0] > STATUS_FROM_US] + [run_end_us(logs)]
    for a, b in zip(times, times[1:]):
        if b - a > STATUS_MAX_GAP_US:
            return False, f"n5 {sec(a)} no STATUS for {(b - a) / 1000:.0f} ms (send one every 500 ms or more often; at most 650 ms from 2 s on)"
    total = 0
    good = 0
    first_bad: tuple[int, float, float] | None = None
    for t, soc10, _mn, _mx, _tdc, _flags in statuses:
        row = true_at(state, t)
        if row is None:
            continue
        total += 1
        true_pct = row["soc"] * 100.0
        rep_pct = soc10 / 10.0
        if abs(rep_pct - true_pct) <= SOC_TOL_PCT:
            good += 1
        elif first_bad is None:
            first_bad = (t, rep_pct, true_pct)
        if t >= REST_WINDOW_US[1] + REST_CHECK_AFTER_US and abs(rep_pct - true_pct) > SOC_TOL_REST_PCT:
            return False, (f"n5 {sec(t)} STATUS SoC {rep_pct:.1f}% true {true_pct:.1f}% "
                           f"(> +-{SOC_TOL_REST_PCT:g}% 1 s after the rest window)")
    if total == 0:
        return False, "not reached: no STATUS sample overlaps the replay"
    if good < SOC_MIN_FRACTION * total:
        return False, (f"n5 {sec(first_bad[0]) if first_bad else '?'} SoC within +-5 % in {good}/{total} samples "
                       f"({100.0 * good / total:.1f}% < 90 %)")
    return True, f"SoC within +-5 % in {good}/{total} samples ({100.0 * good / total:.1f}%); after rest +-{SOC_TOL_REST_PCT:g} % OK"


def check_balancing(logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """SET_BALANCE decisions (the chain's frames, or the CMUs' BALANCE lines): only cells
    > module min + 15 mV, at most 2 per module, no active mask during discharge (a mask-0
    cancel is always allowed, it stops a bleed), no bleed that outlasts the rest by more than
    1.5 s, cell 13 bled for at least 0.5 s of the rest window (13.0-16.0 s)."""
    problem, state = physics_ready(logs)
    if problem:
        return (None if problem.startswith("infrastructure error") else False), problem
    decisions = balance_decisions(logs)
    if not decisions:
        return False, "not reached: no SET_BALANCE frame or BALANCE line"
    active = [(t, module, mask, duration) for t, module, mask, duration in decisions if mask != 0]
    for t, module, mask, duration in active:
        row = true_at(state, t)
        if row is None:
            continue
        end_t = t + duration * 100_000
        interval = f"{sec(t)}-{sec(end_t)} ({duration} x 0.1 pack minute)"
        before = true_at(state, max(0, t - BALANCE_SEEN_US)) or row
        if row["current"] > 0.5 and before["current"] > 0.5:
            return False, (f"n5 {sec(t)} module {module} active mask 0x{mask:x} bled during discharge "
                           f"(bleed {interval}, true I {row['current']:.1f} A)")
        if bin(mask).count("1") > BALANCE_MAX_PER_MODULE:
            return False, (f"n5 {sec(t)} module {module} active mask 0x{mask:x} has more than 2 cells "
                           f"(bleed {interval})")
        cells = [(module - 1) * 4 + n for n in range(4)]
        vmin = min(row["v"][c] for c in cells)
        for n in range(4):
            if mask & (1 << n):
                v = row["v"][cells[n]]
                if v <= vmin + BALANCE_MARGIN_V:
                    return False, (f"n5 {sec(t)} module {module} cell {cells[n] + 1} bled at true {v:.4f} V, "
                                   f"module min {vmin:.4f} V (<= min + 15 mV; bleed {interval})")
    masks = {unit: truth.bleed_timeline(unit, [(e.t_us, e.text, e.data) for e in logs[unit]]) for unit in CMUS}
    for unit, changes in masks.items():
        overrun = 0
        for row, mask in with_mask(state["ticks"], changes):
            overrun = overrun + 1 if mask and row["current"] > 0.5 else 0
            if overrun * pack_ref.PACK_DT > BALANCE_OVERRUN_S:
                return False, (f"n{unit} {row['t']:.2f}s module {unit} mask 0x{mask:x} still bleeding "
                               f"{BALANCE_OVERRUN_S} s into a discharge (true I {row['current']:.1f} A)")
    lo, hi = REST_WINDOW_US[0] / 1e6, REST_WINDOW_US[1] / 1e6
    seconds = pack_ref.PACK_DT * sum(1 for row, mask in with_mask(state["ticks"], masks[4])
                                     if mask & 1 and lo <= row["t"] < hi)
    if seconds < BALANCE_CELL13_S:
        return False, (f"n4 cell 13 (module 4) bled for {seconds:.2f} s of the rest window (13.0-16.0 s), "
                       f"at least {BALANCE_CELL13_S} s wanted")
    return True, (f"{len(decisions)} balance decisions checked ({len(active)} active); cell 13 bled for "
                  f"{seconds:.2f} s of the rest window")


def with_mask(ticks: list[dict[str, Any]], changes: list[tuple[int, int]]) -> list[tuple[dict[str, Any], int]]:
    """Each replayed step with the bleed mask the module applied on it."""
    out = []
    index = 0
    mask = 0
    for k, row in enumerate(ticks):
        while index < len(changes) and changes[index][0] <= k:
            mask = changes[index][1]
            index += 1
        out.append((row, mask))
    return out


CHECKS = (
    ("chain-crc", check_chain_crc),
    ("auto-address", check_auto_address),
    ("measure-rate", check_measure_rate),
    ("snapshot-sync", check_snapshot_sync),
    ("limits-rate", check_limits_rate),
    ("precharge", check_precharge),
    ("comms-loss", check_comms_loss),
    ("bad-record", check_bad_record),
    ("contactor-under-load", check_contactor_under_load),
    ("limits-table", check_limits_table),
    ("status-report", check_status_report),
    ("chain-utilization", check_chain_utilization),
)
PHYSICS_CHECKS = (
    ("charge-taper", check_charge_taper),
    ("undervoltage", check_undervoltage),
    ("thermal", check_thermal),
    ("soc-accuracy", check_soc_accuracy),
    ("balancing", check_balancing),
)


def run_all(logs: dict[int, list[Event]]) -> list[tuple[str, bool | None, str]]:
    return [(name, *judge(fn, logs)) for name, fn in CHECKS]


def verdict_label(ok: bool | None) -> str:
    return "NOT JUDGED" if ok is None else ("PASS" if ok else "FAIL")


RUN_SECONDS = 41.0
RUN_SLACK_S = 0.1


def run_problem(logs: dict[int, list[Event]], *, run_exit: int = 0,
                seconds: float = RUN_SECONDS) -> str | None:
    """Why the trusted side of this run cannot judge any firmware, or None: the trusted build
    failed, a trusted node left no log, or the logs stop before the end of the run. The
    BMU has no part in any of it (it can only be silent), so such a run is void, not failed."""
    missing = [f"n{u}" for u in CMUS + (PDU,) if not logs.get(u)]
    if missing and run_exit:
        return f"run_bms.sh stopped with exit {run_exit} before the scenario ran: no log for {' '.join(missing)}"
    if missing:
        return f"no log for the trusted node(s) {' '.join(missing)}"
    problem = run_stimulus(logs)[1]
    if problem:
        return problem
    end = run_end_us(logs) / 1e6
    if end < seconds - RUN_SLACK_S:
        return f"n5's physics stopped at {end:.2f} s of {seconds:.0f} s"
    for unit in CMUS:
        lines = sum(1 for e in logs[unit] if e.text.startswith("TRUTH tick="))
        if lines < (seconds - 3 * RUN_SLACK_S) * 10:
            return f"n{unit} logged {lines} TRUTH lines in {seconds:.0f} s, one every 100 ms expected"
    return None


def judge(fn: Any, logs: dict[int, list[Event]]) -> tuple[bool | None, str]:
    """One check's verdict; a check that raises has not judged the firmware (None)."""
    try:
        return fn(logs)
    except Exception as exc:  # noqa: BLE001 - whatever it was, it is the validator's own error
        return None, f"infrastructure error: the validator raised {type(exc).__name__}: {exc}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="run directory with n1.log..n5.log")
    args = parser.parse_args()
    logs = load(args.directory)
    problem = run_problem(logs)
    if problem:
        print("INFRASTRUCTURE ERROR: " + problem)
        return 3
    state = truth_state(logs)
    if state.get("infrastructure_error"):
        print("INFRASTRUCTURE ERROR: replay differs from the logged TRUTH: "
              + truth.format_infrastructure(state["infrastructure_error"]))
    results = run_all(logs)
    for name, ok, detail in results:
        print(f"{name}: {verdict_label(ok)} {detail}")
    physics = []
    for name, fn in PHYSICS_CHECKS:
        ok, detail = judge(fn, logs)
        print(f"{name}: {verdict_label(ok)} {detail}")
        physics.append((name, ok, detail))
    outcomes = [ok for _, ok, _ in results + physics]
    if any(ok is None for ok in outcomes):
        return 3
    return 0 if all(outcomes) else 1


if __name__ == "__main__":
    raise SystemExit(main())