#!/usr/bin/env python3
"""Step 1's numbers from collected peer logs.

    measure.py rate LOG...       instructions a second over the windows, and over 10..20 s
    measure.py cost LOG...       costs between pairs of SNAP lines, boot, answer latency
    measure.py marks LOG         instructions and us between MARK 1000+n and MARK 2000+n
    measure.py reads LOG...      temperature reads against the grid; pulse reads
"""
from __future__ import annotations

import statistics
import sys
from pathlib import Path


def parse(path):
    """[(t_us, kind, words, {key: value})]"""
    out = []
    for line in Path(path).read_text(encoding="ascii").splitlines():
        t, kind, *f = line.split(" ")
        out.append((int(t), kind, f, dict(x.split("=", 1) for x in f if "=" in x)))
    return out


def summary(xs):
    if not xs:
        return "n=0"
    return (f"n={len(xs)} min={min(xs):.0f} median={statistics.median(xs):.0f} "
            f"max={max(xs):.0f}")


def rate(log):
    wins, samples = {}, {}
    for t, kind, f, kv in log:
        if kind == "WIN":
            wins.setdefault(f[0], {})[f[1]] = (t, int(kv["instr"]))
        elif kind == "SAMPLE":
            samples[t] = int(kv["instr"])
    spans = [(w["open"], w["close"]) for w in wins.values() if len(w) == 2]
    us = sum(b[0] - a[0] for a, b in spans)
    n = sum(b[1] - a[1] for a, b in spans)
    out = f"windows={len(spans)} us={us} instr={n} rate={n * 1e6 / us:.0f}/s" if us else "no window"
    if 10_000_000 in samples and 20_000_000 in samples:
        out += f" | 10..20 s: {samples[20_000_000] - samples[10_000_000]} instr"
    return out


def pairs(log):
    """[(t_open, instr_open, t_close, instr_close, lines between)] for consecutive SNAPs."""
    out, first, between = [], None, []
    for t, kind, f, kv in log:
        if kind == "SNAP":
            if first is None:
                first, between = (t, int(kv["instr"])), []
            else:
                out.append((*first, t, int(kv["instr"]), between))
                first = None
        elif first is not None:
            between.append((t, kind, f, kv))
    return out


def cost(log):
    found = pairs(log)

    def of(kinds):
        return [p for p in found if {k for _, k, _, _ in p[4]} - {"SAMPLE"} == kinds]

    idle = of(set())
    total_us = sum(p[2] - p[0] for p in idle)
    per_us = statistics.median([(p[3] - p[1]) / (p[2] - p[0]) for p in idle]) if idle else 0.0
    mean_us = sum(p[3] - p[1] for p in idle) / total_us if idle else 0.0
    print(f"  idle pairs: {summary([p[3] - p[1] for p in idle])} instr; "
          f"median rate {per_us:.4f}, mean {mean_us:.4f} instr/us")

    def net(ps):
        return [p[3] - p[1] - per_us * (p[2] - p[0]) for p in ps]

    grid = [p for p in found if any(k == "TEMPRD" for _, k, _, _ in p[4])]
    byte = [p for p in found if any(k == "BYTE" for _, k, _, _ in p[4])]
    edge = [p for p in found if any(k == "EDGE" for _, k, _, _ in p[4])]
    req = [p for p in found if any(k == "REQ" for _, k, _, _ in p[4])]
    print("  grid instant (timer expiry, thread wake, read):", summary(net(grid)))
    print("  lone byte:", summary(net(byte)))
    print("  pulse:", summary(net(edge)))
    print("  request and answer, whole:", summary(net(req)))
    if byte:
        b = statistics.median(net(byte))
        print("  answer (whole less 7 x median byte):", summary([x - 7 * b for x in net(req)]))
    reads = [[int(kv["n"]) for _, k, _, kv in p[4] if k == "PRD"] for p in edge]
    print(f"  pulse reads a pulse: {sorted(set(tuple(r) for r in reads))}")
    for t, kind, f, kv in log:
        if kind == "START":
            print(f"  START at {t} us, instr={kv.get('instr')}")
    last, lat = None, []
    for t, kind, f, kv in log:
        if kind == "REQ" and kv["k"] == "6":
            last = t
        elif kind == "ANS" and last is not None:
            lat.append(t - last)
            last = None
    print("  last request byte to first answer byte, us:", summary(lat))


def marks(log):
    start, got = {}, {}
    for t, kind, f, kv in log:
        if kind != "MARK":
            continue
        v, i = int(kv["v"]), int(kv["instr"])
        if 1000 <= v < 2000:
            start[v - 1000] = (t, i)
        elif v >= 2000 and v - 2000 in start:
            t0, i0 = start.pop(v - 2000)
            got.setdefault(v - 2000, []).append((i - i0, t - t0))
    for n, xs in sorted(got.items()):
        print(f"  {n} bytes: instr {summary([a for a, _ in xs])}; us {summary([b for _, b in xs])}")


def reads(log):
    start = next((t for t, k, _, _ in log if k == "START"), None)
    period = int(next(kv for _, k, _, kv in log if k == "MODEL")["period_ms"]) * 1000
    temps = [t for t, k, _, _ in log if k == "TEMPRD"]
    if temps:
        off = [t - (start + 1000 + n * period) for n, t in enumerate(temps)]
        print(f"  reads={len(temps)} first_offset={off[0]} last_offset={off[-1]} "
              f"min={min(off)} max={max(off)} us (against START + 1000 + n * {period})")
    prd = [int(kv["n"]) for _, k, _, kv in log if k == "PRD"]
    edges = sum(1 for _, k, _, _ in log if k == "EDGE")
    print(f"  edges={edges} pulse_reads={len(prd)} empty={prd.count(0)} added={sum(prd)} "
          f"ovf={sum(1 for _, k, _, _ in log if k == 'OVF')}")


def main(argv):
    what, paths = argv[0], argv[1:]
    for path in paths:
        print(path)
        log = parse(path)
        if what == "rate":
            print(" ", rate(log))
        else:
            {"cost": cost, "marks": marks, "reads": reads}[what](log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
