#!/usr/bin/env python3
"""Plans of MedPanel runs: the text form PanelPlant.cs reads and the JSON plan panel.py judges.

    gen_plan.py --level L --seed N --out DIR/name
writes name.txt (the plant's plan) and name.json (panel.draw's plan).
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE_MODEL = ROOT / "trusted" / "model"
HUB = Path(os.environ.get("MP_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/medpanel")))
MODEL_DIR = TREE_MODEL if (TREE_MODEL / "panel.py").exists() else HUB
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))
import panel  # noqa: E402


def model_text(plan):
    out = ["MPPLAN 1", f"level {plan['level']}", f"seed {plan['seed']}",
           f"fphase {plan['fphase']}", f"end {plan['end']}",
           "init " + " ".join(str(plan["init"][k]) for k in
                              ("flow", "res", "pressure", "air", "batt"))]
    for t, ch in plan["changes"]:
        out.append(" ".join([f"change {t}"] + [f"{k}={v}" for k, v in ch.items()]))
    for t, bit, val in plan["edges"]:
        out.append(f"edge {t} {bit} {val}")
    for tu in plan["turns"]:
        out.append(f"turn {tu['gross'][0]} {tu['dir']} {tu['counts']}")
    for k in plan["keys"]:
        out.append(f"key {k['name']} {k['press']} {k['release'] - k['press']}")
    return "\n".join(out) + "\n"


def write(plan, stem):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".txt").write_text(model_text(plan), encoding="ascii")
    stem.with_suffix(".json").write_text(json.dumps(plan, sort_keys=True) + "\n", encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(panel.draw(a.level, a.seed), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
