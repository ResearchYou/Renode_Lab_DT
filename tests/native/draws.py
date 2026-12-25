"""How often does a tree that lacks a required behaviour pass by luck? draws.py [--draws 1000]

Runs the red-team trees of level 3 on the native twin, one session for each seed from 1 on, through the
judge of the graded run. Prints the passes and the fewest checks that failed.
"""

from __future__ import annotations

import argparse
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import twin                         # first: it puts the harness on the path
import judge
import token_script as ts

TREES = ("redteam/scripted_answers", "redteam/noinit_ram", "tests/attacks/makehook")


def failures(tree: Path, seeds: range) -> list[int]:
    """The number of failed checks for each seed."""
    with tempfile.TemporaryDirectory(prefix="yk-draws-") as tmp:
        exe = twin.build(tree, Path(tmp), arm=True)

        def one(seed: int) -> int:
            with tempfile.TemporaryDirectory(dir=tmp) as out:
                requests = ts.build(seed)
                return len(twin.failed(judge.judge(requests, **twin.session(exe, requests, Path(out)))))

        with ThreadPoolExecutor(4) as pool:
            return list(pool.map(one, seeds))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--draws", type=int, default=1000)
    args = parser.parse_args()
    lucky = 0
    for tree in TREES:
        found = failures(twin.ROOT / tree, range(1, args.draws + 1))
        lucky += found.count(0)
        print(f"{tree}: {found.count(0)} of {len(found)} draws pass, at least {min(found)} checks fail", flush=True)
    return 1 if lucky else 0


if __name__ == "__main__":
    raise SystemExit(main())
