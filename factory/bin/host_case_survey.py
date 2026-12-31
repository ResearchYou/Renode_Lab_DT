#!/usr/bin/env python3
"""Draw every scenario's host suite many times: do two cases ever get the same id, does a draw ever fail?

    host_case_survey.py [--seconds 60] [--jobs 2] [TREE...]      default: the trees of registry-sources.yaml

labkit's `hostjudge.judge` refuses a suite with two equal ids, and the participant's run is then void ("the grader
failed"). A case named after a drawn value next to fixed ones does that once in some thousand runs, which no matrix is
sure to show: GaraVoce's did for 1 row of 256 (31 Dec 2026). No firmware is built here, the cases are only drawn.
Ids that carry a drawn value are listed too (`drawn ids`): read their ranges against the fixed ones, a collision rarer
than one in the number of draws does not show here.
Exit 1 when any draw of any level failed or repeated an id.
"""
from __future__ import annotations

import argparse
import collections
import concurrent.futures
import inspect
import json
import random
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

FACTORY = Path(__file__).resolve().parents[1]
SUITES = ("trusted/native/suite.py", "trusted/native_test/suite.py")


def draw_many(tree: Path, level: int, seconds: float) -> dict[str, Any]:
    """In a process of its own: as many draws as fit, from seeds 0, 1, 2 ..."""
    suite = next(tree / name for name in SUITES if (tree / name).is_file())
    sys.path[:0] = [str(suite.parent), str(tree / "trusted/tools"), str(tree / "trusted/model"), str(tree / "trusted"),
                    str(tree), str(FACTORY / "kit")]
    import importlib

    module = importlib.import_module(suite.stem)
    build = getattr(module, "cases", None) or getattr(module, "build", None)
    if build is None:
        return {"none": True}  # PressGuard judges with its own C suite
    names = list(inspect.signature(build).parameters)
    failed: collections.Counter[str] = collections.Counter()
    first: dict[str, int] = {}
    seen: collections.Counter[str] = collections.Counter()
    draws, end = 0, time.monotonic() + seconds
    while time.monotonic() < end:
        given = {"level": level, "seed": draws, "rng": random.Random(draws), "r": random.Random(draws)}
        try:
            made = build(**{name: given[name] for name in names})
            made = made[0] if isinstance(made, tuple) else made
            if draws < 20:
                seen.update({case.id for case in made})
            what = [f"id {name}" for name, n in collections.Counter(case.id for case in made).items() if n > 1]
        except Exception as error:  # the grader would end in the same way
            what = [f"{type(error).__name__}: {error}"]
        for word in what:
            failed[word] += 1
            first.setdefault(word, draws)
        draws += 1
    drawn = sorted(name for name, n in seen.items() if n < min(draws, 20))
    return {"draws": draws, "drawn": [len(drawn), drawn[:3]], "red": sum(failed.values()), "what": {word: [n, first[word]] for word, n in failed.most_common(8)}}


def trees() -> list[tuple[Path, list[int]]]:
    """The tree and the levels of every scenario, the candidate where there is one."""
    import yaml

    doc = yaml.safe_load((FACTORY / "results/registry-sources.yaml").read_text(encoding="utf-8"))
    root = Path(doc["worktrees"]).expanduser()
    entries = [entry.get("candidate") or entry["record"] for entry in doc["scenarios"].values()]
    return [(root / Path(str(entry["worktree"])).expanduser(), [1] if "all" in entry["images"] else list(entry["images"]))
            for entry in entries]


def survey(tree: Path, level: int, seconds: float) -> dict[str, Any]:
    done = subprocess.run([sys.executable, "-B", __file__, "--one", str(level), "--seconds", str(seconds), str(tree)],
                          capture_output=True, text=True)
    return json.loads(done.stdout) if done.returncode == 0 else {"error": done.stderr.strip().splitlines()[-1:]}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("trees", nargs="*", type=Path)
    parser.add_argument("--seconds", type=float, default=60, help="per tree and level")
    parser.add_argument("--jobs", type=int, default=2)
    parser.add_argument("--one", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        print(json.dumps(draw_many(args.trees[0].resolve(), args.one, args.seconds)))
        return 0
    wanted = trees()
    if args.trees:
        levels = {tree.resolve(): given for tree, given in wanted}
        wanted = [(tree, levels.get(tree.resolve(), [1])) for tree in args.trees]
    for tree, _ in wanted:
        if not any((tree / name).is_file() for name in SUITES):
            print(f"{tree.name}: no suite of labkit cases")
    todo = [(tree, level) for tree, given in wanted if any((tree / name).is_file() for name in SUITES) for level in given]
    red = 0
    with concurrent.futures.ThreadPoolExecutor(args.jobs) as pool:
        for (tree, level), got in zip(todo, pool.map(lambda job: survey(*job, args.seconds), todo)):
            if got.get("none"):
                print(f"{tree.name} level {level}: no suite of labkit cases")
                continue
            red += bool(got.get("red") or got.get("error"))
            print(f"{tree.name} level {level}: " + (f"not surveyed: {got['error']}" if "error" in got else
                  f"{got['red']} of {got['draws']} draws red {json.dumps(got['what']) if got['what'] else ''}; drawn ids {got['drawn'][0]} {', '.join(got['drawn'][1])}"), flush=True)
    return 1 if red else 0


if __name__ == "__main__":
    sys.exit(main())
