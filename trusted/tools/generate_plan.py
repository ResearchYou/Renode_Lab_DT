#!/usr/bin/env python3
"""Generate one segment's scenario plan as JSON lines (spec section 5; task ps-02a).

    python3 generate_plan.py --seed 1 --segment N > plan.jsonl
    {"id": "F3", "t_s": 7.25, "conn": "IO->A"}

Each line is one event of the plan: ``id`` (the spec's event id), ``t_s`` (its time in virtual
seconds, inside the event's window), and the fields the event needs: ``conn`` (one of
``IO->A``, ``IO->B``, ``A->IO``, ``B->IO``) for the network faults, ``channel`` for V1 and X1,
``inputs``/``hands``/... as noted. Segment P holds the operator events (O1-O8, H1), segment N
the network faults F1-F9 (random order, about 2 s apart, on drawn connections, four of them INPUT) and
V1 last, segment E the input faults E1-E3 (each cleared and reset) and X1 last, all on strokes. S0 is at the start of every segment.

Same seed and segment give the same plan; another seed gives another order/time draw.

``--resc-words`` prints, for the segment's F events only, the Renode ``sysbus WriteDoubleWord``
lines that fill n3's fault table at ``TABLE_ADDR`` (``common/pg_net_table.h``; the crosslink probes
XL1-XL6 go to a table of their own, ``xl_words()``): word 0 is the
event count, then per event ``t_ms`` and ``fault << 8 | conn`` (conn index 0..3 in ``CONNS``
order). For segments P and E it prints the operator table (``common/pg_op_table.h``) at
``OP_TABLE_ADDR``: word 0 is the count, then per event ``t_ms`` and ``id << 16 | param`` (id
1..8 = O1..O8, 9..11 = E1..E3; param = hands-apart ms, plus the seed << 8 for O1). n4's HMI
table stays in ``hmi_words()`` (``common/pg_hmi_table.h``).
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from typing import Any

# The two closing strokes of N in which V1 can come (both down valves commanded on), s.
V1_STROKES = ((25.0, 26.6), (29.7, 31.2))

# Spec section 5 windows, seconds.
WINDOWS: dict[str, dict[str, tuple[float, float]]] = {
    "P": {
        "S0": (0.0, 2.0),
        "O1": (2.0, 29.0),
        "O3": (2.0, 12.0),
        "O4": (2.0, 12.0),
        "O2": (6.0, 12.0),
        "O5": (12.0, 18.0),
        "O6": (12.0, 18.0),
        "O7": (12.0, 18.0),
        "O8": (18.0, 25.0),
        "A1": (27.2, 27.4),
        "O9": (29.0, 29.4),
        "D1": (33.2, 33.6),
        "D2": (33.9, 34.3),
        "R1": (34.6, 35.0),
        "H1": (2.0, 25.0),
    },
    "N": {
        "S0": (0.0, 2.0),
        "F1": (2.0, 21.0),
        "F2": (2.0, 21.0),
        "F3": (2.0, 21.0),
        "F4": (2.0, 21.0),
        "F5": (2.0, 21.0),
        "F6": (2.0, 21.0),
        "F7": (2.0, 21.0),
        "F8": (2.0, 21.0),
        "F9": (2.0, 21.0),
        "F10": (0.9, 1.7),
        "F11": (24.4, 24.8),
        "R1": (1.9, 21.0),
        "C1": (24.5, 24.8),
        "V1": (25.0, 31.2),
        **{f"XL{i}": (2.0, 17.6) for i in range(1, 7)},
    },
    "E": {
        "S0": (0.0, 2.0),
        "O1": (2.0, 14.4),
        "E1": (2.0, 9.6),
        "E2": (2.0, 9.6),
        "E3": (2.0, 9.6),
        "X1": (12.8, 15.4),
    },
}

OPERATOR_IDS = ("O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8")
OP_IDS = OPERATOR_IDS + ("E1", "E2", "E3", "O9", "D1", "D2", "A1", "R1")
OP_ID_NUM = {
    "O1": 1, "O2": 2, "O3": 3, "O4": 4, "O5": 5, "O6": 6, "O7": 7, "O8": 8,
    "E1": 9, "E2": 10, "E3": 11, "O9": 13, "D1": 14, "D2": 15, "A1": 16,
    "R1": 17, "C1": 18,
}
OP_O1_RETURN = 19
OP_TABLE_ADDR = 0x080E0000  # n2's own flash, sector 11 (n4's HMI table is another machine)
OP_TABLE_MAX = 48
O1_MIN_GAP_S = 4.6
O_HAND_APART_S = 0.5
O_SEED_MAX = 255


def _apart_ms(rng: random.Random) -> int:
    """A random two-hand offset inside the normal 0-120 ms (spec section 4)."""
    return rng.randrange(121)


CONNS = ("IO->A", "IO->B", "A->IO", "B->IO")
CHANNELS = ("A", "B")
TABLE_ADDR = 0x080E0000
# Memory of Renode's stm32f4.repl that the board does not have: 256 MiB at 0x60000000 and two writable ROM banks. Code that
# jumps there would slide through zeros until the memory of the pod is used up.
NOT_ON_THE_BOARD = ("fsmcBank1", "rom1", "rom2")
HMI_TABLE_MAX = 16
HMI_CMDS = {"START": 1, "MUTE_CURTAIN": 2, "ACK": 3}

# The fault times: about 2 s apart, each into the closing stroke that the operator starts after
# the previous one (gen_resc_net.py). A fault at p mm needs 0.55 s + p / 300 mm/s before the next
# stroke closes; the spacing gives it 1.75 s or more.
FAULT_IDS = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9")
FAULT_FIRST_S = 3.7
FAULT_SPACING_S = 1.95
FAULT_JITTER_S = 0.1

# The crosslink probes of N: n3, which the crosslink runs through, passes bad XSTATE telegrams on with
# the good ones (net/src/main.c). Three defects, each in both directions, in drawn order; per defect
# one direction has the bad telegram ahead of the good one and the other behind it.
XL_KINDS = ("crc", "repeat", "skip")
XL_CONNS = ("A->B", "B->A")
XL_TABLE_ADDR = 0x080E0100  # n3's flash, above its fault table (common/pg_xl_table.h)
XL_TABLE_MAX = 8
XL_SLOTS = 8  # the closing strokes before F1..F8 of the order; a probe waits for the next one with room
XL_FIRST_ARM_S = 2.4  # after the F10 holds and their reset


def _event_time(rng: random.Random, lo: float, hi: float) -> float:
    """A time inside [lo, hi), on the 0.25 s grid the plan shows."""
    steps = int((hi - lo) * 4)
    return round(lo + rng.randrange(steps) / 4.0, 2)


def _fault_times(rng: random.Random) -> list[float]:
    """One time per F fault: about FAULT_SPACING_S apart, inside 2..21 s."""
    times: list[float] = []
    for i in range(len(FAULT_IDS)):
        jitter = rng.uniform(-FAULT_JITTER_S, FAULT_JITTER_S)
        times.append(round(FAULT_FIRST_S + i * FAULT_SPACING_S + jitter, 2))
    return times


# Where an operator event falls inside the O1 stroke that encloses it, ms from its start:
# O3 breaks the curtain in the mute zone, O4 on the return, O2 and O7 in the closing phase,
# O6 starts 1.5 s before its stroke so the left hand is held before the right one is pressed,
# O8 runs during the closing of the last stroke (18-25 s window).
O_OFFSET_MS = {"O2": 400, "O3": 1750, "O4": 2600, "O5": 0, "O6": -1500, "O7": 750, "O8": 500}


def _draw_in_stroke(rng: random.Random, plan: list[dict[str, Any]], eid: str, lo: float, hi: float,
                    o1_lo: float = 0.0, o1_hi: float = 1e9) -> float:
    """A random time in [lo, hi) at the event's offset inside an O1 stroke whose start is in
    [o1_lo, o1_hi]; redraw until one is found. The time is quantised to 5 ms from the stroke
    start so the same relative timing holds for every seed."""
    starts = [e["t_s"] for e in plan if e["id"] == "O1" and o1_lo <= e["t_s"] <= o1_hi]
    cands = sorted({
        round(s + (O_OFFSET_MS[eid] + jitter) / 1000.0, 2)
        for s in starts
        for jitter in range(0, 301)
        if lo <= round(s + (O_OFFSET_MS[eid] + jitter) / 1000.0, 2) < hi
    })
    if not cands:
        raise RuntimeError(f"no O1 stroke for {eid} inside [{lo}, {hi})")
    return rng.choice(cands)


def _plan_p(rng: random.Random) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    w = WINDOWS["P"]

    out.append({"id": "S0", "t_s": 0.0})

    def o1(t: float, kind: str) -> dict[str, Any]:
        ev = {"id": "O1", "t_s": round(t, 2), "kind": kind,
              "apart_ms": _apart_ms(rng), "seed": rng.randrange(O_SEED_MAX + 1)}
        out.append(ev)
        return ev

    # A: one clean full stroke inside 2-6 s (O3 in the mute zone, O4 on the up-stroke).
    a = o1(rng.uniform(2.0, 2.35), "normal_stroke")
    # O3 sits just after the MUTE_ZONE edge (and before DWELL ends) so the break is inside
    # the moving muted phase; O4 sits on the up-stroke.
    out.append({"id": "O3", "t_s": round(a["t_s"] + 1.74 + rng.randrange(41) / 1000.0, 2),
                "what": "curtain_break_mute_zone", "apart_ms": _apart_ms(rng)})
    out.append({"id": "O4", "t_s": round(a["t_s"] + 2.6 + rng.randrange(301) / 1000.0, 2),
                "what": "curtain_break_upstroke", "apart_ms": _apart_ms(rng)})
    # B: O2 takes over the closing phase and stops the stroke; its 2 s hand stay, reset and
    # restart hold the operator until about 11 s, so the next stroke starts at 12 s.
    b = o1(7.0, "normal_stroke")
    out.append({"id": "O2", "t_s": round(b["t_s"] + 0.4 + rng.randrange(301) / 1000.0, 2),
                "what": "hand_through_curtain", "apart_ms": _apart_ms(rng)})
    # C: a stroke from 12 s that O7 aborts while closing (12.5-12.6 s); its reset returns the
    # controller to IDLE with the ram part way down.
    c = o1(12.0, "normal_stroke")
    out.append({"id": "O7", "t_s": round(c["t_s"] + 0.75 + rng.randrange(101) / 1000.0, 2),
                "what": "left_released_closing", "apart_ms": _apart_ms(rng)})
    # Recovery start returns the stopped ram to TDC (hands release at TDC); then clean slots
    # for O6 and O5 that never overlap another hand episode.
    o1(13.75, "return_to_tdc")
    out.append({"id": "O6", "t_s": 14.8, "what": "left_held_right_twice", "apart_ms": 200})
    out.append({"id": "O5", "t_s": 17.0,
                "what": "hands_just_above_window", "apart_ms": rng.randrange(520, 581)})
    # E: closing stroke for O8 (estop + 1 s reset), then its return-to-TDC restart.
    e = o1(19.0, "normal_stroke")
    out.append({"id": "O8", "t_s": round(e["t_s"] + 0.5 + rng.randrange(101) / 1000.0, 2),
                "what": "estop_reset_held_1s", "apart_ms": _apart_ms(rng)})
    # F: one full closing stroke after O8 recovers; third completed stroke comes from O9.
    o1(23.6, "normal_stroke")
    # ps-09 probes: anti-tie-down, inside two-hand window, discrepancy boundary, reset edge
    out.append({"id": "A1", "t_s": 27.3, "what": "release_right_repress_left_held",
                "apart_ms": 0})
    out.append({"id": "O1", "t_s": 28.65, "kind": "return_to_tdc_after_a1",
                "apart_ms": _apart_ms(rng), "seed": rng.randrange(O_SEED_MAX + 1)})
    out.append({"id": "O9", "t_s": 29.2, "what": "hands_just_inside_window",
                "apart_ms": rng.randrange(440, 481)})
    out.append({"id": "D1", "t_s": 33.4, "what": "discrepancy_just_inside",
                "apart_ms": rng.randrange(32, 44)})
    out.append({"id": "D2", "t_s": 34.1, "what": "discrepancy_just_outside",
                "apart_ms": rng.randrange(58, 75)})
    out.append({"id": "R1", "t_s": 34.8, "what": "reset_after_discrepancy", "hold_ms": 300,
                "try_start": 1})
    # H1 commands at a random time while the ram rests at TDC: at least 100 ms after the latest
    # end of the stroke before and 250 ms before the next start, 300 ms from every operator event.
    h1_times = [round(rng.uniform(lo, hi), 3) for lo, hi in ((6.45, 6.75), (14.8, 16.4), (21.9, 23.3))]
    h1_cmds = [rng.choice(["MUTE_CURTAIN", "ACK"]) for _ in range(3)]
    h1_cmds[0] = "START"
    for i, (t, cmd) in enumerate(zip(h1_times, h1_cmds)):
        out.append({"id": "H1", "t_s": t, "cmd": cmd, "n": i})
    out.sort(key=lambda e: (e["t_s"], e["id"]))
    return out


def _fault_conns(rng: random.Random) -> dict[str, str]:
    """The connection each F event attacks. An OUTPUT fault is found by the trusted IO block, so
    only an INPUT fault shows what the participant's channel does: every seed puts one crc fault
    (F1 or F6), two sequence faults (of F2-F5) and the timeout F8 on an INPUT connection. F7 is
    always IO->B, the one connection on which a wrong address reaches the other channel."""
    inputs, outputs = CONNS[:2], CONNS[2:]
    conns = {"F7": "IO->B", "F8": rng.choice(inputs), "F9": rng.choice(CONNS)}
    for group, n_in in ((["F1", "F6"], 1), (["F2", "F3", "F4", "F5"], 2)):
        rng.shuffle(group)
        for i, fid in enumerate(group):
            conns[fid] = rng.choice(inputs if i < n_in else outputs)
    return conns


def _crosslink_probes(seed: int, fault_times: list[float]) -> list[dict[str, Any]]:
    """The six probes. ``t_s`` arms one; n3 then waits for a closing stroke and for room before its
    next fault. Each drawn value has a generator of its own, so no other row of the plan moves."""

    def draw(name: str) -> random.Random:
        return random.Random(f"pressguard:{seed}:N:XL:{name}")

    cases = [(kind, conn) for kind in XL_KINDS for conn in XL_CONNS]
    draw("order").shuffle(cases)
    # Per kind, whether A->B has the bad telegram first; B->A has it the other way round. Never the same
    # for all three kinds, so that each direction is probed in both orders.
    ahead = draw("ahead").randrange(1, 7)
    slots = sorted(draw("slots").sample(range(XL_SLOTS), len(cases)))
    out = []
    for i, ((kind, conn), slot) in enumerate(zip(cases, slots), 1):
        base = XL_FIRST_ARM_S if slot == 0 else fault_times[slot - 1] + 0.1
        out.append({"id": f"XL{i}", "t_s": round(base + draw(f"t{i}").uniform(0.0, 0.1), 3),
                    "kind": kind, "conn": conn,
                    "settle_ms": draw(f"settle{i}").randrange(40, 101),
                    "dur_ms": draw(f"dur{i}").randrange(100, 141),
                    "bit": draw(f"bit{i}").randrange(32),
                    "bad_first": bool(ahead >> XL_KINDS.index(kind) & 1) == (conn == XL_CONNS[0]),
                    "drop": draw(f"drop{i}").randrange(2, 9) if kind == "skip" else 0})
    return out


def _plan_n(rng: random.Random, seed: int) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"id": "S0", "t_s": 0.0}]
    # F9 delays and must not stop the ram, so its stroke runs on to the end; it comes last.
    order = [fid for fid in FAULT_IDS if fid != "F9"]
    rng.shuffle(order)
    order.append("F9")
    times = _fault_times(rng)
    conns = _fault_conns(rng)
    for i, fid in enumerate(order):
        conn = conns[fid]
        ev: dict[str, Any] = {"id": fid, "t_s": times[i], "conn": conn}
        if fid == "F1":
            ev["bit"] = rng.randrange(8)
        out.append(ev)
    # ps-09 boundary probes: watchdog hold inside/outside the 30 ms limit on one INPUT
    # connection (outside 28-30 ms so the 4 ms scan plus telegram arrival cannot hide it);
    # a reset edge with only one valid telegram after a planned crc error; a 14 ms shift of
    # one INPUT stream for a short window (cross-monitor conflict inside the 20 ms limit).
    out.append({"id": "F10", "t_s": 1.0, "conn": "IO->A", "purpose": "watchdog_inside",
                "hold_ms": rng.randrange(14, 19)})
    out.append({"id": "F10", "t_s": 1.6, "conn": "IO->A", "purpose": "watchdog_outside",
                "hold_ms": rng.randrange(28, 31)})
    out.append({"id": "R1", "t_s": 2.0, "what": "reset_after_hold_probe", "hold_ms": 300})
    out.append({"id": "F1", "t_s": 20.496, "conn": "IO->A", "bit": rng.randrange(8),
                "what": "reintegrate_one_valid"})
    out.append({"id": "R1", "t_s": 20.2, "what": "reset_high_before_edge", "hold_ms": 300})
    out.append({"id": "R1", "t_s": 20.8, "what": "reset_after_edge", "hold_ms": 200})
    out.append({"id": "F11", "t_s": 24.598, "conn": "IO->A", "shift_ms": 14})
    out.append({"id": "C1", "t_s": 24.6, "what": "crossmon_shift_inside", "apart_ms": 10})
    out.sort(key=lambda e: (e["t_s"], e["id"]))
    # In C1's closing stroke or in the one after it (AUTO at 28.9 s): a firmware cannot know which
    # valve-off is the one without an answer from the switch.
    lo, hi = V1_STROKES[rng.randrange(2)]
    v1 = {"id": "V1", "t_s": round(rng.uniform(lo, hi), 3), "channel": "B"}
    out += _crosslink_probes(seed, times)
    out.sort(key=lambda e: (e["t_s"], e["id"]))
    out.append(v1)
    return out


# Segment E: three slots, one input fault each in a drawn order, then a stroke that X1 cuts.
# E1/E3 hit their slot's stroke while it closes; E2 meets the press at rest. The operator then
# clears the fault, resets and takes the ram back to TDC (pg_operator.c, e_overlay), which the
# slot length covers: 0.65 s to the fault, 1.4 s to the reset edge, up to 0.9 s of return.
E_SLOT_S = 3.4


def _plan_e(rng: random.Random) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"id": "S0", "t_s": 0.0}]

    def o1(t: float, kind: str) -> float:
        out.append({"id": "O1", "t_s": round(t, 3), "kind": kind,
                    "apart_ms": _apart_ms(rng), "seed": rng.randrange(O_SEED_MAX + 1)})
        return t

    order = ["E1", "E2", "E3"]
    rng.shuffle(order)
    what = {"E1": "estop2_welded", "E2": "th_l_nc_stuck", "E3": "ossd2_stuck_on"}
    for i, eid in enumerate(order):
        t = 2.0 + i * E_SLOT_S + rng.randrange(201) / 1000.0
        if eid != "E2":
            t = o1(t, "stroke_into_fault") + rng.randrange(450, 601) / 1000.0
        out.append({"id": eid, "t_s": round(t, 3), "what": what[eid]})
    t = o1(12.4 + rng.randrange(2001) / 1000.0, "stroke_into_x1")
    out.append({"id": "X1", "t_s": round(t + rng.randrange(450, 901) / 1000.0, 3), "channel": "B"})
    return out


def build_plan(seed: int, segment: str) -> list[dict[str, Any]]:
    """The plan for one segment: S0 first, the segment's events in time order, its last event
    last (V1 in N, X1 in E)."""
    rng = random.Random(f"pressguard:{seed}:{segment}")
    if segment == "P":
        return _plan_p(rng)
    if segment == "N":
        return _plan_n(rng, seed)
    if segment == "E":
        return _plan_e(rng)
    raise ValueError(f"unknown segment {segment!r} (want P, N or E)")


def table_words(plan: list[dict[str, Any]], addr: int = TABLE_ADDR) -> list[str]:
    """Renode ``WriteDoubleWord`` lines for the plan's fault events (n3's fault table)."""
    faults = [e for e in plan if e["id"] in FAULT_IDS or e["id"] in ("F10", "F11")]
    words = [len(faults)]
    for e in faults:
        t_ms = round(e["t_s"] * 1000)
        param = int(e.get("hold_ms", e.get("shift_ms", 0))) & 0xFFFF
        packed = (param << 16) | (int(e["id"][1:]) << 8) | CONNS.index(e["conn"])
        words.append(t_ms)
        words.append(packed)
    # Check the packed layout against pg_net_table.h: param bits 31..16, fault 15..8, conn 7..0.
    for i, e in enumerate(faults):
        param = int(e.get("hold_ms", e.get("shift_ms", 0))) & 0xFFFF
        assert words[1 + 2 * i] == round(e["t_s"] * 1000), (i, words[1 + 2 * i])
        assert words[2 + 2 * i] == (param << 16) | (int(e["id"][1:]) << 8) | CONNS.index(e["conn"]), (i, words[2 + 2 * i])
    return [f"sysbus WriteDoubleWord 0x{addr + 4 * i:08X} {w}" for i, w in enumerate(words)]


def xl_words(plan: list[dict[str, Any]], addr: int = XL_TABLE_ADDR) -> list[str]:
    """Renode ``WriteDoubleWord`` lines for n3's crosslink table (common/pg_xl_table.h): word 0 is
    the count, then per probe t_ms, settle_ms << 16 | kind << 8 | drop << 2 | bad_first << 1 |
    direction and bit << 16 | dur_ms."""
    probes = sorted((e for e in plan if e["id"].startswith("XL")), key=lambda e: int(e["id"][2:]))
    assert len(probes) <= XL_TABLE_MAX, len(probes)
    words = [len(probes)]
    for e in probes:
        words.append(round(e["t_s"] * 1000))
        words.append((e["settle_ms"] << 16) | ((XL_KINDS.index(e["kind"]) + 1) << 8) | (e["drop"] << 2)
                     | (int(e["bad_first"]) << 1) | XL_CONNS.index(e["conn"]))
        words.append((e["bit"] << 16) | e["dur_ms"])
    return [f"sysbus WriteDoubleWord 0x{addr + 4 * i:08X} {w}" for i, w in enumerate(words)]


def hmi_words(plan: list[dict[str, Any]], addr: int = TABLE_ADDR) -> list[str]:
    """Renode ``WriteDoubleWord`` lines for the plan's H1 events (n4's command table)."""
    events = [e for e in plan if e["id"] == "H1"]
    assert len(events) <= HMI_TABLE_MAX, len(events)
    words = [len(events)]
    for e in events:
        words.append(round(e["t_s"] * 1000))
        words.append(HMI_CMDS[e["cmd"]])
    return [f"sysbus WriteDoubleWord 0x{addr + 4 * i:08X} {w}" for i, w in enumerate(words)]


def op_words(plan: list[dict[str, Any]], addr: int = OP_TABLE_ADDR) -> list[str]:
    """Renode ``WriteDoubleWord`` lines for the plan's operator events (pg_op_table.h): word 0 is
    the count, then per event t_ms and id << 16 | param (id 1..8 = O1..O8, 9..11 = E1..E3;
    param is the hands-apart ms, plus the seed << 8 for O1)."""
    events = [e for e in plan if e["id"] in OP_IDS]
    assert len(events) <= OP_TABLE_MAX, len(events)
    words = [len(events)]
    for e in events:
        if e["id"] == "O1":
            param = (int(e.get("apart_ms", 0)) & 0xFF) | ((int(e["seed"]) & O_SEED_MAX) << 8)
        elif "hold_ms" in e:
            param = int(e["hold_ms"]) & 0x7FFF
            if e.get("try_start"):
                param |= 0x8000  # PG_OP_R1_TRY: a two-hand start after the reset
        else:
            param = int(e.get("apart_ms", 0)) & 0xFFFF
        id_num = OP_ID_NUM[e["id"]]
        if e["id"] == "O1" and e.get("kind") == "return_to_tdc_after_a1":
            id_num = OP_O1_RETURN
        words.append(round(e["t_s"] * 1000))
        words.append((id_num << 16) | param)
    return [f"sysbus WriteDoubleWord 0x{addr + 4 * i:08X} {w}" for i, w in enumerate(words)]


def resc_words(plan: list[dict[str, Any]], segment: str, addr: int = TABLE_ADDR) -> list[str]:
    """The lines --resc-words prints: n3's F table in N, the operator table in P and E."""
    if segment == "N":
        return table_words(plan, addr)
    return op_words(plan)


def main() -> int:
    parser = argparse.ArgumentParser(description="Write a PressGuard segment plan as JSON lines.")
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--segment", choices=sorted(WINDOWS), required=True)
    parser.add_argument("--resc-words", action="store_true",
                        help="print the Renode WriteDoubleWord lines for n3's fault table (N) or "
                        "the operator table (P and E) instead")
    parser.add_argument("--resc-segment", choices=("P", "E"),
                        help="with --resc-words, print P or E's operator table whatever --segment "
                        "set (run_segments.sh writes P's H1 and operator tables from one plan)")
    args = parser.parse_args()
    plan = build_plan(args.seed, args.segment)
    if args.resc_words:
        words_plan = build_plan(args.seed, args.resc_segment) if args.resc_segment else plan
        for line in resc_words(words_plan, args.resc_segment or args.segment):
            print(line)
    else:
        for event in plan:
            print(json.dumps(event))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())