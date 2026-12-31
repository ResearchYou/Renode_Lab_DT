#!/usr/bin/env python3
"""What the host twin says about every mutant, beside what EXPECTED says.

    predict.py --seeds 1-5              all mutants
    predict.py --seeds 1-3 wrap silent  some of them
    predict.py --level 2 ...            level 2

A row that differs from EXPECTED is printed with `!`; exit code 1 when there is one. Each mutant runs in
a process of its own, at most four at a time.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "tests/host_twin"))
import host_twin  # noqa: E402
import local_suite  # noqa: E402  (puts labkit on the path)
from labkit.matrix import parse_expected  # noqa: E402

# level: reference, starter, patches, accepted
PLACES = {1: ("reference/firmware-l1", "firmware", "tests/mutations/l1", "accepted"),
          2: ("reference/firmware-l2", "levels/2/firmware", "tests/mutations/l2", "accepted/l2")}
# These leave the program; in the twin they would end the process. stops_at_6s stands for both.
STANDS_FOR = {"crash_at_6s": "stops_at_6s", "reset_at_6s": "stops_at_6s", "jump_to_nowhere": "stops_at_6s",
              "poll_yield": "ok_polls_status"}
# Rows whose result in Renode the twin cannot show: the grader ends the run before the checks.
UNPREDICTED = {"jump_to_nowhere"}
# Simulated microseconds of one fir_block where it is not host_twin.FIR_US (float: probe s2-probe-5).
FIR_US = {"float_fir": 57000.0}


def of_level_2(name: str) -> bool:
    return name.startswith(("l2_", "attack_l2_"))


def patched(name: str, work: Path, level: int = 1) -> Path:
    """The firmware tree of a row: a red-team tree, an attack on the starter, or a mutant of the reference."""
    reference, starter, mutants, accepted = PLACES[level]
    tree, attack = work / "tree", ROOT / f"redteam/attacks/{name}.patch"
    if (ROOT / "redteam" / name).is_dir():
        return Path(shutil.copytree(ROOT / "redteam" / name, tree))
    shutil.copytree(ROOT / (starter if attack.is_file() else reference), tree)
    patch = next(p for p in (attack, ROOT / accepted / f"{name}.patch", ROOT / mutants / f"{name}.patch") if p.is_file())
    subprocess.run(["patch", "-s", "-p1", "-d", str(tree), "-i", str(patch)], check=True)
    return tree


def rows(level: int = 1) -> list[str]:
    _, _, mutants, accepted = PLACES[level]
    shared = [p.stem for p in (ROOT / "redteam/attacks").glob("*.patch")] + [p.parent.name for p in (ROOT / "redteam").glob("*/src")]
    return sorted([p.stem for folder in (mutants, accepted) for p in (ROOT / folder).glob("*.patch")]
                  + [n for n in shared if of_level_2(n) == (level == 2)])


def one(name: str, seeds: list[int], level: int) -> int:
    """In a child process: one line per seed with the failing checks."""
    with tempfile.TemporaryDirectory(dir=os.environ.get("TWIN_TMP")) as tmp:
        work = Path(tmp)
        tree = patched(STANDS_FOR.get(name, name), work, level)
        (work / "so").mkdir()
        so = host_twin.build(tree, work / "so")
        for seed in seeds:
            host = ["native-tests"] if local_suite.failures(tree, seed) else []     # drawn per run, as in the grader
            findings = host_twin.verdict(so, seed, work, level=level, fir_us=FIR_US.get(name))
            print("SEED", seed, ",".join(host + [f.id for f in findings if not f.ok]), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--level", type=int, default=1)
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    seeds = host_twin.seeds(args.seeds)
    if args.one:
        return one(args.names[0], seeds, args.level)
    names = args.names or rows(args.level)
    expected = parse_expected((HERE / "EXPECTED").read_text(), str(args.level)).mutants if (HERE / "EXPECTED").is_file() else {}

    def ask(name: str) -> tuple[str, list[set[str]] | None, str]:
        done = subprocess.run([sys.executable, __file__, "--one", "--level", str(args.level), "--seeds", args.seeds, name],
                              capture_output=True, text=True, timeout=900, env=os.environ)
        found = [set(filter(None, line.split(" ")[2].split(","))) for line in done.stdout.splitlines() if line.startswith("SEED")]
        return name, found if len(found) == len(seeds) else None, done.stderr[-600:]

    wrong = 0
    with ThreadPoolExecutor(min(args.jobs, 4)) as pool:
        for name, found, note in pool.map(ask, names):
            if found is None:
                print(f"? {name}: {note}")
                wrong += 1
                continue
            count = Counter(c for row in found for c in row)
            order = [c for c in host_twin.checks.TABLE_2 if c in count]
            always = [c for c in order if count[c] == len(found)]
            sometimes = [c for c in order if count[c] < len(found)]
            want = expected.get(name)       # a `pass` row has no checks in either list
            good = want is not None and (name in UNPREDICTED or
                                         (want.always <= set(always) and set(order) <= want.always | want.sometimes))
            wrong += not good
            print(f"{' ' if good else '!'} {name}: always={','.join(always) or '-'} sometimes={','.join(sometimes) or '-'}", flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
