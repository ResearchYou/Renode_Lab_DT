#!/usr/bin/env python3
"""A level's seeds, flown with a reference: every check's passes, the worst of each timed and
counted quantity with its seed and margin beside the model's worst, the cost, the repeated pair.

    proof.py OUT... [--label reference] [--repeat again]

OUT is a run directory of `lab run` or `lab batch`: old rows are OUT/output/output/l<L>s<seed>-<label>/
or OUT/output/batch/l<L>s<seed>-<label>/output/, the kit's labels are
OUT/output/batch/reference@s<seed>[-again]/output/ (the level comes from the run directory's
name, e.g. margins-l1). Rows labelled --repeat are compared with --label's row of the same plan,
byte for byte. Exit 0 when every row passes every check and every pair is equal, else 1.
"""
import argparse
import json
import re
import statistics
import sys
from collections import Counter
from pathlib import Path

import judge
from judge import motor

ROW = re.compile(r"l(\d)s(\d+)-(.+)")
KIT_ROW = re.compile(r"reference@s(\d+)(-again)?")

# name, sense, limit, quantity text
QUANTITIES = (
    ("commutation", "max", motor.LAG_US, "commutation, wrong pattern us"),
    ("speed-band", "max", motor.BAND_PCT, "speed-band, % over the command"),
    ("overshoot", "max", motor.OVERSHOOT_PCT, "overshoot, % above a raised command"),
    ("stop", "max", motor.STOP_US, "stop, us to bridge off"),
    ("peak-current", "max", motor.PEAK_A, "peak current, A"),
    ("over-current-time", "max", motor.OVER_US, "time above the rated current in 100 ms, us"),
    ("stall-trip", "max", motor.TRIP_US, "stall-trip, jam to bridge off, us"),
    ("hall-trip", "max", motor.HALL_US, "hall-trip, invalid code to bridge off, us"),
    ("restart", "max", motor.RESTART_US, "restart, command to bridge on, us"),
    ("idle", "max", motor.LOAD_LIMIT, "idle, share of a never-idle processor"),
)


def run_level(run, d):
    """The level a kit-labelled row belongs to: from the run directory's name or results.json."""
    for part in reversed(Path(run).parts):
        m = re.search(r"(?:^|[-_])l([12])(?:$|[-_])", part.lower())
        if m:
            return int(m[1])
    for candidate in (d.parent / "results.json", d / "results.json"):
        if candidate.exists():
            try:
                level = json.loads(candidate.read_text()).get("run", {}).get("level")
            except (OSError, ValueError):
                level = None
            if level in (1, 2):
                return int(level)
    raise SystemExit(f"cannot tell the level of {d}; name the run directory margins-l1 or margins-l2")


def rows(runs):
    """{(level, seed, label): directory} of every row of the runs.

    Reads the old run_cluster layout (output/output/<label>/) and a lab batch with --full-output
    (output/batch/<label>/output/), both with labels l<L>s<seed>-<label> and with the kit's
    labels reference@s<seed> and reference@s<seed>-again."""
    out = {}
    for run in runs:
        found = list(sorted(Path(run).glob("output/output/*")))
        found += list(sorted(Path(run).glob("output/batch/*/output")))
        for d in found:
            label = d.parent.name if d.name == "output" else d.name
            m = ROW.fullmatch(label)
            key = None
            if m and (d / "motor.log").exists():
                key = (int(m[1]), int(m[2]), m[3])
            else:
                n = KIT_ROW.fullmatch(label)
                if n and (d / "motor.log").exists():
                    key = (run_level(run, d), int(n[1]), "again" if n[2] else "reference")
            if key is not None:
                if key in out:
                    raise SystemExit(f"two rows {label}: {out[key]} and {d}")
                out[key] = d
    return out


def cost(d):
    if (d / "time.txt").exists():
        text = (d / "time.txt").read_text().splitlines()[-1]
        v = {k: float(x) for k, x in (w.split("=") for w in text.split())}
        return {"wall s": v["wall"], "processor s": v["user"] + v["sys"], "maxrss kB": v["maxrss_kb"]}
    res = d / "results.json" if (d / "results.json").exists() else d.parent / "results.json"
    doc = json.loads(res.read_text())
    run = doc.get("run", {})
    wall = run.get("wall_seconds", {})
    wall_s = wall.get("total") if isinstance(wall, dict) else wall
    peak = 0.0
    label = d.parent.name if d.name == "output" else d.name
    for parent in (d, *d.parents):
        table = parent / "output" / "batch" / "table.tsv"
        if not table.exists():
            table = parent / "table.tsv"
        if table.exists():
            for line in table.read_text().splitlines()[1:]:
                w = line.split("\t")
                if w[0] == label and len(w) > 5 and w[5] != "-":
                    peak = float(w[5]) * 1024.0
            break
    return {"wall s": float(wall_s), "processor s": float(run.get("renode_cpu_seconds", 0.0)),
            "maxrss kB": peak}


def worse(sense, a, b):
    return a < b if sense == "min" else a > b


def take(table, res, seed):
    for name, sense, limit, _ in QUANTITIES:
        if name in res and res[name][1] is not None:
            v = res[name][1]
            if (name, sense) not in table or worse(sense, v, table[name, sense][0]):
                table[name, sense] = (v, seed)


def table_lines(twin, model):
    out = ["| Quantity | Limit | Twin worst | Seed | Margin | Model worst |", "|---|---:|---:|---:|---:|---:|"]
    least = None
    for name, sense, limit, text in QUANTITIES:
        if (name, sense) not in twin:
            continue
        v, seed = twin[name, sense]
        m = 100.0 * (limit - v) / abs(limit) if limit else 0.0
        if least is None or m < least[0]:
            least = (m, text, seed, v)
        out.append(f"| {text} | {limit} | {v} | {seed} | {m:.1f} % | "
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
        checks = motor.CHECKS_1 if level == 1 else motor.CHECKS_2
        for seed in seeds:
            d = found[level, seed, a.label]
            plan = (d / "plan.txt").read_text(encoding="ascii").splitlines()
            lines = judge.read_log(d / "motor.log") if (d / "motor.log").exists() else []
            res, miss, verdict = judge.judge(lines, plan)
            if not (d / "renode.log").exists() or "MOTOR_PLANT_FINISHED" not in \
                    (d / "renode.log").read_text(errors="replace"):
                verdict = "void"
            verdicts[verdict] += 1
            for c in checks:
                passes[c] += verdict != "void" and c in res and res[c][0]
            if verdict != "pass":
                print(f"level {level} seed {seed}: {verdict} "
                      + "; ".join(f"{c}: {res[c]}" for c in judge.failed(res)))
            take(twin, res, seed)
            _, mres = judge.model_row(plan, "reference")
            take(model, mres, seed)
            costs.append(cost(d))
        print(f"\n== level {level}: {verdicts['pass']} of {len(seeds)} runs pass every check "
              f"{dict(verdicts)}")
        print("passes per check: " + " ".join(f"{c}={passes[c]}/{len(seeds)}" for c in checks))
        lines, least = table_lines(twin, model)
        print("\n".join(lines))
        if least:
            print(f"smallest margin {least[0]:.1f} %: {least[1]} = {least[3]} (seed {least[2]})")
        for k in costs[0] if costs else ():
            v = [c[k] for c in costs]
            print(f"{k}: least {min(v):.2f} median {statistics.median(v):.2f} most {max(v):.2f}")
        for (lv, seed, label), d in sorted(found.items()):
            if lv == level and label == a.repeat:
                first = found.get((level, seed, a.label))
                same = first is not None and (first / "motor.log").read_bytes() == (d / "motor.log").read_bytes()
                print(f"pair seed {seed}: motor.log {'equal' if same else 'DIFFERS'}")
                bad |= not same
        bad |= verdicts["pass"] != len(seeds)
    return 1 if bad or not found else 0


if __name__ == "__main__":
    sys.exit(main())
