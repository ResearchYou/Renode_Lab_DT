#!/usr/bin/env python3
"""How many drawn shifts a firmware passes in the host twin: every shift is flown and judged by check_gw.py.

    PYTHONPATH=<labkit> redteam_rate.py NAME LEVEL [--shifts 1000] [--first 1] [--jobs 4]

NAME is a mutant, a red-team folder or "reference". Prints one row for docs/INSTRUCTOR.md: shifts, passes, the
95 % upper limit of the pass rate, how often each check failed, and the seeds that passed.
"""
from __future__ import annotations

import argparse
import functools
import math
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import host_matrix  # noqa: E402  (sets the path of the two below)
import check_gw  # noqa: E402
import host_twin  # noqa: E402
import vg_ref  # noqa: E402


vg_ref.crc8_j1850 = functools.lru_cache(100_000)(vg_ref.crc8_j1850)  # half of the time of a shift


def fly(tree: Path, built: Path, level: int, seed: int) -> tuple[int, tuple[str, ...]]:
    with tempfile.TemporaryDirectory(prefix="vg-rate-") as folder:
        logs = host_twin.simulate(tree, Path(folder) / "logs", seed, level, built)
        return seed, tuple(item["name"] for item in check_gw.check(logs, level)["items"] if not item["ok"])


def upper_limit(passes: int, shifts: int) -> float:
    """Wilson's 95 % upper limit of a rate."""
    rate, z = passes / shifts, 1.96
    middle, half = rate + z * z / (2 * shifts), z * math.sqrt(rate * (1 - rate) / shifts + z * z / (4 * shifts * shifts))
    return (middle + half) / (1 + z * z / shifts)


def flown(name: str, level: int, seeds: range, jobs: int) -> dict[int, tuple[str, ...]]:
    """Failed checks by seed."""
    with tempfile.TemporaryDirectory(prefix="vg-rate-tree-") as folder:
        tree = Path(folder) / "tree"
        source = None if name == "reference" else host_matrix.sources()[name]
        if not host_matrix.mutate(level, source, tree):
            raise SystemExit(f"{name} does not apply at level {level}")
        built = host_twin.compile_tree(tree, Path(folder))
        with ProcessPoolExecutor(jobs) as pool:
            return dict(pool.map(functools.partial(fly, tree, built, level), seeds, chunksize=10))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("name")
    parser.add_argument("level", type=int, choices=host_matrix.TREES)
    parser.add_argument("--shifts", type=int, default=1000)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    results = flown(args.name, args.level, range(args.first, args.first + args.shifts), args.jobs)
    passed = [seed for seed, failed in results.items() if not failed]
    counts = Counter(check for failed in results.values() for check in failed)
    print(f"| `{args.name}` | {args.level} | {len(results)} | {len(passed)} | {len(passed) / len(results):.2%} | "
          f"{upper_limit(len(passed), len(results)):.2%} | {', '.join(f'`{c}` {n}' for c, n in counts.most_common()) or '-'} |")
    if len(passed) <= 60:
        print("passed at seeds:", *passed, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
