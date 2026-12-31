#!/usr/bin/env python3
"""Write docs/margins.json (lab.margins/1) from the reference rows flown through each image.

    python3 -B tests/margins.py ~/lab-runs/sw19mx sw19 9b16dc9f

RUNS is a flight of the packs of tests/pack_rows.py --part all (l1-first and l2-first hold the reference
at every seed), TAG its images TAG-l1 and TAG-l2, COMMIT what they were built from.

Every value is read from the runs' results.json or counted again from bench.log, store.txt and plan.txt.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model")]
import judge  # noqa: E402
import proof  # noqa: E402
import watch  # noqa: E402

SEEDS = (*range(1, 11), *range(50001, 50011))
CPU_BUDGET_S = 20.0
# which check holds each timed quantity of watch.margins_of
CHECK = {"boot report after reset, us": "boot-report",
         "boot report after reset at a boot that owes a silent record, us": "silent-death",
         "silent record complete after reset, us (limit: the report's)": "silent-death",
         "job body after the dispatch, us (limit: the validator's bound)": "silent-death",
         "pump off after the last depth mark, us": "overflow",
         "pump off after the hung job's start, us": "supervision",
         "pump off after an instruction fault or panic, us": "safe-state",
         "pump on after reset, us": "restart-hold",
         "pump on after the acknowledgement, us": "restart-hold",
         "record complete after the fault, us (limit: least watchdog)": "record-written",
         proof.LONGEST: "supervision"}
# Accepted alternatives flown on the images beside the reference (all pass at seeds 1 and 2).
SOLUTIONS = {level: sorted(p.name for p in (ROOT / f"reference/alternatives-l{level}").iterdir()) for level in (1, 2)}
COUNTED = (  # check, quantity, unit, limit, sense, reason, key
    ("record-written", "new records a crash leaves", "records", 1, "max",
     "Every crash leaves one new valid record: a second one is the defect itself.", "new"),
    ("ring-sequence", "records of the last three that are gone", "records", 0, "max",
     "The last three records survive everything.", "gone"),
    ("quiet-life", "record words changed in a life without a fault", "words", 0, "max",
     "A healthy life changes no record.", "quiet"),
    ("cut", "records of a cut write that count as valid", "records", 0, "max",
     "After a torn record the report names the newest complete one.", "torn"),
    ("silent-death", "silent records beyond or short of the one owed", "records", 0, "max",
     "A death that left nothing owes exactly one record at the next boot.", "silent"),
)


def counts(run: Path) -> dict:
    """Whole things counted in one run's plan and dumps."""
    plan = judge.gen_plan.plan_from_text((run / "plan.txt").read_text(encoding="ascii"))
    dumps = watch.dump_parse((run / "store.txt").read_text(encoding="ascii"))
    out = {"new": 0, "gone": 0, "quiet": 0, "torn": 0, "silent": 0}
    prev, complete, owed = [0] * watch.STORE_WORDS, [], False
    for life, dump in zip(plan["lives"], dumps):
        recs = [watch.slot(dump, i) for i in range(watch.K) if watch.sw_record_valid(watch.slot(dump, i))]
        before = [watch.slot(prev, i) for i in range(watch.K) if watch.sw_record_valid(watch.slot(prev, i))]
        new = [r for r in recs if r not in before]
        silent = [r for r in new if r[2] == watch.KIND["silent"]]
        new = [r for r in new if r not in silent]
        out["silent"] = max(out["silent"], abs(len(silent) - int(owed)))
        complete += sorted(r[1] for r in silent)
        cut, kind = life["cut"] is not None, life["kind"]
        if kind in ("none", "silent"):
            out["quiet"] = max(out["quiet"], sum(a != b for a, b in zip(dump[:watch.RING_WORDS], prev[:watch.RING_WORDS]))
                               if not silent else 0)
        elif cut:
            out["torn"] = max(out["torn"], len(new))
        else:
            out["new"] = max(out["new"], len(new))
            complete += [r[1] for r in new]
        out["gone"] = max(out["gone"], sum(s not in [r[1] for r in recs] for s in complete[-(watch.K - 1):]))
        owed = plan["level"] == 2 and (kind == "silent" or (cut and kind in ("illegal_t", "panic")))
        prev = dump
    return out


def row(check, level, quantity, unit, limit, values, drawn, sense="max"):
    sign = 1 if sense == "max" else -1
    worst = max(values, key=lambda s: sign * values[s])
    return {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense, "limit": limit,
            "worst": round(values[worst], 4), "worst_draw": f"seed {worst}", "draws": len(values), "drawn": drawn,
            "margin": round(sign * (limit - values[worst]) / limit, 4) if limit else None}


def main(runs: Path, tag: str, commit: str):
    margins, counted, cpus = [], [], {}
    for level in (1, 2):
        batch = runs / f"l{level}-first/output/batch"
        timed, limits, counts_of, cpu = {}, {}, {}, {}
        for seed in SEEDS:
            folder = batch / f"reference@s{seed}"
            doc = json.loads((folder / "results.json").read_text())
            assert doc["passed"] and doc["run"]["seed"] == seed, folder
            cpu[seed] = doc["run"]["renode_cpu_seconds"]
            for name, (value, limit) in proof.flown_margins(folder / "output").items():
                timed.setdefault(name, {})[seed] = value
                limits[name] = limit
            counts_of[seed] = counts(folder / "output")
        cpus[level] = (min(cpu.values()), statistics.median(cpu.values()), max(cpu.values()))
        drawn = f"{runs.name}/l{level}-first, image stackwatch:{tag}-l{level}, seeds 1..10 and 50001..50010"
        for name, values in sorted(timed.items()):
            margins.append(row(CHECK[name], level, name.split(", us")[0], "us", limits[name], values, drawn))
        margins.append(row("run-completes", level, "processor seconds of a run", "s", CPU_BUDGET_S, cpu, drawn))
        for check, quantity, unit, limit, sense, reason, key in COUNTED:
            if level == 1 and check in ("cut", "silent-death"):
                continue
            entry = row(check, level, quantity, unit, limit, {s: c[key] for s, c in counts_of.items()}, drawn, sense)
            del entry["margin"]
            counted.append({**entry, "reason": reason, "solutions": SOLUTIONS[level]})
    doc = {"schema": "lab.margins/1", "commit": commit,
           "image": [f"stackwatch:{tag}-l{level}" for level in (1, 2)], "margins": margins, "counted": counted,
           "not_numeric": ["build", "host-tests", "trusted-inputs", "record-content"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("processor seconds (least, median, most):", cpus)
    print("| level | check | quantity | limit | worst | seed | margin |\n|---|---|---|---:|---:|---|---:|")
    for x in margins:
        print(f"| {x['level']} | {x['check']} | {x['quantity']} | {x['limit']} | {x['worst']} | {x['worst_draw'][5:]} | "
              f"{100 * x['margin']:.1f} % |")
    for x in counted:
        print(f"| {x['level']} | {x['check']} (counted) | {x['quantity']} | {x['limit']} | {x['worst']} | {x['worst_draw'][5:]} | |")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit(__doc__)
    main(Path(sys.argv[1]).expanduser(), *sys.argv[2:])
