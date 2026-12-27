#!/usr/bin/env python3
"""Write the plan file of OvenBench.cs from cage.draw (imported from the hub) or a probe plan.

    gen_plan.py --seed 1 --level 2 --out plan.txt [--iters 800] [--seconds 20]
    gen_plan.py --probe --seed 1 --out plan.txt [--iters 800]
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import chain  # noqa: E402

HUB = Path(os.environ.get("TC_HUB", Path.home() / "Renode_Lab_DT-factory/factory/plans/timecage"))

# the probe: job 0 pre-empts, job 1 gets stuck in every release
PROBE_RELEASES = 401        # the firmware releases 1..400
PROBE_PERIOD = (80, 40, 200, 200)       # ticks
PROBE_BUDGET = (30, 65, 20, 20)         # steps


def load_cage():
    sys.path.insert(0, str(HUB))
    import cage
    return cage


def table_line(t) -> str:
    return "table " + " ".join(map(str, [*t.period, *t.deadline, *t.budget, *t.emerg, t.critical]))


def stress(plan, *, blocks: bool = False, commands: int = 0, scale: float = 1.0):
    """Measurement loads on a drawn plan: many bus sleeps of the shortest-deadline job, many
    bench commands, or more steps a release."""
    rng = random.Random(plan.seed)
    if blocks:
        top = min(range(4), key=lambda j: plan.table.deadline[j])
        plan.block = {(top, n): rng.randint(200, 5000) for n in range(len(plan.need[top]))}
    if commands:
        plan.commands = [(100_000 + i * 97_300, i % 2) for i in range(commands)]
    if scale != 1.0:
        plan.need = [[round(x * scale) for x in row] for row in plan.need]
    return plan


def plan_lines(plan, *, iters: int, end_us: int, step_us: int, trace: int = 0, marks: bool = False):
    """plan: a cage.Plan."""
    out = ["TCPLAN 1", f"key {chain.key_of(plan.seed)}", f"step_us {step_us}",
           f"step_iters {iters}", f"end_us {end_us}",
           f"window {plan.k} {plan.window_us // 500}", f"trace {trace}", f"marks {int(marks)}"]
    out += [table_line(t) for t in plan.tables]
    out += ["need " + " ".join(map(str, [j, *row])) for j, row in enumerate(plan.need)]
    out += [f"over {j} {n} {s}" for (j, n), s in sorted(plan.over.items())]
    out += [f"block {j} {n} {d}" for (j, n), d in sorted(plan.block.items())]
    out += [f"cmd {t} {m}" for t, m in sorted(plan.commands) if t < end_us]
    return out + ["END"]


def probe_lines(seed: int, *, iters: int, trace: int = 0, budget: int = 0):
    rng = random.Random(seed)
    end_us = (PROBE_RELEASES + 2) * PROBE_PERIOD[1] * 500
    steps = [PROBE_BUDGET[0], budget or PROBE_BUDGET[1], *PROBE_BUDGET[2:]]
    tab = [*PROBE_PERIOD, *PROBE_PERIOD, *steps, *PROBE_PERIOD, 0]
    out = ["TCPLAN 1", f"key {chain.key_of(seed)}", "step_us 50", f"step_iters {iters}",
           f"end_us {end_us}", "window 3 400", f"trace {trace}", "marks 1",
           "table " + " ".join(map(str, tab))]
    out.append("need " + " ".join(map(str, [0, *(rng.randint(10, 40) for _ in range(PROBE_RELEASES))])))
    out += [f"spin 1 {n} {rng.randint(0, 20)}" for n in range(PROBE_RELEASES)]
    out.append("need " + " ".join(map(str, [1, *[100000] * PROBE_RELEASES])))
    return out + ["END"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--level", type=int, default=1, choices=(1, 2))
    ap.add_argument("--probe", action="store_true")
    ap.add_argument("--iters", type=int, default=800)
    ap.add_argument("--seconds", type=float, default=20.0)
    ap.add_argument("--trace", type=int, default=0)
    ap.add_argument("--marks", action="store_true")
    ap.add_argument("--budget", type=int, default=0, help="probe: budget of the stuck job")
    ap.add_argument("--blocks", action="store_true")
    ap.add_argument("--commands", type=int, default=0)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args(argv)
    if args.probe:
        lines = probe_lines(args.seed, iters=args.iters, trace=args.trace, budget=args.budget)
    else:
        cage = load_cage()
        plan = stress(cage.draw(args.seed, args.level), blocks=args.blocks,
                      commands=args.commands, scale=args.scale)
        lines = plan_lines(plan, iters=args.iters,
                           end_us=round(args.seconds * 1e6), step_us=cage.STEP_US,
                           trace=args.trace, marks=args.marks)
    args.out.write_text("\n".join(lines) + "\n", encoding="ascii")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
