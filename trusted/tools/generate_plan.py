#!/usr/bin/env python3
"""Generate one segment's scenario plan as JSON lines (spec section 5; task ps-02a).

    python3 generate_plan.py --seed 1 --segment N > plan.jsonl
    {"id": "F3", "t_s": 7.25, "conn": "IO->A"}

Each line is one event of the plan: ``id`` (the spec's event id), ``t_s`` (its time in virtual
seconds, inside the event's window), and the fields the event needs: ``conn`` (one of
``IO->A``, ``IO->B``, ``A->IO``, ``B->IO``) for the network faults, ``channel`` for V1 and X1,
``inputs``/``hands``/... as noted. Segment P holds the operator events (O1-O8, H1), segment N
the network faults F1-F9 (random order, about 2 s apart, on connections drawn at random) and
V1 last, segment E the input faults E1-E3 and X1 last. S0 is at the start of every segment.

Same seed and segment give the same plan; another seed gives another order/time draw.

``--resc-words`` prints, for the segment's F events only, the Renode ``sysbus WriteDoubleWord``
lines that fill n3's fault table at ``TABLE_ADDR`` (``common/pg_net_table.h``): word 0 is the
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

# Spec section 5 windows, seconds.
WINDOWS: dict[str, dict[str, tuple[float, float]]] = {
    "P": {
        "S0": (0.0, 2.0),
        "O1": (2.0, 25.0),
        "O3": (2.0, 12.0),
        "O4": (2.0, 12.0),
        "O2": (6.0, 12.0),
        "O5": (12.0, 18.0),
        "O6": (12.0, 18.0),
        "O7": (12.0, 18.0),
        "O8": (18.0, 25.0),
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
        "V1": (21.0, 25.0),
    },
    "E": {
        "S0": (0.0, 2.0),
        "E1": (2.0, 12.0),
        "E2": (2.0, 12.0),
        "E3": (2.0, 12.0),
        "X1": (12.0, 20.0),
    },
}

OPERATOR_IDS = ("O1", "O2", "O3", "O4", "O5", "O6", "O7", "O8")
OP_IDS = OPERATOR_IDS + ("E1", "E2", "E3")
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
HMI_TABLE_MAX = 16
HMI_CMDS = {"START": 1, "MUTE_CURTAIN": 2, "ACK": 3}

# The fault window and the spacing: "about 2 s apart" (spec section 5).
FAULT_IDS = ("F1", "F2", "F3", "F4", "F5", "F6", "F7", "F8", "F9")
FAULT_FIRST_S = 2.5
FAULT_SPACING_S = 2.0
FAULT_JITTER_S = 0.2


def _event_time(rng: random.Random, lo: float, hi: float) -> float:
    """A time inside [lo, hi), on the 0.25 s grid the plan shows."""
    steps = int((hi - lo) * 4)
    return round(lo + rng.randrange(steps) / 4.0, 2)


def _fault_times(rng: random.Random) -> list[float]:
    """One time per F fault: about FAULT_SPACING_S apart, in random order, inside 2..21 s."""
    times: list[float] = []
    for i in range(len(FAULT_IDS)):
        jitter = rng.uniform(-FAULT_JITTER_S, FAULT_JITTER_S)
        times.append(round(FAULT_FIRST_S + i * FAULT_SPACING_S + jitter, 2))
    return times


# Where an operator event falls inside the O1 stroke that encloses it, ms from its start:
# O3 breaks the curtain in the mute zone, O4 on the return, O2 and O7 in the closing phase,
# O6 starts 1.5 s before its stroke so the left hand is held before the right one is pressed,
# O8 runs during the closing of the last stroke (18-25 s window).
O_OFFSET_MS = {"O2": 400, "O3": 1750, "O4": 2600, "O5": 0, "O6": -1500, "O7": 500, "O8": 500}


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
    # O1 strokes: the operator starts a normal stroke at random times from 2 to 20.5 s,
    # at least O1_MIN_GAP_S apart so each stroke returns to TDC before the next one.
    t = round(rng.uniform(2.0, 2.5), 2)
    while t <= w["O1"][1]:
        out.append({"id": "O1", "t_s": t, "kind": "normal_stroke", "apart_ms": _apart_ms(rng),
                    "seed": rng.randrange(O_SEED_MAX + 1)})
        t = round(t + rng.uniform(O1_MIN_GAP_S, O1_MIN_GAP_S + 0.3), 2)
    # O3/O4/O2 sit inside an O1 stroke that starts in [2, 12) (O2's stroke starts from 6.5 s so
    # p is already in [60, 340] when the O2 time comes); O7/O8/O6 inside a stroke from 12 s;
    # O5 is a separate two-hand try. O6's stroke starts 1.5 s after its table time.
    for eid, key in (("O3", "curtain_break_mute_zone"), ("O4", "curtain_break_upstroke")):
        out.append({"id": eid, "t_s": _draw_in_stroke(rng, out, eid, *w[eid], o1_hi=12.0),
                    "what": key, "apart_ms": _apart_ms(rng)})
    out.append({"id": "O2", "t_s": _draw_in_stroke(rng, out, "O2", *w["O2"], o1_lo=6.5, o1_hi=12.0),
                "what": "hand_through_curtain", "apart_ms": _apart_ms(rng)})
    out.append({"id": "O5", "t_s": _event_time(rng, *w["O5"]), "what": "hands_600ms_apart", "apart_ms": 600})
    out.append({"id": "O6", "t_s": _draw_in_stroke(rng, out, "O6", *w["O6"], o1_lo=12.0),
                "what": "left_held_right_twice", "apart_ms": 200})
    out.append({"id": "O7", "t_s": _draw_in_stroke(rng, out, "O7", *w["O7"], o1_lo=12.0),
                "what": "left_released_closing", "apart_ms": _apart_ms(rng)})
    out.append({"id": "O8", "t_s": _draw_in_stroke(rng, out, "O8", *w["O8"], o1_lo=18.0),
                "what": "estop_reset_held_1s", "apart_ms": _apart_ms(rng)})
    for i in range(3):
        out.append(
            {
                "id": "H1",
                "t_s": _event_time(rng, *w["H1"]),
                "cmd": rng.choice(["START", "MUTE_CURTAIN", "ACK"]),
                "n": i,
            }
        )
    out.sort(key=lambda e: (e["t_s"], e["id"]))
    return out


def _plan_n(rng: random.Random) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"id": "S0", "t_s": 0.0}]
    order = list(FAULT_IDS)
    rng.shuffle(order)
    times = _fault_times(rng)
    for i, fid in enumerate(order):
        conn = rng.choice(CONNS)
        ev: dict[str, Any] = {"id": fid, "t_s": times[i], "conn": conn}
        if fid == "F1":
            ev["bit"] = rng.randrange(8)
        out.append(ev)
    out.sort(key=lambda e: e["t_s"])
    out.append({"id": "V1", "t_s": _event_time(rng, *WINDOWS["N"]["V1"]), "channel": "B"})
    return out


# E1-E3 hold their stuck input for up to 1 s (pg_operator.h PG_OP_E1_HOLD_MS..PG_OP_E3_HOLD_MS)
# and the operator runs one overlay at a time: the three events are at least E_GAP_S apart so
# each one gets its own reaction (episode windows 2..12 s hold six 1 s slots).
E_GAP_S = 2.0


def _plan_e(rng: random.Random) -> list[dict[str, Any]]:
    w = WINDOWS["E"]
    out: list[dict[str, Any]] = [{"id": "S0", "t_s": 0.0}]
    order = ["E1", "E2", "E3"]
    rng.shuffle(order)
    times: list[float] = []
    for _ in order:
        lo, hi = w["E1"]
        for _attempt in range(200):
            t = _event_time(rng, lo, hi)
            if all(abs(t - other) >= E_GAP_S for other in times):
                break
        else:
            raise RuntimeError("no free E slot for the plan")
        times.append(t)
    for eid, t in zip(order, times):
        if eid == "E1":
            out.append({"id": "E1", "t_s": t, "what": "estop2_welded", "apart_ms": _apart_ms(rng)})
        elif eid == "E2":
            out.append({"id": "E2", "t_s": t, "what": "th_l_nc_stuck"})
        else:
            out.append({"id": "E3", "t_s": t, "what": "ossd2_stuck_on"})
    out.sort(key=lambda e: e["t_s"])
    out.append({"id": "X1", "t_s": _event_time(rng, *w["X1"]), "channel": "B"})
    return out


def build_plan(seed: int, segment: str) -> list[dict[str, Any]]:
    """The plan for one segment: S0 first, the segment's events in time order, its last event
    last (V1 in N, X1 in E)."""
    rng = random.Random(f"pressguard:{seed}:{segment}")
    if segment == "P":
        return _plan_p(rng)
    if segment == "N":
        return _plan_n(rng)
    if segment == "E":
        return _plan_e(rng)
    raise ValueError(f"unknown segment {segment!r} (want P, N or E)")


def table_words(plan: list[dict[str, Any]], addr: int = TABLE_ADDR) -> list[str]:
    """Renode ``WriteDoubleWord`` lines for the plan's F events (n3's fault table)."""
    faults = [e for e in plan if e["id"] in FAULT_IDS]
    words = [len(faults)]
    for e in faults:
        t_ms = round(e["t_s"] * 1000)
        packed = (int(e["id"][1:]) << 8) | CONNS.index(e["conn"])
        words.append(t_ms)
        words.append(packed)
    # Check the packed layout against pg_net_table.h: fault in bits 15..8, conn in bits 7..0.
    for i, e in enumerate(faults):
        assert words[1 + 2 * i] == round(e["t_s"] * 1000), (i, words[1 + 2 * i])
        assert words[2 + 2 * i] == (int(e["id"][1:]) << 8) | CONNS.index(e["conn"]), (i, words[2 + 2 * i])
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
        param = int(e.get("apart_ms", 0)) & 0xFF
        if e["id"] == "O1":
            param |= (int(e["seed"]) & O_SEED_MAX) << 8
        words.append(round(e["t_s"] * 1000))
        words.append((OP_IDS.index(e["id"]) + 1 << 16) | param)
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