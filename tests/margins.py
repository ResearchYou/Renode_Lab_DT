#!/usr/bin/env python3
"""Write docs/margins.json (lab.margins/1) from the reference rows flown through each image.

    python3 -B tests/margins.py ~/lab-runs/bn09mx COMMIT bn09

The directory is what factory/bin/fly-matrix wrote for the images TAG-l1 and TAG-l2: batches
l<level>-first and l<level>-rest with the reference at SEEDS.

Every value is read from the runs' results.json: the measures bus.evaluate took from bus.log, the
load of `idle` and the processor seconds of Renode.
"""
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/tools"), str(ROOT / "trusted/model")]
import bus  # noqa: E402
import grade  # noqa: E402
import judge  # noqa: E402

SEEDS = (*range(1, 11), *range(50001, 50011))
TEXT = {(name, sense): (limit, text) for name, sense, limit, text in bus.LIMITS}
# check, measure, sense, lowest level.  `use` is the first byte after a token or a poll, `token_use`
# after a token alone; `reply` holds the Reply Postponed of a slow point too.
ROWS = (("token", "token_use", "max", 1), ("poll-answer", "use", "max", 1), ("reply", "reply", "max", 1),
        ("outbox", "outbox_tokens", "max", 1), ("postponed", "reply", "max", 1), ("retry", "retry", "min", 2),
        ("retry", "retry", "max", 2), ("search", "search", "min", 2), ("search", "search", "max", 2),
        ("lost-token", "slot", "min", 2), ("lost-token", "slot", "max", 2), ("poll-rate", "poll_tokens", "min", 2),
        ("poll-rate", "poll_tokens", "max", 2), ("new-master", "found_tokens", "max", 2),
        ("sole", "sole_found", "max", 2), ("sole", "sole_outbox", "max", 2),
        ("deferred", "deferred_tokens", "max", 1))


def row(check, level, quantity, unit, sense, limit, values, drawn, scale=None):
    sign = 1 if sense == "max" else -1
    worst = max(values, key=lambda s: sign * values[s])
    out = {"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense, "limit": limit,
           "worst": round(values[worst], 4), "worst_draw": f"seed {worst}", "draws": len(values), "drawn": drawn,
           "margin": round(sign * (limit - values[worst]) / (scale or abs(limit)), 4)}
    if scale:
        out["scale"] = scale
    return out


def main(runs: Path, commit: str, tag: str):
    margins, cpus, loads = [], {}, {}
    for level in (1, 2):
        docs = {}
        for s in SEEDS:
            path, = runs.glob(f"l{level}-*/**/output/batch/reference@s{s}/results.json")
            docs[s] = json.loads(path.read_text())
        for seed, doc in docs.items():
            assert doc["run"]["seed"] == seed and all(c["passed"] for c in doc["checks"]), (level, seed)
        drawn = f"{runs.name}, image turnkeeper:{tag}-l{level}, seeds 1..10 and 50001..50010"
        load = {s: d["run"]["load"] for s, d in docs.items()}
        cpu = {s: d["run"]["renode_cpu_seconds"] for s, d in docs.items()}
        loads[level] = (min(load.values()), max(load.values()))
        cpus[level] = (min(cpu.values()), statistics.median(cpu.values()), max(cpu.values()))
        for check, name, sense, lowest in ROWS:
            if level < lowest:
                continue
            values = {s: d["run"]["measures"][name][0 if sense == "min" else 1]
                      for s, d in docs.items() if name in d["run"]["measures"]}
            limit, text = TEXT[("use" if name == "token_use" else name, sense)]
            unit = "tokens" if name.endswith("tokens") else "us"
            quantity = "first byte after a token, us" if name == "token_use" else text
            margins.append(row(check, level, quantity, unit, sense, limit, values, drawn,
                               scale=10_000 if name == "slot" else None))
        margins.append(row("idle", level, "share of a never-idle processor's instructions", "share", "max",
                           judge.LOAD_LIMIT, load, drawn))
        margins.append(row("run-completes", level, "processor seconds of a run", "s", "max",
                           grade.CPU_BUDGET_S[level], cpu, drawn))
    doc = {"schema": "lab.margins/1", "commit": commit, "image": [f"turnkeeper:{tag}-l{lv}" for lv in (1, 2)],
           "margins": margins,
           "not_numeric": ["build", "host-tests", "trusted-inputs", "frame-check", "ignores", "turn", "one-frame",
                           "frame-gap"]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    print("processor seconds (least, median, most):", cpus)
    print("load (least, most):", loads)
    print("| level | check | quantity | limit | worst | seed | draws | margin |\n|---|---|---|---:|---:|---|---:|---:|")
    for x in margins:
        print(f"| {x['level']} | {x['check']} | {x['quantity']} | {x['limit']} | {x['worst']} | {x['worst_draw'][5:]} | "
              f"{x['draws']} | {100 * x['margin']:.1f} % |")


if __name__ == "__main__":
    main(Path(sys.argv[1]).expanduser(), *sys.argv[2:4])
