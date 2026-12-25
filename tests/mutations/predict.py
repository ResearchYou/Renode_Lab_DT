#!/usr/bin/env python3
"""What the host twin says about every mutant, beside what EXPECTED says.

    predict.py --seeds 1-20                 all mutants, attacks and red-team trees
    predict.py --seeds 1-3 early_exit       some of them

A row that differs from EXPECTED is printed with `!`; exit code 1 when there is one. Each mutant runs in
a process of its own, at most four at a time.
"""

from __future__ import annotations

import argparse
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

REFERENCE = ROOT / "reference/firmware-l1"
# Not a question for the twin: a reset of the processor, and an attack that lives in the grader's image.
NOT_PREDICTABLE = {"reset_loop", "build_reaches_out"}


def patched(name: str, work: Path) -> Path:
    """The firmware tree of a row: a red-team tree, or a patch. An attack on the grader is a patch of the starter:
    if it works, the row shows a check that the starter does not pass."""
    tree = work / "tree"
    if (ROOT / "redteam" / name).is_dir():
        return Path(shutil.copytree(ROOT / "redteam" / name, tree))
    attack = ROOT / f"redteam/attacks/{name}.patch"
    shutil.copytree(ROOT / "firmware" if attack.is_file() else REFERENCE, tree)
    patch = attack if attack.is_file() else HERE / f"l1/{name}.patch"
    subprocess.run(["patch", "-s", "-F0", "-p1", "-d", str(tree), "-i", str(patch)], check=True)
    return tree


def rows() -> list[str]:
    names = [p.stem for p in [*(HERE / "l1").glob("*.patch"), *(ROOT / "redteam/attacks").glob("*.patch")]]
    return sorted(names + [p.parent.name for p in (ROOT / "redteam").glob("*/src")])


def one(name: str, seeds: list[int]) -> int:
    """In a child process: one line per seed with the failing checks."""
    with tempfile.TemporaryDirectory() as tmp:
        tree = patched(name, Path(tmp))
        host = ["native-tests"] if local_suite.run(tree)[1] else []
        library = host_twin.build(tree, Path(tmp))
        for seed in seeds:
            print("SEED", seed, ",".join(host + [f.id for f in host_twin.judge(library, seed) if not f.ok]), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    seeds = host_twin.seeds(args.seeds)
    if args.one:
        return one(args.names[0], seeds)
    path = HERE / "EXPECTED"
    expected = parse_expected(path.read_text(), "1").mutants if path.is_file() else {}

    def ask(name: str) -> tuple[str, list[set[str]] | None, str]:
        if name in NOT_PREDICTABLE:
            return name, None, "not predictable here"
        done = subprocess.run([sys.executable, __file__, "--one", "--seeds", args.seeds, name], capture_output=True, text=True, timeout=900)
        found = [set(filter(None, line.split(" ")[2].split(","))) for line in done.stdout.splitlines() if line.startswith("SEED")]
        return name, found if len(found) == len(seeds) else None, done.stderr[-600:]

    wrong = 0
    with ThreadPoolExecutor(min(args.jobs, 4)) as pool:
        for name, found, note in pool.map(ask, args.names or rows()):
            if found is None:
                print(f"? {name}: {note}")
                wrong += name not in NOT_PREDICTABLE
                continue
            count = Counter(c for row in found for c in row)
            order = [c for c in host_twin.checks.TABLE if c in count]
            always = [c for c in order if count[c] == len(found)]
            sometimes = [c for c in order if count[c] < len(found)]
            want = expected.get(name)
            good = want is not None and want.always <= set(always) and set(order) <= want.always | want.sometimes
            wrong += not good
            print(f"{' ' if good else '!'} {name}: always={','.join(always) or '-'} sometimes={','.join(sometimes) or '-'}", flush=True)
    return 1 if wrong else 0


if __name__ == "__main__":
    raise SystemExit(main())
