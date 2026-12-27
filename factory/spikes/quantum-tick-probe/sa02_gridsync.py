#!/usr/bin/env python3
"""GridSync of record, node by node, from the reference runs on disk (no run).

  sa02_gridsync.py MODEL_DIR RUNDIR...

MODEL_DIR holds gs_plan.py, gs_twin.py and checks.py of a7867fb0 (`git show` into scratch). Every
RUNDIR/p*/output/batch/reference@sN/output is judged once per node with the scenario's own checks,
so each margin is that node's alone.
"""
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import checks  # noqa: E402
from gs_plan import Plan  # noqa: E402

FULL = ("s11", "s2101")
rows = defaultdict(dict)  # (level, check, quantity, unit, sense, limit) -> {(seed, node): value}
draws = {}
for root in map(Path, sys.argv[2:]):
    level = int(re.match(r"l(\d)", root.name).group(1))
    for out in sorted(root.glob("p*/output/batch/reference@s*/output")):
        label = out.parent.name.split("@")[1]
        if "again" in label:
            continue
        for n in range(3):
            plan = Plan(int(label[1:]), n, level)
            truth, events = ((out / f"pmu{n + 1}" / f).read_text().splitlines() for f in ("truth.csv", "events.log"))
            draws[level, label, n] = ((plan.nvic_hz - 168_000_000) / 168, (plan.tick_ns - 1_000_000))
            for found in checks.judge([checks.Node(plan, truth, events)]):
                for m in found.margins:
                    rows[level, found.id, m.quantity, m.unit, m.sense, m.limit][label, n] = m.worst

seeds = defaultdict(set)
for level, label, _ in draws:
    seeds[level].add(label)
for level in sorted(seeds):
    print(f"\n## level {level}: draws ({len(seeds[level])} seeds)")
    for label in sorted(seeds[level], key=lambda s: int(s[1:])):
        print(label, " ".join(f"pmu{n + 1}: nvic {draws[level, label, n][0]:+.0f} ppm, tick {draws[level, label, n][1]:+d} ns;"
                             for n in range(3)))
    for label in (s for s in FULL if s in seeds[level]):
        print(f"\n## level {level}, {label}: pmu1 / pmu2 / pmu3 (limit)")
        for key, v in rows.items():
            if key[0] == level:
                print(f"{key[1]:17} {key[2]:34} {' / '.join(f'{v[label, n]:g}' for n in range(3))} ({key[5]:g} {key[3]})")
    print(f"\n## level {level}, all seeds: mean pmu1/pmu2/pmu3; pmu3 minus mean of peers, as share of limit; "
          "worst per node; seeds where pmu3 is better / worse than both")
    for key, v in rows.items():
        if key[0] != level:
            continue
        lv, check, quantity, unit, sense, limit = key
        names = sorted(seeds[lv])
        cols = [[v[s, n] for s in names] for n in range(3)]
        mean = [sum(c) / len(c) for c in cols]
        worst = [(max if sense == "max" else min)(c) for c in cols]
        sign = 1 if sense == "max" else -1
        better = sum(sign * v[s, 2] < min(sign * v[s, 0], sign * v[s, 1]) for s in names)
        worse = sum(sign * v[s, 2] > max(sign * v[s, 0], sign * v[s, 1]) for s in names)
        diff = mean[2] - (mean[0] + mean[1]) / 2
        per_seed = max((v[s, 2] - (v[s, 0] + v[s, 1]) / 2 for s in names), key=abs)
        print(f"{check:17} {quantity:34} mean {' / '.join(f'{m:.4g}' for m in mean)} diff {100 * diff / limit:+.2f}% "
              f"largest one-seed {100 * per_seed / limit:+.2f}% worst {' / '.join(f'{w:g}' for w in worst)} "
              f"better {better} worse {worse} ({limit:g} {unit})")

positive = {level: [sum(draws[level, s, n][0] > 0 for s in seeds[level] for n in (0, 1)), 2 * len(seeds[level])]
            for level in seeds}
print("\nfast SysTick on pmu1/pmu2 [count, of]:", positive)

# How soon each node's firmware answers, in model ticks: TX, ADJ or STEP after the last RX line.
lags = defaultdict(lambda: defaultdict(int))
for root in map(Path, sys.argv[2:]):
    for out in root.glob("p*/output/batch/reference@s*/output"):
        if "again" in out.parent.name:
            continue
        for n in range(3):
            rx = None
            for line in (out / f"pmu{n + 1}" / "events.log").read_text().splitlines():
                word, k = line.split(" ")[:2]
                if word == "RX":
                    rx = int(k)
                elif word in ("TX", "ADJ", "STEP", "QUAL") and rx is not None:
                    lags[word, n][min(int(k) - rx, 2)] += 1
print("\nanswer after the last RX, model ticks (2 = two or more): word node {lag: count}")
for key in sorted(lags):
    print(key[0], f"pmu{key[1] + 1}", dict(sorted(lags[key].items())))
