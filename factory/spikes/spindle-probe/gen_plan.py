#!/usr/bin/env python3
"""Plan of one run from a seed (standard library only): gen_plan.py KIND SEED [STEP_US]."""
import random
import sys

from plant import draw_motor


def plan(kind, seed, step_us=10):
    rng = random.Random(seed * 7919 + 17)
    m = draw_motor(seed)
    out = [f"# {kind} seed {seed}", f"step_us {step_us}", "log_us 1000",
           "motor " + " ".join(f"{m[k]:.7g}" for k in ("r", "l", "ke", "j", "b", "tc"))]
    ev = []

    def at(t, what, arg=None):
        ev.append((int(round(t * 1e6)), what, arg))

    if kind == "whole":
        at(0.0, "load", rng.randint(10, 20))
        at(0.5, "cmd", rng.randint(30, 45) * 100)
        at(2.5 + rng.random() * 0.2, "cmd", rng.randint(55, 65) * 100)
        at(4.3 + rng.random() * 0.2, "load", rng.randint(25, 35))
        at(5.8 + rng.random() * 0.2, "cmd", rng.randint(20, 40) * 100)
        at(7.5 + rng.random() * 0.2, "load", rng.randint(5, 15))
        jam = 9.0 + rng.random() * 0.4
        at(jam, "jam")
        at(jam + 0.8, "release")
        at(jam + 1.5, "cmd", rng.randint(30, 60) * 100)
        end = 13.0
    elif kind == "lat":
        at(0.0, "load", 10)
        at(0.05, "dyno", 1200)
        at(0.05, "cmd", 3000)
        at(8.65, "dyno", 6000)
        at(10.45, "dyno", 10000)
        at(11.55, "dyno", 20000)
        at(11.75, "dyno", 40000)
        at(11.95, "dyno", 80000)
        end = 12.0
    elif kind == "cost":
        at(0.0, "load", 15)
        at(0.1, "cmd", 5000)
        at(5.0, "load", 30)
        end = 10.0
    elif kind == "q1":
        end = 0.1
    else:
        raise SystemExit("unknown kind " + kind)
    out += [f"{t} {w}" + ("" if a is None else f" {a}") for t, w, a in ev]
    out.append(f"end_us {int(end * 1e6)}")
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    sys.stdout.write(plan(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) if len(sys.argv) > 3 else 10))
