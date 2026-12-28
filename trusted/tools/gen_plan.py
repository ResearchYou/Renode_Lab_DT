#!/usr/bin/env python3
"""Plans of TurnKeeper runs: the text form BusPeer.cs reads and the form bus.py judges.

    gen_plan.py --level L --seed N --out DIR/name    writes name.txt (model) and name.json (judge)
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import bus  # noqa: E402

DATA_KEYS = ("point", "seq", "gap", "cut", "who", "dst", "what")


def model_text(plan):
    """One line a fact. `think` keys and the stations are integers, data is hex."""
    out = ["TKPLAN 1", f"level {plan['level']}", f"seed {plan['seed']}", f"ts {plan['ts']}",
           f"ns {plan['ns']}", f"end {plan['end']}"]
    if plan.get("measure"):
        out.append("measure 1")
    if plan["masters"]:
        out.append("masters " + " ".join(map(str, plan["masters"])))
    out += [f"think {a} {us}" for a, us in plan["think"].items()]
    for e in plan["events"]:
        fields = [f"{k}={e[k]}" for k in DATA_KEYS if k in e]
        if "chain" in e:
            fields.append(f"chain={int(e['chain'])}")
        if "data" in e:
            fields.append("data=" + bytes(e["data"]).hex())
        if "hex" in e:
            fields.append("data=" + e["hex"])
        out.append(" ".join(["ev", str(e["t"]), e["kind"], *fields]))
    return "\n".join(out) + "\n"


def write(plan, stem):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".txt").write_text(model_text(plan), encoding="ascii")
    stem.with_suffix(".json").write_text(bus.plan_text(plan), encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(bus.draw(a.level, a.seed), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
