#!/usr/bin/env python3
"""Analysis of mt03 pod runs (no scratch loops): q2, q1, q4, q5, q3, lines."""
import glob
import hashlib
import os
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import motor  # noqa: E402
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
        for base, sel in (("base1", lambda s: s < 50000), ("base50001", lambda s: s >= 50000)):
            b = sorted([x for x in arr if sel(x[1])])
            bv = [x[0] for x in b]
            print(f"  {name} {base}: n={len(bv)} least={min(bv):.3f} median={statistics.median(bv):.3f} "
                  f"most={max(bv):.3f}; worst {b[-1][2]} seed {b[-1][1]} margin="
                  f"{100 * (lim - b[-1][0]) / lim:.1f}%")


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



def q3_oc(root):
    root = Path(root)
    for d in run_dirs(root):
        lines = judge.read_log(d / "motor.log")
        rows = [x.split() for x in lines]
        rises = [int(w[0]) for w in rows if len(w) > 2 and w[1] == "O" and w[2] == "1"]
        bs = [(int(w[0]), int(w[2])) for w in rows if len(w) > 2 and w[1] == "B"]
        lats = []
        for t in rises:
            nxt = next((tb for tb, mask in bs if tb >= t and mask == 0), None)
            if nxt is not None and nxt - t < 5000:
                lats.append(nxt - t)
        if lats:
            lats.sort()
            print(f"{d.name}: rises={len(rises)} matched={len(lats)} least={lats[0]} "
                  f"median={lats[len(lats)//2]} most={lats[-1]} us")
        else:
            print(f"{d.name}: rises={len(rises)} matched=0")


def q3_boot(root):
    root = Path(root)
    for d in run_dirs(root):
        text = (d / "console.log").read_text(errors="replace") if (d / "console.log").exists() else ""
        marks = [x for x in text.splitlines() if "SC_MARK" in x or "OCPROBE" in x or "RAW " in x]
        print(f"{d.name}: console_lines={len(text.splitlines())} marks={marks[:20]}")


def q3_raw(root):
    root = Path(root)
    for d in run_dirs(root):
        text = (d / "console.log").read_text(errors="replace") if (d / "console.log").exists() else ""
        print(f"== {d.name} console:")
        for x in text.splitlines():
            if "RAW" in x or "SC_MARK" in x:
                print("  ", x)
        rows = [x.split() for x in judge.read_log(d / "motor.log")]
        print(f"  B lines (n={sum(1 for w in rows if len(w)>1 and w[1]=='B')}):")
        for w in rows:
            if len(w) > 1 and w[1] == "B":
                print("  ", " ".join(w))


def q5mem(root):
    root = Path(root)
    for d in sorted(run_dirs(root)):
        mem = d / "mem.tsv"
        if not mem.exists():
            continue
        rows = [x.split() for x in mem.read_text().splitlines() if x.strip()]
        if not rows:
            continue
        print(f"== {d.name}: samples={len(rows)}")
        prev = None
        for r in rows:
            el, rss, jif, stamp, lbytes = float(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4])
            vt = stamp / 1e6
            rate = ""
            if prev and vt > prev[1]:
                rate = f" rate={(rss - prev[0]) / 1024 / (vt - prev[1]):.1f} MB/vs"
            print(f"  real={el:5.0f}s rss={rss/1024:7.1f}MB proc={jif/100:6.1f}s vt={vt:5.2f}s{rate}")
            prev = (rss, vt)



def q2host(root_unused):
    for name in ("commutation_polled_1ms", "count_per_1ms_window", "bridge_on_after_stop",
                 "limit_ignored", "stall_never_seen", "hall_fault_only_as_stall",
                 "trip_not_latched", "antiwindup_duty_only"):
        levels, opts = motor.WRONG[name]
        for level in levels:
            out = []
            for seed in range(1, 6):
                plan = motor.plan_text(level, seed)
                res = motor.evaluate(motor.simulate(level, seed, opts), plan, level)
                out.append(f"s{seed}=" + (" ".join(judge.failed(res)) or "-"))
            print(f"{name:26s} L{level} " + " | ".join(out))


def main():
    cmd, root = sys.argv[1], sys.argv[2]
    {"q2": q2, "q1": q1, "q4": q4, "q5": q5, "q3oc": q3_oc, "q3boot": q3_boot, "q3raw": q3_raw, "q5mem": q5mem, "q2host": q2host}[cmd](root)


if __name__ == "__main__":
    main()