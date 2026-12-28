#!/usr/bin/env python3
"""Write docs/margins.json (lab.margins/1) from the reference rows flown through each image.

    python3 -B tests/margins.py ~/lab-runs/mt07 COMMIT

The runs are the proof batches: margins-l1 and margins-l2, rows reference@s<seed> at seeds
1 to 20 (plus reference@s1-again), or the old labels l<L>s<seed>-reference (plus l<L>s1-again).
Every value is read from the rows' results.json: the measures motor.evaluate took from
motor.log, the load of `idle` and the processor seconds of Renode.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model"), str(ROOT / "trusted/labkit")]
import grade  # noqa: E402
import judge  # noqa: E402
import motor  # noqa: E402

SEEDS = tuple(range(1, 21))
TAGS = {1: "mt07-l1", 2: "mt07-l2"}
ROWS = (
    ("commutation", "commutation", "us", "max", motor.LAG_US, 1,
     "wrong pattern with the bridge on, us"),
    ("speed-band", "speed-band", "%", "max", motor.BAND_PCT, 1,
     "worst 10 ms mean error over the command, %"),
    ("overshoot", "overshoot", "%", "max", motor.OVERSHOOT_PCT, 1,
     "highest speed above a raised command, %"),
    ("stop", "stop", "us", "max", motor.STOP_US, 1, "time from a stop to the bridge off, us"),
    ("peak-current", "peak-current", "A", "max", motor.PEAK_A, 2, "highest phase current, A"),
    ("over-current-time", "over-current-time", "us", "max", motor.OVER_US, 2,
     "longest time above the rated current in 100 ms, us"),
    ("stall-trip", "stall-trip", "us", "max", motor.TRIP_US, 2,
     "time from the jam to the bridge off, us"),
    ("hall-trip", "hall-trip", "us", "max", motor.HALL_US, 2,
     "time from the first invalid code to the bridge off, us"),
    ("restart", "restart", "us", "max", motor.RESTART_US, 2,
     "time from a restart command to the bridge on, us"),
)


def row(check, level, quantity, unit, sense, limit, values, drawn, scale=None):
    sign = 1 if sense == "max" else -1
    worst = max(values, key=lambda s: sign * values[s])
    out = {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
           "limit": limit, "worst": round(values[worst], 4), "worst_draw": f"seed {worst}",
           "draws": len(values), "drawn": drawn,
           "margin": round(sign * (limit - values[worst]) / (scale or abs(limit)), 4)}
    if scale:
        out["scale"] = scale
    return out


def main(runs: Path, commit: str):
    margins, cpus, loads = [], {}, {}
    for level in (1, 2):
        docs = {}
        batch = runs / f"margins-l{level}"
        try:
            run_id = json.loads((batch / "metrics.json").read_text()).get("run_id")
        except (OSError, ValueError):
            run_id = None
        for seed in SEEDS:
            path = batch / f"output/batch/reference@s{seed}/results.json"
            if not path.exists():
                path = batch / f"output/batch/l{level}s{seed}-reference/results.json"
            docs[seed] = json.loads(path.read_text())
        for seed, doc in docs.items():
            assert doc["run"]["seed"] == seed and all(c["passed"] for c in doc["checks"]), (level, seed)
        drawn = f"{run_id or batch.name} proof, image steadycut:{TAGS[level]}, seeds 1..20"
        load = {s: d["run"]["load"] for s, d in docs.items()}
        cpu = {s: d["run"]["renode_cpu_seconds"] for s, d in docs.items()}
        loads[level] = (min(load.values()), max(load.values()))
        cpus[level] = (min(cpu.values()), statistics.median(cpu.values()), max(cpu.values()))
        for check, name, unit, sense, limit, lowest, quantity in ROWS:
            if level < lowest:
                continue
            values = {s: d["run"]["measures"][name] for s, d in docs.items() if name in d["run"]["measures"]}
            margins.append(row(check, level, quantity, unit, sense, limit, values, drawn))
        margins.append(row("idle", level, "share of a never-idle processor's instructions", "share",
                           "max", motor.LOAD_LIMIT, load, drawn))
        margins.append(row("run-completes", level, "processor seconds of a run", "s", "max",
                           grade.CPU_BUDGET_S[level], cpu, drawn))
    doc = {"schema": "lab.margins/1", "commit": commit, "image": [f"steadycut:{TAGS[lv]}" for lv in (1, 2)],
           "margins": margins,
           "not_numeric": ["build", "host-tests", "trusted-inputs", "no-start"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("processor seconds (least, median, most):", cpus)
    print("load (least, most):", loads)
    print("| level | check | quantity | limit | worst | seed | draws | margin |\n|---|---|---|---:|---:|---|---:|---:|")
    for x in margins:
        print(f"| {x['level']} | {x['check']} | {x['quantity']} | {x['limit']} | {x['worst']} | "
              f"{x['worst_draw'][5:]} | {x['draws']} | {100 * x['margin']:.1f} % |")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), sys.argv[2])