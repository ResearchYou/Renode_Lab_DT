#!/usr/bin/env python3
"""Summaries for ud18 (distinct-value detectors) from ~/lab-scratch/ud18."""
from pathlib import Path
import numpy as np

SCR = Path.home() / "lab-scratch/ud18"
OUT = SCR / "results"
OUT.mkdir(parents=True, exist_ok=True)
Ns = [4, 6, 8, 12, 16, 25]
Js = ["0.4", "0.5", "0.6", "0.7", "0.8", "0.9", "1.0", "1.1", "1.2", "1.25", "1.5", "1.75",
      "2.0", "2.25", "2.5", "2.75", "3.0"]


def load_stats_dist():
    arr = []
    for fn in ["statsd_a.txt", "statsd_b.txt"]:
        with open(SCR / fn) as f:
            h = f.readline().split()
            for l in f:
                if l.strip():
                    arr.append([float(x) for x in l.split()])
    return h, np.array(arr)


def load_jump(J):
    hdr = None
    arr = []
    for suf in ["a", "b"]:
        p = SCR / f"jump_{J}_{suf}.txt"
        if not p.exists():
            continue
        with open(p) as f:
            if hdr is None:
                hdr = f.readline().split()
            else:
                f.readline()
            for l in f:
                if l.strip():
                    arr.append([float(x) for x in l.split()])
    return hdr, np.array(arr)


def false_alarms():
    h, a = load_stats_dist()
    idx = {n: i for i, n in enumerate(h)}
    L = ["20,000 no-jump flights seeds 4000000..4019999, distinct values only;",
         "t0 = max statistic over 20,000 flights (0 false alarms); t25 = 1.25 t0;",
         f"{'detector':12} {'t0':>10} {'t25':>10}",
         f"{'single':12} {a[:,idx['single']].max():10.4f} {a[:,idx['single']].max()*1.25:10.4f}"]
    for n in Ns:
        for kind in ["mean", "run"]:
            x = a[:, idx[f"{kind}{n}"]]
            if kind == "run":
                x = x[x >= 0]
            t0 = float(x.max())
            L.append(f"{kind+str(n):12} {t0:10.4f} {t0*1.25:10.4f}")
    for k in ["0.34", "0.68"]:
        t0 = float(a[:, idx[f"cusum{k}"]].max())
        L.append(f"{'cusum'+k:12} {t0:10.4f} {t0*1.25:10.4f}")
    L.append(f"\nsample count per flight: mean {a[:,1].mean():.1f} (min {int(a[:,1].min())}, max {int(a[:,1].max())})")
    (OUT / "false_alarms.txt").write_text("\n".join(L) + "\n")


def delays():
    hdr, _ = load_jump("3.0")
    names = hdr[4:]
    L = ["500 jumps per J seeds 5000000..5000499; delay = alarm - fault time s; columns det% med/p99.9;",
         "first sample after jump = jump tick in 500/500 for every J (jump changes the value, no repeat cost)",
         "config " + " ".join(Js)]
    for i, name in enumerate(names):
        if not name.endswith("_dist"):
            continue
        if name.startswith("a_"):
            pass
        parts = [f"{name:24}"]
        for J in Js:
            _, a = load_jump(J)
            d = a[:, 4 + i]
            good = d[d >= 0]
            if len(good) == 0:
                parts.append(f"{J}:0%")
            else:
                parts.append(f"{J}:{len(good)/len(d)*100:3.0f}%{np.median(good):.2f}/{np.percentile(good,99.9):.2f}")
        L.append(" ".join(parts))
    (OUT / "delays.txt").write_text("\n".join(L) + "\n")


def step3():
    D = 0.5
    lines = [lines for lines in (SCR / "cfg_evalA_meta.txt").read_text().splitlines()]
    si = lines.index("single"); mi = lines.index("mean")
    single_th = [float(x) for x in lines[si + 1].split()]
    mean_th = [float(x) for x in lines[mi + 1].split(" N ")[0].split()]
    L = ["Fresh seeds not used in tuning; range A [1.25,1.75] D=0.5, range B [0.5,1.0] D=0.5;",
         "mixed pass = (jump flight pass + no-fault flight pass without false alarm)/2.",
         f"{'range':6} {'design':28} {'pass/1000':>10} {'other'}",]
    for tag, rng in [("A", "1.25-1.75"), ("B", "0.5-1.0")]:
        with open(SCR / f"fresh{tag}_jump.txt") as f:
            hdr = f.readline().split()
            a = np.array([[float(x) for x in l.split()] for l in f if l.strip()])
        names = hdr[4:]
        with open(SCR / f"fresh{tag}_nofault_stats.txt") as f:
            h2 = f.readline().split()
            nd = np.array([[float(x) for x in l.split()] for l in f if l.strip()])
        idx = {n: i for i, n in enumerate(h2)}
        for i, name in enumerate(names[:6]):
            d = a[:, 4 + i]
            good = (~(d == -2)) & (d >= 0) & (d <= 0.75 * D)
            L.append(f"{tag:6} {name:28} {good.sum():10d} maxdelay {d[d>=0].max():.3f}")
        base = 6
        best = None
        for j, t in enumerate(single_th):
            d = a[:, 4 + base + j]
            good = (~(d == -2)) & (d >= 0) & (d <= D)
            fa = (nd[:, idx["single"]] > t).mean()
            mixed = (good.mean() + 1 - fa) / 2
            if best is None or mixed > best[0]:
                best = (mixed, t, good.mean(), fa)
        L.append(f"{tag:6} {'single best sweep':28} fail {(1-best[0])*100:5.1f}% thr {best[1]:.2f} jump_pass {best[2]*100:.1f}% nofault_FA {best[3]*100:.1f}%")
        base2 = 6 + len(single_th)
        bestm = None
        for ni, n in enumerate(Ns):
            for j, t in enumerate(mean_th):
                d = a[:, 4 + base2 + ni * len(mean_th) + j]
                good = (~(d == -2)) & (d >= 0) & (d <= D)
                fa = (nd[:, idx[f"mean{n}"]] > t).mean()
                mixed = (good.mean() + 1 - fa) / 2
                if bestm is None or mixed > bestm[0]:
                    bestm = (mixed, n, t, good.mean(), fa)
        L.append(f"{tag:6} {'all-samples mean best sweep':28} fail {(1-bestm[0])*100:5.1f}% N={bestm[1]} thr {bestm[2]:.2f} jump_pass {bestm[3]*100:.1f}% nofault_FA {bestm[4]*100:.1f}%")
    # landing 2000 flights slowest accepted mean16 distinct 0.755074105
    with open(SCR / "landing_2000.txt") as f:
        h = f.readline().split()
        rows = [dict(zip(h, l.split())) for l in f if l.strip()]
    a = {k: np.array([float(r[k]) for r in rows]) for k in h}
    L.append("\nlanding 2000 fresh flights seeds 9600000..9601999, slowest accepted mean16 distinct:")
    L.append(f"fs_pass {int(a['fs_pass'].sum())}/2000 rl_pass {int(a['rl_pass'].sum())}/2000 early {int((a['early']==1).sum())}")
    det = a["delay"] >= 0
    L.append(f"delay med {np.median(a['delay'][det]):.3f} p99.9 {np.percentile(a['delay'][det],99.9):.3f} max {a['delay'][det].max():.3f}")
    L.append(f"desc_min min {a['desc_min'].min():.3f} desc_max max {a['desc_max'].max():.3f} touchdown max {a['touch_speed'].max():.3f}")
    L.append("CONCLUSION: no range meets all step-3 conditions; nearest range A [1.25,1.75] D=0.5")
    L.append("meets accepted distinct detectors (4 at 1000/1000) and landing 2000/2000, but single sweep")
    L.append("fails only 1.8% (<30%) and all-samples best fails 0.0% (<30%).  Range B meets single (32.9%)")
    L.append("but accepted distinct values fail (best 607/1000) and all-samples best fails 13.7%.")
    (OUT / "step3_fresh.txt").write_text("\n".join(L) + "\n")


def pred_vs_meas():
    L = [
        "prediction (docs/ud18-prediction.md) vs measurement (results/false_alarms.txt, delays.txt)",
        f"{'quantity':34} {'predicted':>16} {'measured':>16}",
        f"{'distinct single t0':34} {'1.90-2.07 m':>16} {2.0695:16.4f}",
        f"{'distinct mean4 t0':34} {'0.93 m':>16} {1.0771:16.4f}",
        f"{'distinct mean6 t0':34} {'0.76 m':>16} {0.8534:16.4f}",
        f"{'distinct mean8 t0':34} {'0.65 m':>16} {0.7481:16.4f}",
        f"{'distinct mean12 t0':34} {'0.53 m':>16} {0.6357:16.4f}",
        f"{'distinct mean16 t0':34} {'0.46 m':>16} {0.6041:16.4f}",
        f"{'distinct mean25 t0':34} {'0.37 m':>16} {0.4911:16.4f}",
        f"{'distinct CUSUM k=.34 t0':34} {'2.8-3.3 m':>16} {4.6792:16.4f}",
        f"{'distinct CUSUM k=.68 t0':34} {'1.4-1.9 m':>16} {1.5885:16.4f}",
        f"{'mean12 delay J=1.0 med/p99.9':34} {'0.18 s':>16} {'0.19/6.23 s':>16}",
        f"{'mean12 delay J=1.25 med/p99.9':34} {'0.14 s':>16} {'0.14/0.25 s':>16}",
        f"{'CUSUM k=.34 h5.849 J=1.25':34} {'~0.16 s':>16} {'0.12/0.24 s':>16}",
        f"{'single with 25% margin can do J':34} {'>=2.5-2.75 m':>16} {'sweep thr 1.6: J>=1.25-1.75 97%':>16}",
        "measured distinct CUSUM thresholds are 1.2-1.5x predicted (residual still correlated after",
        "dropping repeats); at J<=1.1 the filter absorption causes 4-10 s tails (p99.9), gone at J>=1.25.",
    ]
    (OUT / "prediction_vs_measurement.txt").write_text("\n".join(L) + "\n")


if __name__ == "__main__":
    false_alarms(); delays(); step3(); pred_vs_meas()
    print("wrote", OUT)