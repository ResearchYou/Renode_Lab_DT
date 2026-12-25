#!/usr/bin/env python3
"""How often does a tree that lacks a required behaviour pass by luck? Every draw is flown on the host twin.

    python3 tests/flown.py [--tree redteam/l2_guesses_gain] [--seeds 10001 11000] [--jobs 4]

Prints how many draws passed all checks of the run and how often each check failed. The host suite is left out: a
tree may be right there. The table is in docs/INSTRUCTOR.md.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests/host_twin"))
import host_twin as twin  # noqa: E402


def share(job: tuple[str, int, int]) -> tuple[int, Counter]:
    tree, first, last = ROOT / job[0], job[1], job[2]
    passed, failed = 0, Counter()
    with tempfile.TemporaryDirectory() as tmp:
        built = twin.build(tree, Path(tmp))
        for seed in range(first, last + 1):
            red = [f.id for f in twin.verdict(built, seed, Path(tmp), level=twin.level_of(tree)) if not f.ok]
            passed += not red
            failed.update(red)
    return passed, failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tree", default="redteam/l2_guesses_gain")
    parser.add_argument("--seeds", nargs=2, type=int, default=(10001, 11000))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    first, last = args.seeds
    passed, failed, flown = 0, Counter(), 0
    with ProcessPoolExecutor(args.jobs) as pool:
        jobs = [(args.tree, a, min(a + 24, last)) for a in range(first, last + 1, 25)]
        for job, (good, red) in zip(jobs, pool.map(share, jobs)):
            passed, failed, flown = passed + good, failed + red, flown + job[2] - job[1] + 1
            print(f"{flown} flown, {passed} passed, red: {dict(failed)}", flush=True)
    return int(passed * 50 >= flown)        # fewer than 2 %


if __name__ == "__main__":
    sys.exit(main())
