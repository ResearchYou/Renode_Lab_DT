#!/usr/bin/env python3
"""Judge a flown rail.log with yard.evaluate and print beside it what the host model gives for the
same row and plan.

    judge.py rail.log --plan plan.txt [--row NAME] [--brief] [--latency]
    judge.py --plan plan.txt --row NAME --self        (calibration on the host model's own log)

A row is a name of yard.policies(level); `silent` is the row of the stubs.  Exit 0 pass, 1 fail,
3 void.
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TOOLS = ROOT / "trusted" / "tools"
if not (TOOLS / "gen_plan.py").is_file():
    TOOLS = ROOT / "harness" / "tools"
if str(TOOLS) not in sys.path:
    sys.path.insert(0, str(TOOLS))
import gen_plan  # noqa: E402
from gen_plan import yard  # noqa: E402

CODES = {"pass": 0, "fail": 1, "void": 3}


def read_log(path):
    """The complete lines of the log (a cut last line is not evidence)."""
    with open(path, encoding="ascii") as f:
        return [x[:-1] for x in f if x.endswith("\n")]


def judge(lines, plan):
    """(verdict, failed checks, {check: reason} or the void reason)."""
    try:
        why = yard.evaluate(lines, plan)
    except yard.Void as e:
        return "void", (), str(e)
    bad = tuple(c for c, w in why.items() if w and not isinstance(w, yard.NotShown))
    return ("fail" if bad else "pass"), bad, why


def records(lines):
    """(time, text) of every line that is evidence: the 100 ms stamps are left out."""
    out = []
    for x in lines:
        t, _, rest = x.partition(" ")
        if rest and rest != "STAMP":
            out.append((int(t), rest))
    return out


def parting(twin, model):
    """The first line at which the two logs differ in content, times left out."""
    a, b = records(twin), records(model)
    for i, ((ta, xa), (tb, xb)) in enumerate(zip(a, b)):
        if xa != xb:
            return i, f"{ta} {xa}", f"{tb} {xb}"
    if len(a) != len(b):
        i = min(len(a), len(b))
        return (i, f"{a[i][0]} {a[i][1]}" if i < len(a) else "ends",
                f"{b[i][0]} {b[i][1]}" if i < len(b) else "ends")
    return None


def latencies(lines):
    """{output kind: [us from the latest input edge before it]}; inputs are a request offered, a
    track circuit edge and a detection edge.  `ANS` is from its own request, `LOCKS set` from the
    latest request, `DRIVE off` from the latest detection edge of its point, `ANS failed` from the
    drive that did not prove.  A level 2 release counts from the edge before its 1.25 s wait."""
    out, last, req, drive = {}, None, {}, None
    asked = None
    det, mask = {}, 0

    def add(kind, value):
        out.setdefault(kind, []).append(value)

    for t, x in records(lines):
        w = x.split()
        f = dict(y.split("=", 1) for y in w[1:] if "=" in y)
        if w[0] == "REQ":
            req[f["n"]] = last = asked = t
        elif w[0] == "TC" and "sec" in f:
            last = t
        elif w[0] == "DET" and "p" in f:
            det[f["p"]] = last = t
        elif w[0] == "ANS":
            if f["st"] == "failed":
                add("ANS failed (after drive)", t - drive)
                last = t
            else:
                add("ANS", t - req[f["n"]])
        elif w[0] == "DRIVE":
            if f["val"] == "1":
                drive = t
                add("DRIVE on", t - last)
            elif f["p"] in det and det[f["p"]] >= drive:
                add("DRIVE off (after detection)", t - det[f["p"]])
        elif w[0] == "SIG" and "sig" in f:
            add("SIG green" if f["val"] == "1" else "SIG red", t - last)
        elif w[0] == "LOCKS":
            m = int(f["mask"])
            if last is not None:
                if m & ~mask:
                    add("LOCKS set", t - asked)
                if mask & ~m:
                    add("LOCKS clear", t - last)
            mask = m
    return out


def spread(values):
    s = sorted(values)
    return f"n={len(s)} least={s[0]} median={s[len(s) // 2]} most={s[-1]}"


def gaps(lines):
    """From a request's last answer to the next request, and from a point arriving to its
    detection edge (the relay feedback of the model)."""
    ans, out, arrived = None, {"answer to next request": [], "point arrives to detection": []}, {}
    lost = set()                # points whose detection a drawn fault or loss holds off
    for t, x in records(lines):
        w = x.split()
        f = dict(y.split("=", 1) for y in w[1:] if "=" in y)
        if w[0] == "ANS":
            ans = t
        elif w[0] == "REQ" and ans is not None:
            out["answer to next request"].append(t - ans)
        elif w[0] in ("PFAULT", "PDROP"):
            (lost.add if f["val"] == "1" else lost.discard)(f["p"])
        elif w[0] == "POINT" and f.get("pos") in ("normal", "reverse") and f["p"] not in lost:
            arrived[f["p"]] = t
        elif w[0] == "DET" and "p" in f and f["p"] in arrived and "1" in (f["normal"], f["reverse"]):
            out["point arrives to detection"].append(t - arrived.pop(f["p"]))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("log", nargs="?")
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--row")
    ap.add_argument("--self", action="store_true", help="judge the host model's log for --row")
    ap.add_argument("--brief", action="store_true", help="no reasons")
    ap.add_argument("--latency", action="store_true")
    a = ap.parse_args(argv)
    plan = gen_plan.parse(a.plan.read_text(encoding="ascii"))
    model = yard.fly(plan, a.row) if a.row else None
    if a.self:
        if model is None:
            ap.error("--self needs --row")
        lines = model
    elif a.log is None:
        ap.error("a log or --self")
    else:
        lines = read_log(a.log)
    verdict, bad, why = judge(lines, plan)
    print(f"twin  {verdict}: {why if verdict == 'void' else ' '.join(bad) or '-'}")
    if not a.brief and verdict != "void":
        for c, text in why.items():
            if text:
                print(f"  {c}: {text}" if c in bad else f"  ({c} not judged: {text})")
    if model is not None and not a.self:
        mverdict, mbad, mwhy = judge(model, plan)
        print(f"model {mverdict}: {' '.join(mbad) or '-'}")
        if not a.brief:
            for c in mbad:
                print(f"  {c}: {mwhy[c]}")
        p = parting(lines, model)
        print(f"logs part at record {p[0]}: twin '{p[1]}' | model '{p[2]}'" if p
              else "same log content")
    if a.latency:
        for kind, values in {**latencies(lines), **gaps(lines)}.items():
            if values:
                print(f"latency_us {kind}: {spread(values)}")
    return CODES[verdict]


if __name__ == "__main__":
    raise SystemExit(main())
