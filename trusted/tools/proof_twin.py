#!/usr/bin/env python3
"""Compare twin runs of the smoke firmware with the host model, then judge them.

    python3 trusted/tools/proof_twin.py RUNDIR ...

A RUNDIR is named l<level>-s<seed> (a suffix after the seed is ignored) and holds the logs
of one run.  Compared: every centre frame of bus.log and centre.log (time and bytes), every
button and fault edge of io<i>.log, the width and id each controller printed, the END lines.
Then each run is judged with evaluate(), and the clock error of each controller is measured
from the smoke firmware's 1 s PED_R lamp.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import corridor  # noqa: E402

LOGS = [f"lamps{i}.log" for i in range(4)] + [f"io{i}.log" for i in range(4)]
CFG = re.compile(r"SMOKE CFG magic=55564346 width_mm=(\d+) id=(\d)")


def body(path):
    lines = path.read_text().splitlines()
    return lines[:-1], lines[-1]


def measured_ppm(path):
    """From the first and last edge of PED_R after the boot write; its period is 1 s local."""
    edges = [int(x.split()[0]) for x in path.read_text().splitlines() if " PED_R " in x]
    edges = [t for t in edges if t > 500_000]
    period = (edges[-1] - edges[0]) / (len(edges) - 1)
    return (1e6 / period - 1) * 1e6, (edges[-1] - edges[0]) / 1e6


def main(argv):
    total = {}
    late = {i: [0, 0, None, None] for i in range(4)}     # edges, equal, min, max of twin - plan
    frames = [0, 0, 0]                                    # compared, equal, largest time difference
    widths = [0, 0]
    markers = [0, 0]
    checks = {}
    unseen = {}
    ppm = []
    for run in map(Path, argv):
        m = re.match(r"l(\d)-s(\d+)", run.name)
        level, seed = int(m.group(1)), int(m.group(2))
        d = corridor.draw(seed)
        end = corridor.L1_END_US if level == 1 else corridor.L2_END_US
        host = corridor.centre_schedule(seed, level)
        want = {"bus.log": [f"{t} centre {f.hex()} crc_ok={int(corridor.parse_frame(f) is not None)}"
                            for t, _, f in host],
                "centre.log": [f"{t} {k} {f.hex()}" for t, k, f in host]}
        for name in LOGS + ["bus.log"] + (["centre.log"] if level == 2 else []):
            markers[0] += 1
            markers[1] += body(run / name)[1] == f"{end} END"
        for name in ("bus.log", "centre.log") if level == 2 else ("bus.log",):
            got = body(run / name)[0]
            frames[0] += max(len(got), len(want[name]))
            frames[1] += sum(a == b for a, b in zip(got, want[name]))
            for a, b in zip(got, want[name]):
                frames[2] = max(frames[2], abs(int(a.split()[0]) - int(b.split()[0])))
            if got != want[name]:
                print(f"DIFF {run.name} {name}: {len(got)} lines, host {len(want[name])}")
        for i in range(4):
            plan = sorted([(t, f"BTN {lv}") for t, lv in corridor.button_edges(d, i, end)]
                          + [(t, k.upper()) for t, k in corridor.fault_times(d, end)], key=lambda e: e[0])
            got = [(int(x.split()[0]), x.split(" ", 1)[1]) for x in body(run / f"io{i}.log")[0]
                   if " BTN " in x or "FAULT" in x]
            row = late[i]
            if [g[1] for g in got] != [p[1] for p in plan]:
                print(f"DIFF {run.name} io{i}: {len(got)} edges, plan {len(plan)}, or another order")
            for p, g in zip(plan, got):
                diff = g[0] - p[0]
                row[0] += 1
                row[1] += diff == 0
                if row[2] is None or diff < row[2]:
                    row[2] = diff
                if row[3] is None or diff > row[3]:
                    row[3] = diff
                    row.append((run.name, p[0], g[0]))
            found = CFG.search((run / f"console{i}.log").read_text())
            widths[0] += 1
            widths[1] += bool(found) and (int(found[1]), int(found[2])) == (d["nodes"][i]["width_mm"], i)
        verdict, failed, metrics, reason = corridor.judge_dir(run, seed, level)
        names = set(metrics.get("_void", []))
        print(f"{run.name} verdict={verdict} failed={','.join(sorted(failed))} "
              f"void={','.join(sorted(names))} {reason}")
        total[level, verdict] = total.get((level, verdict), 0) + 1
        for check in metrics.get("_why", {}):
            unseen[level, check] = unseen.get((level, check), 0) + 1
        for check in CHECKS[level]:
            state = "failed" if check in failed else "void" if check in names else "passed"
            checks.setdefault((level, check), {"failed": 0, "passed": 0, "void": 0})[state] += 1
        if level == 2:
            for i in range(4):
                got, span = measured_ppm(run / f"lamps{i}.log")
                ppm.append((run.name, i, d["nodes"][i]["clock_ppm"], got, span))
    print(f"verdicts {total}")
    print(f"frames compared={frames[0]} equal={frames[1]} largest_dt_us={frames[2]}")
    for i, row in late.items():
        print(f"edges c{i} compared={row[0]} equal={row[1]} dt_us min={row[2]} max={row[3]} "
              f"worst={row[-1] if len(row) > 4 else None}")
    print(f"widths_and_ids equal={widths[1]}/{widths[0]} end_markers={markers[1]}/{markers[0]}")
    for (level, check), c in checks.items():
        print(f"L{level} {check:18s} failed={c['failed']} passed={c['passed']} void={c['void']} "
              f"unseen={unseen.get((level, check), 0)}")
    for i in range(4):
        rows = [r for r in ppm if r[1] == i]
        if rows:
            err = [r[3] - r[2] for r in rows]
            print(f"clock c{i} measured-drawn ppm min={min(err):.2f} max={max(err):.2f} over {len(rows)} runs")
    for name, i, drawn, got, span in ppm:
        if name == "l2-s1":
            print(f"clock {name} c{i} drawn={drawn:+d} measured={got:+.2f} span_s={span:.1f}")
    return 0


L1 = ["startup-sequence", "conflict-free", "phase-order", "min-green", "cycle-split", "pedestrian", "no-dark"]
CHECKS = {1: L1, 2: L1 + ["bus-filter", "corridor-offset", "slew-limit", "green-wave", "plan-change",
                          "preemption", "holdover-silence", "fail-safe-flash"]}

if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
