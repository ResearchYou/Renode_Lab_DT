#!/usr/bin/env python3
"""Collect the vg02 check_gw results of all cluster runs under ~/lab-runs/vg02."""
from __future__ import annotations

import json
from pathlib import Path

ITEMS = ("cluster-period", "signal-packing", "door-routing", "e2e-drop", "timeout",
         "firewall", "no-flood")


def main() -> int:
    root = Path.home() / "lab-runs" / "vg02"
    rows = []
    for run in sorted(root.iterdir()):
        if not run.is_dir():
            continue
        check = run / "output" / "out" / "check_gw.txt"
        if not check.is_file():
            continue
        status = {}
        first_fail = {}
        for line in check.read_text(errors="replace").splitlines():
            if ":" not in line:
                continue
            name, rest = line.split(":", 1)
            name = name.strip()
            if name not in ITEMS:
                continue
            words = rest.strip().split(" ", 1)
            status[name] = words[0]
            if words[0] == "FAIL" and name not in first_fail:
                first_fail[name] = words[1] if len(words) > 1 else ""
        metrics = {}
        mpath = run / "output" / "out" / "metrics.json"
        if mpath.is_file():
            metrics = json.loads(mpath.read_text())
        rows.append((run.name, status, first_fail, metrics))
    for name, status, first_fail, metrics in rows:
        failed = [item for item in ITEMS if status.get(item) != "PASS"]
        print(f"{name}: failed={failed} renode_wall={metrics.get('renode_wall_s')} "
              f"peak_mb={metrics.get('peak_rss_mb')} opts={metrics.get('cmake_opts')}")
        for item in failed:
            print(f"  {item}: {first_fail.get(item, '')[:300]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
