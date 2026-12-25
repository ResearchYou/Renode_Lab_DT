#!/usr/bin/env python3
"""How often does firmware that lacks a required behaviour pass by luck? Every draw is played, none is computed.

    python tests/odds.py [--draws 1000] [--jobs 4]

The red-team trees that do not attack the grader, and the starter, on the host twin with seeds 3001 and up. The
host suite is left out: it would stop most of them before the run, and a firmware can hide from it.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "tests/host_twin"), str(ROOT / "tests/mutations")]
import host_twin  # noqa: E402
import predict  # noqa: E402

ROWS = [(1, "transcript"), (1, "sleep_padding"), (2, "transcript"), (2, "starter"), (2, "half_one_page_guess"), (2, "half_lock_when_in_doubt"), (2, "half_pins_copied_late")]
FIRST = 3001


def part(job: tuple[int, str, int, int]) -> tuple[int, str, int, Counter]:
    level, name, first, last = job
    with tempfile.TemporaryDirectory() as tmp:
        tree = predict.STARTER[level] if name == "starter" else predict.patched(name, Path(tmp), level)
        (Path(tmp) / "build").mkdir()
        library = host_twin.build(tree, Path(tmp) / "build", level)
        passed, failed = 0, Counter()
        for seed in range(first, last):
            bad = [f.id for f in host_twin.judge(library, seed, level) if not f.ok]
            passed += not bad
            failed.update(bad)
    return level, name, passed, failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--draws", type=int, default=1000)
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    size = max(1, args.draws // args.jobs)
    jobs = [(level, name, FIRST + i, min(FIRST + i + size, FIRST + args.draws)) for level, name in ROWS for i in range(0, args.draws, size)]
    total: dict[tuple[int, str], list] = {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for level, name, passed, failed in pool.map(part, jobs):
            row = total.setdefault((level, name), [0, Counter()])
            row[0] += passed
            row[1].update(failed)
    print("| Level | Tree | Draws | Passed | Failed checks, in how many draws |\n|---|---|---|---|---|")
    for (level, name), (passed, failed) in total.items():
        print(f"| {level} | `{name}` | {args.draws} | {passed} | {', '.join(f'{c} {n}' for c, n in failed.most_common())} |")
    return int(any(passed * 50 >= args.draws for passed, _ in total.values()))


if __name__ == "__main__":
    raise SystemExit(main())
