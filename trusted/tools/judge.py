#!/usr/bin/env python3
"""Judge a flown bus.log with the host model's `evaluate`, and compare it with the model's own
flight of the same variant on the same plan.

    judge.py bus.log --plan plan.json [--variant NAME] [--show]

NAME is a mutant or alternative of bus.py ("reference" for the plain firmware). Prints the failed
checks of both sides and, where the two frame sequences part, the first differing frame.
Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import bus  # noqa: E402


def read_log(path):
    """The complete lines of a log: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def failed(result):
    return tuple(c for c, why in result.items() if why)


def frame_key(f):
    t0, t1, who, ftype, dst, src, data, good = f
    return (who, ftype, dst, src, len(data), good)


def parting(twin, model):
    """Index of the first frame that differs between the two logs (None: the same sequence)."""
    a, b = bus.parse(twin)[0], bus.parse(model)[0]
    for i, (x, y) in enumerate(zip(a, b)):
        if frame_key(x) != frame_key(y):
            return i, a, b
    if len(a) != len(b):
        return min(len(a), len(b)), a, b
    return None


def show_frame(f):
    t0, t1, who, ftype, dst, src, data, good = f
    return f"t={t1} {who} type={ftype} {src}->{dst} len={len(data)}{'' if good else ' BAD'}"


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--variant")
    ap.add_argument("--show", action="store_true", help="each failed check's first reason")
    a = ap.parse_args(argv)
    plan = bus.load_plan(a.plan)
    lines = read_log(a.log)
    result, _, verdict = bus.evaluate(lines, plan)
    print(f"twin  {verdict}: {' '.join(failed(result)) or '-'}")
    if a.show:
        for c in failed(result):
            print(f"  {c}: {result[c]}")
    if a.variant:
        model = bus.fly(plan["level"], plan, a.variant)
        mres, _, mverdict = bus.evaluate(model, plan)
        print(f"model {mverdict}: {' '.join(failed(mres)) or '-'}")
        if a.show:
            for c in failed(mres):
                print(f"  {c}: {mres[c]}")
        p = parting(lines, model)
        if p:
            i, x, y = p
            print(f"ring parts at frame {i}: twin {show_frame(x[i]) if i < len(x) else 'ends'} | "
                  f"model {show_frame(y[i]) if i < len(y) else 'ends'}")
        else:
            print("same frame sequence")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
