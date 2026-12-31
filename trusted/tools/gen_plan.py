#!/usr/bin/env python3
"""Write the stage's plan text from stage.draw (the model draws nothing the plan holds), and read
it back into stage.Plan (judge and tests).

    gen_plan.py --level L --seed N --out DIR/name     -> DIR/name.txt (+ name.json for the seed)
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE_MODEL = ROOT / "trusted" / "model"
HUB = Path(os.environ.get("SS_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/slidestage")))
MODEL_DIR = TREE_MODEL if (TREE_MODEL / "stage.py").exists() else HUB
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))
import stage  # noqa: E402


def text(plan):
    out = ["SSPLAN 1", f"level {plan.level}", f"seed {plan.seed}",
           f"home_x {plan.home_x}", f"home_y {plan.home_y}",
           f"init_x {plan.init_x}", f"init_y {plan.init_y}",
           f"mark_steps {plan.mark_steps}", f"slip_index {plan.slip_index}"]
    for op in plan.ops:
        out.append("op " + op.kind + " x=" + str(op.x) + " y=" + str(op.y)
                   + " stop=" + (op.stop or "-") + " slip_us=" + str(op.slip_us)
                   + " slip_steps=" + str(op.slip_steps) + " line=" + ("1" if op.line else "0"))
    out.append("END")
    return "\n".join(out) + "\n"


def parse(text_or_lines):
    lines = text_or_lines.splitlines() if isinstance(text_or_lines, str) else list(text_or_lines)
    if len(lines) < 3 or lines[0] != "SSPLAN 1" or lines[-1] != "END":
        raise ValueError("not a complete SSPLAN 1 plan")
    kw = {"level": 1, "seed": 0, "home_x": 0, "home_y": 0, "init_x": 0, "init_y": 0,
          "mark_steps": 578, "slip_index": -1}
    ops = []
    for line in lines[1:-1]:
        if not line.strip():
            continue
        w = line.split()
        if w[0] == "op":
            kw2 = {"kind": w[1]}
            for x in w[2:]:
                k, v = x.split("=", 1)
                if k == "stop":
                    kw2[k] = "" if v == "-" else v
                elif k in ("x", "y", "slip_steps"):
                    kw2[k] = int(v)
                elif k == "slip_us":
                    kw2[k] = int(v)
                elif k == "line":
                    kw2[k] = v == "1"
            ops.append(stage.Op(**kw2))
        else:
            k, v = w[0], w[1]
            if k not in kw:
                raise ValueError(f"unknown plan line: {line}")
            kw[k] = int(v)
    return stage.Plan(ops=ops, **kw)


def write(plan, stem):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    t = text(plan)
    stem.with_suffix(".txt").write_text(t, encoding="ascii")
    stem.with_suffix(".json").write_text(json.dumps({"level": plan.level, "seed": plan.seed}) + "\n",
                                         encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(stage.draw(a.level, a.seed), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
