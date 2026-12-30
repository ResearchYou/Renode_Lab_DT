#!/usr/bin/env python3
"""Probe plans of MedPanel measurements (M1..M5), in PanelPlant.cs's MPPLAN 1 text format.

    gen_probe.py --kind m1 --out DIR/probe_m1
writes DIR/probe_m1.txt (read by PanelPlant.cs) and a small .json marker (run_cluster.sh copies
both; the probes are not judged by panel.evaluate).
"""
import argparse
import json
from pathlib import Path

INIT = "init 60 500 200 0 90"


def plan_text(kind):
    if kind == "m1":
        end = 6_000_000
        lines = ["MPPLAN 1", "level 1", "seed 0", "fphase 0", f"end {end}", INIT]
        # one burst of 200 edges on PC0 (bit 0), 20 ms apart
        for i in range(200):
            t = 500_000 + i * 20_000
            lines.append(f"edge {t} 0 {(i + 1) % 2}")
        return "\n".join(lines) + "\n"
    ends = {"m2": 1_000_000, "m3": 1_000_000, "m4": 7_000_000, "m5": 3_500_000}
    if kind not in ends:
        raise SystemExit(f"unknown probe kind {kind}")
    return "\n".join(["MPPLAN 1", "level 1", "seed 0", "fphase 0", f"end {ends[kind]}", INIT]) + "\n"


def write(kind, out):
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".txt").write_text(plan_text(kind), encoding="ascii")
    out.with_suffix(".json").write_text(json.dumps({"probe": kind}) + "\n", encoding="ascii")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", choices=("m1", "m2", "m3", "m4", "m5"), required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    write(a.kind, a.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
