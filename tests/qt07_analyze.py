#!/usr/bin/env python3
"""Read qt07's flown pods: margins, pairs, processor seconds, alternatives, graded rows,
on-target verdicts and matrix comparison against EXPECTED."""
from __future__ import annotations

import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools"),
                str(Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit")))]
import meter  # noqa: E402

RUNS = Path.home() / "lab-runs/qt07"
SEEDS = (*range(1, 11), *range(50001, 50011))


def read_measures(level: int):
    batch = RUNS / f"margins-l{level}/output/batch"
    per, cpus = {}, []
    for seed in SEEDS:
        doc = json.loads((batch / f"reference@s{seed}/results.json").read_text())
        assert doc["passed"] and doc["run"]["seed"] == seed, (level, seed)
        per[seed] = doc["run"]["measures"]
        cpus.append(doc["run"]["renode_cpu_seconds"])
    return per, (min(cpus), statistics.median(cpus), max(cpus))


def main() -> int:
    for level in (1, 2):
        batch = RUNS / f"margins-l{level}/output/batch"
        if not batch.is_dir():
            print(f"L{level} margins not yet flown")
            continue
        per, cpu = read_measures(level)
        print(f"L{level}: {len(per)} of 20 seeds pass; processor seconds {cpu[0]:.3f} / {cpu[1]:.3f} / {cpu[2]:.3f}")
        limits = {"answer_lat": ("answer-deadline", meter.ANSWER_DEADLINE_US, "max"),
                  "grid_late": ("temp-grid", meter.GRID_LATE_US, "max"),
                  "grid_early": ("temp-grid", meter.GRID_EARLY_US, "max"),
                  "idle": ("idle-cost", meter.IDLE_L1_INSTR_S if level == 1 else meter.IDLE_L2_INSTR_S, "max"),
                  "busiest": ("idle-cost", meter.CAP_INSTR, "max"),
                  "edge_cost": ("pulse-cost", meter.EDGE_LIMIT_INSTR, "max")}
        if level == 2:
            limits["defer_max"] = ("deferred-deadline", meter.DEFER_WINDOW_US, "max")
        for key, (check, limit, sense) in limits.items():
            vals = {s: m[key] for s, m in per.items() if key in m}
            if not vals:
                continue
            s = max(vals, key=vals.get) if sense == "max" else min(vals, key=vals.get)
            margin = (limit - vals[s]) / limit if limit else 0.0
            print(f"  {check:18s} {key:11s} limit {limit:>10} worst {vals[s]:10.4f} seed {s} margin {100*margin:.1f}%")
        if level == 2:
            print("  defer_min", min(m["defer_min"] for m in per.values()),
                  "defer_early", max(m["defer_early"] for m in per.values()))
        a = (batch / "reference@s1/output/peer.log").read_bytes()
        b = (batch / "reference@s1-again/output/peer.log").read_bytes()
        print(f"  pair seed 1: peer.log identical={a == b} ({len(a)} bytes)")
    for level in (1, 2):
        for part in ("matrix-l1", "matrix-l2a", "matrix-l2b", "graded-l1", "graded-l2"):
            table = RUNS / part / "table.tsv"
            if not table.exists():
                print(f"{part}: not yet flown")
    for level in (1, 2):
        table = RUNS / f"graded-l{level}/table.tsv"
        if table.exists():
            print(f"\ngraded L{level}:")
            print(table.read_text().rstrip())
    for alt in sorted((ROOT / "reference/alternatives-l2").iterdir()):
        print("alt", alt.name, "dir ok", (alt / "app.conf").is_file())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
