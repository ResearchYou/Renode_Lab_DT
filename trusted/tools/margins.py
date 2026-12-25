#!/usr/bin/env python3
"""docs/margins.json from winters the reference has run (SCENARIO_CONTRACT.md, "margins.json").

    python3 trusted/tools/margins.py --image TAG --commit SHA RUN_DIR... > docs/margins.json

RUN_DIR is any directory above results.json files of the reference; every one must have passed.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "harness"))
import check_skypatch as ck  # noqa: E402

CPU_BUDGET_S = 1000.0
# check, quantity, unit, limit, key in run info (check_skypatch.numbers)
MEASURED = (
    ("resume-after-cut", "bytes a station asks for beyond the progress in its journal", "B", ck.MAX_LAG, "journal_lag_bytes"),
    ("resume-after-cut", "DATA for station A's interrupted image", "B", int(ck.TRANSFER_FACTOR * 32768), "data_bytes"),
    ("airtime", "bytes of radio per byte of image, worst station", "ratio", ck.AIRTIME_FACTOR, "airtime_share"),
    ("no-silence", "longest time without a frame", "s", ck.SILENCE_S, "silence_s"),
    ("erase-discipline", "erases of the journal per station", "count", ck.JOURNAL_ERASES, "journal_erases"),
    ("run-completes", "processor time of the simulation", "s", CPU_BUDGET_S, "renode_cpu_s"),
)
NOT_NUMERIC = ("build", "trusted-inputs", "all-updated", "commit-cut", "trial-cut", "forged-rejected", "downgrade-rejected", "truncated-rejected")
NOT_NUMERIC_BECAUSE = {
    "rollback": "at most 3 starts of a trial is a count of the given bootloader, which no level 1 firmware can change; the reference has 3. "
                "At level 2, where the bootloader is the task, it becomes a counted limit and needs five independent solutions",
}


def margins(runs: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    rows = []
    for check, quantity, unit, limit, key in MEASURED:
        seed, info = max(runs, key=lambda run: run[1][key])
        worst = round(info[key], 4)
        rows.append({"check": check, "level": 1, "quantity": quantity, "unit": unit, "sense": "max", "limit": limit, "worst": worst,
                     "worst_draw": f"seed {seed}", "draws": len(runs), "drawn": "whole winters on Renode, seeds " +
                     ", ".join(str(s) for s, _ in sorted(runs, key=lambda run: run[0])), "margin": round((limit - worst) / limit, 3)})
    return rows


def read(directories: list[Path]) -> list[tuple[int, dict[str, Any]]]:
    found = {}
    for path in sorted(p for d in directories for p in d.rglob("results.json")):
        data = json.loads(path.read_text())
        if "checks" not in data:
            continue
        if data["verdict"] != "pass":
            raise SystemExit(f"{path}: the reference did not pass")
        found[int(data["run"]["seed"])] = data["run"]
    if not found:
        raise SystemExit("no results.json found")
    return list(found.items())


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--image", required=True)
    parser.add_argument("--commit", required=True)
    parser.add_argument("runs", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image, "margins": margins(read(args.runs)),
                      "not_numeric": [*NOT_NUMERIC, "rollback"], "not_numeric_because": NOT_NUMERIC_BECAUSE}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
