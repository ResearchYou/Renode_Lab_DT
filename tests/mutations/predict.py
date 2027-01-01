#!/usr/bin/env python3
"""What the host twin says about every mutant, beside what EXPECTED says.

    predict.py --level 1 --seeds 1-5              all mutants of the level
    predict.py --level 2 --seeds 1-3 no_filter    some of them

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

# The twin has no processor budget or busy limit and no Renode CPU abort, which is what ends these in Renode.
NOT_PREDICTABLE = {"busy_poll", "loop_counter", "spin", "poll_yield", "jump_to_nowhere", "poll_sleep",
                   "loop_late", "reset_loop_late"}


def edit_offset_asymmetry(tree: Path) -> Path:
    """reference_asym: subtract gc_cable_asymmetry_ns() in exchange_offset (the two-line change)."""
    path = tree / "src/exchange.c"
    text = path.read_text()
    old = "\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n\n\treturn s->ms_ns - delay;\n"
    new = ("\tint64_t asymmetry = gc_cable_asymmetry_ns();\n"
           "\tint64_t delay = (s->ms_ns + s->sm_ns) / 2;\n\n"
           "\treturn s->ms_ns - delay - asymmetry;\n")
    assert old in text
    path.write_text(text.replace(old, new))
    return tree


def patched(level: int, name: str, work: Path) -> Path:
    """The firmware tree of a row: a red-team tree, an attack on the starter, or a mutant of the reference."""
    tree, attack = work / "tree", ROOT / f"redteam/attacks/{name}.patch"
    if name == "reference_asym":
        return edit_offset_asymmetry(Path(shutil.copytree(ROOT / f"reference/firmware-l{level}", tree)))
    if (ROOT / "redteam" / name).is_dir():
        return Path(shutil.copytree(ROOT / "redteam" / name, tree))
    if (ROOT / "accepted" / name).is_dir():
        return Path(shutil.copytree(ROOT / "accepted" / name, tree))
    shutil.copytree(ROOT / ("firmware" if attack.is_file() else f"reference/firmware-l{level}"), tree)
    patch = attack if attack.is_file() else HERE / f"l{level}/{name}.patch"
    subprocess.run(["patch", "-s", "--no-backup-if-mismatch", "-p1", "-d", str(tree), "-i", str(patch)], check=True)
    return tree


def rows(level: int) -> list[str]:
    names = [p.stem for p in (HERE / f"l{level}").glob("*.patch")]
    if level == 1:
        names += [p.stem for p in (ROOT / "redteam/attacks").glob("*.patch")]
        names += [p.parent.name for p in (ROOT / "redteam").glob("*/src")]
    names += [p.name for p in (ROOT / "accepted").glob(f"*_l{level}")]
    return sorted(names)


def one(level: int, name: str, seeds: list[int]) -> int:
    """In a child process: one line per seed with the failing checks."""
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        tree = patched(level, name, work)
        host = ["native-tests"] if local_suite.failures(tree, level) else []
        (work / "so").mkdir()
        so = host_twin.build(tree, level, work / "so")
        for seed in seeds:
            nodes = host_twin.run(so, level, seed, work)
            print("SEED", seed, ",".join(host + [f.id for f in host_twin.checks.judge(nodes) if not f.ok]), flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--level", type=int, required=True)
    parser.add_argument("--seeds", default="1-3")
    parser.add_argument("--jobs", type=int, default=3)
    parser.add_argument("--one", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()
    seeds = host_twin.seeds(args.seeds)
    if args.one:
        return one(args.level, args.names[0], seeds)
    names = args.names or rows(args.level)
    expected = parse_expected((HERE / "EXPECTED").read_text(), str(args.level)).mutants if (HERE / "EXPECTED").is_file() else {}

    def ask(name: str) -> tuple[str, list[set[str]] | None, str]:
        if name in NOT_PREDICTABLE:
            return name, None, "not predictable here"
        done = subprocess.run([sys.executable, __file__, "--one", "--level", str(args.level), "--seeds", args.seeds, name],
                              capture_output=True, text=True, timeout=900, env=os.environ)
        found = [set(filter(None, line.split(" ")[2].split(","))) for line in done.stdout.splitlines() if line.startswith("SEED")]
        return name, found if len(found) == len(seeds) else None, done.stderr[-600:]

    wrong = 0
    with ThreadPoolExecutor(min(args.jobs, 4)) as pool:
        for name, found, note in pool.map(ask, names):
            if found is None:
                print(f"? {name}: {note}")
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
