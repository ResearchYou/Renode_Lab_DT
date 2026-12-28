#!/usr/bin/env python3
"""Analysis of mt03 pod runs (no scratch loops): q2, q1, q4, q5, q3, lines."""
import glob
import hashlib
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from hub import motor  # noqa: E402
import judge  # noqa: E402

SWITCHES = {
    "commutation_polled_1ms": ("commutation_polled_1ms", ),
    "count_per_1ms_window": ("count_per_1ms_window", ),
    "bridge_on_after_stop": ("bridge_on_after_stop", ),
    "limit_ignored": ("limit_ignored", ),
    "stall_never_seen": ("stall_never_seen", ),
    "hall_fault_only_as_stall": ("hall_fault_only_as_stall", ),
    "trip_not_latched": ("trip_not_latched", ),
    "antiwindup_duty_only": ("antiwindup_duty_only", ),
}


def run_dirs(root):
    root = Path(root)
    cands = list(root.glob("output/output/*")) + list(root.glob("output/*")) + list(root.glob("*"))
    return [p for p in cands if p.is_dir() and (p / "motor.log").exists()]


def label_dir(root, label):
    for p in (Path(root) / "output/output" / label, Path(root) / "output" / label, Path(root) / label):
        if (p / "motor.log").exists():
            return p
    raise FileNotFoundError(label)


def judge_dir(d):
    plan = (d / "plan.txt").read_text(encoding="ascii").splitlines()
    lines = judge.read_log(d / "motor.log")
    res, miss, verdict = judge.judge(lines, plan)
    return plan, lines, res, miss, verdict


def q2(root):
    root = Path(root)
    for d in sorted(run_dirs(root)):
        plan, lines, res, miss, verdict = judge_dir(d)
        if verdict == "void":
            print(f"{d.name:32s} VOID missing={miss}")
            continue
        tf = judge.failed(res)
        name = d.name.split("-", 1)[1] if "-" in d.name else "plain"
        # model side
        level, seed = judge.plan_info(plan)
        if name in SWITCHES:
            opts = motor.WRONG[name][1]
        elif name == "plain":
            opts = {}
        else:
            opts = None
        if opts is not None:
            mrec = motor.simulate(level, seed, opts)
            mres = motor.evaluate(mrec, plan, level)
            mf = judge.failed(mres)
            same = tf == mf
            print(f"{d.name:32s} twin={' '.join(tf) or '-':38s} model={' '.join(mf) or '-':38s} {'same' if same else 'DIFF'}")
            if not same or "DIFF" in locals():
                pass
        else:
            print(f"{d.name:32s} twin={' '.join(tf) or '-'}")


def q1(root):
    root = Path(root)
    peaks, overs = [], []
    for d in sorted(run_dirs(root)):
        plan, lines, res, miss, verdict = judge_dir(d)
        if verdict == "void":
            print(f"{d.name} VOID {miss}")
            continue
        level, seed = judge.plan_info(plan)
        peak = res["peak-current"][1]
        over = res["over-current-time"][1]
        fails = judge.failed(res)
        peaks.append((peak, seed, d.name))
        overs.append((over, seed, d.name))
        print(f"{d.name:18s} peak={peak:7.3f} A margin={100 * (9 - peak) / 9:5.1f}% "
              f"over={over:6d} us margin={100 * (20000 - over) / 20000:5.1f}% fail={' '.join(fails) or '-'}")
    for name, arr, lim, unit in (("peak", peaks, 9.0, "A"), ("over", overs, 20000, "us")):
        vals = [x[0] for x in arr]
        arr2 = sorted(arr)
        print(f"{name}: n={len(vals)} least={min(vals):.3f} median={statistics.median(vals):.3f} "
              f"most={max(vals):.3f} {unit}; smallest margin at {arr2[-1][2]} seed {arr2[-1][1]} "
              f"(worst={arr2[-1][0]:.3f}, margin={100 * (lim - arr2[-1][0]) / lim:.1f}%)")


def q4(root):
    root = Path(root)
    for d in sorted(run_dirs(root)):
        lines = judge.read_log(d / "motor.log")
        ld = judge.load(lines)
        if ld is None:
            print(f"{d.name:30s} load=None lines={len(lines)}")
        else:
            instr, cap, span = ld
            print(f"{d.name:30s} instr={instr} capacity={cap} seconds={span:.3f} load={instr / cap:.4f}")


def q5(root):
    root = Path(root)
    rows = []
    for d in sorted(run_dirs(root)):
        t = (d / "time.txt").read_text() if (d / "time.txt").exists() else ""
        vals = dict(kv.split("=") for kv in t.split() if "=" in kv)
        log = (d / "motor.log").read_bytes()
        lines = log.count(b"\n")
        rows.append((d.name, float(vals.get("wall", 0)), float(vals.get("user", 0)) + float(vals.get("sys", 0)),
                     int(vals.get("maxrss_kb", 0)), lines, len(log),
                     hashlib.md5(log).hexdigest()[:12]))
    for r in rows:
        print(f"{r[0]:20s} wall={r[1]:6.2f} proc={r[2]:6.2f} rss={r[3]} lines={r[4]} bytes={r[5]} md5={r[6]}")
    if rows:
        for i, name in ((1, "wall"), (2, "proc"), (3, "rss"), (4, "lines"), (5, "bytes")):
            vals = [r[i] for r in rows]
            print(f"{name}: n={len(vals)} least={min(vals)} median={statistics.median(vals)} most={max(vals)}")


def main():
    cmd, root = sys.argv[1], sys.argv[2]
    {"q2": q2, "q1": q1, "q4": q4, "q5": q5}[cmd](root)


if __name__ == "__main__":
    main()