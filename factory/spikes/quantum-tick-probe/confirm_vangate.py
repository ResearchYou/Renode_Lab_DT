#!/usr/bin/env python3
"""sa01 item 4 on a VanGate reference run already on disk: per machine, the sub-quantum phase
of the times at which its frames were stamped, and how regular its periodic sends are.

  confirm_vangate.py LOGS_DIR     (a row's output/logs: n0..n4.log, gw_pt.log, gw_body.log)

gw_*.log is the trusted CAN hub tap (virtual time of the gateway's sends; the gateway is n2,
created third of five). n*.log are the nodes' own stamps (their own clock).
"""
import collections
import re
import sys
from pathlib import Path

logs = Path(sys.argv[1])


def show(name, times_by_id):
    times = [t for v in times_by_id.values() for t in v]
    mod = collections.Counter(t % 100 for t in times)
    print(f"{name}: sends={len(times)} distinct(t mod 100 us)={len(mod)} top={mod.most_common(4)}")
    for ident, v in sorted(times_by_id.items()):
        gaps = [b - a for a, b in zip(v, v[1:])]
        if len(gaps) > 20:
            s = sorted(gaps)
            print(f"  id={ident} n={len(v)} gap min/median/max={s[0]}/{s[len(s) // 2]}/{s[-1]} us")


for f in ("gw_pt", "gw_body"):
    by = collections.defaultdict(list)
    for m in re.finditer(r"TAP TX t=(\d+) id=(0x[0-9a-f]+)", (logs / f"{f}.log").read_text()):
        by[m[2]].append(int(m[1]))
    show(f + " (gateway n2, not last)", by)
for n in (0, 1, 3, 4):
    by = collections.defaultdict(list)
    for m in re.finditer(rf"N{n} TX t=(\d+) id=(0x[0-9a-f]+)", (logs / f"n{n}.log").read_text()):
        by[m[2]].append(int(m[1]))
    show(f"n{n} ({'created last' if n == 4 else 'not last'})", by)

# The same 0x300 frame as the two body-bus nodes stamp it, against the tap's virtual time.
tap = {m[2]: int(m[1]) for m in re.finditer(r"TAP TX t=(\d+) id=0x300 .*data=(\w+)", (logs / "gw_body.log").read_text())}
for n in (3, 4):
    d = [int(m[1]) - tap[m[2]]
         for m in re.finditer(rf"N{n} RX t=(\d+) id=0x300 .*data=(\w+)", (logs / f"n{n}.log").read_text()) if m[2] in tap]
    if d:
        s = sorted(d)
        print(f"n{n} stamp - tap time of 0x300: n={len(d)} min/median/max={s[0]}/{s[len(s) // 2]}/{s[-1]} us spread={s[-1] - s[0]}")
    else:
        print(f"n{n} logs no 0x300")
