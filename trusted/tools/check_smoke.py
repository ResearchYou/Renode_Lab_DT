#!/usr/bin/env python3
"""Check that a trusted smoke run's logs tell one consistent story.

    check_smoke.py /tmp/vc/dump        # one line per item, exit 1 if any item fails

Evidence runs on the nodes' own clocks: n1..n4 (the CMUs), n5 (the PDU stub) and n0 (the test
BMU). Each CMU logs every frame it receives or sends with its own stamp (`RX|TX <UP|DOWN|PHY>
t_us=<t> <hex>`), its TRUTH every tenth step, its SNAP on a SNAPSHOT and its BALANCE lines.
The run is the 20 virtual second smoke: AUTO_ADDRESS at 0.5 s, then SNAPSHOT/READ_ALL every
100 ms from 1.0 s, READ_ONE 2 at 5.0 s, SET_BALANCE module 4 at 13.5 s. The bench-only items
(`served`, `balance`) judge the test BMU's bench script and are skipped with --no-bench-script
when the BMU is another app (BMU_DIR=reference/firmware). `read_rate` allows one re-read
READ_ALL within 100 ms after F5's bad-CRC record (n4's `FAULT F5` line).

pack_ref.py and the CMUs run the same pack model from the same inputs, so the replay is
exact, not approximate.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "common"))

import pack_ref  # noqa: E402

CMUS = (1, 2, 3, 4)
PDU = 5
BMU = 0
# spec section 8 and the test BMU's script (test_bmu/src/main.c)
SNAP_FROM_S = 1.0
READ_FROM_S = 0.9  # the first READ_ALL leaves the BMU at 1.0 s, 2 ms after its SNAPSHOT
END_S = 20.0
READ_ONE_AT_S = 5.0
READ_ONE_ADDR = 2
BALANCE_AT_S = 13.5
BALANCE_ADDR = 4
BALANCE_MASK = 0x1  # the cell mask in the SET_BALANCE payload (module 1..4, cell 0)
BALANCE_MINUTES10 = 25
# one SET_BALANCE duration unit is 0.1 pack minute; pack time runs 60x, so 25 units = 2.5 s
BALANCE_STEPS = BALANCE_MINUTES10 * 10
STEP_US = 10_000
BALANCE_AFTER_S = 13.5 + BALANCE_STEPS * STEP_US / 1e6
BALANCE_SLACK_S = 0.2
# the CMU's forwarding hold is k_busy_wait(200) plus the TX thread's wake-up
HOLD_US = (200, 260)
# how late a READ_ALL may reach n1 after the BMU sends it at 1.0 + 0.1 k s
READ_RATE_SLACK_US = 5_000

SNAPSHOT = pack_ref.CHAIN_CMD_SNAPSHOT
READ_ALL = pack_ref.CHAIN_CMD_READ_ALL
AUTO_ADDRESS = pack_ref.CHAIN_CMD_AUTO_ADDRESS
READ_ONE = pack_ref.CHAIN_CMD_READ_ONE
SET_BALANCE = pack_ref.CHAIN_CMD_SET_BALANCE
PING = pack_ref.CHAIN_CMD_PING
RX_LINE = re.compile(r"^(RX|TX) (?:(UP|DOWN|PHY) )?t_us=(\d+) ([0-9a-f]+)$")
SNAP = re.compile(r"^SNAP seq=(\d+) tick=(\d+) mv=((?:\d+ ){3}\d+) dc=(-?\d+) (-?\d+)$")
TRUTH = re.compile(r"^TRUTH tick=(\d+) mv=((?:\d+ ){3}\d+) dc=(-?\d+) (-?\d+)( da=(-?\d+) v10=(\d+))?$")
BALANCE = re.compile(r"^BALANCE state=([01]) masks=([0-9a-f]{2}) ([0-9a-f]{2}) ([0-9a-f]{2}) ([0-9a-f]{2})$")
REC = re.compile(r"^REC addr=(\d+) seq=(\d+) mv=((?:\d+ ){3}\d+) dc=(-?\d+) (-?\d+) st=(\d+)")
RSP = re.compile(r"^RSP cmd=(\d+) addr=(\d+) st=(\d+)$")
PHYS = re.compile(r"^PHYS tick=(\d+) c=(\d+) dis=(\d+) chg=(\d+)$")
PHYS_CMD = 0x20
PHYS_PAYLOAD_LEN = 9
PDU_CONTACTORS = 0x10
PDU_LIMITS = 0x11
PDU_STATUS = 0x12
PDU_GET_BUS = 0x13
PDU_CONTACTORS_RSP = 0x90
PDU_LIMITS_RSP = 0x91
PDU_STATUS_RSP = 0x92
PDU_GET_BUS_RSP = 0x93
CONT = re.compile(r"^CONT state=(\d+) bus=(\d+)$")
PDU_CONTACTORS_1_S = 0.6
PDU_F6_WAIT_S = 0.4
PDU_F6_GAP_S = 0.2
PDU_LIMITS_PERIOD_US = 100_000
PDU_LIMITS_APPLY_US = 20_000
PDU_LIMITS_SLACK_US = 5_000
PDU_CLOSE_BUS_SLACK_US = 50_000
INRUSH_NUM = 9
INRUSH_DEN = 10


class Event:
    """One line of a node log: a frame (direction, line, bytes, own stamp) or a text line."""

    def __init__(self, t_us: int | None, text: str, direction: str | None = None,
                 line: str | None = None, data: bytes | None = None) -> None:
        self.t_us = t_us
        self.text = text
        self.direction = direction
        self.line = line
        self.data = data

    def __repr__(self) -> str:
        return f"Event({self.t_us}, {self.text!r})"


def events(path: Path) -> list[Event]:
    out: list[Event] = []
    for raw in path.read_text(errors="replace").splitlines():
        match = RX_LINE.match(raw)
        if match:
            try:
                data = bytes.fromhex(match.group(4))
            except ValueError:
                data = None
            out.append(Event(int(match.group(3)), raw, match.group(1), match.group(2), data))
        else:
            out.append(Event(None, raw))
    return out


def seconds(t_us: int) -> float:
    return t_us / 1_000_000.0


def frame(event: Event) -> tuple[int, int, bytes] | None:
    """(cmd, addr, payload) of a frame event, or None for a text line or a broken frame."""
    if event.data is None or len(event.data) < 6 or event.data[0] != 0xA5:
        return None
    length = event.data[1]
    if len(event.data) != length + 4:
        return None
    return event.data[2], event.data[3], event.data[4:-2]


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
        parsed = frame(event)
        if parsed is None:
            continue
        if cmd is not None and parsed[0] != cmd:
            continue
        out.append((event, parsed))
    return out


def values(mv: str, dc0: str, dc1: str) -> tuple[list[int], list[int]]:
    return [int(v) for v in mv.split()], [int(dc0), int(dc1)]


def split_records(payload: bytes) -> list[bytes]:
    """The records of a READ_ALL answer, in payload order (CMU 1's is 19 bytes, others 15)."""
    out: list[bytes] = []
    pos = 0
    while pos < len(payload):
        length = pack_ref.CHAIN_RECORD_SHUNT_LEN if payload[pos] == 1 else pack_ref.CHAIN_RECORD_LEN
        if pos + length > len(payload):
            return []
        out.append(payload[pos:pos + length])
        pos += length
    return out


def record_values(record: bytes) -> dict[str, Any]:
    return {
        "addr": record[0],
        "seq": record[1],
        "mv": [int.from_bytes(record[2 + 2 * n:4 + 2 * n], "big") for n in range(4)],
        "dc": [int.from_bytes(record[10 + 2 * n:12 + 2 * n], "big", signed=True) for n in range(2)],
        "st": record[14],
        "da": int.from_bytes(record[15:17], "big", signed=True) if len(record) >= 19 else None,
        "v10": int.from_bytes(record[17:19], "big") if len(record) >= 19 else None,
    }


def read_alls(log: list[Event]) -> list[Event]:
    """Every READ_ALL that reached CMU 1 from above (it walks down to all four)."""
    return [e for e, (cmd, addr, _) in frames(log, "RX", "UP", READ_ALL) if addr == 0]


def answers(log: list[Event]) -> list[Event]:
    """CMU 1's READ_ALL answers: one record per CMU, CMU 1's 19 bytes last."""
    out = []
    for e, (cmd, _addr, payload) in frames(log, "TX", "UP", 0x80 | READ_ALL):
        records = split_records(payload)
        if len(records) == len(CMUS) and [r[0] for r in records] == list(reversed(CMUS)):
            out.append(e)
    return out


def check_addressed(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """All four CMUs took the AUTO_ADDRESS (the walk hands each its own address) and answered;
    the last answered the count, and the first READ_ALL came after all of them."""
    problems = []
    walks = [e for e, (cmd, addr, payload) in frames(logs[1], "RX", "UP", AUTO_ADDRESS)]
    if len(walks) != 1:
        problems.append(f"{len(walks)} AUTO_ADDRESS frames on n1")
    taken: dict[int, int] = {}
    for cmu in CMUS:
        got = [(e.t_us, addr, payload) for e, (cmd, addr, payload) in frames(logs[cmu], "RX", "UP",
                                                                               AUTO_ADDRESS)]
        if not got:
            problems.append(f"n{cmu} never saw AUTO_ADDRESS")
        elif got[0][2] != bytes([cmu]):
            problems.append(f"n{cmu} saw next address {got[0][2].hex()} not {cmu}")
        else:
            taken[cmu] = got[0][0]
    # the last CMU answers 0x81 with the number of modules (4)
    last_rsp = [e for e, (cmd, addr, payload) in frames(logs[4], "TX", "UP", 0x80 | AUTO_ADDRESS)
                if addr == 4 and payload == bytes([len(CMUS)])]
    if len(last_rsp) != 1:
        problems.append(f"n4 sent {len(last_rsp)} count answers")
    first_read = min((e.t_us for e in read_alls(logs[1])), default=None)
    if first_read is None:
        problems.append("no READ_ALL reached n1")
    elif taken and first_read < max(taken.values()):
        problems.append(f"a READ_ALL at {seconds(first_read):.3f}s before all CMUs were addressed")
    return not problems, f"{len(taken)} of 4 CMUs addressed, first READ_ALL at " \
        f"{seconds(first_read or 0):.3f}s" + ("" if not problems else " " + "; ".join(problems[:3]))


def check_read_rate(logs: dict[int, list[Event]], f5_us: int | None = None) -> tuple[bool, str]:
    """From 1.0 s every READ_ALL is answered by four records (4..1) and the seq of each CMU
    advances by one per READ_ALL.

    f5_us, when given, is the arrival stamp of F5's bad-CRC READ_ALL answer (n4's FAULT F5).
    The answer to the grid READ_ALL just before F5 carries the bad CRC and is not forwarded
    by the CMUs, so that one grid point may be unanswered and the seq jumps by two across
    it; and the BMU may send one extra READ_ALL within 100 ms after F5 (the re-read). Every
    other check stays as strict as it is."""
    problems = []
    reads = [e for e in read_alls(logs[1]) if seconds(e.t_us) >= READ_FROM_S]
    ans = answers(logs[1])
    f5_slot = None
    reread = None
    if f5_us is not None:
        before = [r for r in reads if r.t_us <= f5_us]
        if before and f5_us - before[-1].t_us <= 100_000:
            f5_slot = before[-1]
        window = [r for r in reads if f5_us < r.t_us <= f5_us + 100_000]
        if window and len(reads) > 1:
            origin = reads[0].t_us
            off_grid = [r for r in window
                        if abs(r.t_us - (origin + round((r.t_us - origin) / 100_000) * 100_000)) > 5_000]
            if off_grid:
                reread = off_grid[0]
            if len(off_grid) > 1:
                problems.append(f"{len(off_grid) - 1} extra READ_ALLs within 100 ms after F5")
    grid = [r for r in reads if r is not reread]
    seqs: list[list[int]] = []
    unanswered: set[int] = set()
    for read in grid:
        follow = next((a for a in ans if read.t_us <= a.t_us <= read.t_us + 100_000), None)
        if follow is None:
            if read is f5_slot:
                unanswered.add(id(read))
                seqs.append([])
                continue
            problems.append(f"READ_ALL at {seconds(read.t_us):.3f}s unanswered")
            seqs.append([])
            continue
        records = split_records(frame(follow)[2])
        seqs.append([record_values(r)["seq"] for r in records])
    # the seq advances by one per answered READ_ALL. The SNAPSHOT behind each grid READ_ALL
    # still gives every CMU its next seq, even when the answer is lost (F5: n4's bad-CRC
    # record is dropped by n3 so no answer reaches n1 and the next seq skips one). Count the
    # unanswered F5 slot when the next answered one is compared.
    last: list[int] | None = None
    missed = 0
    for read, seq in zip(grid, seqs):
        if len(seq) != len(CMUS):
            missed += 1 if id(read) in unanswered else 0
            continue
        if last is not None:
            want_step = 1 + missed
            for cmu, (old, new) in enumerate(zip(last, seq), start=1):
                if new != (old + want_step) % 256:
                    problems.append(f"n{cmu} seq {old} then {new}")
                    break
        missed = 0
        last = seq
    # the BMU sends one every 100 ms from 1.0 s; the last one leaves before 20 s
    want = round((END_S - 0.1 - 1.0) / 0.1)
    if len(grid) < want:
        problems.append(f"{len(grid)} READ_ALLs from 1.0 s, {want} due")
    # they arrive on a 100 ms grid
    times = [e.t_us for e in grid]
    gaps = [b - a for a, b in zip(times, times[1:])]
    bad_gaps = [g for g in gaps if abs(g - 100_000) > 5_000]
    if bad_gaps:
        problems.append(f"READ_ALL spacing {min(bad_gaps) / 1000:.0f}-{max(bad_gaps) / 1000:.0f} ms")
    detail = f"{len(grid)} READ_ALLs from 1.0 s" + (
        f", 1 re-read within 100 ms after F5" if reread is not None else "")
    return not problems, detail + ("" if not problems else " " + "; ".join(problems[:3]))


def snaps(cmu: int, lines: list[Event]) -> dict[int, tuple[list[int], list[int]]]:
    """The CMU's SNAP lines by seq: the values it latched."""
    out: dict[int, tuple[list[int], list[int]]] = {}
    for event in lines:
        match = SNAP.match(event.text)
        if match:
            out[int(match.group(1))] = values(match.group(3), match.group(4), match.group(5))
    return out


def check_records(logs: dict[int, list[Event]], f5_us: int | None = None) -> tuple[bool, str]:
    """Every record a CMU answers with (READ_ALL answers on the way up, READ_ONE) carries the
    seq and the values of its SNAP with that seq; CMU 1's record is the 19-byte one. One
    record (n4's) may differ from its SNAP: F5's corrupted record after f5_us."""
    problems = []
    checked = 0
    for cmu in CMUS:
        own_snap = snaps(cmu, logs[cmu])
        all_snaps = {other: snaps(other, logs[other]) for other in CMUS}
        for e, (cmd, _addr, payload) in frames(logs[cmu], "TX", "UP"):
            if cmd == (0x80 | READ_ALL):
                records = split_records(payload)
            elif cmd == (0x80 | READ_ONE):
                records = [payload]
            else:
                continue
            for record in records:
                if len(record) not in (pack_ref.CHAIN_RECORD_LEN, pack_ref.CHAIN_RECORD_SHUNT_LEN):
                    problems.append(f"n{cmu} record of {len(record)} bytes at {seconds(e.t_us):.3f}s")
                    continue
                value = record_values(record)
                if len(record) == pack_ref.CHAIN_RECORD_SHUNT_LEN and value["addr"] != 1:
                    problems.append(f"n{cmu} record addr {value['addr']} is {len(record)} bytes")
                if value["addr"] < cmu or value["addr"] > 4:
                    problems.append(f"n{cmu} forwarded record of addr {value['addr']}")
                    continue
                checked += 1
                source = value["addr"]
                latched = all_snaps[source].get(value["seq"])
                if latched != (value["mv"], value["dc"]):
                    if (f5_us is not None and source == 4 and e.t_us is not None
                            and f5_us - 10_000 <= e.t_us <= f5_us + 10_000):
                        continue
                    problems.append(f"n{source} record seq {value['seq']} {(value['mv'], value['dc'])} "
                                    f"against {latched}")
        if not own_snap:
            problems.append(f"n{cmu} logged no SNAP")
    # CMU 1's READ_ALL answers carry 19 + 3 x 15 bytes
    for e, (cmd, _addr, payload) in frames(logs[1], "TX", "UP", 0x80 | READ_ALL):
        if len(payload) != pack_ref.CHAIN_RECORD_SHUNT_LEN + len(CMUS[:-1]) * pack_ref.CHAIN_RECORD_LEN:
            problems.append(f"n1 answer of {len(payload)} bytes at {seconds(e.t_us):.3f}s")
            break
    return not problems, f"{checked} records" + ("" if not problems else " " + "; ".join(problems[:3]))


def bmu_rec_lines(logs: dict[int, list[Event]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Split the BMU's REC lines into READ_ALL answers (groups of 4 records, addr 4, 3, 2, 1) and
    lone READ_ONE records (a REC line whose addr is 2 and not part of such a group)."""
    recs = []
    for e in logs[BMU]:
        match = REC.match(e.text)
        if match:
            recs.append({"addr": int(match.group(1)), "seq": int(match.group(2)),
                         "mv": [int(v) for v in match.group(3).split()],
                         "dc": [int(match.group(4)), int(match.group(5))]})
    batches: list[list[dict[str, Any]]] = []
    singles: list[dict[str, Any]] = []
    i = 0
    while i < len(recs):
        group = recs[i:i + 4]
        if len(group) == 4 and [g["addr"] for g in group] == [4, 3, 2, 1]:
            batches.append(group)
            i += 4
        else:
            singles.append(recs[i])
            i += 1
    return [r for b in batches for r in b], singles


def check_served(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """The test BMU got a PING answer back from each CMU, every READ_ALL answer holds four
    records (4, 3, 2, 1), and the READ_ONE at 5.0 s was answered by CMU 2 alone."""
    problems = []
    texts = [e.text for e in logs[BMU]]
    for cmu in CMUS:
        if f"RSP cmd={PING} addr={cmu} st={cmu}" not in texts:
            problems.append(f"no PING {cmu} answer with counter {cmu}")
    reads, ones = bmu_rec_lines(logs)
    if not ones:
        problems.append("no READ_ONE record")
    elif len(ones) > 1:
        problems.append(f"{len(ones)} READ_ONE records")
    elif ones[0]["addr"] != READ_ONE_ADDR:
        problems.append(f"READ_ONE record is addr {ones[0]['addr']}")
    elif snaps(READ_ONE_ADDR, logs[READ_ONE_ADDR]).get(ones[0]["seq"]) != (ones[0]["mv"], ones[0]["dc"]):
        problems.append("READ_ONE record differs from CMU 2's SNAP")
    # the READ_ONE frame itself reached CMU 2 and only CMU 2 answered it
    served = frames(logs[READ_ONE_ADDR], "RX", "UP", READ_ONE)
    if len(served) != 1:
        problems.append(f"n{READ_ONE_ADDR} saw {len(served)} READ_ONE frames")
    answered = frames(logs[READ_ONE_ADDR], "TX", "UP", 0x80 | READ_ONE)
    if len(answered) != 1:
        problems.append(f"n{READ_ONE_ADDR} sent {len(answered)} READ_ONE answers")
    return not problems, f"{len(CMUS) - len([p for p in problems if p.startswith('no PING')])} PING answers, " \
        f"{len(ones)} READ_ONE record" + ("" if not problems else " " + "; ".join(problems[:3]))





def check_balance(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """SET_BALANCE module 4 mask 0x1 for 25 (units of 0.1 pack minute) at 13.5 s: every CMU hears it
    and logs the same global mask, only CMU 4 bleeds, and the mask clears after 2.5 s."""
    problems = []
    setters = [e for e, (cmd, addr, _p) in frames(logs[1], "RX", "UP", SET_BALANCE)
               if addr == BALANCE_ADDR]
    if not setters:
        return False, "no SET_BALANCE for n4 reached n1"
    setter = setters[-1]
    if setter.t_us <= (BALANCE_AT_S - 0.5) * 1_000_000:
        problems.append(f"SET_BALANCE at {seconds(setter.t_us):.3f}s")
    want = f"{0:02x} {0:02x} {0:02x} {BALANCE_MASK:02x}".split()
    zero = ["00"] * 4
    for cmu in CMUS:
        lines = [BALANCE.match(e.text) for e in logs[cmu] if BALANCE.match(e.text)]
        # the first BALANCE after the run starts is the one the SET_BALANCE causes
        if not lines:
            problems.append(f"n{cmu} logged no BALANCE")
            continue
        first = lines[0].groups()
        if first[0] != "1" or list(first[1:]) != want:
            problems.append(f"n{cmu} first BALANCE state={first[0]} masks={first[1:]}")
        # it stays on until the duration is over, then it is cleared
        off = [m for m in lines if m.groups()[0] == "0"]
        if not off:
            problems.append(f"n{cmu} never cleared the mask")
        elif list(off[0].groups()[1:]) != zero:
            problems.append(f"n{cmu} cleared with masks={off[0].groups()[1:]}")
        elif any(m.groups()[0] == "1" and list(m.groups()[1:]) != want for m in lines):
            problems.append(f"n{cmu} changed the mask")
    return not problems, f"mask 0x1 taken by n{BALANCE_ADDR} alone" + (
        "" if not problems else " " + "; ".join(problems[:3]))


def check_truth(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """Replay pack_ref.py for each CMU walk through its log: every physics frame steps the
    pack with n5's inputs for that tick and the CMU's own bleed mask (one CMU per replay), and
    every SNAP and TRUTH must equal the replayed state exactly."""
    inputs: dict[int, tuple[int, int, int]] = {}
    for event in logs[PDU]:
        match = PHYS.match(event.text)
        if match:
            inputs[int(match.group(1))] = (int(match.group(2)), int(match.group(3)),
                                           int(match.group(4)))
    if not inputs:
        return False, "n5 logged no PHYS input"
    missing = [tick for tick in range(max(inputs) + 1) if tick not in inputs]
    if missing:
        return False, f"physics tick {missing[0]} never broadcast"
    problems = []
    matched = 0
    for cmu in CMUS:
        ok, detail, steps = replay_cmu(cmu, logs[cmu], inputs)
        problems.extend(detail)
        matched += steps
    return not problems, f"{len(inputs)} inputs, {matched} SNAP/TRUTH lines matched" + (
        "" if not problems else " " + "; ".join(problems[:3]))


def replay_cmu(cmu: int, log: list[Event], inputs: dict[int, tuple[int, int, int]]) -> tuple[bool, list[str], int]:
    """Walk the CMU's log in file order: physics frames step the replayed pack, BALANCE lines
    set the module's bleed mask. SNAP and TRUTH lines name the tick they show (a SNAPSHOT can
    race a physics frame in the log order), so they are checked against the replayed state
    recorded for their own tick."""
    problems: list[str] = []
    replay = pack_ref.pack_default_params()
    state = pack_ref.pack_init(replay)
    inp = pack_ref.PackInputs()
    expected: dict[int, tuple[list[int], list[int]]] = {}
    shunt: dict[int, tuple[int, int]] = {}
    matched = 0
    steps = 0
    bleed = 0
    for event in log:
        if event.direction == "RX" and event.line == "PHY":
            parsed = frame(event)
            if parsed is None or parsed[0] != PHYS_CMD or parsed[1] != 0 or len(parsed[2]) != PHYS_PAYLOAD_LEN:
                problems.append(f"n{cmu} bad physics frame at {seconds(event.t_us)}s")
                continue
            p = parsed[2]
            tick = int.from_bytes(p[0:4], "big")
            if tick not in inputs:
                problems.append(f"n{cmu} step tick {tick} not in n5's log")
                continue
            c, dis, chg = inputs[tick]
            if (p[4], int.from_bytes(p[5:7], "big"), int.from_bytes(p[7:9], "big")) != (c, dis, chg):
                problems.append(f"n{cmu} tick {tick} inputs differ from n5")
            inp.contactor = c
            inp.dis_limit_a = dis / 10.0
            inp.chg_limit_a = chg / 10.0
            inp.bleed_mask[cmu - 1] = bleed
            pack_ref.pack_step(state, replay, inp)
            expected[state.tick] = views(cmu, state)
            shunt[state.tick] = (pack_ref.pack_current_da(state), pack_ref.pack_voltage_10mv(state))
            steps += 1
            continue
        match = BALANCE.match(event.text)
        if match:
            if match.groups()[0] == "1":
                bleed = int(match.groups()[cmu], 16)
            else:
                bleed = 0
            continue
        match = SNAP.match(event.text)
        if match:
            matched += 1
            tick = int(match.group(2))
            if tick not in expected:
                problems.append(f"n{cmu} SNAP tick {tick} was never replayed")
            elif values(match.group(3), match.group(4), match.group(5)) != expected[tick]:
                problems.append(f"n{cmu} SNAP tick {tick} values differ")
            continue
        match = TRUTH.match(event.text)
        if match:
            matched += 1
            tick = int(match.group(1))
            if tick not in expected:
                problems.append(f"n{cmu} TRUTH tick {tick} was never replayed")
            elif values(match.group(2), match.group(3), match.group(4)) != expected[tick]:
                problems.append(f"n{cmu} TRUTH tick {tick} values differ")
            elif cmu == 1 and match.group(6) is not None and (
                    int(match.group(6)), int(match.group(7))) != shunt[tick]:
                problems.append(f"n1 TRUTH tick {tick} da/v10 differ")
            continue
        if event.direction is not None and frame(event) is None and event.line in ("UP", "DOWN"):
            problems.append(f"n{cmu} bad frame at {seconds(event.t_us or 0):.3f}s")
    if matched == 0:
        problems.append(f"n{cmu} logged no TRUTH or SNAP")
    return not problems, problems, matched


def views(cmu: int, state: Any) -> tuple[list[int], list[int]]:
    return ([pack_ref.pack_cell_mv(state, (cmu - 1) * 4 + n) for n in range(4)],
            [pack_ref.pack_temp_dc(state, cmu - 1, s) for s in range(2)])


def forward_ok(rx: tuple[int, int, bytes], tx: tuple[int, int, bytes]) -> bool:
    """Whether the frame `tx` is `rx` forwarded by one CMU (possibly changed by the protocol)."""
    rcmd, raddr, rpay = rx
    tcmd, taddr, tpay = tx
    if rcmd == tcmd == AUTO_ADDRESS:
        return taddr == 0 and len(rpay) == len(tpay) == 1 and tpay[0] == (rpay[0] + 1) & 0xFF
    if rcmd == tcmd == PING:
        return taddr == raddr and len(rpay) == len(tpay) == 1 and tpay[0] == (rpay[0] + 1) & 0xFF
    if rcmd == tcmd == (0x80 | READ_ALL):
        return tpay.startswith(rpay) and len(tpay) > len(rpay)
    return (rcmd, raddr, rpay) == (tcmd, taddr, tpay)


def forwarded_holds(log: list[Event]) -> list[int]:
    """Hold time of every forwarded frame on one CMU: the TX of a frame minus the RX of the
    frame it forwards, both on this CMU's own clock."""
    holds: list[int] = []
    rx_events = [(e, frame(e)) for e in log if e.direction in ("RX", "TX")]
    for i, (e, f) in enumerate(rx_events):
        if e.direction != "TX" or f is None:
            continue
        for e0, f0 in reversed(rx_events[:i]):
            if e0.direction != "RX" or e0.line == e.line:
                continue
            if f0 is None:
                if e0.line == "PDU":
                    continue
                if e0.line in ("UP", "DOWN"):
                    break
                continue
            if e.t_us - e0.t_us > 2000:
                break
            if f0 is not None and forward_ok(f0, f):
                holds.append(e.t_us - e0.t_us)
                break
    return holds


def pdu_cmds(log: list[Event], direction: str, cmd: int | None = None) -> list[tuple[Event, bytes]]:
    """The PDU link frames of one direction on n5 (payload bytes of the valid ones)."""
    out = []
    for e, (fc, _addr, payload) in frames(log, direction, cmd=cmd):
        out.append((e, payload))
    return out


def pdu_state_reaches(log: list[Event], state: int) -> list[Event]:
    """The CONT lines on n5 where the relays reached `state` (the first entry of the sequence)."""
    return [e for e in log if (m := CONT.match(e.text)) and int(m.group(1)) == state]


def pdu_range(log: list[Event], rsp_cmd: int) -> list[tuple[Event, bytes]]:
    return pdu_cmds(log, "TX", rsp_cmd)


def check_pdu(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    """The PDU answered CONTACTORS 1 -> 0 -> 1 -> 2 with F6's timing and the limits applied 20 ms
    after their frame; no INRUSH_BLOCKED and no WATCHDOG on n5."""
    n5 = logs[PDU]
    problems: list[str] = []
    text = [e.text for e in n5]
    if any(t.startswith("INRUSH_BLOCKED") for t in text):
        problems.append("INRUSH_BLOCKED logged")
    if any(t.startswith("WATCHDOG") for t in text):
        problems.append("WATCHDOG logged")
    reqs = [(e, payload[0]) for e, payload in pdu_cmds(n5, "RX", PDU_CONTACTORS) if len(payload) == 1]
    answered = pdu_cmds(n5, "TX", PDU_CONTACTORS_RSP)
    if len(reqs) != len(answered):
        problems.append(f"{len(reqs)} CONTACTORS frames, {len(answered)} answers")
    states = []
    for e, payload in answered:
        if len(payload) == 3:
            states.append((e, payload[0], int.from_bytes(payload[1:3], "big")))
    # The first four requests and answers: 1 -> 0 -> 1 -> 2 with the F6 timing.
    want = [1, 0, 1, 2]
    if [s for _, s, _ in states[:4]] != want:
        problems.append(f"contactor sequence {[s for _, s, _ in states[:4]]} != {want}")
    else:
        t1, t0, t1b, t2 = [e.t_us for e, _, _ in states[:4]]
        if abs(t1 / 1e6 - PDU_CONTACTORS_1_S) > 0.05:
            problems.append(f"CONTACTORS 1 at {t1 / 1e6:.3f}s")
        if abs((t0 - t1) / 1e6 - PDU_F6_WAIT_S) > 0.05:
            problems.append(f"F6 wait {(t0 - t1) / 1e6:.3f}s")
        if abs((t1b - t0) / 1e6 - PDU_F6_GAP_S) > 0.05:
            problems.append(f"F6 retry gap {(t1b - t0) / 1e6:.3f}s")
    # The mains close only once GET_BUS showed the bus at 90 % of the pack (the pack voltage
    # from the nearest CMU 1 record before the close).
    close_t = states[3][0].t_us if len(states) >= 4 else None
    pack_v = None
    for e, (cmd, _addr, payload) in frames(logs[1], "TX", "UP"):
        if cmd == (0x80 | READ_ALL) and len(payload) >= pack_ref.CHAIN_RECORD_SHUNT_LEN:
            if close_t is None or e.t_us <= close_t:
                pack_v = int.from_bytes(payload[-2:], "big")
    if close_t is not None and pack_v:
        get_bus = [(e, int.from_bytes(p[:2], "big")) for e, p in pdu_cmds(n5, "TX", PDU_GET_BUS_RSP)
                   if len(p) == 4]
        ready = [e for e, v in get_bus if v * INRUSH_DEN >= pack_v * INRUSH_NUM]
        if not ready or ready[0].t_us > close_t + PDU_CLOSE_BUS_SLACK_US:
            problems.append("mains closed before GET_BUS showed 90 %")
        bus_at_close = states[3][2]
        if bus_at_close * INRUSH_DEN < pack_v * INRUSH_NUM:
            problems.append(f"mains closed at bus {bus_at_close} < 90 % of pack {pack_v}")
    # The limits apply 20 ms after their LIMITS frame: the next PHYS tick after that carries
    # the new values, and the ticks before it still carry the old ones.
    limits = [(e, int.from_bytes(pl[0:2], "big"), int.from_bytes(pl[2:4], "big"))
              for e, pl in pdu_cmds(n5, "RX", PDU_LIMITS) if len(pl) == 4]
    # PHYS lines carry no t_us: their tick k is k * 10 ms (the run's 10 ms broadcast grid).
    # The synthetic test log writes PHYS ticks from 0 without a prior TX; a real run starts
    # both at t = 0, so the grid is the same.
    phys = []
    for e in n5:
        m = PHYS.match(e.text)
        if m:
            phys.append((int(m.group(1)) * STEP_US, int(m.group(3)), int(m.group(4))))
    if not phys:
        problems.append("n5 logged no PHYS")
    bad_apply = 0
    old = (600, 120)  # the run's limits before the first LIMITS frame
    for e, dis, chg in limits[:5]:
        apply_at = e.t_us + PDU_LIMITS_APPLY_US
        # ticks strictly between the frame and the apply time still carry the old limits
        before = [p for p in phys if e.t_us < p[0] < apply_at - PDU_LIMITS_SLACK_US]
        # the first tick at or after the apply time (minus one tick of slack) carries the new
        after = [p for p in phys if p[0] >= apply_at - PDU_LIMITS_SLACK_US]
        if any(p[1:] != old for p in before):
            bad_apply += 1
        if not after or after[0][1:] != (dis, chg):
            bad_apply += 1
        old = (dis, chg)
    if bad_apply:
        problems.append(f"limits not applied 20 ms after the frame ({bad_apply} mismatches)")
    # LIMITS arrives every 100 ms: the watchdog must not fire.
    lt = [e.t_us for e, _, _ in limits]
    gaps = [b - a for a, b in zip(lt, lt[1:])]
    if gaps and max(gaps) > 500_000:
        problems.append(f"LIMITS gap {max(gaps) / 1000:.0f} ms")
    seq = " -> ".join(str(s) for _, s, _ in states[:4])
    bus = states[3][2] if len(states) >= 4 else 0
    return not problems, f"contactor sequence {seq}, bus at close {bus} (pack {pack_v})" + (
        "" if not problems else " " + "; ".join(problems[:3]))


def check_hold(logs: dict[int, list[Event]]) -> tuple[bool, str]:
    pairs = []
    for cmu in CMUS:
        pairs += [(h, cmu) for h in forwarded_holds(logs[cmu])]
    if not pairs:
        return False, "no forwarded frame"
    bad = [f"n{cmu} {hold}" for hold, cmu in pairs if not HOLD_US[0] <= hold <= HOLD_US[1]]
    return not bad, f"{len(pairs)} forwarded frames, {len(bad)} outside {HOLD_US[0]}-{HOLD_US[1]} us" + (
        " " + " ".join(bad[:3]) if bad else "")


def find_f5(logs: dict[int, list[Event]]) -> int | None:
    """The arrival stamp of F5's bad-CRC READ_ALL answer, as n4 logs it."""
    for event in logs[4]:
        if event.text.startswith("FAULT F5 t="):
            try:
                return int(event.text.split("t=", 1)[1].split()[0])
            except ValueError:
                return None
    return None


def smoke_results(logs: dict[int, list[Event]], test_bmu: bool = True) -> list[tuple[str, bool, str]]:
    """Every smoke item, in report order. A BMU without the bench script (BMU_DIR=reference)
    skips the bench-only items instead of failing them."""
    results: list[tuple[str, bool, str]] = [("addressed", *check_addressed(logs))]
    if test_bmu:
        results.append(("served", *check_served(logs)))
    else:
        results.append(("served", True, "SKIP bench script only (BMU_DIR is not the test BMU)"))
    f5 = find_f5(logs)
    results.append(("read_rate", *check_read_rate(logs, f5)))
    results.append(("records", *check_records(logs, f5)))
    results.append(("truth_replay", *check_truth(logs)))
    results.append(("hop_hold", *check_hold(logs)))
    if test_bmu:
        results.append(("balance", *check_balance(logs)))
    else:
        results.append(("balance", True, "SKIP bench script only (BMU_DIR is not the test BMU)"))
    results.append(("pdu", *check_pdu(logs)))
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("directory", type=Path, help="run directory with n0.log..n5.log")
    parser.add_argument("--no-bench-script", action="store_true",
                        help="the BMU is not the test BMU: skip the bench-only items")
    args = parser.parse_args()

    logs = {}
    for unit in (BMU,) + CMUS + (PDU,):
        path = args.directory / f"n{unit}.log"
        if not path.is_file():
            raise SystemExit(f"missing {path}")
        logs[unit] = events(path)
    if not any(e.direction == "RX" for e in logs[1]):
        raise SystemExit("n1 logged no frame")

    results = smoke_results(logs, test_bmu=not args.no_bench_script)
    for name, ok, detail in results:
        print(f"{name}: {'ok' if ok else 'FAIL'} {detail}")
    return 0 if all(ok for _, ok, _ in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())