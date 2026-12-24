#!/usr/bin/env python3
"""Run firmware trees through hostsim and tabulate the failed checks.

    matrix.py [--seeds 3,8,21] [--level 1|2] [--jobs 6] [--out DIR] [--expected] TREE_OR_MUTANT...

A name without a slash is a mutant (trusted/tests/mutations/<name>.patch on the reference);
`all` means every row of EXPECTED for the level. With --expected each row is compared with
EXPECTED (exit 1 on a mismatch). A mutant that only native-suite fails is printed as
NATIVE-ONLY, one that nothing fails on some seed as SURVIVES.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import hostsim as hs

MUT = hs.TRUSTED / "tests/mutations"


def expected(level: int) -> dict[str, tuple[set[str], set[str]] | None]:
    rows: dict[str, tuple[set[str], set[str]] | None] = {}
    for raw in (MUT / "EXPECTED").read_text().splitlines():
        line = raw.split("#", 1)[0].strip()
        if not line.startswith(f"L{level} "):
            continue
        name, rest = line[3:].split(":", 1)
        kv = dict(t.split("=", 1) for t in rest.split() if "=" in t)
        rows[name.strip()] = None if not kv else tuple(  # type: ignore[assignment]
            {c for c in kv.get(k, "-").split(",") if c != "-"} for k in ("always", "sometimes"))
    return rows


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="+")
    ap.add_argument("--seeds", default="3,8,21")
    ap.add_argument("--phases", default="0")
    ap.add_argument("--level", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=6)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--expected", action="store_true")
    args = ap.parse_args()
    out = (args.out or Path(tempfile.mkdtemp(prefix="pg-matrix-"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    exp = expected(args.level)
    names = [n for n in exp if exp[n] is not None] if args.names == ["all"] else args.names
    trees: dict[str, Path] = {}
    for n in names:
        if "/" in n:
            trees[Path(n).resolve().name if Path(n).name != "firmware" else n.strip("/").replace("/", "_")] = Path(n).resolve()
        else:
            r = hs.sh([hs.TRUSTED / "tests/run_mutations.sh", "prepare", out / "trees", n])
            if r.returncode:
                print(f"matrix: {n}: {r.stderr or r.stdout}", file=sys.stderr)
                return 3
            trees[n] = out / "trees" / n
    seeds = hs.parse_seeds(args.seeds)
    phases = tuple(int(p) for p in args.phases.split(","))

    def one(item: tuple[str, Path]) -> tuple[str, list[dict] | str]:
        name, tree = item
        try:
            return name, hs.simulate(tree, seeds, args.level, out / f"run-{name}", 1, phases)
        except (hs.SimError, subprocess.TimeoutExpired) as err:
            return name, str(err)

    bad, table = 0, {}
    with ThreadPoolExecutor(args.jobs) as pool:
        for name, runs in pool.map(one, trees.items()):
            if isinstance(runs, str):
                print(f"{name:32s} ERROR {runs[:300]}", flush=True)
                bad += 1
                continue
            sets = [set(r["failed"]) for r in runs]
            always, some = set.intersection(*sets), set.union(*sets)
            run_always = always - {"native-suite"}
            by_run = all(s - {"native-suite"} for s in sets)
            kind = ("KILLED" if run_always else "KILLED-BY-DIFFERENT-CHECKS" if by_run
                    else "NATIVE-ONLY" if "native-suite" in always else "SURVIVES")
            verdict = ""
            if args.expected and exp.get(name):
                a, s = exp[name]  # type: ignore[misc]
                ok = all(a <= x <= a | s for x in sets)
                verdict = "MATCH" if ok else "MISMATCH"
                bad += not ok
            print(f"{name:32s} {kind:12s} always={','.join(sorted(always)) or '-'} "
                  f"sometimes={','.join(sorted(some - always)) or '-'} {verdict}", flush=True)
            table[name] = runs
    (out / "matrix.json").write_text(json.dumps(table, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
