#!/usr/bin/env python3
"""Judge level 1 twin runs of a firmware tree and set them against the host model.

    python3 trusted/tools/proof_l1.py RUNDIR ...

A RUNDIR is named l1-s<seed> and holds the logs of one run. Each is judged with evaluate().
Metrics per controller come from evaluate() on four copies of that controller's lamp log (and
of its draw), for the twin and for the host model's reference on the same seed. Also counted:
pedestrian phases against presses drawn, button interrupts the firmware printed against the
drawn edges, and the smallest time between two interrupts of one press, by the cycle counter.
"""
from __future__ import annotations

import copy
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import corridor  # noqa: E402

CHECKS = ["startup-sequence", "conflict-free", "phase-order", "min-green", "cycle-split",
          "pedestrian", "no-dark"]
# check, metric, lower limit, upper limit
METRICS = [("startup-sequence", "startup_latency", None, 500), ("startup-sequence", "startup_flash_ms", 1000, 2500),
           ("startup-sequence", "startup_allred_ms", 300, 800), ("phase-order", "yellow_dev", None, 15),
           ("phase-order", "allred_dev", None, 10), ("min-green", "min_green_min", 1000, None),
           ("cycle-split", "split_dev", None, 30), ("cycle-split", "cycle_dev", None, 20),
           ("pedestrian", "ped_delay", None, 1.0), ("pedestrian", "walk_dev", None, 15),
           ("pedestrian", "clear_dev", None, 10)]
BTN = re.compile(r"UV BTN lv=(\d) ms=\d+ cyc=(\d+)")


def one_controller(run, i):
    """The run with controller i's lamps and draw in all four places."""
    view = copy.copy(run)
    view.d = copy.deepcopy(run.d)
    view.d["nodes"] = [view.d["nodes"][i]] * 4
    view.lamp_logs = [run.lamp_logs[i]] * 4
    return view


def fold(into, metrics):
    for _, name, low, high in METRICS:
        if name not in metrics:
            continue
        v = metrics[name]
        rows = into.setdefault(name, [v, v])          # smallest, largest
        rows[0], rows[1] = min(rows[0], v), max(rows[1], v)


def margin(low, high, vals):
    """Distance of the worst value to the nearest limit, and that limit."""
    out = []
    if low is not None:
        out.append((vals[0] - low, vals[0], low))
    if high is not None:
        out.append((high - vals[1], vals[1], high))
    return min(out)


def main(argv):
    groups = {"twin c3": {}, "twin c0..c2": {}, "host c3": {}, "host c0..c2": {}}
    verdicts, checks = {}, {c: {"passed": 0, "failed": 0, "void": 0} for c in CHECKS}
    served = [0, 0]
    edges = [0, 0]
    gaps = {"c3": None, "c0..c2": None}
    for path in map(Path, argv):
        seed = int(re.match(r"l1-s(\d+)", path.name).group(1))
        verdict, failed, metrics, reason = corridor.judge_dir(path, seed, 1)
        verdicts[verdict] = verdicts.get(verdict, 0) + 1
        for c in CHECKS:
            state = "failed" if c in failed else "void" if c in metrics.get("_void", []) else "passed"
            checks[c][state] += 1
        print(f"{path.name} verdict={verdict} failed={','.join(sorted(failed))} {reason}")
        for name, what in metrics.get("_why", {}).items():
            print(f"  not seen: {name}: {what}")
        if verdict == "void":
            continue
        twin = corridor.LogRun(path, seed, 1)
        host = corridor.Plant(seed, level=1).run()
        for i in range(4):
            group = "c3" if i == 3 else "c0..c2"
            for label, run in (("twin", twin), ("host", host)):
                bad, m = corridor.evaluate(one_controller(run, i))
                fold(groups[f"{label} {group}"], m)
                if label == "twin":
                    print(f"  c{i} failed={','.join(sorted(bad)) or '-'} "
                          + " ".join(f"{n}={m[n]:.3f}" for _, n, _, _ in METRICS if n in m))
            presses = [p for p in twin.d["nodes"][i]["presses"] if p["t_us"] < twin.end_us]
            served[1] += len(presses)
            served[0] += len(corridor.ped_episodes(corridor.events_to_intervals(twin.lamp_logs[i], twin.end_us)))
            seen = [(int(lv), int(c)) for lv, c in BTN.findall((path / f"console{i}.log").read_text())]
            edges[1] += len(corridor.button_edges(twin.d, i, twin.end_us))
            edges[0] += len(seen)
            for (_, a), (_, b) in zip(seen, seen[1:]):
                us = ((b - a) % 2**32) / 168.0
                if us < 50_000 and (gaps[group] is None or us < gaps[group]):
                    gaps[group] = us
    print(f"verdicts {verdicts}")
    for c, n in checks.items():
        print(f"{c:18s} passed={n['passed']} failed={n['failed']} void={n['void']}")
    print(f"presses served={served[0]} drawn={served[1]}")
    print(f"button interrupts seen={edges[0]} drawn edges={edges[1]}")
    print("smallest gap between two interrupts us: "
          + " ".join(f"{k}={v:.1f}" for k, v in gaps.items() if v is not None))
    print("metric (worst, margin to limit) | " + " | ".join(groups))
    for check, name, low, high in METRICS:
        row = []
        for vals in groups.values():
            if name in vals:
                m, worst, limit = margin(low, high, vals[name])
                row.append(f"{worst:.3f} ({m:.3f} to {limit}; {100 * m / limit:.1f} %)")
        print(f"{check:16s} {name:18s} " + " | ".join(row))
    return 0 if set(verdicts) == {"pass"} else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
