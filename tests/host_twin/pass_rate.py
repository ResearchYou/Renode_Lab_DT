#!/usr/bin/env python3
"""How many drawn runs a firmware tree passes on the host twin.

    pass_rate.py [TREE] [--seeds 500] [--jobs 4]      # default tree: redteam/open_loop

The first line is the draw of a run without a seed, the one the tape was recorded with; it counts as
one of the draws. The seeds are fixed, so two people get the same table.
"""

from __future__ import annotations

import argparse
import multiprocessing
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import host_twin

BENCH: host_twin.Bench
PLC: Path


def judge(draw: dict[str, Any]) -> set[str]:
    return host_twin.failed(BENCH.verdict(PLC, **draw))


def rate(tree: Path, seeds: int, jobs: int = 4) -> tuple[list[dict[str, Any]], list[set[str]]]:
    """The draws and the failed checks of each: the recorded draw first, then `seeds` seeds."""
    global BENCH, PLC
    numbers = random.Random(77)
    draws: list[dict[str, Any]] = [{}] + [host_twin.seeded(numbers.randrange(1, 1 << 31)) for _ in range(seeds)]
    BENCH = host_twin.Bench()
    try:
        PLC = BENCH.plc(tree)
        with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("fork")) as pool:
            return draws, list(pool.map(judge, draws))
    finally:
        BENCH.close()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("tree", type=Path, nargs="?", default=host_twin.ROOT / "redteam/open_loop")
    parser.add_argument("--seeds", type=int, default=500)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    draws, results = rate(args.tree, args.seeds, args.jobs)
    print(f"recorded draw: {host_twin.show(results[0]) if results[0] else 'passes'}")
    passed = [draw for draw, bad in zip(draws, results) if not bad]
    print(f"passes {len(passed)} of {len(draws)} draws, {100 * len(passed) / len(draws):.1f} %")
    for name, count in Counter(name for bad in results for name in bad).most_common():
        alone = sum(bad == {name} for bad in results)
        print(f"  {name:22} fails {count:4} draws, {alone} of them alone")
    for draw in passed[:20]:
        print(f"  passed: {draw or 'recorded draw'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
