#!/usr/bin/env python3
"""How far the reference stays from every numeric limit of level 1: docs/margins.json.

Reads the trusted logs of the `reference@sN` rows of `lab batch --full-output` and judges them
again with corridor.py, so every value is the image's own measurement.

    python3 tests/margins.py --commit SHA --image undaverde:uv10-l1 ~/lab-runs/uv10/rows ...
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/model"))
import corridor  # noqa: E402

NOT_NUMERIC = ["build", "host-tests", "trusted-inputs", "conflict-free", "no-dark", "run-completes"]
# (check, quantity, key, limit, unit, sense)
ROWS = (
    ("startup-sequence", "flashing begins after boot", "startup_latency", 500.0, "ms", "max"),
    ("startup-sequence", "shortest start-up flashing", "flash_min", 1000.0, "ms", "min"),
    ("startup-sequence", "longest start-up flashing", "flash_max", 2500.0, "ms", "max"),
    ("startup-sequence", "shortest start-up all red", "red_min", 300.0, "ms", "min"),
    ("startup-sequence", "longest start-up all red", "red_max", 800.0, "ms", "max"),
    ("phase-order", "yellow off 300 ms", "yellow_dev", 15.0, "ms", "max"),
    ("phase-order", "all red off 100 ms", "allred_dev", 10.0, "ms", "max"),
    ("min-green", "shortest vehicle green", "min_green_min", 1000.0, "ms", "min"),
    ("cycle-split", "MAIN green off the plan", "split_dev", 30.0, "ms", "max"),
    ("cycle-split", "cycle off the plan", "cycle_dev", 20.0, "ms", "max"),
    ("pedestrian", "walk after its press, in plan cycles", "ped_delay", 1.0, "cycles", "max"),
    ("pedestrian", "steady walk off 300 ms", "walk_dev", 15.0, "ms", "max"),
    ("pedestrian", "clearance off ceil(width/12)", "clear_dev", 10.0, "ms", "max"),
)


def startup_times(run) -> tuple[list[float], list[float]]:
    """(flashing ms, all red ms) of each controller, as check_startup measures them."""
    flashes, reds = [], []
    for log in run.lamp_logs:
        ivs = corridor.events_to_intervals(log, run.end_us)
        first = next(t0 for t0, _, m in ivs if m in (corridor.FLASH_ON, corridor.FLASH_OFF))
        red = next(t0 for t0, t1, m in ivs if t0 >= first and m == corridor.ALL_RED and t1 - t0 >= 200_000)
        green = next(t0 for t0, _, m in ivs if t0 >= red and m & (corridor.MAIN_G | corridor.CROSS_G))
        flashes.append((red - first) / 1000)
        reds.append((green - red) / 1000)
    return flashes, reds


def values(folder: Path, seed: int) -> dict:
    run = corridor.LogRun(folder, seed, 1)
    failed, metrics = corridor.evaluate(run)
    if failed or metrics.get("_void"):
        raise SystemExit(f"{folder}: the reference does not pass: {sorted(failed)} {metrics.get('_void')}")
    flashes, reds = startup_times(run)
    return {**metrics, "flash_min": min(flashes), "flash_max": max(flashes),
            "red_min": min(reds), "red_max": max(reds)}


def reference_runs(dirs: list[Path]) -> dict[int, dict]:
    """{seed: values} of every `reference@sN` row, one per seed (a pair's `-again` is left out)."""
    out: dict[int, dict] = {}
    for top in dirs:
        for row in sorted(Path(top).glob("**/reference@s*")):
            found = re.fullmatch(r"reference@s(\d+)", row.name)
            if not found or not (row / "output/results.json").exists():
                continue
            doc = json.loads((row / "output/results.json").read_text())
            seed = int(found[1])
            if doc["verdict"] != "pass" or doc["run"]["seeds"] != [seed]:
                raise SystemExit(f"{row}: verdict {doc['verdict']}, seeds {doc['run']['seeds']}")
            out[seed] = values(row / "output/run1", seed)
    return out


def margin_rows(runs: dict[int, dict]) -> list[dict]:
    seeds = sorted(runs)
    out = []
    for check, quantity, key, limit, unit, sense in ROWS:
        pick = min if sense == "min" else max
        worst, seed = pick(((runs[s][key], s) for s in seeds), key=lambda v: v[0])
        margin = (worst - limit if sense == "min" else limit - worst) / limit
        out.append({"check": check, "level": 1, "quantity": quantity, "unit": unit, "sense": sense,
                    "limit": limit, "worst": round(worst, 3), "worst_draw": f"seed {seed}", "draws": len(seeds),
                    "drawn": "Renode, seeds " + ", ".join(map(str, seeds)), "margin": round(margin, 4)})
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--image", required=True)
    a = ap.parse_args(argv)
    runs = reference_runs(a.runs)
    if not runs:
        raise SystemExit("no reference rows")
    rows = margin_rows(runs)
    doc = {"schema": "lab.margins/1", "commit": a.commit, "image": a.image, "margins": rows,
           "not_numeric": NOT_NUMERIC}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n")
    for r in rows:
        note = "  UNDER 25 %" if r["margin"] < 0.25 else ""
        print(f"{r['check']:17} {r['quantity']:38} {r['worst']:>9} {r['sense']} {r['limit']:<7} "
              f"{r['margin']:.1%} {r['worst_draw']}{note}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
