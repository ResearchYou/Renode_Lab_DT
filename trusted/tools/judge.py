#!/usr/bin/env python3
"""Judge a flown bench.log with parti.evaluate, beside parti.py's own flight of the same row.

    judge.py RUNDIR [--row NAME]            # bench.log, plan.json, syms.json, renode.log
    judge.py --log FILE --plan plan.json    # a bare log, model addresses (calibration)

A run that its budget stopped (rc.txt: timeout's 124) before half of the plan, by the bench's
last STAMP, is the firmware's: it fails run-completes and nothing else is judged. Stopped later,
or cut for another reason, it is void (labkit.completion's rule; SPEC section 5).

NAME is a row of parti.py ("reference" for the plain smoke firmware). The address constants of
the module parti are set from the ELF's symbols (syms.json) for the twin's log only; parti.py
itself is never changed. Prints the failed checks of both sides and the first line at which the
two logs part. Exit 0 pass, 1 fail, 3 void.
"""
import argparse
import contextlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gen_plan  # noqa: E402

parti = gen_plan.parti


@contextlib.contextmanager
def addresses(syms):
    """parti's address constants, and what follows from them, from the build's symbols."""
    if not syms:
        yield
        return
    names = ("SCRATCH", "NEIGH", "STACK_OBJ", "BELOW", "FAR", "PROTECTED")
    old = {n: getattr(parti, n) for n in names}
    parti.SCRATCH, parti.NEIGH = syms["scratch"], syms["neigh"]
    parti.STACK_OBJ, parti.BELOW = syms["stack"], syms["stack"] - 4
    parti.FAR = syms["far"]
    parti.PROTECTED = ((parti.NEIGH, 64), (parti.BELOW, 4), (parti.FAR, 4), (parti.VALVE, 4))
    try:
        yield
    finally:
        for n, v in old.items():
            setattr(parti, n, v)


def read_log(path):
    """The complete lines of a log: a cut last line (a killed run) is not a record."""
    with open(path, encoding="ascii") as f:
        return [x.rstrip("\n") for x in f if x.endswith("\n")]


def judge(lines, plan, syms=None):
    """(verdict, failed checks in parti's order, {check: reason})."""
    with addresses(syms):
        try:
            why = parti.evaluate(lines, plan)
        except (parti.Void, ValueError, KeyError, IndexError) as e:
            return "void", (), {"void": str(e)}
    bad = tuple(c for c, w in why.items() if w)
    return ("fail" if bad else "pass"), bad, {c: why[c] for c in bad}


def stopped_by_budget(rc_text, lines, plan):
    """The last STAMP's time if the budget stopped a booted run before half of its plan."""
    stamps = [int(x.split()[0]) for x in lines if x.endswith(" STAMP")]
    booted = bool(lines) and " MODEL " in lines[0]
    if rc_text.split()[:1] == ["rc=124"] and booted and stamps and stamps[-1] < plan.end / 2:
        return stamps[-1]
    return None


def judge_run(directory):
    """One flown row: void without the bench's finishing marker (Renode exits 0 after a C#
    compile error), after a bench error, or without the MODEL line; but see stopped_by_budget."""
    d = Path(directory)
    plan = gen_plan.from_json((d / "plan.json").read_text())
    log, syms, renode = d / "bench.log", d / "syms.json", d / "renode.log"
    text = renode.read_text(errors="replace") if renode.exists() else ""
    if not log.exists() or not syms.exists():
        return plan, ("void", (), {"void": "no bench.log or syms.json"}), []
    lines = read_log(log)
    rc = d / "rc.txt"
    if "PARTI BENCH ERROR" not in text and "PARTI_BENCH_FINISHED" not in text and rc.exists():
        last = stopped_by_budget(rc.read_text(), lines, plan)
        if last is not None:
            why = f"stopped by its budget at {last} of {plan.end} us"
            return plan, ("fail", ("run-completes",), {"run-completes": why}), lines
    if "PARTI_BENCH_FINISHED" not in text or "PARTI BENCH ERROR" in text:
        return plan, ("void", (), {"void": "no finishing marker, or a bench error"}), lines
    return plan, judge(lines, plan, json.loads(syms.read_text())), lines


def events(lines, plan):
    """The lines that say what happened, without times and addresses."""
    out = []
    for line in lines:
        w = line.split()
        if len(w) < 2 or w[1] in ("HEART", "STAMP", "END", "MODEL"):
            continue
        if w[1] == "VALVE":
            if w[2] != "v=1999":
                continue
        f = dict(x.split("=", 1) for x in w[2:] if "=" in x)
        for k in ("tid", "addr"):
            f.pop(k, None)
        if w[1] == "PEEK":
            f["w"] = "secret" if int(f["w"], 16) == plan.secret else "other"
        text = w[1] + " " + " ".join(f"{k}={v}" for k, v in f.items())
        if w[1] in ("TOUCH", "VALVE"):
            text = " ".join(w[1:])
        out.append((text.strip(), line))
    return out


def parting(twin, model, plan):
    """None, or (twin's line, model's line) where their content first differs."""
    a, b = events(twin, plan), events(model, plan)
    for i in range(max(len(a), len(b))):
        x = a[i] if i < len(a) else ("", "(end)")
        y = b[i] if i < len(b) else ("", "(end)")
        if x[0] != y[0]:
            return x[1], y[1]
    return None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path, nargs="?")
    ap.add_argument("--row", default="reference")
    ap.add_argument("--log", type=Path)
    ap.add_argument("--plan", type=Path)
    a = ap.parse_args(argv)
    if a.log:
        plan = gen_plan.from_json(a.plan.read_text())
        lines = read_log(a.log)
        verdict, bad, why = judge(lines, plan)
    else:
        plan, (verdict, bad, why), lines = judge_run(a.run)
    model = parti.fly(plan, a.row)
    _, model_bad, _ = judge(model, plan)
    print(f"twin  {verdict:4s} failed: {' '.join(bad) or 'none'}")
    print(f"model {a.row} failed: {' '.join(model_bad) or 'none'}")
    for c, w in why.items():
        print(f"  {c}: {w}")
    part = parting(lines, model, plan)
    if part:
        print(f"first parting: twin '{part[0]}' | model '{part[1]}'")
    print("SAME" if verdict != "void" and bad == model_bad else "DIFFER")
    return {"pass": 0, "fail": 1, "void": 3}[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
