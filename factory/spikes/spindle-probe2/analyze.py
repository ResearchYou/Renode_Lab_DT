#!/usr/bin/env python3
"""P2: Hall edge to the write that completes the new pattern (forward): analyze.py LOG..."""
import sys

TABLE = {1: (0, 2), 2: (1, 0), 3: (1, 2), 4: (2, 1), 5: (0, 1), 6: (2, 0)}  # code -> (pwm, low)


def lat(path):
    want, edge, out, lost = None, None, [], 0
    for line in open(path):
        p = line.split()
        t = int(p[0])
        if p[1] == "H" and t > 150000:
            lost += edge is not None
            edge, want = t, TABLE[int(p[2])]
        elif p[1] == "B" and edge is not None:
            hi, lo = want
            if int(p[2]) == (1 << hi) | (1 << lo) and int(p[3 + lo]) == 0:
                out.append(t - edge)
                edge = None
    out.sort()
    return f"{path}: n={len(out)} least={out[0]} median={out[len(out) // 2]} most={out[-1]} us, edges without a pattern={lost}"


if __name__ == "__main__":
    for path in sys.argv[1:]:
        print(lat(path))
