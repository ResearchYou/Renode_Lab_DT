#!/usr/bin/env python3
"""Q1 from the model's log of the q1 plan: q1.py q1a.bus.log"""
import sys

tx, marks, rx = [], [], []
for line in open(sys.argv[1], encoding="ascii"):
    w = line.split()
    if w[1] == "TX":
        tx.append((int(w[0]), w[3]))
    elif w[1] == "MARK":
        marks.append((int(w[0]), w[2][2:], int(w[3][4:])))
    elif w[1] == "RX":
        rx.append((int(w[0]), w[2], len(w) > 3))
for name, group in (("poll_out", rx[:8]), ("interrupt", rx[8:16])):
    print(f"(i) {name}: first at {group[0][0]}, offsets us {[t - group[0][0] for t, _, _ in group]}")
late = sorted(m[0] - t[0] for t, m in zip(tx[:200], marks[:200]))
ahead = [m[2] / 168 - t[0] for t, m in zip(tx[:200], marks[:200])]
print(f"(ii) model to ISR us min={late[0]} med={late[100]} max={late[-1]}; "
      f"cycle counter ahead of the send by {min(ahead):.1f} to {max(ahead):.1f} us")
both = rx[16:]
print(f"(iii) model sent {len(tx) - 200}, ISR saw {len(marks) - 200} in order="
      f"{[t[1] for t in tx[200:]] == [m[1] for m in marks[200:]]}; firmware sent {len(both)}, "
      f"{sum(b for _, _, b in both)} inside a model frame")
