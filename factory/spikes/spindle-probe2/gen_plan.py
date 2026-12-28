#!/usr/bin/env python3
"""Probe plans of mt02 (P1, P2): gen_plan.py KIND SEED STEP_US L_mH."""
import random
import sys

NOMINAL = {"r": (1.0, 0.10), "l": (1.0e-3, 0.10), "ke": (0.010, 0.05), "j": (2.0e-5, 0.15),
           "b": (5.0e-6, 0.20), "tc": (0.005, 0.20)}


def plan(kind, seed, step_us, l_mh):
    rng = random.Random(seed)
    m = {k: v * (1.0 + t * (2 * rng.random() - 1)) for k, (v, t) in NOMINAL.items()}
    m["l"] *= l_mh
    out = [f"# {kind} seed {seed}", f"step_us {step_us}", "log_us 1000",
           "motor " + " ".join(f"{m[k]:.7g}" for k in ("r", "l", "ke", "j", "b", "tc")),
           "comp_ma 6000"]
    if kind == "cost":
        ev, end = ["0 load 15", "100000 cmd 5000", "2500000 load 30"], 5000000
    elif kind == "lat":
        ev, end = ["0 load 10", "50000 dyno 4000", "50000 cmd 4000"], 2650000
    elif kind == "spin":
        ev, end = [], 500000
    elif kind == "boot":
        ev, end = [], 10000
    else:
        raise SystemExit("unknown kind")
    return "\n".join(out + ev + [f"end_us {end}"]) + "\n"


if __name__ == "__main__":
    sys.stdout.write(plan(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), float(sys.argv[4])))
