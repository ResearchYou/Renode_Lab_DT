#!/usr/bin/env python3
"""Check that the five trusted node logs tell one consistent, faulted story.

    check_smoke.py /tmp/aql            # prints one JSON object, exit 1 if any item fails

Every item reads only n1.log..n5.log of the run directory. n5 is the bus monitor, logs every
frame and is also the unit the test master writes its HMI mirror to; the other nodes only
speak for themselves. The run uses the full fault plan, the master's scripted timings and 30
virtual seconds.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from pathlib import Path
from typing import Any

UNITS = (1, 2, 3, 4, 5)
MONITOR = 5
# spec section 6: each unit's fixed reply delay; 1 ms slack for the clock skew of the machines
REPLY_MS = {1: 8, 2: 12, 3: 6, 4: 15, 5: 10}
REPLY_SLACK_US = 1000
AIR_US_PER_BYTE = 573
T35_US = 2005
FULL_MASK = 0x17
RUN_END_S = 30.0
EVENT_TOLERANCE_S = 0.4
REQUEST_FCS = {0x01, 0x03, 0x04, 0x05, 0x06, 0x10}
FC_MULTIPLE = 0x10
FC_END = 4  # unit + function code in hex text: one byte plus the high nibble of the next
EXCEPTION_BIT = 0x80
STATE_FIELDS = ("lvl", "flow", "clt", "tb", "pump", "valve")
APPLY_FIELDS = ("unit", "fc", "addr", "v", "tick")
SLACK_US = 200_000  # one-tick-apart applies swap the two replies in the master's log: 22 ms apart
# The node applies a confirmed write at the frame's own time and logs that in APPLY, but the log
# carries up to deciseconds of printk latency: the times are not comparable between nodes.
# plant_model.h PLANT_DT: one plant step is 10 ms of virtual time
STEP_US = 10_000
# the nodes log one STATE line per 200 ms, i.e. every 20 plant steps
STATE_PERIOD_TICKS = 20
# plant_model.h, for the per-step register movements in per_step_rise()
PLANT_DT = 0.01
PLANT_TANK_AREA_M2 = 6.0
PLANT_REG_SCALE = 10.0
PLANT_SPEED_MAX_PCT = 100
PLANT_PUMP_LPM_PER_PCT = 8.0
PLANT_DEMAND_PEAK_LPM = 600.0
PLANT_DOSE_MAX_ML_H = 400.0
PLANT_MIN_LEVEL_MM = 50.0
MAX_FLOW_LPM = PLANT_SPEED_MAX_PCT * PLANT_PUMP_LPM_PER_PCT
# every node applies a confirmed write at the confirming frame's own time and steps the plant
# to that time first, but the nodes' clocks differ by up to one 100 us Renode quantum. A frame
# whose first byte lands within that quantum of a 10 ms step is therefore stepped one tick
# apart on two nodes (aql5c-pfx: the 6.1105 s FC 05 of unit 1, tick 610 on n5, 611 on n1).
# One tick is the most that difference can make; two ticks or another value/order is a bug.
APPLY_TICK_SLACK = 1
F1_FROM_S = 5.0
F2_FROM_S = 9.0
F2_TO_S = 12.0
F3_FROM_S = 14.0
F5_FROM_S = 25.0
# a reply landing before the previous one's 3.5 characters are over is how n4's late F2
# answers look; the master's own wait is 50 ms
REQUEST_GAP_US = 50_000
# the master gives up REPLY_GAP_US after a request (main.c collect()): 40..60 ms
F2_WAIT_SLACK_MS = (40.0, 60.0)
STALE_AFTER_F2_US = 200_000
STALE_GAP_US = 20_000
# the unit-9 read the master sends 1400 us before the n3 poll, straight after the n3 read
# the master pairs: a node that opened a frame with it logs the two on one CRC_BAD line
SPLIT_FRAME = re.compile(r"09040000000130820304000000013028")
# the n3 read the master stalls in, as it starts on the wire
SPLIT_READ = re.compile(r"0304000000013028")
# node lines within this much of the GAP_SPLIT belong to it
LINE_MATCH_S = 0.002
# the master lets its 8-byte FIFO drain 200 us before every send and leaves 1400 us between
# the unit-9 read and the n3 poll of the 21 s event (test_master main.c FIFO_GAP_US,
# GAP_TIGHT_US on top of it): the n3 poll starts 1600 us after the unit-9 SEND
FIFO_GAP_US = 200
GAP_TIGHT_US = 1400

NODE_LINE = re.compile(r"^N(\d) (.*)$")
KIND = re.compile(r"^([A-Z_]+)\b ?(.*)$")
FIELD = re.compile(r"([a-z]+)=(\S*)")
BUSY_REPLY = re.compile(r"^[0-9a-f]{2}8606")


def parse(path: Path) -> list[tuple[int, str, dict[str, Any]]]:
    """(t_us, kind, fields) of every node line; lines without t get -1."""
    events: list[tuple[int, str, dict[str, Any]]] = []
    for raw in path.read_text(errors="replace").splitlines():
        match = NODE_LINE.match(raw)
        if not match:
            continue
        kind_match = KIND.match(match.group(2))
        if not kind_match:
            continue
        fields: dict[str, Any] = dict(FIELD.findall(kind_match.group(2)))
        fields["raw"] = match.group(2)
        events.append((int(fields.get("t", -1)), kind_match.group(1), fields))
    return events


def seconds(t_us: int) -> float:
    return t_us / 1_000_000.0


def item(name: str, ok: bool, detail: Any = None) -> dict[str, Any]:
    return {"name": name, "ok": ok, "detail": detail}


def hex_byte(fields: dict[str, Any], index: int) -> int:
    hexes = fields.get("hex", "")
    return int(hexes[2 * index:2 * index + 2], 16) if len(hexes) >= 2 * index + 2 else -1


def is_request(fields: dict[str, Any]) -> bool:
    """The master only sends FC 01/03/04/05/06/10 and keeps t3.5 before every request. A
    reply to a write repeats its function code, so those two counts tell the two apart too."""
    gap = fields.get("gap", "-")
    if hex_byte(fields, 1) not in REQUEST_FCS or not (gap == "-" or int(gap) >= T35_US):
        return False
    return int(fields.get("len", "0")) > 8 if hex_byte(fields, 1) in (0x05, 0x06) else True


def is_reply(fields: dict[str, Any], sent: dict[str, Any]) -> bool:
    """A reply repeats unit and function code of its request (fc | 0x80 for an exception);
    the FC 0x10 reply is the 8-byte start and quantity header."""
    if hex_byte(fields, 0) != hex_byte(sent, 0):
        return False
    code = hex_byte(fields, 1)
    if code == hex_byte(sent, 1) | EXCEPTION_BIT:
        return True
    if hex_byte(sent, 1) == FC_MULTIPLE:
        return int(fields["len"]) == 8
    return code == hex_byte(sent, 1)


def master_events(directory: Path) -> list[tuple[str, dict[str, Any]]]:
    """The scripted master's SEND / REPLY lines with their fields, or [] without its log."""
    path = directory / "n0.log"
    if not path.is_file():
        return []
    events = []
    for raw in path.read_text(errors="replace").splitlines():
        for kind in ("SEND", "REPLY"):
            if raw.startswith(f"M t=") and f" {kind} " in raw:
                events.append((kind, dict(FIELD.findall(raw))))
                break
    return events


def master_pairs(directory: Path) -> list[dict[str, Any]]:
    """Every answered request: request time, hex, every reply time and hex, exception flag. A
    reply that lands after its own request was given up on has overtaken the next ones and
    matches none of them, so those are left out."""
    pairs: list[dict[str, Any]] = []
    for kind, fields in master_events(directory):
        if kind == "SEND":
            pairs.append({"sent": int(fields["t"]), "request": fields.get("hex", ""), "replies": []})
        elif pairs:
            pairs[-1]["replies"].append((int(fields["t"]), fields.get("hex", "")))
    out = []
    for index, pair in enumerate(pairs):
        done = pair["replies"][0][0] if pair["replies"] else None
        later = [sent for sent in pairs[index + 1:] if done is not None and sent["sent"] < done]
        if done is not None and not later:
            out.append(pair)
    return out


def frames(logs: dict[int, list]) -> list[tuple[int, dict[str, Any]]]:
    return [(t_us, fields) for t_us, kind, fields in logs[MONITOR] if kind == "FRAME" and fields.get("st") == "OK"]


def reply_pairs(logs: dict[int, list], directory: Path | None = None) -> list[tuple[int, dict[str, Any], int, str]]:
    """(request time, request, reply time, reply hex), the first answer to each request.
    The master's two lines are always about each other, so its log alone is the pairing when
    it has one (aql5c-pfx: a one-tick-apart apply swapped the order of two on the bus). No
    master log: request and reply are paired on the monitor's own frames."""
    if directory is not None and (directory / "n0.log").is_file():
        # the first answer to each request, once per request: master_pairs lists a request once
        return [(pair["sent"], {"hex": pair["request"], "len": str(len(pair["request"]) // 2)},
                 pair["replies"][0][0], pair["replies"][0][1]) for pair in master_pairs(directory)]
    pairs: list[tuple[int, dict[str, Any], int, str]] = []
    request: tuple[int, dict[str, Any]] | None = None
    for t_us, fields in frames(logs):
        if request is None:
            request = (t_us, fields) if is_request(fields) else None
        elif is_reply(fields, request[1]):
            pairs.append((request[0], request[1], t_us, fields.get("hex", "")))
            request = None
    return pairs


def check_boot(logs: dict[int, list]) -> dict[str, Any]:
    problems = []
    for unit in UNITS:
        boots = [fields for _, kind, fields in logs[unit] if kind == "BOOT"]
        if len(boots) != 1:
            problems.append(f"n{unit}: {len(boots)} BOOT lines")
        elif boots[0].get("unit") != str(unit) or boots[0].get("faults") != f"0x{FULL_MASK:02x}":
            problems.append(f"n{unit}: BOOT {boots[0]['raw']!r}, want unit={unit} faults=0x{FULL_MASK:02x}")
    return item("boot", not problems, problems or "five nodes, right unit and mask")


def same_apply(mine: tuple | None, theirs: tuple | None) -> bool:
    """Same unit, function, address and value; the tick may differ by APPLY_TICK_SLACK (see
    above), nothing else may."""
    if mine is None or theirs is None:
        return mine is None and theirs is None
    return mine[:-1] == theirs[:-1] and abs(int(mine[-1]) - int(theirs[-1])) <= APPLY_TICK_SLACK


def check_apply_consistent(logs: dict[int, list]) -> dict[str, Any]:
    reference = [tuple(fields.get(key) for key in APPLY_FIELDS) for _, kind, fields in logs[1] if kind == "APPLY"]
    if not reference:
        return item("apply_consistent", False, "n1 logged no APPLY lines")
    for unit in UNITS[1:]:
        other = [tuple(fields.get(key) for key in APPLY_FIELDS) for _, kind, fields in logs[unit] if kind == "APPLY"]
        for index in range(max(len(reference), len(other))):
            mine = reference[index] if index < len(reference) else None
            theirs = other[index] if index < len(other) else None
            if not same_apply(mine, theirs):
                return item("apply_consistent", False,
                            {"first_difference": index, "n1": mine, f"n{unit}": theirs})
    return item("apply_consistent", True, {"count": len(reference)})


def per_step_rise(field: str) -> float:
    """How far one plant step (10 ms) can move the register of `field`.

    Derived from plant_model.c plant_step, which is stepped every PLANT_DT = 0.01 s
    (plant_model.h:17): lvl moves by (flow - demand) / PLANT_TANK_AREA_M2 * dt, clamped to the
    register scale 10 (plant_model.h:18, 55); clt (plant_model.c:161) is cl_mg_l * 100, and its
    hardest term is a 400 mL/h dose into the 50 mm volume floor times 100 (plant_model.c:158-159,
    plant_model.h:37); flow is a tenth of the step's target and clt a tenth of the delay line."""
    per_second = {
        "lvl": (MAX_FLOW_LPM + PLANT_DEMAND_PEAK_LPM) / PLANT_TANK_AREA_M2 * PLANT_REG_SCALE,
        "flow": MAX_FLOW_LPM * PLANT_REG_SCALE,
        "clt": (PLANT_DOSE_MAX_ML_H * 2.0 / PLANT_MIN_LEVEL_MM) * PLANT_REG_SCALE,
    }
    return per_second.get(field, 0.0) * PLANT_DT


def tick_offset(entries: dict[int, tuple[int, dict[str, Any]]], stepping: set[int]) -> int:
    """The tick difference between the `stepping` nodes and the others. Not a plain
    max - min: one node alone on the far side of a slot boundary (an apply at the boundary)
    must not stretch the offset to 2; the median of the pair differences is robust to it."""
    ahead = sorted(tick for unit, (tick, _) in entries.items() if unit in stepping)
    behind = sorted(tick for unit, (tick, _) in entries.items() if unit not in stepping)
    if not ahead or not behind:
        return 0
    # median of a*b pair differences, a median of a and b
    return statistics.median([x - y for x in ahead for y in behind])


def check_state_consistent(logs: dict[int, list]) -> dict[str, Any]:
    """Each of the five nodes reports every 200 ms. The slot of a STATE line is its tick / 20
    (one STATE period), not its wall time: the 200 ms classes drift apart by up to a quantum
    over the run (aql5c-pfx: 1607 us), so a wall-time slot would mix neighbours. A node logs at
    most one line per slot and the other nodes are compared at the same slot.

    The nodes do not sample the same tick there, though: their clocks differ by up to a 100 us
    quantum (plant_model.c:132 flow, :149 lvl, :161 clt, one PLANT_DT per step). An apply inside
    that quantum is then one tick apart and shows as one step's difference on the next lines,
    where the field moved hardest: aql5c-pfx n5 at slot 32 was 2 ticks behind n1 with flow one
    step off (2545 against 2482; a step off zero is (0 - 800 L/min) / 0.5 s * 0.01 s, about 16
    L/min = 160 registers). The tolerance of a pair is therefore the tick difference times the
    largest step of that field, a smaller difference or a further field still fails."""
    slots: dict[int, dict[int, tuple[int, dict[str, Any]]]] = {}
    for unit in UNITS:
        for _, kind, fields in logs[unit]:
            if kind == "STATE":
                tick = int(fields["tick"])
                slots.setdefault(tick // STATE_PERIOD_TICKS, {})[unit] = (tick, fields)
    shared = 0
    worst_field: dict[str, float] = dict.fromkeys(STATE_FIELDS, 0.0)
    worst: dict[str, Any] = {}
    for slot, entries in sorted(slots.items()):
        if len(entries) < len(UNITS):
            continue
        shared += 1
        for field in STATE_FIELDS:
            for unit, (tick, mine) in entries.items():
                for other, (other_tick, other_fields) in entries.items():
                    if other == unit:
                        continue
                    tolerance = abs(tick - other_tick) * per_step_rise(field)
                    difference = abs(int(mine[field]) - int(other_fields[field]))
                    if difference > worst_field[field]:
                        worst_field[field] = difference
                        worst[field] = {"slot": slot, "ticks": {unit: tick, other: other_tick},
                                        "difference": difference, "tolerance": round(tolerance, 3),
                                        "values": {f"n{unit}": int(mine[field]), f"n{other}": int(other_fields[field])}}
    over = {field: found for field, found in worst.items() if found["difference"] > found["tolerance"]}
    detail: dict[str, Any] = {"shared_slots": shared, "max_difference": int(max(worst_field.values())),
                              "worst_per_field": worst, "over_tolerance": over}
    return item("state_consistent", shared > 0 and not over, detail)


def same_fc(request: str, answer: str) -> bool:
    """The answer repeats the request's unit and function code. Hex text puts one byte per two
    characters: the unit is the first pair and the FC the second. The thin prefix
    request[:FC_END] also carries the high nibble of the FC and confuses FC10 with FC1."""
    if len(answer) < FC_END:
        return False
    same_unit = answer[:2] == request[:2]
    same_function = int(answer[2:4], 16) | EXCEPTION_BIT == int(request[2:4], 16) | EXCEPTION_BIT
    return same_unit and same_function


def answered_pair(pair: dict[str, Any]) -> bool:
    """The whole answer arrived: a reply repeating the request's unit and function (| 0x80 for
    an exception), within the master's wait. A request taken off the bus before its answer is
    shorter, or answered by another unit."""
    reply = pair.get("reply_hex", "")
    return same_fc(pair["request"], reply) and pair["reply"] - pair["sent"] <= REQUEST_GAP_US + T35_US


def ticketed_requests(directory: Path) -> list[dict[str, Any]]:
    """Every master SEND with whether it got a REPLY and its own TIMEOUT. The TIMEOUT belongs
    to the request before it, or the last one still unanswered when a tight-gap poll follows."""
    requests: list[dict[str, Any]] = []
    for raw in (directory / "n0.log").read_text(errors="replace").splitlines():
        fields = dict(FIELD.findall(raw))
        if raw.startswith("M t=") and " SEND " in raw:
            # the request starts FIFO_GAP_US public after the previous reply, or after the
            # tight gap the 21 s event puts between its unit-9 read and the n3 poll
            before = int(fields["t"])
            tight = 0
            if requests and requests[-1]["request"].startswith("09"):
                tight = GAP_TIGHT_US
            elif requests and requests[-1]["reply"] is not None:
                tight = FIFO_GAP_US
            requests.append({"sent": int(fields["t"]), "request": fields.get("hex", ""),
                             "start": before - tight, "reply": None, "tight": None})
        elif requests and raw.startswith("M t=") and " TIMEOUT" in raw:
            # a TIMEOUT belongs to the request it gives up on: still-unanswered unit-9 requests
            # (the tight gap) before, the last SEND
            waiting = [sent for sent in requests if sent["request"].startswith("09") and sent["tight"] is None
                       and sent["reply"] is None]
            (waiting[0] if waiting else requests[-1])["tight"] = int(fields["t"])
        elif requests and raw.startswith("M t=") and " REPLY " in raw and requests[-1]["reply"] is None:
            requests[-1]["reply"] = int(fields["t"])
            requests[-1]["reply_hex"] = fields.get("hex", "")
    return requests


def check_f2_signature(sent: dict[str, Any]) -> list[str]:
    """F2 means n4 is silent: the master gives up after its own wait and nothing answers."""
    gap_ms = (sent["tight"] or 0) / 1000.0 - sent["sent"] / 1000.0
    if sent["tight"] is not None and sent["reply"] is None and F2_WAIT_SLACK_MS[0] <= gap_ms <= F2_WAIT_SLACK_MS[1]:
        return []
    return [f"n4 request at {seconds(sent['sent']):.3f}s inside F2 answered={sent['reply'] is not None} "
            f"timeout={sent['tight'] is not None} gap_ms={gap_ms:.1f}"]


def check_f2_end(sent: dict[str, Any]) -> list[str]:
    """The monitor's frame is one airtime behind the master's stamp, so it may lag the node's."""
    if sent["reply"] is None or not answered_pair(sent):
        return [f"first n4 request after F2 at {seconds(sent['sent']):.3f}s is still unanswered"]
    return []


def check_n4_silence(logs: dict[int, list], directory: Path) -> tuple[list[str], dict[str, Any]]:
    """F2 means n4 is silent: every unit-4 request the master sends in [9.0, 12.0) s is
    answered by nothing and ends in a TIMEOUT after the master's own wait; the first unit-4
    request after 12.0 s is answered on time. Address and length are each 8 bytes, one request
    per 200 ms tick (test_master/src/main.c poll(4u, 4u)), so only the master's unit-4 SENDs
    are looked at; the plant, n4's state and the other units carry on undisturbed."""
    requests = ticketed_requests(directory) if (directory / "n0.log").is_file() else []
    if not requests:
        return ["no master log (n0.log) to read the unit-4 requests from"], {}
    n4 = [sent for sent in requests if sent["request"][0:2] == "04"]
    inside = [sent for sent in n4 if F2_FROM_S <= seconds(sent["sent"]) < F2_TO_S]
    problems: list[str] = []
    if not inside:
        problems.append("no unit-4 request in the F2 window")
    else:
        for sent in inside:
            problems += check_f2_signature(sent)
        answered = [sent for sent in inside if sent["reply"] is not None]
        if answered:
            problems.append(f"{len(inside)} unit-4 requests inside F2, {len(answered)} answered")
    after = [sent for sent in n4 if seconds(sent["sent"]) >= F2_TO_S]
    if after:
        problems += check_f2_end(after[0])
    else:
        problems.append("no n4 request after F2")
    detail: dict[str, Any] = {
        "n4_requests_in_window": len(inside),
        "n4_answered_in_window": len(inside) - len([s for s in inside if s["reply"] is None]),
        "first_n4_after": round(seconds(after[0]["sent"]), 3) if after else None,
    }
    return problems, detail


def request_length(sent: dict[str, Any]) -> int:
    """The request's length in bytes, as the master logged it."""
    return int(sent["len"])


def check_replies(logs: dict[int, list], directory: Path | None = None) -> dict[str, Any]:
    """Every reply leaves its unit's fixed delay after the request's length. The F5 burst at
    25.0 s is an asynchronous frame of its own, logged with its own request's start, so it is
    compared like a reply; a master REPLY that starts re-sending the request it follows before
    its own reply is one the monitor dropped from the bus and is left out."""
    problems = []
    checked = 0
    pairs = reply_pairs(logs, directory)
    # every answer the master logged to a request, by that request's send time, so that the
    # F3 retries below can be told from a first answer
    answers: dict[int, list[int]] = {}
    for other in master_pairs(directory):
        answers[other["sent"]] = [reply for reply, _ in other["replies"]]
    unchecked: list[str] = []
    for first, sent, t_us, reply_hex in pairs:
        unit = hex_byte(sent, 0)
        if unit not in REPLY_MS or not same_fc(sent["hex"], reply_hex):
            unchecked.append(f"{sent['hex'][:4]}@{seconds(first):.3f}s")
            continue
        # F3 answers its two busiest requests with a busy exception at once, then retries them
        # 60 ms later and the retry is the one that completes: two answers are logged for the
        # one request, and timing both would read the retried request as answered late.
        first_answer = min(answers.get(first, []), default=None)
        if first_answer is not None and first_answer < t_us:
            continue
        checked += 1
        delay_ms = (t_us - first) / 1000.0
        want_ms = REPLY_MS[unit] + request_length(sent) * AIR_US_PER_BYTE / 1000.0
        if abs(delay_ms - want_ms) > REPLY_SLACK_US / 1000.0:
            problems.append({"unit": unit, "t_s": round(seconds(t_us), 4), "delay_ms": round(delay_ms, 3),
                             "want_ms": round(want_ms, 3), "request": f"{sent['hex']}: {reply_hex}"})
    if not checked:
        return item("replies", False, {"problems": problems[:10], "unchecked": unchecked, "note": "no replies to check"})
    detail: dict[str, Any] = {"checked": checked, "problems": problems[:10], "unchecked": unchecked}
    return item("replies", checked > 0 and not problems, detail)


def check_faults(logs: dict[int, list], directory: Path) -> dict[str, Any]:
    problems = []
    fault_lines = {f"{fields.get('id')}@n{unit}": round(seconds(t_us), 3)
                   for unit in UNITS for t_us, kind, fields in logs[unit] if kind == "FAULT"}
    f1 = [t_us for t_us, kind, fields in logs[1] if kind == "FAULT" and fields.get("id") == "F1"]
    if len(f1) != 1 or seconds(f1[0]) < F1_FROM_S:
        problems.append(f"F1: {[round(seconds(t), 3) for t in f1]}")
    starts = [t_us for t_us, kind, fields in logs[4] if kind == "FAULT" and fields.get("id") == "F2"
              and fields.get("phase") == "start"]
    ends = [t_us for t_us, kind, fields in logs[4] if kind == "FAULT" and fields.get("id") == "F2"
            and fields.get("phase") == "end"]
    if len(starts) != 1 or abs(seconds(starts[0]) - F2_FROM_S) > EVENT_TOLERANCE_S:
        problems.append(f"F2 start: {[round(seconds(t), 3) for t in starts]}")

    if len(ends) != 1 or abs(seconds(ends[0]) - F2_TO_S) > EVENT_TOLERANCE_S:
        problems.append(f"F2 end: {[round(seconds(t), 3) for t in ends]}")
    if starts and ends:
        # F2 silences n4: the requests to it inside the window must all time out, the first
        # one after it must be answered. Other units' traffic is not F2's business.
        problems += check_n4_silence(logs, directory)[0]
    f3 = [t_us for t_us, kind, fields in logs[2] if kind == "FAULT" and fields.get("id") == "F3"]
    if len(f3) != 2 or any(seconds(t) < F3_FROM_S for t in f3):
        problems.append(f"F3: {[round(seconds(t), 3) for t in f3]}")
    busy = [t for t, fields in frames(logs)
            if BUSY_REPLY.search(fields.get("hex", "")) and seconds(t) >= F3_FROM_S]
    if len(busy) != 2:
        problems.append(f"busy replies on the bus: {[round(seconds(t), 3) for t in busy]}")
    f5 = [t_us for t_us, kind, fields in logs[MONITOR] if kind == "FAULT" and fields.get("id") == "F5"]
    if len(f5) != 1 or seconds(f5[0]) < F5_FROM_S:
        problems.append(f"F5: {[round(seconds(t), 3) for t in f5]}")
    detail: dict[str, Any] = {"fault_lines": fault_lines, "problems": problems}
    return item("faults", not problems, detail)


def flat_requests(directory: Path) -> list[dict[str, Any]]:
    """The master's SENDs, so a split seen by the monitor can be traced to a request."""
    flat = []
    for raw in (directory / "n0.log").read_text(errors="replace").splitlines():
        fields = dict(FIELD.findall(raw))
        if raw.startswith("M t=") and " SEND " in raw:
            flat.append({"t": int(fields["t"]), "hex": fields.get("hex", "")})
    return flat


def check_split_lines(logs: dict[int, list], t_split: float) -> list[str]:
    """The split read, as the node that logged it and as the monitor carry it: the node's
    GAP_SPLIT line right after the start of an 8-byte read of its own unit, the monitor's
    SPLIT frame the bytes of that read."""
    broken = []
    rows = [(t_us, kind, fields) for t_us, kind, fields in logs[3] if abs(seconds(t_us) - t_split) <= LINE_MATCH_S]
    for index, (t_us, kind, fields) in enumerate(rows):
        if kind != "GAP_SPLIT":
            continue
        before = rows[index - 1] if index else None
        # the GAP_SPLIT is stamped with the last byte of its frame, so it comes between zero and
        # one byte airtime after the read's own start; the line before only proves which read
        before_is_read = before is not None and before[1] == "IDLE" and SPLIT_READ.match(before[2].get("hex", ""))
        if not before_is_read or abs(t_us - before[0]) > AIR_US_PER_BYTE:
            broken.append(f"n3 GAP_SPLIT without a broken n3 read before it: {fields.get('raw')}")
    for unit in UNITS:
        for t_us, kind, fields in logs[unit]:
            if kind == "FRAME" and abs(seconds(t_us) - t_split) <= LINE_MATCH_S + AIR_US_PER_BYTE / 1_000_000.0:
                if fields.get("st") == "SPLIT" and not SPLIT_READ.search(fields.get("hex", "")):
                    broken.append(f"n{unit} split frame is {fields.get('hex')}")
    return broken


def check_violation_causes(logs: dict[int, list]) -> list[str]:
    """Every GAP_VIOLATION line names its frame's start. Only the 21 s and 22 s events are
    scripted: each is the frame of an 8-byte read (the unit 3 read, the unit 9 read before it).
    A line on any other frame, or with a gap of T3.5 or more, is a send that queued behind
    another node's frame or lost it."""
    problems = []
    for unit in UNITS:
        for t_us, kind, fields in logs[unit]:
            if kind != "GAP_VIOLATION" or seconds(t_us) > RUN_END_S:
                continue
            frame = [fields for at, other, fields in logs[unit] if other == "IDLE" and at == t_us]
            hexes = frame[0].get("hex", "") if frame else ""
            if int(fields.get("len", len(hexes) // 2)) != 8:
                problems.append(f"n{unit} GAP_VIOLATION on a non-8-byte frame at {seconds(t_us):.3f}s")
            if int(fields.get("gap", 0)) >= T35_US:
                problems.append(f"n{unit} GAP_VIOLATION with gap {fields.get('gap')} at {seconds(t_us):.3f}s")
    return problems


def check_violations(logs: dict[int, list], directory: Path) -> dict[str, Any]:
    """Both scripted gap events must show as what they were meant to be.

    21 s (master event 5): a request to unit 9, which nobody serves, then the n3 poll 1400 us
    behind it, under T3.5. The request is logged with a TIMEOUT by the master and the n3 poll
    must be seen as a GAP_VIOLATION, at 21 s on n3 or on the monitor (whose clock is the
    master's own; it needs a byte of the n3 poll to intern the start). The n3 clock can also
    put the 1400 us as low as about 660 us (100 us quantum, spec section 6) and T1.5 is
    860 us, so whoever started the unit-9 frame interning logs a short frame from unit 9 with
    a bad CRC instead: n3 must then log a CRC_BAD for it. The TIMEOUT of unit 9 is the event
    too.

    22 s (event 6): the master stalls 1 ms after the third byte of an 8-byte n3 read, over
    T1.5, for a GAP_SPLIT; nobody else may open a frame in those 1000 us or it would be the
    bad-CRC interleave of two senders."""
    near: dict[str, list[float]] = {"GAP_VIOLATION": [], "GAP_SPLIT": []}
    for unit in UNITS:
        for t_us, kind, _ in logs[unit]:
            if kind in near and seconds(t_us) <= RUN_END_S:
                near[kind].append(round(seconds(t_us), 3))
    problems: list[str] = []
    problems += check_violation_causes(logs)
    # the n3 poll of the event starts about 660 us after the unit-9 request is over, so a
    # frame that starts there and ends in a bad CRC carries its bytes.
    crc_bad = [round(seconds(t_us), 3) for t_us, kind, fields in logs[3] if kind == "CRC_BAD"
               and SPLIT_FRAME.search(fields.get("hex", "")) and abs(seconds(t_us) - 21.0) <= EVENT_TOLERANCE_S]
    hits = [t for t in near["GAP_VIOLATION"] if abs(t - 21.0) <= EVENT_TOLERANCE_S]
    if not hits and not crc_bad:
        problems.append("the 21.0s n3 poll was taken without a GAP_VIOLATION (aql5c-pfx: n3 and "
                        "n5 logged the unit-9 read and the n3 poll as one 16-byte frame)")
    # the poll starts GAP_TIGHT_US after the unit-9 SEND, before its own FIFO wait, and a node
    # logs the gap from the last byte it heard: only earlier than the tight gap itself is wrong
    restricted = [t for t in near["GAP_VIOLATION"] if t < 21.0 + (GAP_TIGHT_US - FIFO_GAP_US) / 1_000_000.0]
    if restricted:
        problems.append(f"GAP_VIOLATION at the unit-9 request's own start: {restricted}")
    if directory is not None and (directory / "n0.log").is_file() and not [
            sent for sent in ticketed_requests(directory)
            if sent["request"].startswith("09") and sent["tight"] is not None
            and abs(seconds(sent["start"]) - 21.0) <= EVENT_TOLERANCE_S]:
        problems.append("no master TIMEOUT for the unserved unit 9 at 21.0s")

    # 22 s: the split n3 read, and only it. Its bytes reach n3 broken after the stall, so
    # read the line right before the GAP_SPLIT line.
    split = [t for t in near["GAP_SPLIT"] if abs(t - 22.0) <= EVENT_TOLERANCE_S]
    if not split:
        problems.append("no GAP_SPLIT near 22.0s")
    elif len(split) > 1:
        problems.append(f"GAP_SPLIT {len(split)} times at 22.0s")
    else:
        problems += check_split_lines(logs, split[0])
        # the last line a node can take for the split is one byte airtime past the line the
        # GAP_SPLIT is stamped with
        late = [seconds(t_us) for t_us, kind, _ in logs[3] if kind == "GAP_SPLIT" and split[0] < seconds(t_us)]
        href = late[0] if late and late[0] - split[0] <= AIR_US_PER_BYTE / 1_000_000.0 else split[0]
        problems += check_split_lines(logs, href)
    if len(near["GAP_SPLIT"]) > len(split):
        problems.append(f"GAP_SPLIT away from 22.0s: {sorted(set(near['GAP_SPLIT']) - set(split))}")
    detail: dict[str, Any] = {key: sorted(value) for key, value in near.items()}
    detail["crc_bad"] = crc_bad
    detail["splits"] = split
    return item("violations", not problems, {"problems": problems, **detail})


def check_plant(logs: dict[int, list]) -> dict[str, Any]:
    states = [fields for _, kind, fields in logs[MONITOR] if kind == "STATE"]
    if not states:
        return item("plant", False, "n5 logged no STATE lines")
    return item("plant", True, {
        "level_mm_at_end": int(states[-1]["lvl"]),
        "pump_starts": int(states[-1]["starts"]),
        "overflow": int(states[-1]["ovf"]),
    })


def check(directory: Path) -> dict[str, Any]:
    logs = {}
    for unit in UNITS:
        path = directory / f"n{unit}.log"
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        logs[unit] = parse(path)
    result: dict[str, Any] = {
        "directory": str(directory),
        "items": [
            check_boot(logs),
            check_apply_consistent(logs),
            check_state_consistent(logs),
            check_replies(logs, directory),
            check_faults(logs, directory),
            check_violations(logs, directory),
            check_plant(logs),
        ],
    }
    result["ok"] = all(entry["ok"] for entry in result["items"])
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="run directory holding n1.log..n5.log")
    args = parser.parse_args()

    result = check(args.directory)
    print(json.dumps(result, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())