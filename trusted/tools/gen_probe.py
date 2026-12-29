#!/usr/bin/env python3
"""Write the probe plans of lk03 in the reader's plan text format.

    gen_probe.py --kind m1 --out DIR/name
    gen_probe.py --kind m2 --out DIR/name
    gen_probe.py --kind m3 --out DIR/name

m1: one noise step, room for the 300-byte and 1000-byte firmware bursts.
m2: one flood step (1000 short RR frames, fgap=0) and a fixed end after it.
m3: six read steps: 4, 64, 900 bytes without and with the CRC (reg bit 0x1000).
"""
import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HUB = Path(os.environ.get("ML_HUB", str(Path.home() / "Renode_Lab_DT-factory/factory/plans/meterlink")))
LOCAL = ROOT / "trusted/model"
for _p in (HUB, LOCAL):
    if (_p / "link.py").exists():
        sys.path.insert(0, str(_p))
        break
import link  # noqa: E402

BASE = {"level": 1, "seed": 1, "addr": 0x44, "other": 0x51, "ack": 50000, "phase": 0}


def m1():
    return dict(BASE, end=2_500_000,
                steps=[{"kind": "noise", "gap": 0, "limit": 200000, "reg": 0x0100,
                        "cut": 3, "what": "cut"}])


def m2():
    return dict(BASE, end=4_000_000,
                steps=[{"kind": "flood", "gap": 0, "limit": 3_000_000,
                        "count": 1000, "fgap": 0}])


def m3():
    steps = []
    serial = 1
    for n in (4, 64, 900):
        for crc in (0, 1):
            reg = (0x0004 if n == 4 else 0x0040 if n == 64 else 0x0900) | (0x1000 if crc else 0)
            steps.append({"kind": "read", "gap": 100000, "limit": 250000, "reg": reg,
                          "n": n, "serial": serial, "split": 0, "quiet": 0})
            serial += 1
    return dict(BASE, end=3_000_000, steps=steps)


def values_of(plan):
    vals = {}
    for s in plan["steps"]:
        if s["kind"] == "read":
            key = (s["reg"], int(s["serial"]), int(s["n"]))
            vals[key] = link.value(plan["seed"], *key)
        if "reg" in s:
            key = (s["reg"], 0, 4)
            vals.setdefault(key, link.value(plan["seed"], *key))
    return vals


def text_of(plan):
    out = ["MLPLAN 1", f"level {plan['level']}", f"seed {plan['seed']}",
           f"addr {plan['addr']}", f"other {plan['other']}", f"ack {plan['ack']}",
           f"phase {plan['phase']}", f"end {plan['end']}"]
    for i, s in enumerate(plan["steps"]):
        fields = [f"gap={int(s['gap'])}", f"limit={int(s['limit'])}"]
        for k in ("window", "maxi", "reg", "n", "serial", "split", "cut",
                  "count", "fgap"):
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
    stem.with_suffix(".txt").write_text(text_of(plan), encoding="ascii")
    stem.with_suffix(".json").write_text(json.dumps(plan, sort_keys=True) + "\n", encoding="ascii")


KINDS = {"m1": m1, "m2": m2, "m3": m3}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=sorted(KINDS), required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(KINDS[a.kind](), a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())