#!/usr/bin/env python3
"""o18 analysis helper: one patch's failed flight rules on native flights at the given seeds.

    o18_trial.py NAME SEED...   builds the tree of mutant NAME (at this head) natively and prints,
                                for each seed pair, every failed rule of the validator.

Used to tune a repaired patch before `mutants.py rate NAME 200 1000`.
"""
from __future__ import annotations

import concurrent.futures
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "trusted" / "tools")]

import mutants  # noqa: E402
import o18_board  # noqa: E402
import seed_pair  # noqa: E402


def job(arg: tuple[str, int]) -> tuple[int, dict]:
    exe, one = arg
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        rules: dict = {}
        for seed in (one, seed_pair.second_seed(one)):
            flight = tmp / str(seed)
            flight.mkdir()
            subprocess.run([exe, str(seed), str(flight)], check=True, timeout=300)
            for cid, items in o18_board.judge_flight(flight).items():
                rules.setdefault(cid, []).extend(items)
        return one, rules


def main(argv: list[str]) -> int:
    name = argv[0]
    seeds = [int(s) for s in argv[1:]]
    with tempfile.TemporaryDirectory() as tmp:
        tree = mutants.make(name, Path(tmp) / "tree")
        exe = str(Path(tmp) / "fly")
        subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), exe, "-D__arm__"], check=True)
        with concurrent.futures.ProcessPoolExecutor(2) as pool:
            for one, rules in pool.map(job, [(exe, s) for s in seeds]):
                print(one)
                for cid in sorted(rules):
                    for dist, text in rules[cid]:
                        print(f"  {cid}: {text}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))