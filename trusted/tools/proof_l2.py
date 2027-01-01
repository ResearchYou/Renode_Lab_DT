#!/usr/bin/env python3
"""Judge level 2 or level 3 twin runs of a firmware tree and set them against the host model.

    python3 trusted/tools/proof_l2.py [--level 2|3] RUNDIR ...

A RUNDIR is named l<n>-s<seed> and holds the logs of one run; it is judged at --level (default 2).
uv11's runs are named l2-s<seed> and are level 3's: judge them with --level 3. Each is judged with evaluate().
Per controller: every check and quantity of evaluate() on four copies of that controller's lamp
log, draw and plan offsets, for the twin and for the host model's reference on the same seed.
The green wave needs all four controllers, so it is judged once per run. Printed: one row a
seed, then the worst of all seeds, twin beside host, with the margin to each limit.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import corridor  # noqa: E402
import proof_l1  # noqa: E402

L1_CHECKS = proof_l1.CHECKS
L2_CHECKS = ["bus-filter", "corridor-offset", "slew-limit", "green-wave",
             "holdover-silence", "fail-safe-flash"]
CHECKS = {2: L1_CHECKS + L2_CHECKS, 3: L1_CHECKS + L2_CHECKS + ["plan-change", "preemption"]}
# metric, limit, "max" (worst is the largest) or "min"
METRICS = [("startup_latency", 500, "max"), ("startup_flash_ms", 1000, "min"),
           ("startup_flash_ms_max", 2500, "max"), ("startup_allred_ms", 300, "min"),
           ("yellow_dev", 15, "max"), ("allred_dev", 10, "max"), ("min_green_min", 1000, "min"),
           ("split_dev", 30, "max"), ("cycle_dev", 20, "max"), ("ped_delay", 1.0, "max"),
           ("walk_dev", 15, "max"), ("clear_dev", 10, "max"), ("corridor_offset", 5, "max"),
           ("slew_cycle_change", 6, "max"), ("wave_width_ratio", 0.75, "min"),
           ("wave_start", 8, "max"),
           ("plan_change_time", 1.0, "max"), ("preempt_response", 2500, "max"),
           ("recovery_time", 1.0, "max"), ("holdover_offset", 5, "max"),
           ("fault_response", 200, "max"), ("flash_period_max", 200, "max"),
           ("flash_period_min", 50, "min")]
CORRIDOR_WIDE = {"wave_width_ratio", "wave_start"}
# proof_l2's name -> the quantity of docs/margins.json (level 1's own reference on the twin)
LEVEL_1 = {"startup_latency": "flashing begins after boot", "startup_flash_ms": "shortest start-up flashing",
           "startup_flash_ms_max": "longest start-up flashing", "startup_allred_ms": "shortest start-up all red",
           "yellow_dev": "yellow off 300 ms", "allred_dev": "all red off 100 ms",
           "min_green_min": "shortest vehicle green", "split_dev": "MAIN green off the plan",
           "cycle_dev": "cycle off the plan", "ped_delay": "walk after its press, in plan cycles",
           "walk_dev": "steady walk off 300 ms", "clear_dev": "clearance off ceil(width/12)"}
SHOWN = ["corridor_offset", "slew_cycle_change", "wave_width_ratio", "plan_change_time",
         "preempt_response", "recovery_time", "holdover_offset", "fault_response",
         "min_green_min", "clear_dev", "ped_delay"]


def one_controller(run, i):
    """The run with controller i's lamps, draw and offsets in all four places."""
    view = proof_l1.one_controller(run, i)
    for plan in (view.d["base"], view.d["new"]):
        plan["offsets"] = [plan["offsets"][i]] * 4
    view.d["plans"] = [view.d["base"], view.d["new"]]
    return view


def flash_periods(run, i):
    """Periods (ms) of controller i's vehicle yellows between the lamp fault and its RESET."""
    fault, reset = run.d["fault_t_ms"] * 1000, run.d["reset_t_ms"] * 1000
    on = [t for t, m in run.lamp_logs[i] if fault <= t < reset and m == corridor.FLASH_ON]
    return [(b - a) / 1000.0 for a, b in zip(on, on[1:])]


def values(run, i, metrics):
    """The METRICS of one controller's view."""
    out = {k: v for k, v in metrics.items() if not k.startswith("_")}
    if "startup_flash_ms" in out:
        out["startup_flash_ms_max"] = out["startup_flash_ms"]
    periods = flash_periods(run, i)
    if periods:
        out["flash_period_min"], out["flash_period_max"] = min(periods), max(periods)
    return out


def fold(into, got):
    for name, _, sense in METRICS:
        if name in got:
            pick = max if sense == "max" else min
            into[name] = pick(into.get(name, got[name]), got[name])


def margin(name, value):
    limit, sense = next((lim, s) for n, lim, s in METRICS if n == name)
    return 100.0 * (limit - value if sense == "max" else value - limit) / limit


def judge_run(run):
    """(failed by controller, metrics by controller) of one run; the wave under 'all'."""
    failed, seen = {}, {}
    for i in range(4):
        bad, metrics = corridor.evaluate(one_controller(run, i))
        failed[i] = bad - {"green-wave"}
        got = values(run, i, metrics)
        seen[i] = {k: v for k, v in got.items() if k not in CORRIDOR_WIDE}
    bad, metrics = corridor.evaluate(run)
    failed["all"] = bad
    seen["all"] = {k: metrics[k] for k in CORRIDOR_WIDE if k in metrics}
    return failed, seen


def main(argv):
    level = 2
    if argv[:1] == ["--level"]:
        level, argv = int(argv[1]), argv[2:]
    checks = CHECKS[level]
    worst = {"twin": {}, "host": {}}
    where = {}
    counts = {c: 0 for c in checks}
    edges = [0, 0]
    passed = 0
    print("| seed | verdict | failed c0 / c1 / c2 / c3 | corridor | "
          + " | ".join(SHOWN) + " |")
    print("|" + "---|" * (4 + len(SHOWN)))
    for path in map(Path, argv):
        seed = int(path.name.split("-s")[1].split("-")[0])
        verdict, failed, metrics, reason = corridor.judge_dir(path, seed, level)
        passed += verdict == "pass"
        for c in checks:
            counts[c] += c not in failed and c not in metrics.get("_void", [])
        if verdict == "void":
            print(f"| {seed} | void {reason} |")
            continue
        twin = corridor.LogRun(path, seed, level)
        host = corridor.Plant(seed, level=level).run()
        by_ctl, seen = judge_run(twin)
        _, seen_host = judge_run(host)
        row = {}
        for label, run_seen in (("twin", seen), ("host", seen_host)):
            for key, got in run_seen.items():
                before = dict(worst[label])
                fold(worst[label], got)
                if label == "twin":
                    fold(row, got)
                    for name, value in worst[label].items():
                        if before.get(name) != value:
                            where[name] = (seed, key)
        for i in range(4):
            seen_btn = proof_l1.BTN.findall((path / f"console{i}.log").read_text())
            edges[0] += len(seen_btn)
            edges[1] += len(corridor.button_edges(twin.d, i, twin.end_us))
        per = " / ".join(",".join(sorted(by_ctl[i])) or "-" for i in range(4))
        whole = ",".join(sorted(by_ctl["all"])) or "-"
        print(f"| {seed} | {verdict} | {per} | {whole} | "
              + " | ".join(f"{row[n]:.3f}" if n in row else "-" for n in SHOWN) + " |")
        for name, what in metrics.get("_reasons", {}).items():
            print(f"  reason {name}: {what}")
    print(f"\nseeds passed {passed} of {len(argv)}")
    print("passed per check: " + ", ".join(f"{c} {n}" for c, n in counts.items()))
    print(f"button interrupts seen={edges[0]} drawn edges={edges[1]}")
    rows = json.loads((Path(__file__).resolve().parents[2] / "docs/margins.json").read_text())["margins"]
    level_1 = {r["quantity"]: r["worst"] for r in rows}
    print("\n| quantity | limit | twin worst | margin % | seed, controller | host worst | margin % "
          "| level 1 reference |")
    print("|---|---:|---:|---:|---|---:|---:|---:|")
    for name, limit, sense in METRICS:
        t, h = worst["twin"].get(name), worst["host"].get(name)
        if t is None:
            continue
        seed, ctl = where[name]
        print(f"| {name} | {'<=' if sense == 'max' else '>='} {limit} | {t:.3f} | {margin(name, t):.1f} "
              f"| {seed}, c{ctl} | " + (f"{h:.3f} | {margin(name, h):.1f} |" if h is not None else "- | - |")
              + f" {level_1.get(LEVEL_1.get(name), '-')} |")
    return 0 if passed == len(argv) else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
