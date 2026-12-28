#!/usr/bin/env python3
"""Judge a flown motor.log with the host model's `evaluate`, and compare it with the model's
own flight of the same variant on the same plan.

    judge.py motor.log --plan plan.txt [--variant NAME] [--show] [--parting]

NAME is a wrong row of motor.py (or "plain"). Prints the failed checks of both sides and where
the H/B/C event sequences part. Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hub import motor  # noqa: E402

LOAD_LIMIT = 0.50
LOAD_SPAN_US = 500_000
ORDER = ("no-start", "commutation", "speed-band", "stop", "stall-trip", "hall-trip", "restart",
         "peak-current", "over-current-time", "overshoot", "run-completes")


def read_log(path):
    """The complete lines of a log: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii", errors="replace") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def load(lines):
    """(instructions, instructions of a never-idle processor, seconds) between the first and the
    last LOAD line, which the model writes with every STAMP; None under LOAD_SPAN_US."""
    rows = [w for w in (x.split() for x in lines) if len(w) == 4 and w[1] == "LOAD"]
    if len(rows) < 2 or int(rows[-1][0]) - int(rows[0][0]) < LOAD_SPAN_US:
        return None
    span = int(rows[-1][0]) - int(rows[0][0])
    instr = int(rows[-1][2]) - int(rows[0][2])
    capacity = span * int(rows[0][3])
    return instr, capacity, span / 1e6


def plan_info(plan_lines):
    level = seed = None
    for ln in plan_lines:
        p = ln.split()
        if ln.startswith("# steadycut") and len(p) >= 6 and p[2] == "level":
            level, seed = int(p[3]), int(p[5])
    return level, seed


def missing_trusted(lines, plan_lines):
    """Trusted lines a non-void run has: INIT, every planned C event, END, a STAMP."""
    out = []
    words = [x.split() for x in lines]
    if not any(len(w) > 1 and w[1] == "INIT" for w in words):
        out.append("INIT")
    if not any(len(w) > 1 and w[1] == "END" for w in words):
        out.append("END")
    if not any(len(w) > 1 and w[1] == "STAMP" for w in words):
        out.append("STAMP")
    events, _ = motor.read_plan(plan_lines)
    got = [(int(w[0]), w[2], int(w[3]) if len(w) > 3 else 0, int(w[4]) if len(w) > 4 else 0)
           for w in words if len(w) > 2 and w[1] == "C"]
    i = 0
    for t, kind, a, b in events:
        want = (t, kind, a, b)
        while i < len(got) and got[i] != want:
            i += 1
        if i >= len(got):
            out.append(f"C {kind} {a} {b}@{t}")
        else:
            i += 1
    return out


def failed(result):
    return tuple(c for c in ORDER if c in result and not result[c][0])


def judge(lines, plan_lines, level=None):
    if level is None:
        level, _ = plan_info(plan_lines)
    res = motor.evaluate(lines, plan_lines, level)
    verdict = "pass" if not failed(res) else "fail"
    miss = missing_trusted(lines, plan_lines)
    if miss:
        verdict = "void"
    return res, miss, verdict


def variant_options(name):
    if name in ("plain", "reference", ""):
        return {}
    return motor.WRONG[name][1]


def model_log(plan_lines, variant):
    level, seed = plan_info(plan_lines)
    return motor.simulate(level, seed, variant_options(variant))


def hbc(records):
    out = []
    for rec in records:
        if rec[1] == "H":
            out.append(("H", rec[2]))
        elif rec[1] == "B":
            out.append(("B", rec[2], rec[3], rec[4], rec[5]))
        elif rec[1] == "C":
            out.append(("C", rec[2], rec[3], rec[4]))
    return out


def parting(lines, model_records):
    twin = motor.parse_log(lines)
    # parse_log drops C; parse C directly too
    def allrec(lines_):
        out = []
        for line in lines_:
            p = line.split()
            if len(p) < 2:
                continue
            t, k = int(p[0]), p[1]
            if k == "H":
                out.append((t, "H", int(p[2])))
            elif k == "B":
                out.append((t, "B", int(p[2]), int(p[3]), int(p[4]), int(p[5])))
            elif k == "C":
                out.append((t, "C", p[2], int(p[3]), int(p[4])))
            elif k == "S":
                out.append((t, "S", float(p[3]), float(p[9]), int(p[10])))
        return out

    a = allrec(lines)
    b = [r for r in model_records if r[1] in ("H", "B", "C", "S")]
    # normalize model S/text records to same tuple shape
    bn = []
    for r in b:
        if r[1] == "S":
            bn.append((r[0], "S", r[2], r[3], r[4]))
        elif r[1] == "H":
            bn.append((r[0], "H", r[2]))
        elif r[1] == "B":
            bn.append((r[0], "B", r[2], r[3], r[4], r[5]))
        elif r[1] == "C":
            bn.append((r[0], "C", r[2], r[3], r[4]))
    ah = [x for x in a if x[1] != "S"]
    bh = [x for x in bn if x[1] != "S"]
    for i in range(max(len(ah), len(bh))):
        x = ah[i] if i < len(ah) else None
        y = bh[i] if i < len(bh) else None
        if x is None or y is None or x[1:] != y[1:]:
            return i, x, y, len(ah), len(bh)
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--variant", default="plain")
    ap.add_argument("--level", type=int)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--parting", action="store_true")
    a = ap.parse_args(argv)
    plan_lines = Path(a.plan).read_text(encoding="ascii").splitlines()
    lines = read_log(a.log)
    res, miss, verdict = judge(lines, plan_lines, a.level)
    print(f"twin  {verdict}: {' '.join(failed(res)) or '-'}"
          + (f" missing={' '.join(miss)}" if miss else ""))
    if a.show:
        for c in failed(res):
            print(f"  {c}: {res[c]}")
    if a.variant:
        mrec = model_log(plan_lines, a.variant)
        level, _ = plan_info(plan_lines)
        mres = motor.evaluate(mrec, plan_lines, level)
        print(f"model {'fail' if failed(mres) else 'pass'}: {' '.join(failed(mres)) or '-'}")
        if a.show:
            for c in failed(mres):
                print(f"  {c}: {mres[c]}")
        if a.parting:
            p = parting(lines, mrec)
            if p:
                i, x, y, na, nb = p
                print(f"HBC parts at event {i} (twin {na}, model {nb}): twin {x} | model {y}")
            else:
                print(f"same H/B/C sequence ({len([x for x in motor.parse_log(lines)])} records)")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())