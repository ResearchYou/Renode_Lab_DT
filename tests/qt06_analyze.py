#!/usr/bin/env python3
"""Read qt06's flown pods: reference margins, deferred lateness, processor seconds, F1, F2,
F3, alternatives, pad 0 and starter failures."""
from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "trusted/model"), str(ROOT / "trusted/tools")]
import gen_plan  # noqa: E402
import judge as run_judge  # noqa: E402
import meter  # noqa: E402

RUNS = Path.home() / "lab-runs/qt06"


def batch(part: str, label: str):
    return RUNS / part / "output/batch" / label / "output"


def read(part: str, label: str):
    folder = batch(part, label)
    plan = run_judge.plan_from_text((folder / "plan.txt").read_text())
    lines = (folder / "peer.log").read_text().splitlines()
    doc = json.loads((folder / "results.json").read_text())
    return plan, lines, doc, folder


def defer_offsets(plan, lines):
    """(offset from tr+t for each deferred answer, answer time, request time, arg, due_tick_begin)."""
    log = meter.parse_log(lines)
    reqs = []
    for i in range(len(plan.reqs)):
        bs = log["reqs"][i]
        parsed = meter.parse_request(bytes(b for _, b in bs))
        reqs.append((bs[-1][0], parsed))
    by_nonce = {parsed[2]: i for i, (_, parsed) in enumerate(reqs)}
    # tickless clock from the START in the log
    k0 = log["start"] + meter.ORIGIN_AFTER_US
    ppb = meter.TICKLESS_PPB

    def tick_of(t):
        x = k0 + (t - k0) / (1 - ppb * 1e-9)
        return int(x // meter.TICK_US)

    def kernel_time(t):
        return k0 + (t - k0) * (1 - ppb * 1e-9)

    out = []
    for t, frame in log["ans"]:
        a = meter.parse_answer(frame)
        i = by_nonce[a[1]]
        end, (cmd, arg, nonce) = reqs[i]
        if cmd != meter.CMD_DEFER:
            continue
        due_tick = tick_of(end) + arg * 2 + meter.DEFER_PAD_TICKS
        out.append((t - (end + arg * 1000), t, end, arg,
                    kernel_time(due_tick * meter.TICK_US)))
    return out


def main():
    seeds = [*range(1, 11), *range(50001, 50011)]
    worst = {}
    cpus, defer_late, f1 = [], [], []
    for seed in seeds:
        plan, lines, doc, _ = read("ref20", f"reference@s{seed}")
        assert doc["passed"] and all(c["passed"] for c in doc["checks"])
        m = doc["run"]["measures"]
        cpus.append(doc["run"]["renode_cpu_seconds"])
        for k, v in m.items():
            worst.setdefault(k, []).append((v, seed))
        for off, ans, end, arg, tick_begin in defer_offsets(plan, lines):
            defer_late.append((off, seed))
            f1.append((ans - tick_begin, seed))
        # the model on the same seed
    print("reference 20/20 passed; model defer_max seed1", end=" ")
    mp = meter.draw(1, 2)
    _, mmod = meter.evaluate(meter.simulate(mp, meter.reference(2)), mp)
    print(f"{mmod['defer_max']:.1f} defer_min {mmod['defer_min']:.1f} idle {mmod['idle']:.1f}")

    def row(name, limit, sense="max"):
        vals = worst[name]
        if sense == "max":
            v, s = max(vals)
            margin = (limit - v) / limit
        else:
            v, s = min(vals)
            margin = (v - limit) / limit
        print(f"  {name:12s} limit {limit} worst {v:.4f} seed {s} margin {100 * margin:.1f}%")

    print("margins (twin):")
    row("answer_lat", 2000)
    row("grid_late", 2000)
    row("grid_early", 600)
    row("idle", 18000)
    row("busiest", 2_000_000)
    row("edge_cost", 5000)
    row("defer_max", 1600)
    print("  defer_min (least offset from t)", min(v for v, _ in defer_late))
    offs = sorted(v for v, _ in defer_late)
    print(f"  deferred lateness both requests over 20 seeds: least {offs[0]:.0f} median {statistics.median(offs):.0f} most {offs[-1]:.0f} us (n={len(offs)})")
    print(f"  processor seconds: least {min(cpus)} median {statistics.median(cpus)} most {max(cpus)} budget 30 ratio {max(cpus)/30:.3f}")
    f1v = sorted(v for v, _ in f1)
    print(f"  F1 after due tick beginning: least {f1v[0]:.0f} median {statistics.median(f1v):.0f} most {f1v[-1]:.0f} us (n={len(f1v)})")

    for label in ("defer_relative_work", "defer_one_tick_pad", "one_thread_k_event_abs_sleep"):
        vals = []
        checks = {}
        for seed in (1, 2):
            plan, lines, doc, _ = read("variants", f"{label}@s{seed}")
            checks[seed] = doc["passed"]
            vals += [v for v, *_ in defer_offsets(plan, lines)]
        print(f"{label}: pass {checks} defer offsets least {min(vals):.0f} most {max(vals):.0f} us")
    # model defer_one_tick_pad on seeds 1,2
    alt = next(d for d, _ in meter.alternatives(2) if d.name == "defer_one_tick_pad")
    for seed in (1, 2):
        pp = meter.draw(seed, 2)
        _, mm = meter.evaluate(meter.simulate(pp, alt), pp)
        print(f"  model defer_one_tick_pad seed {seed}: defer_min {mm['defer_min']:.1f} defer_max {mm['defer_max']:.1f}")

    for label in ("defer_poll_1ms", "defer_no_tick_pad", "starter"):
        for seed in (1, 2):
            plan, lines, doc, folder = read("variants", f"{label}@s{seed}")
            failed = [c for c in doc["checks"] if c["passed"] is False]
            detail = next((c["detail"] for c in doc["checks"] if c["id"] == ("deferred-deadline" if label != "starter" else "answers")), "")
            print(f"{label} s{seed}: failed={[c['id'] for c in failed]} detail={detail[:200]}")
            if label == "defer_poll_1ms":
                print("   idle", doc["run"]["measures"]["idle"], "defer_max", doc["run"]["measures"].get("defer_max"),
                      "defer_min", doc["run"]["measures"].get("defer_min"))
                for c in doc["checks"]:
                    if c["id"] == "idle-cost":
                        print("   idle-cost detail:", c["detail"][:200])
            if label == "defer_no_tick_pad":
                print("   defer_max", doc["run"]["measures"].get("defer_max"),
                      "defer_min", doc["run"]["measures"].get("defer_min"))
                for c in doc["checks"]:
                    if c["id"] == "deferred-deadline":
                        print("   deferred detail:", c["detail"][:220])


if __name__ == "__main__":
    main()
