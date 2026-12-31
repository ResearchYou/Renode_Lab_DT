#!/usr/bin/env python3
"""Read the raw ud17 runs under ~/lab-scratch/ud17 and write the summary files."""
import math
from pathlib import Path
import numpy as np

SCR = Path.home() / "lab-scratch/ud17"
OUT = SCR / "results"
OUT.mkdir(parents=True, exist_ok=True)
phases = ["platform", "climb", "train", "hold", "buoy", "hold_after",
          "brownout", "recovery", "slow", "drift"]
Ns = [4, 6, 8, 10, 12, 16, 20, 25, 30, 40, 50]
Js = ["0.4", "0.5", "0.6", "0.8", "1.0", "1.5", "2.0", "2.5", "2.8", "2.9", "3.0"]


def step1():
    lines = []
    for name in ["none", "stuck", "missing"]:
        with open(SCR / "step1" / f"{name}.txt") as f:
            f.readline()
            rows = [[float(x) for x in line.split()] for line in f if line.strip()]
        lines.append(f"== {name}: {len(rows)} flights")
        lines.append(f"{'phase':10} {'samples':>10} {'mean_mm':>9} {'sd_mm':>8} {'max_m':>7} {'lag1':>7}")
        for p, ph in enumerate(phases):
            n = sum(int(r[2 + 5 * p]) for r in rows)
            s = sum(r[2 + 5 * p + 1] for r in rows)
            s2 = sum(r[2 + 5 * p + 2] for r in rows)
            mx = max(r[2 + 5 * p + 3] for r in rows)
            prod = sum(r[2 + 5 * p + 4] for r in rows)
            npairs = sum(max(0, int(r[2 + 5 * p]) - 1) for r in rows if int(r[2 + 5 * p]) > 0)
            if not n:
                continue
            mean = s / n
            var = max(0.0, s2 / n - mean * mean)
            sd = math.sqrt(var)
            cov = (prod / npairs - mean * mean) if npairs else 0.0
            corr = cov / var if var > 0 else 0.0
            lines.append(f"{ph:10} {n:10d} {mean*1000:9.2f} {sd*1000:8.2f} {mx:7.3f} {corr:7.3f}")
    (OUT / "step1.txt").write_text("\n".join(lines) + "\n")


def load_stats():
    arr = []
    for fn in ["stats_a.txt", "stats_b.txt"]:
        with open(SCR / fn) as f:
            hdr = f.readline().split()
            for line in f:
                if line.strip():
                    arr.append([float(x) for x in line.split()])
    return hdr, np.array(arr)


def step3_false_alarms():
    hdr, a = load_stats()
    idx = {n: i for i, n in enumerate(hdr)}
    L = ["20,000 no-fault flights, seeds 4000000..4019999; statistic = maximum over one flight;",
         "threshold t0 = max over 20,000 flights (0 false alarms), t25 = 1.25 t0;",
         f"{'detector':16} {'t0':>9} {'t25':>9} {'t0_FAflights':>12} {'t25_FAflights':>13}"]
    rows = [("a single", "single"), ("b mean4", "mean4"), ("b mean6", "mean6"), ("b mean8", "mean8"),
            ("b mean10", "mean10"), ("b mean12", "mean12"), ("b mean16", "mean16"), ("b mean20", "mean20"),
            ("b mean25", "mean25"), ("b mean30", "mean30"), ("b mean40", "mean40"), ("b mean50", "mean50"),
            ("c run4", "run4"), ("c run6", "run6"), ("c run8", "run8"), ("c run10", "run10"),
            ("c run12", "run12"), ("c run16", "run16"), ("c run20", "run20"), ("c run25", "run25"),
            ("c run30", "run30"), ("c run40", "run40"), ("c run50", "run50"),
            ("d cusum0.17", "cusum0.17"), ("d cusum0.34", "cusum0.34"), ("d cusum0.68", "cusum0.68")]
    for label, col in rows:
        x = a[:, idx[col]]
        if col.startswith("run"):
            x = x[x >= 0]
        t0 = float(x.max())
        t25 = 1.25 * t0
        fa0 = int((x > t0).sum())
        fa25 = int((x > t25).sum())
        L.append(f"{label:16} {t0:9.4f} {t25:9.4f} {fa0:12d} {fa25:13d}")
    # wrong-design threshold false alarms over the same 20,000
    wl = []
    for label, col, thr in [("single 3 sigma 1.02", "single", 1.02), ("single 0.90", "single", 0.90),
                            ("mean4 0.80", "mean4", 0.80), ("mean10 0.50", "mean10", 0.50)]:
        x = a[:, idx[col]]
        fa = int((x > thr).sum())
        wl.append(f"{label:20} threshold {thr:g} false-alarm flights {fa}/20000 ({fa/200:.1f}%)")
    (OUT / "step3_false_alarms.txt").write_text("\n".join(L + wl) + "\n")


def load_jump(J):
    hdr = None
    arr = []
    for suf in ["a", "b"]:
        p = SCR / f"jump_raw_{J}_{suf}.txt"
        if not p.exists():
            continue
        with open(p) as f:
            if hdr is None:
                hdr = f.readline().split()
            else:
                f.readline()
            for line in f:
                if line.strip():
                    arr.append([float(x) for x in line.split()])
    return hdr, np.array(arr)


def step3_delays():
    hdr, _ = load_jump("3.0")
    names = hdr[4:]
    L = ["500 jumps per J (seeds 5000000..5000499); delay = alarm_time - fault_time in s;",
         "values are detection% median p99.9 (all values include the healthy 50 Hz rate after the fault);"]
    hdr2 = "config " + " ".join(f"J{J}:det/med/p99.9" for J in Js if (SCR / f"jump_raw_{J}_a.txt").exists())
    L.append(hdr2)
    for i, name in enumerate(names):
        parts = [f"{name:20}"]
        for J in Js:
            if not (SCR / f"jump_raw_{J}_a.txt").exists():
                continue
            _, a = load_jump(J)
            d = a[:, 4 + i]
            good = d[d >= 0]
            if len(good) == 0:
                parts.append(" 0%/-/-")
            else:
                parts.append(f"{len(good)/len(d)*100:3.0f}% {np.median(good):.2f}/{np.percentile(good,99.9):.2f}")
        L.append(" ".join(parts))
    (OUT / "step3_delays.txt").write_text("\n".join(L) + "\n")


def step4_grid():
    Ds = ["0.0", "0.1", "0.2", "0.4", "0.6", "1.0", "2.0", "4.0"]
    L = ["forced detection delay grid, 200 flights per cell, seeds 6000000..6000199,",
         "reference health descent (-0.42 high / -0.34 low), reference fusion;",
         "cells = failsafe-landing pass% / rate-limits pass% / anti-windup pass% ; |z_est-true| mean at fault (m)"]
    for J in ["0.4", "0.6", "0.8", "1.0", "1.5", "2.0", "3.0"]:
        parts = [f"J={J}"]
        for D in Ds:
            f = SCR / "landgrid" / f"J{J}_D{D}.txt"
            with open(f) as fh:
                h = fh.readline().split()
                rows = [dict(zip(h, l.split())) for l in fh if l.strip()]
            fs = sum(float(r["fs_pass"]) for r in rows) / len(rows) * 100
            rl = sum(float(r["rl_pass"]) for r in rows) / len(rows) * 100
            aw = sum(float(r["aw_pass"]) for r in rows) / len(rows) * 100
            ef = np.mean([abs(float(r["zest_fault"]) - float(r["ztrue_fault"])) for r in rows])
            parts.append(f"D={D}:{fs:.0f}/{rl:.0f}/{aw:.0f}/{ef:.2f}")
        L.append(" ".join(parts))
    # proposal 2000 flights
    f = SCR / "fresh/data/proposal_land_d68_2000.txt"
    with open(f) as fh:
        h = fh.readline().split()
        rows = [dict(zip(h, l.split())) for l in fh if l.strip()]
    a = {k: np.array([float(r[k]) for r in rows]) for k in h}
    ef = np.abs(a["zest_fault"] - a["ztrue_fault"])
    el = np.abs(a["zest_land_err"])
    L.append("\nproposal (J drawn 2.9..3.0, CUSUM k=0.68 h=7.8945, D=0.2 s), 2000 flights seeds 9300000..9301999:")
    L.append(f"fs_pass {int(a['fs_pass'].sum())}/2000 rl_pass {int(a['rl_pass'].sum())}/2000 early {int((a['early']==1).sum())}")
    L.append(f"delay median {np.median(a['delay']):.3f} p99.9 {np.percentile(a['delay'],99.9):.3f} max {a['delay'].max():.3f}")
    L.append(f"desc_min min {a['desc_min'].min():.3f} desc_max max {a['desc_max'].max():.3f} touchdown_speed max {a['touch_speed'].max():.3f} bounce max {a['bounce'].max():.3f}")
    L.append(f"|z_est-true| at fault median {np.median(ef):.3f} p99 {np.percentile(ef,99):.3f} p99.9 {np.percentile(ef,99.9):.3f} max {ef.max():.3f}")
    L.append(f"|z_est-true| at touchdown/landing max {el.max():.3f} median {np.median(el):.3f}")
    L.append(f"sink_after_claim min {a['sink_after_claim'].min():.3f}; anti-windup pass {int(a['aw_pass'].sum())}/2000 (failures all jump_tick<32000: {int(((a['aw_pass']==0)&(a['jump_tick']<32000)).sum())}/{int((a['aw_pass']==0).sum())})")
    (OUT / "step4_grid.txt").write_text("\n".join(L) + "\n")


def step5_fresh():
    D = 0.2
    bound = 0.75 * D
    L = [f"1000 fresh seeds 9000000..9000999, J drawn 2.9..3.0, time/sign drawn; D={D} s;",
         f"pass = no alarm before jump, alarm delay <= {bound} s (keeps 25% of D), failsafe-landing and rate-limits pass",
         f"{'design':14} {'pass_1000':>10} {'early%':>7} {'delay>D%':>9} {'none%':>6} {'nofault_FA_1000':>16}"]
    nofault = {}
    with open(SCR / "fresh/nofault_stats.txt") as f:
        hdr = f.readline().split()
        arr = [[float(x) for x in l.split()] for l in f if l.strip()]
    a0 = np.array(arr)
    idx = {n: i for i, n in enumerate(hdr)}
    def fa1000(col, thr):
        x = a0[:, idx[col]]
        if col.startswith("run"):
            x = x[x >= 0]
        return int((x > thr).sum())
    designs = [("acc_a", "a 1 2.58688", "single", 2.58688),
               ("acc_b6", "b 6 1.77704", "mean6", 1.77704),
               ("acc_b8", "b 8 1.664", "mean8", 1.664),
               ("acc_c6", "c 6 1.57922", "run6", 1.57922),
               ("acc_d68", "d 0.68 7.8945", "cusum0.68", 7.8945),
               ("w_single3s", "a 1 1.02", "single", 1.02),
               ("w_long", "b 50 0.770023", "mean50", 0.770023),
               ("w_none", "a 1 999", "single", 999),
               ("w_slow", "b 4 0.6", "mean4", 0.6)]
    for label, cfg, col, thr in designs:
        fn = f"w_slow_b4_06.txt" if label == "w_slow" else f"{label}.txt"
        with open(SCR / "fresh/data" / fn) as fh:
            h = fh.readline().split()
            rows = [dict(zip(h, l.split())) for l in fh if l.strip()]
        early = np.array([float(r["early"]) for r in rows])
        delay = np.array([float(r["delay"]) for r in rows])
        fs = np.array([float(r["fs_pass"]) for r in rows])
        rl = np.array([float(r["rl_pass"]) for r in rows])
        e = early == 1
        passed = (~e) & (delay >= 0) & (delay <= bound) & (fs == 1) & (rl == 1)
        L.append(f"{label:14} {int(passed.sum()):10d} {e.mean()*100:7.1f} {((delay>D)&(~e)).mean()*100:9.1f} {((delay==-1)&(~e)).mean()*100:6.1f} {fa1000(col,thr):16d}  [{cfg}]")
    (OUT / "step5_fresh.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    step1()
    step3_false_alarms()
    step3_delays()
    step4_grid()
    step5_fresh()
    print("wrote", OUT)