#!/usr/bin/env python3
"""SteadyCut plans: the text form MotorPlant.cs reads, drawn by motor.py's draw.

    gen_plan.py --level L --seed N --out DIR/name     writes name.txt
"""
import argparse
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import motor


def write(level, seed, stem):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".txt").write_text("\n".join(motor.plan_text(level, seed)) + "\n",
                                        encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(a.level, a.seed, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())