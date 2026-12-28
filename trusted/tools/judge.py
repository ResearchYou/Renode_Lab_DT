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


LOAD_LIMIT = 0.5             # the processor is idle for at least half of the run
LOAD_SPAN_US = 500_000       # virtual time between the first and the last STAMP to judge it on


def load(lines):
    """(instructions executed, instructions a never-idle processor executes, seconds) between the
    first and the last LOAD line, which the bench writes with every STAMP; None under LOAD_SPAN_US."""
    rows = [w for w in (x.split() for x in lines) if len(w) == 4 and w[1] == "LOAD"]
    if len(rows) < 2 or int(rows[-1][0]) - int(rows[0][0]) < LOAD_SPAN_US:
        return None
    span = int(rows[-1][0]) - int(rows[0][0])
    return int(rows[-1][2]) - int(rows[0][2]), span * int(rows[0][3]), span / 1e6


def failed(result):
    return tuple(c for c, why in result.items() if why)


def missing(lines, plan):
    """The planned events the model performs by the clock (die, join, killall) and did not log:
    without them the run says nothing about the firmware (SPEC section 5)."""
    logged = {(w[2], w[3] if len(w) > 3 else None) for w in (x.split() for x in lines)
              if len(w) > 2 and w[1] == "EV"}
    out = []
    for e in plan["events"]:
        if e["kind"] in ("die", "join") and (e["kind"], str(e["who"])) not in logged:
            out.append(f"EV {e['kind']} {e['who']}")
        elif e["kind"] == "killall" and ("killall", None) not in logged:
            out.append("EV killall")
    return out


def judge(lines, plan):
    """bus.evaluate, and void where a trusted line is missing: (result, measured, verdict)."""
    result, meas, verdict = bus.evaluate(lines, plan)
    cut = any(x.split()[1:2] == ["BUDGET"] for x in lines)    # the model's never_sleeps row
    if not cut and missing(lines, plan):
        verdict = "void"
    return result, meas, verdict


def judge_run(directory):
    """One flown row (run_cluster.sh's directory): as `judge`, void also without the model's
    finishing line in renode.log (Renode exits 0 after a C# compile error)."""
    d = Path(directory)
    plan = bus.load_plan(d / "plan.json")
    lines = read_log(d / "bus.log") if (d / "bus.log").exists() else []
    result, meas, verdict = judge(lines, plan)
    renode = d / "renode.log"
    if not renode.exists() or "BUS_PEER_FINISHED" not in renode.read_text(errors="replace"):
        verdict = "void"
    return plan, result, meas, verdict


def model_row(plan, variant):
    """The model's own flight of a variant on a plan; "level1" is the level 1 node on it."""
    if variant == "level1":
        log = bus.Sim(plan, bus.Node(1)).run()
    else:
        log = bus.fly(plan["level"], plan, variant)
    return log, bus.evaluate(log, plan)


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
    result, _, verdict = judge(lines, plan)
    print(f"twin  {verdict}: {' '.join(failed(result)) or '-'}")
    if a.show:
        for c in failed(result):
            print(f"  {c}: {result[c]}")
    if a.variant:
        model, (mres, _, mverdict) = model_row(plan, a.variant)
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
