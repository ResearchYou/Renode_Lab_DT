#!/usr/bin/env python3
"""Offline model of one GridSync node: failure rates behind the SPEC's limits.

Replays the stimulus of SPEC.md section 4 (clock, path, stamps, faults) against a simple
servo, at the Sync rate, and counts how often a correct solution breaks each limit. Times in
seconds, clock errors and delays in ns, rates in ppb (= ns/s). No Renode, no dependencies.

  python3 limits.py --level 2 --runs 2000            the table used in SPEC section 3
  python3 limits.py --level 1 --runs 200 --gains     which gain pairs pass (is it one point?)
  python3 limits.py --level 2 --runs 200 --mutants   how far wrong solutions land
"""
import argparse
import random
import statistics

DT = 0.125             # Sync interval, 8 per second
LIM_ERR = 1000.0       # ns, while LOCKED
LIM_HOLD = 8000.0      # ns, during holdover
LIM_RATE = 50000.0     # ppb, after the first LOCKED
T_LOCK = 15.0          # s, first LOCKED
MIN_AVAIL = 0.95       # share of the steady window with the LOCKED flag
T_RELOCK = 5.0         # s, LOCKED and accurate again after the time source is back
END = {1: 40.0, 2: 85.0}


def jitter(rng):
    """One hardware stamp: +-50 ns of PHY latency, then the 8 ns grid."""
    return round(rng.uniform(-50, 50) / 8) * 8


def queue_plan(rng, n, active):
    """Queueing delay per message: at most two of any eight consecutive ones are delayed."""
    out, hits = [], []
    for i in range(n):
        hits = [h for h in hits if i - h < 8]
        if active(i) and len(hits) < 2 and rng.random() < 0.4:
            hits.append(i)
            out.append(rng.uniform(20e3, 200e3))
        else:
            out.append(0.0)
    return out


def run(seed, level, kp=2.8, ki=2.0, mut="", trace=None):
    rng = random.Random(seed)
    n = int(END[level] / DT)
    osc = rng.choice((-1, 1)) * rng.uniform(10e3, 50e3)
    ramp = rng.choice((-1, 1)) * 2000.0 / 10.0     # cabinet fan: 2 ppm in 10 s, 18 to 28 s
    mean_d = rng.uniform(6e3, 20e3)
    asym = rng.choice((-1, 1)) * rng.uniform(3e3, 8e3) if level == 2 else 0.0
    d_ms, d_sm = mean_d + asym / 2, mean_d - asym / 2
    lost, back = (rng.uniform(44, 46), 0) if level == 2 else (1e9, 1e9)
    back = lost + 20.0 if level == 2 else 1e9
    prim = back + 10.0
    b_off = rng.uniform(-200, 200)
    active = lambda i: level == 2 and 18 <= i * DT < 43
    q_ms, q_sm = queue_plan(rng, n, active), queue_plan(rng, n, active)

    err, adj, integ = rng.uniform(-1e9, 1e9), 0.0, 0.0
    stepped, good, locked_at = False, 0, None
    off_h, del_h, tq = [], [], "UNSYNC"
    r = dict(steady=0.0, hold=0.0, rate=0.0, lock=1e9, relock=0.0, dishonest=0.0, unlocked=0.0)
    tq_n = tq_bad = 0
    width = 1 if level == 1 or mut == "no_filter" else 5
    last_bad = None
    for i in range(n):
        t = i * DT
        have = t < lost or t >= back
        src = b_off if back <= t < prim else 0.0
        if have:
            res1, res2 = rng.uniform(5e3, 300e3), rng.uniform(5e3, 300e3)
            c1 = 0 if mut == "no_correction" else res1
            c2 = 0 if mut == "no_correction" else res2
            # t2 - t1 and t4 - t3; err is this clock minus true time
            ms = d_ms + res1 + q_ms[i] + err - src + jitter(rng) + jitter(rng) - c1
            e3 = err + (osc + adj) * 0.010
            sm = d_sm + res2 + q_sm[i] - e3 + src + jitter(rng) + jitter(rng) - c2
            del_h = (del_h + [(ms + sm) / 2])[-(1 if width == 1 else 16):]
            delay = 0.0 if mut == "no_delay" else min(del_h)
            known = asym / 2 if mut != "no_asymmetry" else 0.0
            if not stepped:
                # One raw pair; the step removes the epoch, the servo the rest.
                err -= ms - delay - known
                stepped, del_h, off_h = True, [], []
            else:
                off_h = (off_h + [ms - delay - known])[-width:]
                off = statistics.median(off_h)
                if mut != "no_integral":
                    integ = max(-100e3, min(100e3, integ - ki * off * DT))
                if not (mut == "freeze_after_lock" and tq == "LOCKED"):
                    adj = max(-100e3, min(100e3, integ - kp * off))
                if tq != "UNSYNC" and mut != "freeze_after_lock":
                    # Slew limit: never more than 40 ppm away from the learned rate.
                    adj = max(integ - 40e3, min(integ + 40e3, adj))
                good = good + 1 if abs(off) < 400 else 0
                if good >= 8:
                    tq = "LOCKED"
                    if locked_at is None:
                        locked_at = r["lock"] = t
                elif abs(off) > 800 and tq == "LOCKED":
                    tq = "HOLDOVER"
        else:
            good, off_h, del_h = 0, [], []
            if tq == "LOCKED":
                tq = "HOLDOVER"
            adj = 0.0 if mut == "holdover_rate_zero" else integ
        osc += ramp * DT if 18 <= t < 28 else 0.0
        osc += rng.gauss(0, 5.0 * DT ** 0.5)        # frequency random walk
        before, err = err, err + (osc + adj) * DT
        worst = max(abs(before), abs(err))
        if trace is not None:
            trace.append((t, err, osc + adj, tq))
        if T_LOCK <= t < min(lost, END[level]):
            tq_n += 1
            tq_bad += tq != "LOCKED"
            r["unlocked"] = tq_bad / tq_n
        if locked_at is None:
            continue
        r["rate"] = max(r["rate"], abs(osc + adj))
        if lost <= t < back:
            r["hold"] = max(r["hold"], worst)
        elif back <= t < back + T_RELOCK:
            if worst > LIM_ERR or tq != "LOCKED":
                last_bad = t + DT - back
            r["relock"] = last_bad or 0.0
        elif t >= T_LOCK:
            r["steady"] = max(r["steady"], worst)
        if tq == "LOCKED":
            r["dishonest"] = max(r["dishonest"], worst)
    return r


LIMITS = (("lock", T_LOCK, 1, "s"), ("steady", LIM_ERR, 1, "ns"), ("dishonest", LIM_ERR, 1, "ns"),
          ("unlocked", 1 - MIN_AVAIL, 1, "1"), ("rate", LIM_RATE, 1, "ppb"), ("hold", LIM_HOLD, 2, "ns"), ("relock", T_RELOCK, 2, "s"))


def table(level, runs, **kw):
    rows = [run(s, level, **kw) for s in range(runs)]
    for name, lim, lvl, unit in LIMITS:
        if lvl <= level:
            v = sorted(x[name] for x in rows)
            print(f"  {name:9s} limit {lim:8.2f} {unit:3s} median {v[len(v)//2]:9.2f} "
                  f"p99 {v[int(len(v)*.99)]:9.2f} worst {v[-1]:9.2f} "
                  f"fails {sum(x >= lim for x in v)}/{runs}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, default=2)
    ap.add_argument("--runs", type=int, default=500)
    ap.add_argument("--gains", action="store_true")
    ap.add_argument("--mutants", action="store_true")
    a = ap.parse_args()
    table(a.level, a.runs)
    if a.gains:
        for kp in (0.5, 1.0, 2.0, 2.8, 4.0, 5.6, 8.0):
            line = []
            for z in (0.1, 0.25, 0.5, 1.0):
                bad = sum(any(x[n] >= lim for n, lim, lv, _ in LIMITS if lv <= a.level)
                          for x in (run(s, a.level, kp, z * kp * kp) for s in range(a.runs)))
                line.append(f"ki={z}kp^2: {bad:4d}")
            print(f"  kp={kp:3.1f}/s failing runs of {a.runs}:", "  ".join(line))
    if a.mutants:
        for m in ("no_delay", "no_correction", "no_asymmetry",
                  "no_filter", "holdover_rate_zero", "no_integral", "freeze_after_lock"):
            rows = [run(s, a.level, mut=m) for s in range(a.runs)]
            print(f"  {m:20s} fails " + ", ".join(
                f"{n} {sum(x[n] >= lim for x in rows)}" for n, lim, lv, _ in LIMITS if lv <= a.level))


if __name__ == "__main__":
    main()
