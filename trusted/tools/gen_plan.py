#!/usr/bin/env python3
"""The bench's plan of one seed, from the host model's draw (imported from the hub, not copied).

    gen_plan.py --seed N --level 2 --out plan.txt
    STACKWATCH_MODEL_DIR overrides where watch.py is read from.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

MODEL_DIR = os.environ.get("STACKWATCH_MODEL_DIR",
                           str(Path.home() / "Renode_Lab_DT-factory/factory/plans/stackwatch"))
GAP_US = 1000        # between two jobs of one worker, and before the dying job
LONG_US = 36_000     # the draw's near-longest job: placed first, never dropped for a shorter one


def model():
    sys.dont_write_bytecode = True
    if MODEL_DIR not in sys.path:
        sys.path.insert(0, MODEL_DIR)
    import watch
    return watch


def jobs_of(w, life, w_us):
    """The life's healthy jobs as the bench can dispatch them: one at a time on a worker.

    The model's draw lets two jobs of one worker overlap and lets a job run into the dying job's
    instant; a worker does one job at a time, so those are dropped (docs/SPEC-DELTA-sw02.md)."""
    end = life["t_f"] + w_us
    drawn = life["jobs"] if end <= 320_000 else w._more_jobs(life)
    drawn = [j for j in drawn if j[0] < end]
    dying = life["job"] if life["kind"] in ("illegal_t", "panic", "overflow", "hang") else None
    kept = []
    for start, dur, worker in sorted(drawn, key=lambda j: (j[1] < LONG_US, j[0])):
        if worker == dying and start + dur + GAP_US > life["t_f"]:
            continue
        if all(worker != k[2] or start + dur + GAP_US <= k[0] or k[0] + k[1] + GAP_US <= start
               for k in kept):
            kept.append((start, dur, worker))
    return sorted(kept)


def plan_of(seed, level):
    """The model's plan with the two things only the bench needs: who is acknowledged, and jobs."""
    w = model()
    p = w.draw(seed, level)
    lives = []
    for n, life in enumerate(p["lives"]):
        lives.append({
            "kind": life["kind"], "t_f": life["t_f"], "site": life["site"], "worker": life["job"],
            "id": life["ids"][life["job"] - 1], "code": life["code"],
            "ack_us": life["ack_us"] if w._held(p, n) else None, "cut": life["cut"],
            "jobs": [(t, d, j, life["ids"][j - 1]) for t, d, j in jobs_of(w, life, p["w_us"])],
        })
    return {"level": level, "w_us": p["w_us"], "lives": lives}


def text_of(plan, *, marks=0, once=1, program_us=500):
    out = ["PUMPPLAN 1", f"level {plan['level']}", f"w_us {plan['w_us']}",
           f"program_us {program_us}", f"marks {marks}", f"once {once}"]
    jobs = []
    for n, lf in enumerate(plan["lives"]):
        row = (f"life {n} kind={lf['kind']} t_f={lf['t_f']} site={lf['site']} worker={lf['worker']}"
               f" id={lf['id']} code={lf['code']}")
        for key in ("w_us", "ack_us", "cut"):
            if lf.get(key) is not None:
                row += f" {key}={lf[key]}"
        out.append(row)
        jobs += [f"job {n} {t} {d} {j} {i}" for t, d, j, i in lf["jobs"]]
    return "\n".join(out + jobs + ["END"]) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, choices=(1, 2), default=2)
    ap.add_argument("--marks", type=int, default=0)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    a.out.write_text(text_of(plan_of(a.seed, a.level), marks=a.marks), encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
