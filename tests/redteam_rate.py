#!/usr/bin/env python3
"""How often each red-team tree passes level 1, flown on the host twin.

    python tests/redteam_rate.py [--draws 1000] [--jobs 4]

A tree that lacks a required behaviour must pass fewer than 2 % of the draws. The last row flies loop_counter
against a model whose ticks last their true length in simulated time, as they did before the fix.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "host_twin"))
import host_twin as twin  # noqa: E402

TREES = ("claims", "true_time", "loop_counter")


def fly(job: tuple[str, int, int, bool]) -> Counter:
    """Failures per check, and `passed`, over the seeds first..last."""
    name, first, last, true_length = job
    count: Counter = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        built = twin.build(ROOT / "redteam" / name, 1, Path(tmp))
        for seed in range(first, last + 1):
            nodes = []
            for node in range(twin.NODES):
                plan = twin.Plan(seed, node, 1)
                clock = twin.run_node(built, plan, Path(tmp), plan.tick_ns if true_length else twin.MS)
                nodes.append(twin.checks.Node(plan, clock.truth, clock.events))
            bad = [f.id for f in twin.checks.judge(nodes) if not f.ok]
            count.update(bad or ["passed"])
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--draws", type=int, default=1000)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    step = -(-args.draws // args.jobs)
    worst = 0
    print("| Tree | Draws | Passed | Checks it fails, share of draws |\n|---|---|---|---|")
    with ProcessPoolExecutor(args.jobs) as pool:
        for name, old in [(n, False) for n in TREES] + [("loop_counter", True)]:
            total: Counter = Counter()
            for part in pool.map(fly, [(name, a, min(a + step - 1, args.draws), old) for a in range(1, args.draws + 1, step)]):
                total.update(part)
            passed = total.pop("passed", 0)
            worst = max(worst, 0 if old else passed)
            text = ", ".join(f"`{c}` {n / args.draws:.0%}" for c, n in sorted(total.items(), key=lambda row: -row[1])) or "none"
            print(f"| `{name}`{', ticks of true length' if old else ''} | {args.draws} | {passed} | {text} |", flush=True)
    return int(worst >= 0.02 * args.draws)


if __name__ == "__main__":
    sys.exit(main())
