#!/usr/bin/env python3
"""Read the flown runs of sw02 and print step 1's numbers.

    measure.py q1|entry|late|healthy|report|sup|cut|reboot|peek|load RUNDIR/output/output/LABEL ...
"""
from __future__ import annotations

import statistics
import sys
import zlib
from pathlib import Path


def lives(d):
    """[(boot_us, [(t, kind, args)])] of bench.log, one entry a BOOT line."""
    out = []
    for row in (Path(d) / "bench.log").read_text().splitlines():
        p = row.split()
        t, kind, args = int(p[0]), p[1], p[2:]
        if kind == "BOOT":
            out.append((t, []))
        elif out and kind not in ("STAMP", "END"):
            out[-1][1].append((t, kind, args))
    return out


def dumps(d):
    return [[int(w, 16) for w in row.split()] for row in (Path(d) / "store.txt").read_text().splitlines()]


def plan(d):
    p = {"lives": [], "jobs": {}}
    for row in (Path(d) / "plan.txt").read_text().splitlines():
        w = row.split()
        if w[0] == "life":
            p["lives"].append(dict(x.split("=") for x in w[2:]))
        elif w[0] == "job":
            p["jobs"].setdefault(int(w[1]), []).append(tuple(map(int, w[2:])))
    return p


def stats(xs):
    if not xs:
        return "n=0"
    return f"n={len(xs)} min={min(xs)} med={statistics.median(xs):g} max={max(xs)}"


def first(ev, kind, after=0, arg0=None):
    for t, k, a in ev:
        if k == kind and t >= after and (arg0 is None or a[0] == arg0):
            return t, a
    return None


def inject(ev):
    for t, k, a in ev:
        if k == "INJECT":
            return t, dict(x.split("=") for x in a[1:])
    return None


def mark(ev, tag, after=0):
    hit = first(ev, "MARK", after, str(tag))
    return None if hit is None else int(hit[1][1], 16)


def record_ok(w):
    return w[0] == 0x53574154 and w[8] == zlib.crc32(b"".join(x.to_bytes(4, "little") for x in w[:8]))


def q1(d):
    p, out = plan(d), {}
    faults, reasons, thread, last, levels, total = 0, {}, 0, [], [], []
    for n, (_, ev) in enumerate(lives(d)):
        inj = inject(ev)
        off = first(ev, "PUMP", inj[0], "0")
        reason = mark(ev, 1, inj[0])
        if reason is None or off is None:
            continue
        faults += 1
        reasons[reason] = reasons.get(reason, 0) + 1
        thread += mark(ev, 5, inj[0]) == int(p["lives"][n]["worker"])
        depth = [t for t, k, _ in ev if k == "DEPTH"]
        levels.append(len(depth))
        last.append(off[0] - depth[-1])
        total.append(off[0] - inj[0])
    print(f"faults={faults}/{len(p['lives'])} reasons={reasons} right_thread={thread} levels: {stats(levels)}")
    print(f"  last DEPTH to handler us: {stats(last)}")
    print(f"  INJECT to handler us: {stats(total)}")


def entry(d):
    off, take, inside = {}, {}, {}
    for n, (_, ev) in enumerate(lives(d)):
        inj = inject(ev)
        t, kv = inj
        k = kv["kind"]
        o = first(ev, "PUMP", t, "0")
        if o is None:
            continue
        off.setdefault(k, []).append(o[0] - t)
        tk = next((tt for tt, kk, a in ev if kk == "TAKE" and tt >= t and
                   (a[1] == "fptr" if k == "illegal_i" else a[1] in ("2", "3", "5"))), None)
        take.setdefault(k, []).append(tk - t)
        pc, lr = mark(ev, 2, t), mark(ev, 3, t)
        if k == "panic":
            good = int(kv["pc_lo"], 16) <= pc < int(kv["pc_hi"], 16) and int(kv["lr_lo"], 16) <= lr < int(kv["lr_hi"], 16)
        else:
            good = pc == int(kv["pc"], 16) and int(kv["lr_lo"], 16) <= lr < int(kv["lr_hi"], 16)
        inside.setdefault(k, []).append(good and lr % 2 == 1)
    for k in off:
        print(f"{k}: INJECT to PUMP 0 us: {stats(off[k])}; to the pointer read us: {stats(take[k])}; "
              f"pc and lr inside the logged ranges: {sum(inside[k])}/{len(inside[k])}")


def late(d, sup_us):
    lat, off, rec, pending = [], [], 0, 0
    p = plan(d)
    for n, ((boot, ev), dump) in enumerate(zip(lives(d), dumps(d))):
        inj = inject(ev)
        t_inj = inj[0]
        begin = {}
        exp = None
        for t, k, a in ev:
            if k == "MARK" and a[0] == "10":
                begin[int(a[1], 16)] = t
            if k == "MARK" and a[0] == "12" and exp is None:
                exp = (t, int(a[1], 16))
        o = first(ev, "PUMP", t_inj, "0")
        if o:
            off.append(o[0] - t_inj)
        if exp:
            lat.append(exp[0] - begin[exp[1]] - sup_us)
        rec += record_ok(dump[:9]) and dump[2] == 4
        done = first(ev, "MARK", t_inj, "13")
        if exp and done:
            pending += any(exp[0] - boot < j[0] < done[0] - boot for j in p["jobs"].get(n, []))
    print(f"timer lateness from sw_job_begin us: {stats(lat)}")
    print(f"hung job's start (INJECT) to PUMP 0 us: {stats(off)}; inside 100 ms: {sum(x <= 100000 for x in off)}/{len(off)}")
    print(f"kind 4 records valid at the reset: {rec}/{len(off)}; written while a job interrupt was pending: {pending}")


def healthy(d):
    drawn, took = [], []
    p = plan(d)
    for n, (boot, ev) in enumerate(lives(d)):
        begin, job = {}, {}
        for t0, dur, w, i in p["jobs"].get(n, []):
            job.setdefault(w, []).append((t0, dur))
        count = {}
        for t, k, a in ev:
            if k == "MARK" and a[0] == "10":
                begin[int(a[1], 16)] = t
            if k == "MARK" and a[0] == "11":
                i = int(a[1], 16)
                c = count.get(i, 0)
                count[i] = c + 1
                took.append(t - begin[i])
                drawn.append(t - begin[i] - job[i][c][1])
    print(f"healthy job begin to end us: {stats(took)}; less the drawn duration: {stats(drawn)}")


def report(d):
    per, read = [], []
    for boot, ev in lives(d):
        fr = [t for t, k, _ in ev if k == "FRAME"][:39]
        if len(fr) == 39:
            per.append(round((fr[-1] - fr[0]) / 38, 2))
        a, b = first(ev, "MARK", 0, "30"), first(ev, "MARK", 0, "31")
        if a and b:
            read.append(round((b[0] - a[0]) / 36, 2))
    print(f"us a REPORT byte: {stats(per)}; us a store read (36 reads): {stats(read)}")


def cut(d):
    p = plan(d)
    ls, ds = lives(d), dumps(d)
    prev = [0] * 128
    for n, ((boot, ev), dump) in enumerate(zip(ls, ds)):
        c = first(ev, "CUT")
        r = first(ev, "RESET")
        stores = [a for t, k, a in ev if k == "STORE" and int(a[0]) < 9]
        new = sum(1 for i, v in stores if dump[int(i)] == int(v, 16))
        same = sum(1 for i in range(9) if dump[i] == prev[i])
        nxt = ""
        if n + 1 < len(ls):
            fr = bytes(int(a[0], 16) for t, k, a in ls[n + 1][1] if k == "FRAME")
            seen = [int.from_bytes(fr[2 + 4 * i:6 + 4 * i], "little") for i in range(9)]
            nxt = f" next boot reports the slot: {seen == dump[:9]} seq={seen[1]}"
        print(f"life {n} cut={p['lives'][n].get('cut', '-')} stored={len(stores)}/9 new_in_dump={new} "
              f"unchanged_words={same} CUT_to_RESET_us={r[0] - c[0] if c else '-'} valid={record_ok(dump[:9])}{nxt}")
        prev = dump


def reboot(d):
    for n, ((boot, ev), dump) in enumerate(zip(lives(d), dumps(d))):
        frames = sum(1 for _, k, _ in ev if k == "FRAME")
        self_at = [t for t, k, _ in ev if k == "SELFRESET"]
        print(f"life {n}: SELFRESET at {self_at} frame bytes={frames} slot0={[f'{w:08x}' for w in dump[:4]]} "
              f"records valid={record_ok(dump[:9])}")


if __name__ == "__main__":
    what, dirs = sys.argv[1], sys.argv[2:]
    for d in dirs:
        print(f"== {what} {d}")
        if what == "late":
            late(d, 60000)
        elif what == "sup":
            late(d, int(Path(d).name[3:]) * 1000)
        else:
            {"q1": q1, "entry": entry, "healthy": healthy, "report": report, "cut": cut,
             "reboot": reboot}[what](d)
