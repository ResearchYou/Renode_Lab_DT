#!/usr/bin/env python3
"""Q2: latency from a Hall edge to the write that completes the new pattern: analyze.py PLAN LOG."""
import sys

from judge import pattern_ok, read_log, read_plan


def main():
    events, end = read_plan(sys.argv[1])
    rows = read_log(sys.argv[2])
    marks = [(t, a) for t, k, a in events if k == "dyno"] + [(end, 0)]
    for (t0, rpm), (t1, _) in zip(marks, marks[1:]):
        lat, lost, extra = [], 0, 0
        code, en, duty, edge, done, changes = 0, 0, [0, 0, 0], None, True, 0
        for t, kind, a in rows:
            if t >= t1:
                break
            if kind == "H":
                if edge is not None and t >= t0 + 20_000:
                    lost += not done
                    extra += changes > 1
                code, edge, done, changes = int(a[0]), t, False, 0
                if t < t0 + 20_000:
                    edge = None
            elif kind == "B":
                new_en, duty = int(a[0]), [int(x) for x in a[1:4]]
                changes += new_en != en
                en = new_en
                if edge is not None and not done and en and pattern_ok(code, en, duty):
                    lat.append(t - edge)
                    done = True
        lat.sort()
        head = f"rpm={rpm:.0f} edges_per_s={rpm * 0.2:.0f} n={len(lat)} no_write_before_next={lost} en_changed_twice={extra}"
        if lat:
            head += f" us least={lat[0]} median={lat[len(lat) // 2]} p99={lat[len(lat) * 99 // 100]} most={lat[-1]}"
        print(head)


if __name__ == "__main__":
    main()
