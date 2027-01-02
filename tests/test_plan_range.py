"""1000 seeds a level: every guarantee of SPEC section 4 that the plan's own text holds, read
with a reader of this file's own (not gen_plan.parse).

Not in the text, so not here: what needs the ideal charger or the panel's curve (the full
battery's hold and ramp, the two maxima of a shadowed panel).  Measured values are printed
with pytest -s."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import gen_plan  # noqa: E402

SEEDS = 1000
EPS = 1e-9
REACT_2, ZONE, JUDGED_MIN = 2.0, 2.5, 30        # level 2's settle, the fault's zone, 30 bins


def read(text):
    lines = text.splitlines()
    assert lines[0] == "HCPLAN 1" and lines[-1] == "END"
    level, runs = None, []
    for w in (x.split() for x in lines[1:-1]):
        if w[0] == "level":
            level = int(w[1])
        elif w[0] == "run":
            n = [float(x) for x in w[3:8]]
            runs.append({"panel": w[1], "nstr": int(w[2]), "v0": n[0], "kv": n[1], "rbat": n[2],
                         "kt": n[3], "rc": n[4], "full": int(w[9]), "t0": float(w[10]),
                         "t1": float(w[11]), "fault": int(w[12]),
                         "sky": [], "edge": [], "shadow": []})
        elif w[0] in ("sky", "edge", "shadow"):
            runs[-1][w[0]].append(tuple(float(x) for x in w[1:]))
    return level, runs


class Range(dict):
    def see(self, name, value):
        lo, hi = self.get(name, (value, value))
        self[name] = (min(lo, value), max(hi, value))


def within(m, name, value, lo, hi):
    m.see(name, value)
    assert lo - EPS <= value <= hi + EPS, (name, value)


def judged_bins(run, a, b):
    cut = (run["t0"], run["t1"] + ZONE + REACT_2) if run["fault"] else (99.0, 99.0)
    return sum(1 for k in range(int(a * 100) - 1, int(b * 100) + 1)
               if 0 <= k < 3000 and a <= (k + 0.5) / 100 < b
               and not cut[0] <= (k + 0.5) / 100 < cut[1])


def windows(run):
    ev = sorted(run["edge"] + [(t, t) for a, b, _ in run["shadow"] for t in (a, b)])
    out = [(REACT_2, ev[0][0])] if ev[0][0] > REACT_2 else []
    for i, (_, end) in enumerate(ev):
        b = ev[i + 1][0] if i + 1 < len(ev) else 30.0
        if b > end + REACT_2 + EPS:
            out.append((end + REACT_2, b))
    return out


def sky_checks(m, level, run):
    sky, edges = run["sky"], run["edge"]
    assert sky[0][0] == 0.0 and sky[-1][0] >= 30.0
    assert all(a[0] < b[0] for a, b in zip(sky, sky[1:]))
    within(m, "ramps", len(edges), 3, 4)
    for a, b in edges:
        within(m, "ramp length, s", b - a, 0.3, 1.5)
    if level == 1:
        for (a, _), (c, _) in zip(edges, edges[1:]):
            within(m, "ramp starts apart, s", c - a, 5.0, 30.0)
    # the flats alternate between the two bands
    flats = [sky[0][1]] + [g for (a, b) in edges for t, g in sky if abs(t - b) < EPS]
    assert len(flats) == len(edges) + 1
    bands = []
    for g in flats:
        high = g >= 0.65
        within(m, "high light" if high else "low light", g,
               *((0.85, 1.0) if high else (0.25, 0.45)))
        bands.append(high)
    assert all(a != b for a, b in zip(bands, bands[1:]))


def level1(m, runs):
    assert [r["panel"] for r in runs] == ["A", "B"]
    assert [r["full"] for r in runs] == [0, 1]
    for r, kt, rc, v0, kv in ((runs[0], (1.05, 1.10), (0.0, 0.3), (12.2, 12.8), (0.005, 0.005)),
                              (runs[1], (1.00, 1.05), (7.0, 8.0), (13.40, 13.60),
                               (0.020, 0.028))):
        p = "L1 run " + r["panel"] + " "
        within(m, p + "cells", r["nstr"] * 18, 72, 72)
        within(m, p + "kt", r["kt"], *kt)
        within(m, p + "cable ohm", r["rc"], *rc)
        within(m, p + "battery V", r["v0"], *v0)
        within(m, p + "battery V/As", r["kv"], *kv)
        within(m, p + "battery ohm", r["rbat"], 0.15, 0.15)
        assert r["fault"] == 0 and not r["shadow"]
        sky_checks(m, 1, r)


def level2(m, runs):
    s, long_ = runs
    assert (s["panel"], long_["panel"]) == ("S", "L")
    within(m, "panel S cells", s["nstr"] * 18, 54, 54)
    within(m, "panel L cells", long_["nstr"] * 18, 72, 72)
    assert sorted(r["fault"] for r in runs) == [1, 2]
    m.see("the short is panel S's", int(s["fault"] == 1))
    for r in runs:
        within(m, "L2 kt", r["kt"], 0.95, 1.00)
        within(m, "L2 cable ohm", r["rc"], 0.0, 0.3)
        within(m, "L2 battery V", r["v0"], 12.2, 12.8)
        within(m, "fault start, s", r["t0"], 6.0, 22.0)
        within(m, "fault length, s", r["t1"] - r["t0"], 1.0, 2.0)
        assert not r["full"]
        sky_checks(m, 2, r)
        within(m, "shadows", len(r["shadow"]), 2, 2)
        for a, b, f in r["shadow"]:
            within(m, "shadow length, s", b - a, 4.5, 6.0)
            before = max(e for _, e in r["edge"] if e <= a + EPS)
            after = min((x for x, _ in r["edge"] if x >= b - EPS), default=30.0)
            within(m, "shadow after its ramp, s", a - before, 2.5, 3.0)
            within(m, "shadow before the next ramp, s", after - b, 1.0, 1.6)
    weak = [(a, b) for a, b, f in long_["shadow"] if f > 0.7]
    assert len(weak) == 1 and all(f < 0.7 for _, _, f in s["shadow"])
    for a, b, f in long_["shadow"]:
        within(m, "weak factor" if f > 0.7 else "strong factor", f,
               *((0.74, 0.76) if f > 0.7 else (0.25, 0.45)))
    for _, _, f in s["shadow"]:
        within(m, "strong factor", f, 0.25, 0.45)
    on, off = weak[0]
    judged = max(judged_bins(long_, a, b) for a, b in windows(long_) if on <= a < off)
    within(m, "weak shadow judged, bins", judged, JUDGED_MIN, 10 ** 4)
    # the weak shadow arrives after the fault's unjudged time, or is judged before the fault
    after_fault = on - (long_["t1"] + ZONE + REACT_2)       # 4.5 s
    before_fault = long_["t0"] - (on + REACT_2 + JUDGED_MIN / 100)
    m.see("weak shadow: 4.5 s after the fault, or judged before it (margin, s)",
          max(after_fault, before_fault))
    assert max(after_fault, before_fault) >= -EPS
    strong = [judged_bins(s, a, b) for a, b in windows(s)
              if any(x - 1e-6 <= a <= y for x, y, _ in s["shadow"])]
    within(m, "strong shadow of S judged, bins", max(strong), 100, 10 ** 4)


@pytest.mark.parametrize("level", (1, 2))
def test_every_guarantee_in_the_plan_text(level):
    m = Range()
    for seed in range(1, SEEDS + 1):
        got, runs = read(gen_plan.text(gen_plan.solar.draw(level, seed), seed, 1))
        assert got == level and len(runs) == 2
        (level1 if level == 1 else level2)(m, runs)
    for name, (lo, hi) in sorted(m.items()):
        print(f"L{level} {name}: {lo:.6g} .. {hi:.6g}")
