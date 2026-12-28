#!/usr/bin/env python3
"""D4: each wrong row and alternative at seeds 1 to 20 with five tick phases.

    phases.py [--first 1] [--runs 20] [--jobs 4]

Prints each row/check whose pass/fail changes with the phase, with the seeds and phases.
"""
import argparse
import multiprocessing
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import motor  # noqa: E402


def one(args):
    level, name, kind, o, seed, phase = args
    oo = dict(o)
    oo["phase_us"] = phase
    log = motor.simulate(level, seed, oo)
    res = motor.evaluate(log, motor.plan_text(level, seed), level)
    checks = motor.CHECKS_1 if level == 1 else motor.CHECKS_2
    return level, kind, name, seed, phase, tuple(c for c in checks if not res[c][0])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--runs", type=int, default=20)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args(argv)
    jobs = []
    for level in (1, 2):
        for kind, table in (("wrong", motor.WRONG), ("alternative", motor.ALTERNATIVES)):
            for name, (levels, o) in table.items():
                if level not in levels:
                    continue
                for seed in range(a.first, a.first + a.runs):
                    for phase in motor.PHASES:
                        jobs.append((level, name, kind, o, seed, phase))
    with multiprocessing.get_context("fork").Pool(a.jobs) as pool:
        rows = pool.map(one, jobs, chunksize=8)
    by = defaultdict(dict)
    for level, kind, name, seed, phase, failed in rows:
        by[(level, kind, name, seed)][phase] = set(failed)
    changed = defaultdict(lambda: defaultdict(dict))
    for (level, kind, name, seed), phases in by.items():
        checks = motor.CHECKS_1 if level == 1 else motor.CHECKS_2
        for c in checks:
            states = {p: c in f for p, f in phases.items()}
            if len(set(states.values())) > 1:
                changed[(level, kind, name)][c][seed] = states
    print(f"phases {list(motor.PHASES)}, seeds {a.first}..{a.first + a.runs - 1}")
    for (level, kind, name), checks in sorted(changed.items()):
        for c, seeds in sorted(checks.items()):
            first = min(seeds)
            states = seeds[first]
            failp = [p for p, f in states.items() if f]
            passp = [p for p, f in states.items() if not f]
            print(f"PHASE L{level} {kind} {name} check={c} seeds={len(seeds)}/{a.runs} "
                  f"example seed={first} fail_phases={failp} pass_phases={passp}")
    if not changed:
        print("no verdict changes with the tick's phase")
    return 0


if __name__ == "__main__":
    sys.exit(main())
