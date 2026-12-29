#!/usr/bin/env python3
"""Plans of MeterLink runs: the text form ReaderPeer.cs reads and the form link.py judges.

    gen_plan.py --level L --seed N --out DIR/name    writes name.txt (reader, with the register
                                                     table) and name.json (link.draw's plan)
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = Path(os.environ.get("ML_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/meterlink")))
LOCAL = ROOT / "trusted/model"
for _p in (LOCAL, HUB):
    if (_p / "link.py").exists():
        sys.path.insert(0, str(_p))
        break
import link  # noqa: E402

INT_FIELDS = ("window", "maxi", "reg", "n", "serial", "split", "cut")


def values_of(plan):
    """The register table the reader answers from: every (reg, serial, n) a read asks for,
    and the default (serial 0, length 4) of every register named in a step."""
    values = {}
    for s in plan["steps"]:
        if s["kind"] == "read":
            key = (s["reg"], int(s["serial"]), int(s["n"]))
            values[key] = link.value(plan["seed"], *key)
        if "reg" in s:
            key = (s["reg"], 0, 4)
            values.setdefault(key, link.value(plan["seed"], *key))
    return values


def model_text(plan):
    """One line a fact. The reader's own plan; values are hex bytes from link.value."""
    out = ["MLPLAN 1", f"level {plan['level']}", f"seed {plan['seed']}",
           f"addr {plan['addr']}", f"other {plan['other']}", f"ack {plan['ack']}",
           f"phase {plan['phase']}", f"end {plan['end']}"]
    for i, s in enumerate(plan["steps"]):
        fields = [f"gap={s['gap']}", f"limit={s['limit']}"]
        for k in INT_FIELDS:
            if k in s:
                fields.append(f"{k}={int(s[k])}")
        if "what" in s:
            fields.append(f"what={s['what']}")
        if "quiet" in s:
            fields.append(f"quiet={int(bool(s['quiet']))}")
        for k, v in s.get("faults", {}).items():
            fields.append(f"{k}={int(v)}")
        out.append(" ".join(["step", str(i), s["kind"], *fields]))
    for (reg, serial, n), v in sorted(values_of(plan).items()):
        out.append(f"value {reg} {serial} {n} {v.hex()}")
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
    write(link.draw(a.level, a.seed), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())