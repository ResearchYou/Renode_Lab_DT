#!/usr/bin/env python3
"""Analysis for the TimeCage probe pin logs (sk03).

Usage:
  python3 analyze.py q1 LOG
  python3 analyze.py calib LOG
  python3 analyze.py q3 LOG
  python3 analyze.py q4 LOG [--quote]
  python3 analyze.py q4pair PRE SAME
"""
import sys
import statistics


def load(path):
    edges = []
    with open(path) as f:
        for line in f:
            parts = line.split()
            if len(parts) != 4 or parts[1] != "PIN":
                continue
            edges.append((int(parts[0]), int(parts[2]), int(parts[3])))
    return edges


def pulses(edges, pin):
    out = []
    rise = None
    for t, p, v in edges:
        if p != pin:
            continue
        if v == 1:
            rise = t
        elif v == 0 and rise is not None:
            out.append((rise, t, t - rise))
            rise = None
    return out


def starts(edges, pin):
    return [t for t, p, v in edges if p == pin and v == 1]


def fmt_stats(vals):
    if not vals:
        return "n=0"
    sv = sorted(vals)
    n = len(sv)
    med = statistics.median(sv)
    return "n=%d min=%d median=%s max=%d distinct=%d" % (
        n, sv[0], (str(int(med)) if float(med).is_integer() else "%.1f" % med),
        sv[-1], len(set(sv)))


def cmd_q1(path):
    edges = load(path)
    width = [w for _, _, w in pulses(edges, 0)]
    print("Q1 %s pin0 pulses=%d" % (path, len(width)))
    for i, L in enumerate((1000, 10000, 100000)):
        seg = width[i * 100:(i + 1) * 100]
        if not seg:
            print("  L=%d missing" % L)
            continue
        sv = sorted(set(seg))
        print("  L=%d %s values=%s" % (L, fmt_stats(seg), sv[:12]))


def cmd_calib(path):
    edges = load(path)
    width = [w for _, _, w in pulses(edges, 0)]
    if len(width) < 300:
        print("0")
        return
    w100k = sorted(width[200:300])[50]
    if w100k <= 0:
        it = 100000
    else:
        it = int(round(100000.0 * 1000.0 / w100k))
    print(it)


def grid_stats(ts, period):
    ds = []
    for t in ts:
        d = t - ((t + period // 2) // period) * period
        ds.append(d)
    return ds


def cmd_q3(path):
    edges = load(path)
    periods = {0: 10000, 1: 20000, 2: 50000, 3: 100000}
    print("Q3 %s" % path)
    for pin in range(4):
        ts = starts(edges, pin)
        ds = grid_stats(ts, periods[pin])
        ws = [w for _, _, w in pulses(edges, pin)]
        print("  pin=%d period=%d starts=%d grid_us: %s; widths_us: %s" % (
            pin, periods[pin], len(ts), fmt_stats(ds), fmt_stats(ws)))


def long_pulses(edges):
    ps = pulses(edges, 2)
    if not ps:
        return [], []
    med = statistics.median([w for _, _, w in ps])
    longs = [p for p in ps if p[2] > 2 * med]
    return ps, longs


def cmd_q4(path, quote=False):
    edges = load(path)
    pin_periods = {0: 10000, 1: 20000, 2: 50000, 3: 100000}
    ps, longs = long_pulses(edges)
    print("Q4 %s pin2_pulses=%d long_pulses=%d" % (path, len(ps), len(longs)))
    for pin in range(4):
        ts = starts(edges, pin)
        ds = grid_stats(ts, pin_periods[pin])
        ws = [w for _, _, w in pulses(edges, pin)]
        print("  pin=%d starts=%d grid_us: %s; widths_us: %s" % (
            pin, len(ts), fmt_stats(ds), fmt_stats(ws)))
    if not longs:
        print("  NO long pulse")
        return
    for idx, (s, e, w) in enumerate(longs[:2]):
        nested0 = sum(1 for t in starts(edges, 0) if s < t < e)
        nested1 = sum(1 for t in starts(edges, 1) if s < t < e)
        late3 = [(t, t - ((t + 50000) // 100000) * 100000)
                 for t in starts(edges, 3) if s - 1000 <= t <= e + 50000]
        print("  long[%d] start=%d end=%d width=%d nested_pin0=%d nested_pin1=%d pin3_in_window=%s"
              % (idx, s, e, w, nested0, nested1,
                 [(t, d) for t, d in late3]))
        if quote and idx == 0:
            print("  -- lines around long[0] --")
            for t, p, v in edges:
                if s - 1000 <= t <= e + 30000:
                    print("  %d PIN %d %d" % (t, p, v))


def cmd_q4pair(pre, same):
    for label, path in (("preempt", pre), ("same-prio", same)):
        edges = load(path)
        ps, longs = long_pulses(edges)
        print("Q4PAIR %s %s long=%d" % (label, path, len(longs)))
        if not longs:
            continue
        s, e, w = longs[0]
        n0 = sum(1 for t in starts(edges, 0) if s < t < e)
        n1 = sum(1 for t in starts(edges, 1) if s < t < e)
        late3 = [t - ((t + 50000) // 100000) * 100000
                 for t in starts(edges, 3) if s - 1000 <= t <= e + 50000]
        early0 = [t - ((t + 5000) // 10000) * 10000
                  for t in starts(edges, 0) if s - 1000 <= t <= e + 50000]
        print("  long start=%d end=%d width=%d nested0=%d nested1=%d pin3_grid=%s pin0_grid_window=%s"
              % (s, e, w, n0, n1, late3, early0))


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "q1":
        cmd_q1(sys.argv[2])
    elif cmd == "calib":
        cmd_calib(sys.argv[2])
    elif cmd == "q3":
        cmd_q3(sys.argv[2])
    elif cmd == "q4":
        cmd_q4(sys.argv[2], "--quote" in sys.argv)
    elif cmd == "q4pair":
        cmd_q4pair(sys.argv[2], sys.argv[3])
    else:
        print("unknown command")
        sys.exit(1)