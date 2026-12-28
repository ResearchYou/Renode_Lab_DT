#!/usr/bin/env python3
"""A level's seeds, flown with a reference: every check's passes, the worst of each timed and
counted quantity with its seed and margin beside the model's worst, the cost, the repeated pair.

    proof.py OUT... [--label reference] [--repeat again]

OUT is a run directory of `lab run` (its rows are OUT/output/output/l<L>s<seed>-<label>/). Rows
labelled --repeat are compared with --label's row of the same plan, byte for byte. Exit 0 when
every row passes every check and every pair is equal, else 1.
"""
import argparse
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import judge
import bus

ROW = re.compile(r"l(\d)s(\d+)-(.+)")


def rows(runs):
    """{(level, seed, label): directory} of every row of the runs."""
    out = {}
    for run in runs:
        for d in sorted(Path(run).glob("output/output/*")):
            m = ROW.fullmatch(d.name)
            if m and d.is_dir():
                key = (int(m[1]), int(m[2]), m[3])
                if key in out:
                    raise SystemExit(f"two rows {d.name}: {out[key]} and {d}")
                out[key] = d
    return out


def cost(d):
    text = (d / "time.txt").read_text().splitlines()[-1]
    v = {k: float(x) for k, x in (w.split("=") for w in text.split())}
    return {"wall s": v["wall"], "processor s": v["user"] + v["sys"], "maxrss kB": v["maxrss_kb"]}


def worse(sense, a, b):
    return a < b if sense == "min" else a > b


def take(table, meas, seed):
    for name, sense, _, _ in bus.LIMITS:
        if name in meas:
            v = min(meas[name]) if sense == "min" else max(meas[name])
            if (name, sense) not in table or worse(sense, v, table[name, sense][0]):
                table[name, sense] = (v, seed)


def table_lines(twin, model):
    """The margins table and the smallest margin of it."""
    out = ["| Quantity | Limit | Twin worst | Seed | Margin | Model worst |", "|---|---:|---:|---:|---:|---:|"]
    least = None
    for name, sense, limit, text in bus.LIMITS:
        if (name, sense) not in twin:
            continue
        v, seed = twin[name, sense]
        m = bus.margin(name, sense, limit, v)
        if least is None or m < least[0]:
            least = (m, text, seed)
        out.append(f"| {text} | {limit} | {v} | {seed} | {m:.1%} | "
                   f"{model.get((name, sense), ('-',))[0]} |")
    return out, least


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+")
    ap.add_argument("--label", default="reference")
    ap.add_argument("--repeat", default="again")
    a = ap.parse_args(argv)
    found = rows(a.runs)
    bad = False
    for level in sorted({k[0] for k in found}):
        seeds = sorted(s for lv, s, label in found if lv == level and label == a.label)
        passes, verdicts, twin, model, costs = Counter(), Counter(), {}, {}, []
        checks = bus.CHECKS1 + (bus.CHECKS2 if level >= 2 else ())
        for seed in seeds:
            d = found[level, seed, a.label]
            plan, result, meas, verdict = judge.judge_run(d)
            verdicts[verdict] += 1
            for c in checks:
                passes[c] += verdict != "void" and result[c] is None
            if verdict != "pass":
                print(f"level {level} seed {seed}: {verdict} "
                      + "; ".join(f"{c}: {w}" for c, w in result.items() if w))
            take(twin, meas, seed)
            mres, mmeas, mverdict = judge.model_row(plan, "reference")[1]
            take(model, mmeas, seed)
            if mverdict != "pass":
                print(f"level {level} seed {seed}: model {mverdict}")
            costs.append(cost(d))
        print(f"\n== level {level}: {verdicts['pass']} of {len(seeds)} runs pass every check "
              f"{dict(verdicts)}")
        print("passes per check: " + " ".join(f"{c}={passes[c]}/{len(seeds)}" for c in checks))
        lines, least = table_lines(twin, model)
        print("\n".join(lines))
        if least:
            print(f"smallest margin {least[0]:.1%}: {least[1]} (seed {least[2]})")
        for k in costs[0] if costs else ():
            v = [c[k] for c in costs]
            print(f"{k}: least {min(v):.2f} median {statistics.median(v):.2f} most {max(v):.2f}")
        for (lv, seed, label), d in sorted(found.items()):
            if lv == level and label == a.repeat:
                first = found.get((level, seed, a.label))
                same = first is not None and (first / "bus.log").read_bytes() == (d / "bus.log").read_bytes()
                print(f"pair seed {seed}: bus.log {'equal' if same else 'DIFFERS'}")
                bad |= not same
        bad |= verdicts["pass"] != len(seeds)
    return 1 if bad or not found else 0


if __name__ == "__main__":
    sys.exit(main())
