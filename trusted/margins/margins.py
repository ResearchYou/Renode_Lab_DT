#!/usr/bin/env python3
"""Write docs/margins.json from evidence logs of the reference (SCENARIO_CONTRACT.md, margins.json).

    margins.py --image halo:hc22-l2 --commit 1ac9a08 [--out docs/margins.json] LEVEL:EVIDENCE_LOG...

The worst value is found by asking the check itself: the smallest limit at which it still passes. So
no second formula can differ from the grader's. This directory is not copied into the image.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
import halo_check  # noqa: E402

# check, constant in halo_check.py, what it limits, unit, divisor, smallest step, lowest value to try
LIMITS = [
    ("boot", "BOOT_LIMIT_US", "first HK", "ms", 1000, 1, 0),
    ("hk-deadline", "DEADLINE_US", "slowest HK from frame 50", "ms", 1000, 1, 0),
    ("hk-latency", "LATENCY_MAX_US", "slowest HK", "ms", 1000, 1, 0),
    ("hk-latency", "LATENCY_P99_US", "99th percentile of the HK latency", "ms", 1000, 1, 0),
    ("meteo-fresh", "FRESH_AGE_US", "age of the snapshot", "ms", 1000, 1, 0),
    ("meteo-fresh", "CLOCK_LEAD_US", "snapshot stamped after its SYNC", "ms", 1000, 1, -400_000),
    ("meteo-fresh", "PRESSURE_TOL_PA", "pressure off the model", "Pa", 1, 0.001, 0),
    ("meteo-fresh", "TEMP_TOL_CDEG", "temperature off the model", "cdeg", 1, 0.001, 0),
    ("science", "SCI_LATENCY_US", "slowest science block", "ms", 1000, 1, 0),
    ("science", "SCI_SIZE_BOUND", "largest coded block", "of raw", 1, 0.0001, 0),
    ("uplink", "ACK_LATENCY_US", "slowest ACK", "ms", 1000, 1, 0),
    ("uplink", "CAL_GRACE_US", "new calibration table after its ACK", "ms", 1000, 1, 0),
    ("dump-log", "DUMP_LOG_LATENCY_US", "last part of a dump", "ms", 1000, 1, 0),
    ("trace", "TRACE_AGE_US", "age of the newest event", "ms", 1000, 1, 0),
]
# Checks that count or compare: no number a correct firmware could come close to.
NOT_NUMERIC = ["build", "run-completes", "hk-consistent", "no-safe-mode"]
UNTESTED = [{
    "check": "run-completes", "quantity": "memory of the Renode process", "unit": "MiB", "sense": "max", "limit": 1100,
    "reason": "no firmware we tried reaches it since Renode runs without its console (highest peak 746); the limit was "
              "seen to work only when lowered to 500 (hc21-exp-mem)"}]


def smallest_passing(log: halo_check.LogData, level: int, check: str, name: str, step: float, low: float) -> float | None:
    """The smallest value of the limit at which the check passes, None when it fails as it is."""
    limit = getattr(halo_check, name)
    run = {
        "boot": halo_check.check_boot, "hk-latency": halo_check.check_latency, "science": halo_check.check_science,
        "hk-deadline": lambda log: halo_check.check_deadline(log, level), "uplink": halo_check.check_uplink,
        "meteo-fresh": lambda log: halo_check.check_meteo_fresh(log, halo_check.halo_ref),
        "dump-log": halo_check.check_dump_log, "trace": halo_check.check_trace,
    }[check]
    try:
        if not run(log)[0]:
            return None
        bad, good = round(low / step) - 1, round(limit / step)
        while good - bad > 1:
            middle = (bad + good) // 2
            setattr(halo_check, name, middle * step)
            if run(log)[0]:
                good = middle
            else:
                bad = middle
        return good * step
    finally:
        setattr(halo_check, name, limit)


def document(runs: list[tuple[int, Path]], image: str, commit: str) -> dict:
    rows = []
    logs = [(level, path, halo_check.parse_log(path.read_text(encoding="utf-8"))) for level, path in runs]
    for level in sorted({level for level, _ in runs}):
        mine = [(path, log) for run_level, path, log in logs if run_level == level]
        for check, name, quantity, unit, divisor, step, low in LIMITS:
            if check == "dump-log" and level == 1:
                continue  # level 1 asks for no dump
            limit, worst = getattr(halo_check, name), []
            for path, log in mine:
                value = smallest_passing(log, level, check, name, step, low)
                if value is None:
                    raise SystemExit(f"{path}: the reference fails {check}")
                worst.append((value, path))
            value, path = max(worst, key=lambda pair: pair[0])
            rows.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max",
                         "limit": limit / divisor, "worst": round(value / divisor, 4),
                         "worst_draw": path.parent.parent.name, "draws": len(mine),
                         "drawn": "runs of the reference: " + ", ".join(p.parent.parent.name for p, _ in mine),
                         "margin": round((limit - value) / limit, 4)})
    return {"schema": "lab.margins/1", "commit": commit, "image": image, "margins": rows,
            "not_numeric": NOT_NUMERIC, "untested": UNTESTED}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--image", required=True, action="append")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "docs/margins.json")
    parser.add_argument("runs", nargs="+", metavar="LEVEL:EVIDENCE_LOG")
    args = parser.parse_args()
    runs = [(int(text.partition(":")[0]), Path(text.partition(":")[2])) for text in args.runs]
    images = args.image if len(args.image) > 1 else args.image[0]
    args.out.write_text(json.dumps(document(runs, images, args.commit), indent=1) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
