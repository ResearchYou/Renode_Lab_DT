#!/usr/bin/env python3
"""Judge a flown reader.log with link.evaluate, and compare it with link.py's own flight of
the same variant on the same plan.

    judge.py reader.log --plan plan.json [--variant NAME] [--show]

NAME is a mutant or alternative of link.py ("reference" for the plain firmware). Prints the
failed checks of both sides and, where the two frame sequences part, the first differing frame.
Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = Path(os.environ.get("ML_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/meterlink")))
LOCAL = ROOT / "trusted/model"
for _p in (LOCAL, HUB):
    if (_p / "link.py").exists():
        sys.path.insert(0, str(_p))
        break
import link  # noqa: E402


def read_log(path):
    """The complete lines of a log: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def load_plan(path):
    with open(path, encoding="ascii") as f:
        return json.load(f)


def failed(result):
    return tuple(c for c, why in result.items() if why)


def _missing_frame(lines, plan, reason):
    """Why a long answer stopped short, when the log shows it: the frame the reader waited for was lost
    and never sent again, or was never sent at all. None when it did arrive or the step is not found."""
    found = re.match(r"t=(\d+)", str(reason))
    if not found or plan["level"] != 2:
        return None
    items, _ = link.parse(lines, plan)
    step_at, due, lost, arrived = None, 0, set(), set()
    for i, it in enumerate(items):
        if it[1] == "step":
            if step_at == int(found.group(1)):
                break
            step_at, lost, arrived = it[0], set(), set()
            if plan["steps"][it[2]]["kind"] == "connect":
                due = 0
        elif it[1] == "rx" and it[5] and it[2] == plan["addr"] and not it[3] & 1:
            send = (it[3] >> 1) & 7
            if items[i + 1:i + 2] == [(it[0], "ev", "dropped")]:
                lost.add(send)
                continue
            arrived.add(send)
            due += send == due % 8
    due %= 8
    if step_at != int(found.group(1)) or due in arrived:
        return None
    if due in lost:
        return f"N(S) {due} was lost and never sent again, and the later reads fail with it"
    return f"N(S) {due}, the next one due, was never sent, and the later reads fail with it"


def judge(lines, plan):
    """link.evaluate; a log without a trusted line (link.Void) is void, not a failure."""
    try:
        result, meas, verdict = link.evaluate(lines, plan)
    except link.Void as e:
        return {}, {"void": str(e)}, "void"
    if verdict == "fail" and "short" in str(result.get("long")):
        note = _missing_frame(lines, plan, result["long"])
        for check in ("retransmit", "long"):
            if note and result.get(check):
                result[check] = f"{result[check]}; {note}"
    return result, meas, verdict


def judge_run(directory):
    """One flown row (run_cluster.sh's directory): void without the model's finishing line
    in renode.log or without its first log line (Renode exits 0 after a C# compile error)."""
    d = Path(directory)
    plan = load_plan(d / "plan.json")
    lines = read_log(d / "reader.log") if (d / "reader.log").exists() else []
    result, meas, verdict = judge(lines, plan)
    renode = d / "renode.log"
    if not lines or not lines[0].endswith(" STAMP"):
        return plan, result, meas, "void"
    if not renode.exists() or "ML_PEER_FINISHED" not in renode.read_text(errors="replace"):
        verdict = "void"
    return plan, result, meas, verdict


def model_row(plan, variant="reference"):
    log = link.fly(plan, variant)
    result, meas, verdict = judge(log, plan)
    return log, result, meas, verdict


def frames_of(lines, plan):
    items, _ = link.parse(lines, plan)
    return [it for it in items if it[1] in ("tx", "rx")]


def frame_key(f):
    return (f[1], f[2], f[3], f[4], f[5])


def show_frame(f):
    t, kind, a, c, info, good = f
    cs = "none" if c is None else f"0x{c:02x}"
    ad = "none" if a is None else f"0x{a:02x}"
    return f"t={t} {kind} addr={ad} ctrl={cs} len={len(info)} info={info.hex() or '-'}" \
           + ("" if good else " BAD")


def parting(twin, model, plan):
    """Index of the first frame that differs between the two logs (None: same sequence)."""
    a, b = frames_of(twin, plan), frames_of(model, plan)
    for i, (x, y) in enumerate(zip(a, b)):
        if frame_key(x) != frame_key(y):
            return i, a, b
    if len(a) != len(b):
        return min(len(a), len(b)), a, b
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log")
    ap.add_argument("--plan", required=True)
    ap.add_argument("--variant")
    ap.add_argument("--show", action="store_true", help="each failed check's first reason")
    a = ap.parse_args(argv)
    plan = load_plan(a.plan)
    lines = read_log(a.log)
    result, meas, verdict = judge(lines, plan)
    if verdict == "void":
        print(f"twin  void: {meas.get('void', '')}")
    else:
        print(f"twin  {verdict}: {' '.join(failed(result)) or '-'}")
    if a.show:
        for c in failed(result):
            print(f"  {c}: {result[c]}")
    if a.variant:
        model, mres, mmeas, mverdict = model_row(plan, a.variant)
        if mverdict == "void":
            print(f"model void: {mmeas.get('void', '')}")
        else:
            print(f"model {mverdict}: {' '.join(failed(mres)) or '-'}")
        if a.show:
            for c in failed(mres):
                print(f"  {c}: {mres[c]}")
        if mverdict != "void" and verdict != "void":
            p = parting(lines, model, plan)
            if p:
                i, x, y = p
                xs = show_frame(x[i]) if i < len(x) else "ends"
                ys = show_frame(y[i]) if i < len(y) else "ends"
                print(f"frames part at frame {i}: twin {xs} | model {ys}")
            else:
                print("same frame sequence")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())