#!/usr/bin/env python3
"""Judge a board run directory (or one evaluation directory with a/ and b/).

    judge.py EVALDIR [--level 1|2] [--out DIR]

It calls flight.judge_dir, the same entry point as a native flight directory: the run
directories written by trusted/tools/run_cluster.sh (OUT/<pair>/{a,b}) or by gen_resc.py
have plan.txt, tm24.log and the timed uart.log (`<t_us> <text>`).  A cut tm24.log or one
without its END marker is void.  Exit code 0 (all passed), 1 (a check failed) or 3 (void).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
NATIVE = HERE.parent / "native"
for p in (str(HERE), str(NATIVE)):
    if p not in sys.path:
        sys.path.insert(0, p)

import flight  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Judge one TideMark board evaluation directory.")
    ap.add_argument("directory", type=Path)
    ap.add_argument("--level", type=int, choices=(1, 2))
    ap.add_argument("--out", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    findings, code = flight.judge_dir(args.directory, args.level, args.out, quiet=args.json)
    if args.json:
        import json
        failed = sorted(f.id for f in findings if f.status == "fail")
        void = sorted(f.id for f in findings if f.status == "void")
        print(json.dumps({"code": code,
                          "verdict": "fail" if failed else ("void" if void else "pass"),
                          "failed": failed, "void": void}))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
