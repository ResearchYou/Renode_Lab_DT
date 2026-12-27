#!/usr/bin/env python3
"""Q2: model's last byte to the firmware's first byte. measure.py KIND bus.log...  (poll, token, lost)"""
import sys

import judge

for path in sys.argv[2:]:
    frames, _ = judge.read(path)
    kind, v = sys.argv[1], []
    for a, b in zip(frames, frames[1:]):
        if a[2] == "fw" or b[2] != "fw":
            continue
        if kind == "poll" and a[3] == judge.PFM and a[4] == judge.TS:
            v.append(b[0] - a[1])
        elif kind == "token" and a[3] == judge.TOKEN and a[4] == judge.TS:
            v.append(b[0] - a[1])
        elif kind == "lost" and a[3] == judge.DATA and a[4] == 255:
            v.append(b[0] - a[1])
    v.sort()
    print(f"{path.split('/')[-1]} {kind} n={len(v)} min={v[0]} med={v[len(v) // 2]} max={v[-1]}")
