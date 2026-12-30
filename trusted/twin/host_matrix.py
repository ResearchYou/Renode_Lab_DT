#!/usr/bin/env python3
"""Every mutant of a level through the host suite and the host twin: which checks fail, at which seeds.

    PYTHONPATH=<labkit> host_matrix.py LEVEL [--seeds 1,2,3] [--only NAME,...]

One line per mutant in the words of EXPECTED: always= fails at every seed, sometimes= at some.
Mutants of main.c run in Renode only (the twin has its own main loop); they are listed as such.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
sys.path[:0] = [str(ROOT / "trusted" / part) for part in ("twin", "native", "tools", "common")]

STARTERS = {1: "firmware", 2: "firmware-l2", 3: "firmware-l3"}
TREES = {1: "firmware-l2", 2: "firmware-l3", 3: "reference/firmware"}  # the references


def mutate(level: int, patch: Path | None, target: Path) -> bool:
    """A copy of the level's reference with the patch, or with the files of a red-team folder; False when
    it does not apply at this level."""
    shutil.copytree(ROOT / TREES[level], target)
    if patch is None:
        return True
    if patch.is_dir():
        shutil.copytree(patch, target, dirs_exist_ok=True)
        return level == 3 or patch.name != "key_by_number"
    return subprocess.run(["patch", "-s", "-p1", "-F0", "--no-backup-if-mismatch", "-r", "-", "-i", str(patch)],
                          cwd=target, capture_output=True).returncode == 0


def sources() -> dict[str, Path]:
    """Mutants and accepted designs (patches) and red-team folders by the name they have in EXPECTED."""
    found = {path.stem: path for part in ("trusted/mutations", "accepted") for path in sorted((ROOT / part).glob("*.patch"))}
    return found | {path.name: path for path in sorted((ROOT / "redteam").iterdir()) if path.is_dir()}


def failed_checks(tree: Path, out: Path, seed: int, level: int) -> set[str]:
    done = subprocess.run([sys.executable, "-c", "import sys, json, functools, check_gw, host_twin, vg_ref; from pathlib import Path; "
                           "vg_ref.crc8_j1850 = functools.lru_cache(100_000)(vg_ref.crc8_j1850); "
                           "out = host_twin.simulate(Path(sys.argv[1]), Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4])); "
                           "print(json.dumps([i['name'] for i in check_gw.check(out)['items'] if not i['ok']]))",
                           str(tree), str(out), str(seed), str(level)], capture_output=True, text=True, timeout=120,
                          env={"PYTHONPATH": ":".join(sys.path), "PATH": "/usr/bin:/bin"})
    if done.returncode:
        raise RuntimeError(done.stderr[-2000:])
    return set(json.loads(done.stdout.splitlines()[-1]))


def row(level: int, name: str, patch: Path | None, seeds: list[int]) -> str:
    import run_local
    with tempfile.TemporaryDirectory(prefix="vg-matrix-") as folder:
        tree = Path(folder) / "tree"
        if not mutate(level, patch, tree):
            return f"{name}: does not apply"
        host = set() if run_local.run(tree, level).ok else {"native-tests"}
        if patch is not None and patch.is_file() and "a/src/main.c" in patch.read_text():
            return f"{name}: host-suite={','.join(host) or '-'} main.c: Renode only"
        runs = [failed_checks(tree, Path(folder) / f"s{seed}", seed, level) | host for seed in seeds]
    always, ever = set.intersection(*runs), set.union(*runs)
    return f"{name}: always={','.join(sorted(always)) or '-'} sometimes={','.join(sorted(ever - always)) or '-'}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=TREES)
    parser.add_argument("--seeds", default="1,2,3")
    parser.add_argument("--only", default="")
    args = parser.parse_args()
    seeds = [int(seed) for seed in args.seeds.split(",")]
    patches = {"reference": None, **sources()}
    names = args.only.split(",") if args.only else list(patches)
    with ThreadPoolExecutor(3) as pool:
        for line in pool.map(lambda name: row(args.level, name, patches[name], seeds), names):
            print(line, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
