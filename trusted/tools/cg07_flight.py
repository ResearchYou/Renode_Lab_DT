#!/usr/bin/env python3
"""Drive cg06_flight.py over a gateway or the 17 level 2 mutants.

    cg07_flight.py --level 1 --seeds 1-200 --mutants --out-base DIR [--names a,b]
    cg07_flight.py --level 2 --seeds 1-1000 --gateway accepted/l2_queue4 --out-base DIR
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
for _p in (str(ROOT), str(HERE)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import cg06_flight  # noqa: E402
import mutant_tree  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--seeds", default="1-1000")
    ap.add_argument("--out-base", type=Path, required=True)
    ap.add_argument("--gateway", type=Path)
    ap.add_argument("--mutants", action="store_true")
    ap.add_argument("--names", default="")
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--margins", action="store_true")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--keep-fail", action="store_true")
    a = ap.parse_args(argv)
    base = a.out_base.resolve()
    base.mkdir(parents=True, exist_ok=True)
    todo = []
    if a.gateway:
        todo.append(("gateway-" + a.gateway.name, a.gateway))
    if a.mutants:
        names = [x for x in a.names.split(",") if x] or sorted(
            p.stem for p in (ROOT / "trusted" / "mutations" / "l2").glob("*.patch"))
        for name in names:
            tree = base / "trees" / name
            if mutant_tree.main([name, str(tree)]) != 0:
                return 2
            todo.append((name, tree))
    rc = 0
    for name, tree in todo:
        out = base / f"flight_l{a.level}_{name}"
        print(f"=== {name} level {a.level} seeds {a.seeds} -> {out}", flush=True)
        args = ["--gateway", str(tree), "--level", str(a.level), "--seeds", a.seeds,
                "--out", str(out), "--jobs", str(a.jobs), "--chunk", "100"]
        if a.margins:
            args.append("--margins")
        if a.keep:
            args.append("--keep")
        if a.keep_fail:
            args.append("--keep-fail")
        r = cg06_flight.main(args)
        if r != 0:
            rc = 1
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
