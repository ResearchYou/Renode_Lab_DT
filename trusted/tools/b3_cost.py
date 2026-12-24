#!/usr/bin/env python3
"""Summarise the hc14 B3-cost measurement log (see measure_b3.sh).

Reads the BC evidence log of the diagnostic plan: 5 pairs of each command kind (NOP,
PARAM_SET, CAL, TRACE) and 2 DUMP_LOG pairs; each tested command id (odd) is followed 1.5 ms
later by a TRACE probe id (even). The probe reply's trace ring carries the trace_mark()
0xE000|op / 0xF000|op events the staged firmware puts around execute_cmd, so the enclosing
halolink ISR pair (kind 3 enter, kind 4 exit) and the handler span can be read directly.
The BC cmd/ack lines give the exact virtual-time round trip per command kind.

    b3_cost.py EVIDENCE_LOG
"""
from __future__ import annotations

import re
import statistics
import struct
import sys
from collections import defaultdict
from pathlib import Path

OPS = {0: "NOP", 1: "PARAM_SET", 2: "CAL", 3: "DUMP_LOG", 4: "TRACE"}


def parse(path: Path):
    cmd = {}
    ack = {}
    traces = []
    for line in path.read_text(errors="replace").splitlines():
        if not line.startswith("HALO_EV"):
            continue
        m = re.match(r"HALO_EV t=(\d+) cmd id=(\d+) op=(\d+) arg=(\S+) t_us=(\d+)", line)
        if m:
            cmd[int(m.group(2))] = (int(m.group(5)), int(m.group(3)))
            continue
        m = re.match(r"HALO_EV t=(\d+) ack id=(\d+) status=(\d+) crc=(\S+) want=(\S+) t_us=(\d+)", line)
        if m:
            ack[int(m.group(2))] = (int(m.group(1)), int(m.group(6)))
            continue
        m = re.match(r"HALO_EV t=(\d+) trace count=(\d+) t_us=(\d+) ev=(.*)$", line)
        if m:
            evs = [struct.unpack("<IBBH", bytes.fromhex(tok)) for tok in m.group(4).split()]
            traces.append((int(m.group(1)), int(m.group(2)), evs))
    return cmd, ack, traces


def main() -> int:
    path = Path(sys.argv[1])
    cmd, ack, traces = parse(path)
    print(f"cmd lines {len(cmd)}, ack lines {len(ack)}, trace lines {len(traces)}")
    rt = defaultdict(list)
    for cid, (t_send, op) in sorted(cmd.items()):
        if cid in ack:
            rt[(op, cid % 2)].append(ack[cid][0] - t_send)
    print("\nBC cmd->ack header round trip by op and role (test id odd, probe id even), us:")
    for op in sorted(OPS):
        for role, label in ((1, "test"), (0, "probe")):
            v = sorted(rt.get((op, role), []))
            if v:
                print(f"  {OPS[op]:9s} {label:5s} n={len(v):2d} min={v[0]:5d} med={statistics.median(v):7.1f} "
                      f"max={v[-1]:5d} values={v}")

    # Probe replies: snapshot has the probe's own trailing E mark and one complete tested pair.
    rows = defaultdict(list)
    drain_rows = defaultdict(list)
    for t_trace, count, evs in traces:
        marks = [(i, e) for i, e in enumerate(evs) if e[1] == 8]
        if not marks:
            continue
        # Probe replies carry exactly one complete mark pair (the tested command). A tested
        # TRACE command's own reply has no marks (the previous test is 30 ms earlier, outside
        # the 64-event snapshot); its own marks precede the snapshot and the probe's own mark
        # is trimmed with the probe's unpaired ISR entry.
        pairs = []
        pend = None
        for i, e in marks:
            arg = e[3]
            if 0xE000 <= arg <= 0xE0FF:
                pend = (i, arg & 0xFF, e[0])
            elif 0xF000 <= arg <= 0xF0FF and pend is not None:
                pairs.append((pend[0], i, pend[1], pend[2], e[0]))
                pend = None
        if len(pairs) != 1:
            continue
        e_idx, f_idx, op, t_e, t_f = pairs[0]
        # Enclosing ISR pair by a kind 3/4 stack; choose the innermost one.
        stack = []
        isr_pairs = []
        for i, e in enumerate(evs):
            if e[1] == 3:
                stack.append((i, e[0]))
            elif e[1] == 4 and stack:
                j, t0 = stack.pop()
                isr_pairs.append((j, i, t0, e[0]))
        enclosing = None
        for j, i, t0, t1 in isr_pairs:
            if j <= e_idx and i >= f_idx and (enclosing is None or j > enclosing[0]):
                enclosing = (j, i, t0, t1)
        if enclosing is None:
            continue
        j0, i0, t0, t1 = enclosing
        isr_us = t1 - t0
        mark_us = t_f - t_e
        rows[op].append((isr_us, mark_us, t_trace))
        # Sum every ISR pair from the tested ISR entry onwards (its reply TX-drain ISRs).
        total = 0
        for j, i, ta, tb in isr_pairs:
            if j >= j0:
                total += tb - ta
        drain_rows[op].append(total)

    print("\nFC trace-ring ISR busy time per command kind (chronological units ~= virtual us):")
    for op in sorted(OPS):
        v = rows.get(op, [])
        if not v:
            continue
        isr = sorted(x[0] for x in v)
        mark = sorted(x[1] for x in v)
        tot = sorted(drain_rows[op])
        print(f"  {OPS[op]:9s} n={len(v):2d} ISR(before probe) min={isr[0]:4d} med={statistics.median(isr):6.1f} "
              f"max={isr[-1]:4d} handler+TXISR min={tot[0]:4d} med={statistics.median(tot):6.1f} max={tot[-1]:4d} "
              f"values={isr}")
    # Wire rate: TRACE reply header arrival to the ACK header arrival of the same TRACE cmd.
    diffs = []
    for cid, (t_send, op) in cmd.items():
        if op != 4 or cid % 2 != 0 or cid not in ack:
            continue
        t_ack = ack[cid][0]
        # The trace reply line for this tested TRACE command arrives before its ACK.
        cand = [tt for tt, cnt, evs in traces if t_send <= tt <= t_ack]
        if cand:
            t_tr = max(cand)
            diffs.append(t_ack - t_tr)
    if diffs:
        print("\nTRACE reply header arrival -> ACK header arrival (515 TRACE bytes + 4 ACK header):")
        print(f"  n={len(diffs)} min={min(diffs)} med={statistics.median(diffs):.1f} max={max(diffs)} "
              f"us/byte={statistics.median(diffs)/519.0:.3f}")
        for d in diffs:
            print(f"  {d}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())