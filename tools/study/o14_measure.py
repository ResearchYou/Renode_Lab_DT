#!/usr/bin/env python3
"""o14 proposal measurement helper (analysis only, not the judge).

    o14_measure.py rows EXE COUNT FIRST...      margins rows over COUNT seed pairs of each FIRST
    o14_measure.py verdicts EXE COUNT FIRST...  failed-check counts over the same evaluations

EXE is a trusted/hostfly build of the tree to measure; the four sets are drawn exactly as
margins.py native draws them.  Uses o14_fast.measure/judge (numpy) with two workers.
"""

from __future__ import annotations

import concurrent.futures
import json
import multiprocessing
import random
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "trusted" / "tools"))

import margins  # noqa: E402
import o14_fast  # noqa: E402
import seed_pair  # noqa: E402

TIMING = margins.TIMING


def job(jobarg):
    exe, seed, mode = jobarg
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([exe, str(seed), tmp], check=True, timeout=300)
        if mode == "rows":
            return seed, [v for v in o14_fast.measure(Path(tmp)) if v[1] != TIMING]
        return seed, sorted(o14_fast.judge(Path(tmp)))


def main(argv):
    mode, exe, count = argv[0], argv[1], int(argv[2])
    firsts = [int(x) for x in argv[3:]]
    seeds = []
    for first in firsts:
        rng = random.Random(first)
        for one in [rng.randrange(1, 2_000_000_000) for _ in range(count)]:
            seeds += [one, seed_pair.second_seed(one)]
    with concurrent.futures.ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("fork")) as pool:
        data = list(pool.map(job, [(exe, s, "rows" if mode == "sets" else mode) for s in seeds], chunksize=4))
    if mode == "sets":
        out = {}
        for first in firsts:
            rng = random.Random(first)
            set_seeds = set()
            for one in [rng.randrange(1, 2_000_000_000) for _ in range(count)]:
                set_seeds |= {one, seed_pair.second_seed(one)}
            rows = margins.table([item for item in data if item[0] in set_seeds])
            out[str(first)] = sorted(rows, key=lambda r: r["margin"])
        print(json.dumps(out, indent=1))
    elif mode == "rows":
        rows = margins.table(data)
        print(json.dumps(rows, indent=1))
        for r in sorted(rows, key=lambda r: r["margin"]):
            print(f"{r['margin']:6.0%}  {r['check']:20} {r['quantity'][:64]:64} {r['worst']:g} of {r['limit']:g} "
                  f"({r['draws']})", file=sys.stderr)
    else:
        checks = sorted({cid for _, failed in data for cid in failed})
        counts = {cid: sum(1 for _, failed in data if cid in failed) for cid in checks}
        passed = sum(1 for _, failed in data if not failed)
        print(json.dumps({"evaluations": len(data), "passed": passed, "failed_checks": counts}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])