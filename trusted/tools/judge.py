#!/usr/bin/env python3
"""Judge a flown stage.log with stage.evaluate and print beside it what stage.fly gives for the
same row and plan.

    judge.py stage.log --plan plan.txt [--row NAME] [--show]
    judge.py --plan plan.txt --row reference --self [--show]   (calibration on stage.fly's log)

Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE_MODEL = ROOT / "trusted" / "model"
HUB = Path(os.environ.get("SS_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/slidestage")))
MODEL_DIR = TREE_MODEL if (TREE_MODEL / "stage.py").exists() else HUB
TOOLS = ROOT / "trusted" / "tools"
for p in (str(MODEL_DIR), str(TOOLS)):
    if p not in sys.path:
        sys.path.insert(0, p)
import stage  # noqa: E402
import gen_plan  # noqa: E402

LOAD_LIMIT = stage.IDLE_LIMIT   # the processor is idle for at least half of the run


def read_log(path):
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def failed(result):
    return tuple(c for c, why in result.items() if why)


def judge(lines, plan):
    try:
        why = stage.evaluate(lines, plan)
    except stage.Void as e:
        return None, str(e), "void"
    bad = failed(why)
    return why, bad, ("fail" if bad else "pass")


def content(line):
    w = line.split(" ", 1)
    return w[1] if len(w) == 2 else line


def _records(lines):
    """Lines that are evidence, not the model's own 100 ms clock stamps (whose alignment differs
    because the twin offers its first request after boot)."""
    return [(i, x) for i, x in enumerate(lines) if len(x.split()) > 1 and x.split()[1] != "STAMP"]


def parting(twin, model):
    a = _records(twin)
    b = _records(model)
    for (ia, xa), (ib, xb) in zip(a, b):
        if content(xa) != content(xb):
            return ia, xa, xb
    if len(a) != len(b):
        if len(a) > len(b):
            i, x = a[len(b)]
            return i, x, "ends"
        i, x = b[len(a)]
        return i, "ends", x
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--row")
    ap.add_argument("--self", action="store_true", help="judge stage.fly's log for --row")
    ap.add_argument("--show", action="store_true")
    a = ap.parse_args(argv)
    plan = gen_plan.parse(Path(a.plan).read_text(encoding="ascii"))
    if a.self:
        if not a.row:
            ap.error("--self needs --row")
        lines = stage.fly(plan, stage.policies(plan.level)[a.row])
    else:
        lines = read_log(a.log)
    why, bad, verdict = judge(lines, plan)
    if verdict == "void":
        print(f"twin  void: {bad}")
    else:
        print(f"twin  {verdict}: {' '.join(bad) or '-'}")
        if a.show:
            for c in bad:
                print(f"  {c}: {why[c]}")
    if a.row and verdict != "void":
        model = stage.fly(plan, stage.policies(plan.level)[a.row])
        mwhy, mbad, mverdict = judge(model, plan)
        if mverdict == "void":
            print(f"model void: {mbad}")
        else:
            print(f"model {mverdict}: {' '.join(mbad) or '-'}")
            if a.show:
                for c in mbad:
                    print(f"  {c}: {mwhy[c]}")
            p = parting(lines, model)
            if p:
                i, x, y = p
                print(f"logs part at line {i}: twin {x} | model {y}")
            else:
                print("same log content")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
