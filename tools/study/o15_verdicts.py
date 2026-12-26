#!/usr/bin/env python3
"""o15 repair check: native verdicts of the accepted solution and of every EXPECTED row that
names failsafe-landing, at COUNT seed pairs of FIRST.  Analysis only; not the judge.

    o15_verdicts.py COUNT FIRST OUT.json [WORKDIR]

Each tree is the branch's tree (mutants.make / accepted), built from the reference at this head
(so the repair, if applied, is in every tree).
"""
from __future__ import annotations

import concurrent.futures
import json
import multiprocessing
import random
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))

import o14_fast  # noqa: E402
import mutants  # noqa: E402
import seed_pair  # noqa: E402


def trees() -> list[str]:
    out = []
    for line in (ROOT / "trusted/mutations/EXPECTED").read_text().splitlines():
        if line.startswith("#") or not line.strip():
            continue
        name, rest = line.split(":", 1)
        if "failsafe-landing" in rest:
            out.append(name.strip())
    out.append("accepted_slow_but_right")
    return out


def make_tree(name: str, dest: Path) -> Path:
    if name.startswith("accepted_"):
        mutants.make(name[len("accepted_"):], dest, mutants.ACCEPTED)
    elif name.startswith("redteam_"):
        mutants.red_team(name[len("redteam_"):], dest)
    else:
        mutants.make(name, dest)
    return dest


def job(arg):
    exe, one, two, _name = arg
    failed = set()
    with tempfile.TemporaryDirectory() as tmp:
        for seed in (one, two):
            sub = Path(tmp) / str(seed)
            sub.mkdir()
            subprocess.run([exe, str(seed), str(sub)], check=True, timeout=300)
            failed |= o14_fast.judge(sub)
    return sorted(failed)


def work_job(arg):
    return arg[3], job(arg)


def main(argv):
    count, first, out = int(argv[0]), int(argv[1]), Path(argv[2])
    work = Path(argv[3]) if len(argv) > 3 else Path(tempfile.gettempdir()) / "o15-verdicts"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    rng = random.Random(first)
    pairs = []
    for one in [rng.randrange(1, 2_000_000_000) for _ in range(count)]:
        pairs.append((one, seed_pair.second_seed(one)))
    exes = {}
    for name in trees():
        tree = make_tree(name, work / name)
        exe = work / f"fly-{name}"
        subprocess.run(["bash", str(ROOT / "trusted/hostfly/build.sh"), str(tree), str(exe), "-D__arm__"], check=True)
        exes[name] = exe
    jobs = [(exes[name], one, two, name) for name in exes for one, two in pairs]
    result = {name: {"passed": 0, "failed_checks": {}} for name in exes}
    with concurrent.futures.ProcessPoolExecutor(2, mp_context=multiprocessing.get_context("fork")) as pool:
        for name, failed in pool.map(work_job, jobs, chunksize=4):
            entry = result[name]
            if not failed:
                entry["passed"] += 1
            for cid in failed:
                entry["failed_checks"][cid] = entry["failed_checks"].get(cid, 0) + 1
    result = {"evaluations": count, "first": first, "trees": result}
    out.write_text(json.dumps(result, indent=1))
    for name in sorted(result["trees"]):
        e = result["trees"][name]
        print(f"{name:26} passed {e['passed']:3}/{count}  {sorted(e['failed_checks'].items())}")


if __name__ == "__main__":
    main(sys.argv[1:])
