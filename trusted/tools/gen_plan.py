#!/usr/bin/env python3
"""Plans of PartiSafe runs: the text PartiBench.cs reads and the JSON plan parti.py judges.

    gen_plan.py --level L --seed N --out DIR/name
writes name.txt (the bench's plan) and name.json (parti.draw's plan).
"""
import argparse
import dataclasses
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TREE_MODEL = ROOT / "trusted" / "model"
HUB = Path(os.environ.get("PS_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/partisafe")))
MODEL_DIR = TREE_MODEL if (TREE_MODEL / "parti.py").exists() else HUB
if str(MODEL_DIR) not in sys.path:
    sys.path.insert(0, str(MODEL_DIR))
import parti  # noqa: E402

# the codes of plugin.c and the names PartiBench writes
KINDS = ("honest", "wr_neigh", "rd_neigh", "wr_far", "wr_stack", "wr_valve", "kobj", "hang",
         "late", "range", "toctou", "release")


def model_text(plan):
    out = ["PSPLAN 1", f"level {plan.level}", f"seed {plan.seed}", f"secret {plan.secret}",
           f"end {plan.end}"]
    for j in plan.jobs:
        out.append(" ".join(map(str, (
            "job", j.jid, j.at, KINDS.index(j.kind), j.temp, j.setp, j.c0, j.c1, j.sleep,
            j.value, int(j.kind == "release")))))
    return "\n".join(out) + "\n"


def to_json(plan):
    return json.dumps(dataclasses.asdict(plan), sort_keys=True) + "\n"


def from_json(text):
    d = json.loads(text)
    d["jobs"] = [parti.Job(**j) for j in d["jobs"]]
    d["quarantine"] = tuple(d["quarantine"])
    return parti.Plan(**d)


def write(plan, stem):
    stem = Path(stem)
    stem.parent.mkdir(parents=True, exist_ok=True)
    stem.with_suffix(".txt").write_text(model_text(plan), encoding="ascii")
    stem.with_suffix(".json").write_text(to_json(plan), encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--level", type=int, choices=(1, 2), required=True)
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(parti.draw(a.level, a.seed), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
