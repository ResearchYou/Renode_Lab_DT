#!/usr/bin/env python3
"""Judge a flown solar.log with solar.evaluate, and print beside it the host model's verdict
for the same row and draw.

    judge.py LOG [LOG2] --plan plan.txt [--row NAME] [--windows]
    judge.py --self --row NAME --level L --seed N [--base B]

A twin log is one run (one panel); with two logs the whole evaluation is judged.  One log
alone is judged on its own run, and a check whose situation belongs to the other run is not
shown.  --self judges the host model's own log lines (the calibration).
Exit 0 pass, 1 fail, 3 void.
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
from gen_plan import solar  # noqa: E402

CODES = {"pass": 0, "fail": 1, "void": 3}
MAXOUT = solar.MAXOUT


def read_log_text(raw):
    """Complete log lines converted to solar.fly_run tuples.  A cut last line is not evidence.
    OUT times are microseconds on the twin and become milliseconds by rounding down."""
    lines = []
    for x in raw.splitlines(keepends=True):
        if not x.endswith("\n"):
            continue
        w = x[:-1].split()
        if not w:
            continue
        k = w[0]
        if k == "MODEL":
            lines.append(("MODEL", int(w[1]), w[2]))
        elif k == "EV":
            lines.append(("EV", int(w[1]), w[2], int(w[3])))
        elif k == "OUT":
            lines.append(("OUT", int(w[1]) // 1000, int(w[2]), int(w[3])))
        elif w[0].isdigit() and len(w) >= 4 and w[1] == "OUT":
            lines.append(("OUT", int(w[0]) // 1000, int(w[2]), int(w[3])))
        elif k == "BIN":
            lines.append(("BIN", int(w[1]), float(w[2]), float(w[3]), float(w[4]),
                          int(w[5]), int(w[6])))
        elif k == "STAMP":
            lines.append(("STAMP", int(w[1])))
        elif w[0].isdigit() and len(w) >= 3 and w[1] == "STAMP":
            lines.append(("STAMP", int(w[2])))
        elif k == "END":
            lines.append(("END", int(w[1])))
    return lines


def read_log(path):
    with open(path, encoding="ascii") as f:
        return read_log_text(f.read())


def panel_of(lines):
    for ln in lines:
        if ln[0] == "MODEL":
            return ln[2]
    return None


def judge(lines, plan, single=False):
    """(verdict, failed checks, {check: reason or NotShown})."""
    try:
        why = solar.evaluate(lines, plan)
    except solar.Void as e:
        return "void", (), str(e)
    if single:
        why = dict(why)
        for c, v in why.items():
            if v and not isinstance(v, solar.NotShown) and (
                    (c == "charge-voltage" and "never came to" in v) or
                    (c in ("no-retry", "restart") and "never switched off" in v)):
                why[c] = solar.NotShown(v)
    bad = tuple(c for c, w in why.items() if w and not isinstance(w, solar.NotShown))
    return ("fail" if bad else "pass"), bad, why


def judge_parsed(parsed, plan):
    if len(parsed) == 2:
        by_panel = {panel_of(l): l for l in parsed}
        ordered = [by_panel.get(r.panel) for r in plan["runs"]]
        if any(x is None for x in ordered):
            return "void", (), {"__void__": "a run is missing or has an unknown panel"}
        return judge(ordered, plan)
    lines = parsed[0]
    panel = panel_of(lines)
    runs = [r for r in plan["runs"] if r.panel == panel]
    if not runs:
        return "void", (), {"__void__": "the log's panel is not in the plan"}
    sub = {"level": plan["level"], "runs": runs, "probe": plan["probe"]}
    return judge([lines], sub, single=True)


def judge_logs(raw_logs, plan, row=None):
    """Judge one or two twin logs; returns (verdict, bad, why, ordered_logs)."""
    parsed = [read_log(p) for p in raw_logs]
    v, bad, why = judge_parsed(parsed, plan)
    return v, bad, why, parsed


def judge_logs_text(texts, plan):
    parsed = [read_log_text(t) for t in texts]
    v, bad, why = judge_parsed(parsed, plan)
    return v, bad, why, parsed


def host_logs(plan, row):
    cfg = gen_plan.design_cfg(plan["level"], row)
    return solar.fly(plan, cfg)


def split_lines(run_lines):
    """Host fly_run lines are already a list of tuples."""
    return run_lines


def windows_of(run, log, react, min_bins):
    out = []
    for a, b in run.windows(react):
        ks = solar.judged_bins(run, a, b, log["soft"], react)
        if len(ks) >= min_bins:
            got = sum(log["e"][k] for k in ks) / sum(log["m"][k] for k in ks)
            out.append((a, b, got, len(ks)))
    return out


def compare_twin_host(twin_lines, plan, row):
    """Print window harvests beside the host model's and the first BIN part by >1 %."""
    react = solar.REACT_S[plan["level"]]
    panel = panel_of(twin_lines)
    run = next((r for r in plan["runs"] if r.panel == panel), None)
    if run is None:
        print(f"twin panel {panel} not in plan")
        return
    host = host_logs(plan, row)
    hrun = next(r for r, l in zip(plan["runs"], host) if r.panel == panel)
    hlines = next(l for r, l in zip(plan["runs"], host) if r.panel == panel)
    tlog = solar.parse(twin_lines)
    hlog = solar.parse(hlines)
    tw = windows_of(run, tlog, react, solar.MIN_BINS)
    hw = windows_of(hrun, hlog, react, solar.MIN_BINS)
    print(f"run {panel}: harvest of every judged window, twin beside host ({row})")
    for (a, b, gt, nt), (a2, b2, gh, nh) in zip(tw, hw):
        tag = "" if abs(gt - gh) <= 0.01 else "  >1%"
        print(f"  {a:7.3f}..{b:7.3f}  twin {gt:.6f} ({nt} bins)  host {gh:.6f} ({nh} bins)"
              f"  diff {gt - gh:+.6f}{tag}")
    if len(tw) != len(hw):
        print(f"  window count differs: twin {len(tw)} host {len(hw)}")
    for kind, name in ((0, "energy"), (1, "maximum"), (2, "battery voltage")):
        first = None
        worst = 0.0
        for k in range(solar.NBINS):
            tv = (tlog["e"], tlog["m"], tlog["vb"])[kind][k]
            hv = (hlog["e"], hlog["m"], hlog["vb"])[kind][k]
            rel = abs(tv - hv) / max(abs(hv), 1e-12)
            if rel > worst:
                worst = rel
            if rel > 0.01 and first is None:
                first = (k, tv, hv, rel)
        if first is None:
            print(f"  {name}: no BIN differs by more than 1 % (largest {worst * 100:.3f} %)")
        else:
            print(f"  {name}: first BIN >1 % at {first[0] * solar.BIN_MS} ms "
                  f"twin {first[1]:.6g} host {first[2]:.6g} ({first[3] * 100:.2f} %)")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("logs", nargs="*")
    ap.add_argument("--plan", type=Path)
    ap.add_argument("--row")
    ap.add_argument("--self", action="store_true")
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--base", type=int, default=1)
    ap.add_argument("--brief", action="store_true")
    ap.add_argument("--windows", action="store_true")
    a = ap.parse_args(argv)
    if a.self:
        if not a.row or not a.level:
            ap.error("--self needs --row and --level")
        plan = solar.draw(a.level, a.seed, a.base)
        logs = host_logs(plan, a.row)
        v, bad, why = judge(logs, plan)
        print(f"host {v}: {' '.join(bad) or '-'}")
        if not a.brief:
            for c, text in why.items():
                if text:
                    print(f"  {c}: {text}" if c in bad else f"  ({c} not judged: {text})")
        return CODES[v]
    if len(a.logs) not in (1, 2) or not a.plan:
        ap.error("one or two logs and --plan, or --self")
    plan = gen_plan.parse(a.plan.read_text(encoding="ascii"))
    v, bad, why, parsed = judge_logs(a.logs, plan)
    print(f"twin  {v}: {why if v == 'void' else ' '.join(bad) or '-'}")
    if not a.brief and v != "void":
        for c, text in why.items():
            if text:
                print(f"  {c}: {text}" if c in bad else f"  ({c} not judged: {text})")
    if a.row:
        logs = host_logs(plan, a.row)
        mv, mbad, mwhy = judge(logs, plan)
        print(f"model {mv}: {' '.join(mbad) or '-'}")
        if not a.brief:
            for c in mbad:
                print(f"  {c}: {mwhy[c]}")
        if a.windows and len(parsed) == 1:
            compare_twin_host(parsed[0], plan, a.row)
    elif a.windows and len(parsed) == 1:
        compare_twin_host(parsed[0], plan, "reference")
    return CODES[v]


if __name__ == "__main__":
    raise SystemExit(main())
