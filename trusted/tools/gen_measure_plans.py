#!/usr/bin/env python3
"""The plans of step 1's measurements (sw02), all drawn from fixed seeds.

    gen_measure_plans.py DIR
"""
from __future__ import annotations

import random
import sys
from pathlib import Path

import gen_plan


def life(kind, t_f, *, worker=1, w_us=None, site=0, code=0, jobs=(), ack_us=None, cut=None):
    return {"kind": kind, "t_f": t_f, "site": site, "worker": worker, "id": worker, "code": code,
            "ack_us": ack_us, "cut": cut, "w_us": w_us, "jobs": list(jobs)}


def others(r, worker, until):
    """Healthy jobs on the two other workers."""
    out = []
    for j in (1, 2, 3):
        t = r.randint(500, 3000)
        while j != worker and t < until:
            d = r.randint(2000, 12_000)
            out.append((t, d, j, j))
            t += d + r.randint(1500, 6000)
    return sorted(out)


def deep():                       # Q1: 30 overflows, 10 a worker
    r = random.Random(101)
    out = []
    for n in range(30):
        t_f, worker = r.randint(5000, 25_000), n % 3 + 1
        out.append(life("overflow", t_f, worker=worker, w_us=30_000,
                        jobs=others(r, worker, t_f + 30_000)))
    return out


def alone():                      # Q1 control: the same overflows with no other job running
    return [dict(x, jobs=[]) for x in deep()]


def entry():                      # Q2: 100 faults of each instruction kind
    r = random.Random(102)
    out = []
    for n in range(300):
        kind = ("illegal_t", "illegal_i", "panic")[n % 3]
        worker, t_f = n // 3 % 3 + 1, r.randint(3000, 15_000)
        out.append(life(kind, t_f, worker=worker, w_us=8000, site=n % 8, code=r.randint(1, 250),
                        jobs=others(r, worker, t_f)))
    return out


def hang(seed, count, w_us):      # Q2 lateness, Q3
    r = random.Random(seed)
    out = []
    for n in range(count):
        worker, t_f = n % 3 + 1, r.randint(3000, 30_000)
        out.append(life("hang", t_f, worker=worker, w_us=w_us,
                        jobs=others(r, worker, t_f + w_us)))
    return out


def healthy():                    # Q2: the longest healthy job under the draw's durations
    out, seed, jobs = [], 1, 0
    w = gen_plan.model()
    while jobs < 1200:
        drawn = w.draw(seed, 2)["lives"][0]
        quiet = dict(drawn, kind="none", t_f=200_000)
        kept = [(t, d, j, j) for t, d, j in gen_plan.jobs_of(w, quiet, 140_000)]
        out.append(life("none", 200_000, w_us=140_000, jobs=kept))
        jobs += len(kept)
        seed += 1
    return out


def cut():                        # Q4: a complete crash, then a cut after 0..9 words, then a look
    out = [life("illegal_t", 5000, w_us=10_000, site=7)]
    for n in range(10):
        out.append(life("illegal_t", 5000, w_us=10_000, site=n % 8, cut=n))
    return out + [life("none", 5000, w_us=5000)]


def selfreset():                  # Q4: a firmware that resets itself
    return [life("illegal_t", 5000, w_us=10_000, site=n) for n in range(3)] + [
        life("none", 5000, w_us=5000)]


def peek():                       # Q5
    return [life("illegal_t", 5000, w_us=10_000, site=3), life("panic", 5000, w_us=10_000, code=77),
            life("hang", 5000, w_us=80_000), life("none", 5000, w_us=5000)]


def spin():                       # Q6: 3.3 virtual seconds, no fault
    return [life("none", 3_200_000, w_us=100_000)]


def short():                      # the first pod: two lives
    return [life("illegal_t", 20_000, w_us=30_000, site=2, jobs=[(2000, 8000, 2, 2)]),
            life("none", 20_000, w_us=30_000, ack_us=10_000)]


PLANS = {"short": (short, 1, 1), "deep": (deep, 1, 1), "alone": (alone, 1, 1), "entry": (entry, 1, 1),
         "late": (lambda: hang(103, 100, 75_000), 1, 1), "healthy": (healthy, 1, 1),
         "sup50": (lambda: hang(104, 20, 80_000), 1, 1),
         "sup80": (lambda: hang(104, 20, 110_000), 1, 1),
         "sup90": (lambda: hang(104, 20, 120_000), 1, 1),
         "sup100": (lambda: hang(104, 20, 130_000), 1, 1),
         "sup110": (lambda: hang(104, 20, 140_000), 1, 1),
         "cut": (cut, 1, 1), "selfreset": (selfreset, 1, 1), "peek1": (peek, 1, 1),
         "peek0": (peek, 1, 0), "spin": (spin, 0, 1)}


def main(argv) -> int:
    out = Path(argv[0])
    out.mkdir(parents=True, exist_ok=True)
    for name, (make, marks, once) in PLANS.items():
        lives = make()
        plan = {"level": 2, "w_us": 150_000, "lives": lives}
        (out / f"{name}.txt").write_text(gen_plan.text_of(plan, marks=marks, once=once), "ascii")
    for seed in range(1, 21):
        (out / f"seed{seed}.txt").write_text(gen_plan.text_of(gen_plan.plan_of(seed, 2)), "ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
