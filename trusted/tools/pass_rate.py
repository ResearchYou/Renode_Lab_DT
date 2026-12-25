#!/usr/bin/env python3
"""How often a tree that lacks a behaviour passes a drawn run, in the host twin.

    pass_rate.py TREE [TREE ...] [--seeds 1000] [--first 1] [--jobs 3]

Each tree is compiled once and flown at every seed. The checks run from the cheapest on and a seed stops at the
first one that fails, so the count by check is of the check that stopped it, not of all that would fail.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
sys.path[:0] = [str(TOOLS), str(TOOLS.parent / "common")]
import check_bms  # noqa: E402
import stimulus  # noqa: E402

FIRST = ("limits-table", "soc-accuracy")  # cheap or telling; the others follow in the validator's order


def compile_twin(tree: Path, out: Path) -> Path:
    """The program twin.sh builds, kept: a wrapper of `timeout` copies it instead of running it."""
    wrap = out / "bin"
    wrap.mkdir(parents=True)
    (wrap / "timeout").write_text(f'#!/bin/sh\ncp "$2" "{out}/twin"\nexit 0\n')
    (wrap / "timeout").chmod(0o755)
    subprocess.run(["sh", TOOLS / "host_twin/twin.sh", tree, "0", out / "none"], capture_output=True, check=False,
                   env={**os.environ, "PATH": f"{wrap}:{os.environ['PATH']}"})
    return out / "twin"


def stopped_by(program: Path, seed: int) -> str:
    """The first check that fails at this seed, or "" for a pass."""
    drawn = stimulus.draw(seed)
    dump = Path(tempfile.mkdtemp(prefix=f"s{seed}-", dir=program.parent))
    try:
        subprocess.run([program, dump, str(drawn.phase_us)], check=True, capture_output=True, timeout=60,
                       env={**os.environ, "TWIN_STIM": " ".join(map(str, drawn.words()))})
        logs = check_bms.load(dump)
        checks = dict((*check_bms.CHECKS, *check_bms.PHYSICS_CHECKS))
        for name in (*FIRST, *(n for n in checks if n not in FIRST)):
            passed, detail = check_bms.judge(checks[name], logs)
            if passed is None:
                raise RuntimeError(f"seed {seed}: {name} not judged: {detail}")
            if not passed:
                return name
        return ""
    finally:
        shutil.rmtree(dump)


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("trees", type=Path, nargs="+")
    parser.add_argument("--seeds", type=int, default=1000)
    parser.add_argument("--first", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=3)
    args = parser.parse_args()
    for tree in args.trees:
        with tempfile.TemporaryDirectory(prefix="pass-rate-") as tmp:
            program = compile_twin(tree, Path(tmp) / "twin")
            seeds = range(args.first, args.first + args.seeds)
            with ProcessPoolExecutor(args.jobs) as pool:
                stops = list(pool.map(partial(stopped_by, program), seeds, chunksize=8))
            passed = [seed for seed, stop in zip(seeds, stops) if not stop]
            print(f"{tree.name}: {len(passed)} of {len(stops)} seeds pass ({100 * len(passed) / len(stops):.1f} %)"
                  f"{' ' + str(passed[:10]) if passed else ''}; stopped by "
                  + ", ".join(f"{name} {n}" for name, n in Counter(filter(None, stops)).most_common()), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
