#!/usr/bin/env python3
"""Analyze rep1 summaries: number of runs whose evidence logs differ from the majority, with a
Clopper-Pearson 95% interval, and first differing line of each differing run against a majority run.

  analyze.py LABEL:DIR [LABEL:DIR ...]
DIR holds the collected output of one pod (summary.json and logs4/ or logs/).
"""
from __future__ import annotations

import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path


def binom_cdf(k: int, n: int, p: float) -> float:
    return sum(math.comb(n, i) * p**i * (1 - p) ** (n - i) for i in range(0, k + 1))


def cp_interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    lo = 0.0 if k == 0 else _beta_quantile(alpha / 2, k, n - k + 1)
    hi = 1.0 if k == n else _beta_quantile(1 - alpha / 2, k + 1, n - k)
    return lo, hi


def _beta_quantile(q: float, a: int, b: int) -> float:
    # regularized incomplete beta I_x(a,b) via continued fraction (Numerical Recipes)
    def betacf(a, b, x):
        qab, qap, qam = a + b, a + 1, a - 1
        c = 1.0
        d = 1.0 - qab * x / qap
        if abs(d) < 1e-300:
            d = 1e-300
        d = 1.0 / d
        h = d
        for m in range(1, 300):
            m2 = 2 * m
            aa = m * (b - m) * x / ((qam + m2) * (a + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-300: d = 1e-300
            c = 1.0 + aa / c
            if abs(c) < 1e-300: c = 1e-300
            d = 1.0 / d
            h *= d * c
            aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
            d = 1.0 + aa * d
            if abs(d) < 1e-300: d = 1e-300
            c = 1.0 + aa / c
            if abs(c) < 1e-300: c = 1e-300
            d = 1.0 / d
            de = d * c
            h *= de
            if abs(de - 1.0) < 1e-14:
                break
        return h

    def betai(a, b, x):
        if x <= 0: return 0.0
        if x >= 1: return 1.0
        bt = math.exp(math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x))
        if x < (a + 1) / (a + b + 2):
            return bt * betacf(a, b, x) / a
        return 1.0 - bt * betacf(b, a, 1 - x) / b

    lo, hi = 0.0, 1.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if betai(a, b, mid) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def sig(r: dict) -> tuple:
    h = r["hashes"]
    names = sorted(k for k in h if h[k] is not None)
    return tuple((k, h[k]) for k in names)


def main(argv: list[str]) -> int:
    for spec in argv:
        label, _, d = spec.partition(":")
        base = Path(d)
        # summary may be directly in base or under base/output[/output]
        cands = [base / "summary.json", base / "output/summary.json", base / "output/output/summary.json"]
        sp = next((p for p in cands if p.exists()), None)
        if sp is None:
            print(label, "no summary.json in", base)
            continue
        s = json.loads(sp.read_text())
        res = s["results"]
        keys = ("driver.log", "n0.log", "n1.log", "n2.log", "n3.log", "n4.log")
        if s.get("exp") == "exp4":
            keys = ("n0.log", "n1.log")
        def sigk(r):
            h = r["hashes"]
            return tuple(h.get(k) for k in keys if h.get(k) is not None)
        sigs = [sigk(r) for r in res]
        counts = Counter(sigs)
        mode, mode_n = counts.most_common(1)[0]
        bad = [i for i, x in enumerate(sigs) if x != mode]
        n = len(res)
        lo, hi = cp_interval(len(bad), n)
        print(f"{label}: n={n} differ={len(bad)} rate={len(bad)/n if n else 0:.3f} CP95=[{lo:.3f},{hi:.3f}] mode={mode_n} unique={len(counts)}")
        for r, x in zip(res, sigs):
            if x != mode:
                ways = sum(1 for k in keys if r["hashes"].get(k) is not None and r["hashes"].get(k) != next((rr["hashes"].get(k) for rr in res if sigk(rr) == mode and rr["hashes"].get(k) is not None), None))
                print(f"   run {r['index']:02d} differs in {ways} of {len(keys)} logs rc={r['returncode']} wall={r['wall_seconds']}")
        # first differing lines vs a majority run
        logs_dir = None
        for name in ("logs4", "logs"):
            for root in (base / "output/output" / name, base / "output" / name, base / name):
                if root.exists():
                    logs_dir = root
        if logs_dir:
            majority = next(r["index"] for r, x in zip(res, sigs) if x == mode)
            for r, x in zip(res, sigs):
                if x == mode:
                    continue
                for k in keys:
                    a = logs_dir / f"run_{majority:02d}" / k
                    b = logs_dir / f"run_{r['index']:02d}" / k
                    if a.exists() and b.exists() and a.read_bytes() != b.read_bytes():
                        al = a.read_text(errors="replace").splitlines()
                        bl = b.read_text(errors="replace").splitlines()
                        idx = next((j for j in range(min(len(al), len(bl))) if al[j] != bl[j]), min(len(al), len(bl)))
                        print(f"      run {r['index']:02d} {k} line {idx}:")
                        print(f"         usual: {al[idx][:140] if idx < len(al) else '<eof>'}")
                        print(f"         other: {bl[idx][:140] if idx < len(bl) else '<eof>'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))