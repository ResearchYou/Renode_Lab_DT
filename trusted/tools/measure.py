#!/usr/bin/env python3
"""The measurements of SPEC section 9 from one run directory (oven.log, stats.txt, time.txt)."""
from __future__ import annotations

import argparse
import statistics
from pathlib import Path

TICK_US = 500


def read_log(path: Path) -> list[list]:
    out = []
    for line in path.read_text(encoding="ascii").splitlines():
        f = line.split()
        if len(f) >= 2:
            out.append([int(f[0]), f[1], *[int(x) if x.isdigit() else x for x in f[2:]]])
    return out


def summary(name: str, values) -> str:
    if not values:
        return f"M {name} n=0"
    return (f"M {name} n={len(values)} min={min(values)} median={statistics.median(values)} "
            f"max={max(values)}")


def step_times(log) -> list[int]:
    """Time between two S lines of one release with no other line between them."""
    return [b[0] - a[0] for a, b in zip(log, log[1:])
            if a[1] == b[1] == "S" and a[2:4] == b[2:4] and b[4] == a[4] + 1]


def preemption(log, step: int):
    """For a step interrupted by other jobs' lines: (time of the two steps' distance) minus one
    step and minus the span of the foreign lines: the two switches and what surrounds them."""
    last: dict = {}
    out = []
    for i, e in enumerate(log):
        if e[1] != "S":
            continue
        key = (e[2], e[3])
        if key in last:
            p = last[key]
            foreign = [x for x in log[p + 1:i] if x[1] in ("S", "B") and x[2] != e[2]]
            if foreign and e[4] == log[p][4] + 1:
                out.append(e[0] - log[p][0] - step - (foreign[-1][0] - foreign[0][0]))
        last[key] = i
    return out


def marks(log):
    """1: tick interrupt, 2: top job woken, 3: before sem give, 4: other thread, 5: back."""
    wake, over, back = [], [], []
    prev = {}
    for e in log:
        if e[1] != "MARK":
            continue
        t, v = e[0], e[2]
        if v == 2 and 1 in prev and t - prev[1] < 200:
            wake.append(t - prev[1])
        if v == 4 and 3 in prev and t - prev[3] < 200:
            over.append(t - prev[3])
        if v == 5 and 4 in prev and t - prev[4] < 200:
            back.append(t - prev[4])
        prev[v] = t
    return wake, over, back


def reports(log) -> list[int]:
    last: dict = {}
    out = []
    for e in log:
        if e[1] == "S":
            last[e[2], e[3]] = e[0]
        elif e[1] in ("OVR", "MISS") and (e[2], e[3]) in last:
            out.append(e[0] - last[e[2], e[3]])
    return out


def drift(log, job: int, period_us: int):
    """Least squares fit of the B lines of an absolutely released job: (ppb fast, residuals)."""
    pts = [(e[3], e[0]) for e in log if e[1] == "B" and e[2] == job]
    if len(pts) < 3:
        return None, []
    mx = statistics.fmean(n for n, _ in pts)
    my = statistics.fmean(t for _, t in pts)
    slope = (sum((n - mx) * (t - my) for n, t in pts) /
             sum((n - mx) ** 2 for n, _ in pts))
    res = [round(t - my - slope * (n - mx)) for n, t in pts]
    return round((1 - slope / period_us) * 1e9), res


def top_starts(log, job: int, period_us: int):
    """For each release of the highest job: its first step's start (50 us before the line) less
    its grid time (START + two ticks + n periods). The kernel clock's drift is in it."""
    start = next((e[0] for e in log if e[1] == "START"), None)
    if start is None:
        return []
    return [e[0] - 50 - (start + 2 * TICK_US + e[3] * period_us)
            for e in log if e[1] == "S" and e[2] == job and e[4] == 0]


def blocks(log):
    """(sleep asked, time from BLOCK to the next S of the release, lateness past `until`)."""
    out = []
    for i, e in enumerate(log):
        if e[1] == "BLOCK":
            j, n, until = e[2], e[3], e[4]
            for x in log[i + 1:]:
                if x[1] == "S" and x[2] == j and x[3] == n:
                    out.append((until - e[0], x[0] - e[0], x[0] - until))
                    break
    return out


def plan_top(plan: Path):
    """The job of the shortest deadline and its period in us (the last table of the plan)."""
    tab = [line.split()[1:] for line in plan.read_text().splitlines() if line.startswith("table ")]
    t = [int(x) for x in tab[-1]]
    top = min(range(4), key=lambda j: t[4 + j])
    return top, t[top] * TICK_US


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("run", type=Path)
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--absolute", action="store_true", help="the top job sleeps to its grid")
    args = ap.parse_args(argv)
    log = read_log(args.run / "oven.log")
    stats = (args.run / "stats.txt").read_text().splitlines()
    print("M stats " + " ".join(x for x in stats if not x.startswith(("TOK", "CMDACK"))))
    print(f"M log lines={len(log)} bytes={(args.run / 'oven.log').stat().st_size} "
          f"end={int(bool(log) and log[-1][1] == 'END')} "
          f"flood={sum(e[1] == 'FLOOD' for e in log)} bad={sum(e[1] == 'BAD' for e in log)} "
          f"x={sum(e[1] == 'X' for e in log)}")
    steps = step_times(log)
    print(summary("step_us", steps))
    for j in range(4):
        print(summary(f"step_us_job{j}", [b[0] - a[0] for a, b in zip(log, log[1:])
                      if a[1] == b[1] == "S" and a[2:4] == b[2:4] and a[2] == j]))
    step = int(statistics.median(steps)) if steps else 0
    print(summary("preemption_overhead_us", preemption(log, step)))
    wake, over, back = marks(log)
    print(summary("tick_isr_to_thread_us", wake))
    print(summary("sem_give_to_other_thread_us", over))
    print(summary("other_thread_back_us", back))
    print(summary("last_s_to_report_us", reports(log)))
    top, period = plan_top(args.plan)
    if args.absolute:
        ppb, res = drift(log, top, period)
        print(f"M drift_ppb job={top} ppb={ppb}")
        print(summary("b_residual_us", res))
        print(summary("top_grid_to_first_step_us", top_starts(log, top, period)))
    b = blocks(log)
    print(summary("block_asked_us", [x[0] for x in b]))
    print(summary("block_to_next_s_us", [x[1] for x in b]))
    print(summary("block_past_until_us", [x[2] for x in b]))
    acks = [dict(kv.split("=") for kv in x.split()[1:]) for x in stats if x.startswith("CMDACK")]
    print(summary("cmd_to_mode_read_us", [int(a["mode_read"]) - int(a["cmd"]) for a in acks]))
    print(summary("cmd_to_ack_us", [int(a["ack"]) - int(a["cmd"]) for a in acks]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
