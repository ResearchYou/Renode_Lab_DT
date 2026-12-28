#!/usr/bin/env python3
"""The bench's plan of one seed, from the host model's draw (trusted/model/watch.py).

    gen_plan.py --seed N --level 2 --out plan.txt
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

MODEL_DIR = str(Path(__file__).resolve().parents[1] / "model")


def model():
    sys.dont_write_bytecode = True
    if MODEL_DIR not in sys.path:
        sys.path.insert(0, MODEL_DIR)
    import watch
    return watch


def jobs_of(w, life, w_us):
    """The model's dispatch rule, for a life built by hand (gen_measure_plans.py)."""
    return w.dispatched(life, w_us)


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
            "stretch": life.get("stretch"),
            "jobs": [(t, d, j, life["ids"][j - 1]) for t, d, j in life["jobs"]],
        })
    return {"level": level, "w_us": p["w_us"], "lives": lives}


def text_of(plan, *, marks=0, once=1, program_us=500):
    out = ["PUMPPLAN 1", f"level {plan['level']}", f"w_us {plan['w_us']}",
           f"program_us {program_us}", f"marks {marks}", f"once {once}"]
    jobs = []
    for n, lf in enumerate(plan["lives"]):
        row = (f"life {n} kind={lf['kind']} t_f={lf['t_f']} site={lf['site']} worker={lf['worker']}"
               f" id={lf['id']} code={lf['code']}")
        for key in ("w_us", "ack_us", "cut", "stretch"):
            if lf.get(key) is not None:
                row += f" {key}={lf[key]}"
        out.append(row)
        jobs += [f"job {n} {t} {d} {j} {i}" for t, d, j, i in lf["jobs"]]
    return "\n".join(out + jobs + ["END"]) + "\n"


def plan_from_text(text):
    """What the validator reads of a PUMPPLAN 1 file (the plan that was flown, not a new draw)."""
    rows = text.splitlines()
    if len(rows) < 4 or rows[0] != "PUMPPLAN 1" or rows[-1] != "END":
        raise ValueError("not a complete PUMPPLAN 1 plan")
    plan = {"lives": [], "jobs": []}
    for row in rows[1:-1]:
        key, *w = row.split()
        if key == "life":
            kv = dict(x.split("=") for x in w[1:])
            life = {k: int(v) if k != "kind" else v for k, v in kv.items()}
            life.setdefault("ack_us", None)
            life.setdefault("cut", None)
            plan["lives"].append(life)
        elif key == "job":
            plan["jobs"].append(tuple(int(x) for x in w))
        else:
            plan[key] = int(w[0])
    return plan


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
