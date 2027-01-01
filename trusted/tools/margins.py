#!/usr/bin/env python3
"""docs/margins.json from winters the reference has run (SCENARIO_CONTRACT.md, "margins.json").

    python3 trusted/tools/margins.py --image TAG --commit SHA RUN_DIR... > docs/margins.json

RUN_DIR is any directory above results.json files of the reference; every one must have passed.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "harness"))
import check_skypatch as ck  # noqa: E402
from grade import CPU_BUDGET_S  # noqa: E402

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
AIR_DETAIL = re.compile(r"station ([ABC]) \(id (\d)\) (?:used )?(\d+) (?:bytes of radio time, (\d+) are allowed|of (\d+))")


def margins(runs: list[tuple[int, dict[str, Any]]]) -> list[dict[str, Any]]:
    rows = []
    for check, quantity, unit, limit, key in MEASURED:
        seed, info = max(runs, key=lambda run: run[1][key])
        worst = round(info[key], 4)
        rows.append({"check": check, "level": 1, "quantity": quantity, "unit": unit, "sense": "max", "limit": limit, "worst": worst,
                     "worst_draw": f"seed {seed}", "draws": len(runs), "drawn": "whole winters on Renode, seeds " +
                     ", ".join(str(s) for s, _ in sorted(runs, key=lambda run: run[0])), "margin": round((limit - worst) / limit, 3)})
    return rows


def fixture_rows(path: Path) -> list[dict[str, Any]]:
    """The measured reference fixture rows (trusted/tests/sp18_rows.tsv): DATA A and worst airtime ratio."""
    rows = []
    with path.open(newline="") as handle:
        for record in csv.DictReader(handle, delimiter="\t"):
            roles = {int(record["a"]): "A", int(record["b"]): "B", int(record["c"]): "C"}
            ratios = {int(k.split("_")[1]): int(v) / (66560.0 if roles[int(k.split("_")[1])] == "B" else 32768.0)
                      for k, v in record.items() if k.startswith("radio_")}
            rows.append({"seed": int(record["seed"]), "data_bytes": int(record["data_a"]),
                         "airtime_ratio": max(ratios.values())})
    return rows


def proof_rows(directories: list[Path]) -> list[dict[str, Any]]:
    """Reference results.json rows: DATA A from run info, worst airtime ratio from the airtime check detail."""
    rows: list[dict[str, Any]] = []
    paths = sorted(p for d in directories for p in d.rglob("results.json"))
    output_paths = [p for p in paths if p.parent.name == "output"]
    if output_paths:
        paths = output_paths
    for path in paths:
        data = json.loads(path.read_text())
        if "checks" not in data:
            continue
        if data["verdict"] != "pass":
            raise SystemExit(f"{path}: the reference did not pass")
        info = data["run"]
        check = next(c for c in data["checks"] if c["id"] == "airtime")
        ratios = []
        for _name, _sid, used, allowed, passed_limit in AIR_DETAIL.findall(check["detail"]):
            used, limit = int(used), int(allowed or passed_limit)
            ratios.append(used / (66560.0 if limit > 60000 else 32768.0))
        if not ratios:
            raise SystemExit(f"{path}: the airtime check names no station (transferred nothing?)")
        rows.append({"seed": int(info["seed"]), "data_bytes": int(info["data_bytes"]),
                     "airtime_ratio": max(ratios)})
    if not rows:
        raise SystemExit("no results.json found in the proof runs")
    return rows


def measured_margins(rows: list[dict[str, Any]], drawn_note: str) -> list[dict[str, Any]]:
    """The airtime and resume-after-cut DATA rows from measured reference rows."""
    seeds = ", ".join(str(r["seed"]) for r in rows)
    drawn = f"{drawn_note}; seeds {seeds}; sp19 changes only the limit, and item 5 adds sp19's own rows"
    out = []
    for check, quantity, unit, factor, key in (
            ("resume-after-cut", "DATA for station A's interrupted image", "B", ck.TRANSFER_FACTOR, "data_bytes"),
            ("airtime", "bytes of radio per byte of image, worst station", "ratio", ck.AIRTIME_FACTOR, "airtime_ratio")):
        if check == "resume-after-cut":
            limit = int(factor * 32768)
        else:
            limit = factor
        worst = max(rows, key=lambda r: r[key])
        value = worst[key]
        out.append({"check": check, "level": 1, "quantity": quantity, "unit": unit, "sense": "max",
                    "limit": limit, "worst": round(value, 4) if unit == "ratio" else int(value),
                    "worst_draw": f"seed {worst['seed']}", "draws": len(rows), "drawn": drawn,
                    "margin": round((limit - value) / limit, 3)})
    return out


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
    parser.add_argument("--image")
    parser.add_argument("--commit")
    parser.add_argument("--fixture", type=Path, help="measured reference fixture rows (trusted/tests/sp18_rows.tsv)")
    parser.add_argument("--proof", type=Path, nargs="+", help="directories of reference results.json rows")
    parser.add_argument("--base", type=Path, help="existing margins.json whose other rows are kept")
    parser.add_argument("runs", type=Path, nargs="*")
    args = parser.parse_args()
    if args.fixture or args.proof:
        rows = (fixture_rows(args.fixture) if args.fixture else []) + (proof_rows(args.proof) if args.proof else [])
        if not args.commit or not args.image:
            parser.error("--commit and --image are required")
        drawn_note = (f"whole winters on Renode on image sp16-l1: {len(rows)} measured reference rows "
                      f"(the 25 rows of trusted/tests/sp18_rows.tsv and the 8 of ~/lab-runs/sp18/proof)"
                      if len(rows) == 33 else f"whole winters on Renode: {len(rows)} measured reference rows")
        measured = measured_margins(rows, drawn_note)
        if args.base:
            document = json.loads(args.base.read_text())
            keys = {(r["check"], r["quantity"]) for r in measured}
            document["margins"] = [r for r in document["margins"] if (r["check"], r["quantity"]) not in keys] + measured
        else:
            document = {"schema": "lab.margins/1", "commit": args.commit, "image": args.image, "margins": measured,
                        "not_numeric": [*NOT_NUMERIC, "rollback"], "not_numeric_because": NOT_NUMERIC_BECAUSE}
        print(json.dumps(document, indent=1))
        return 0
    if not args.image or not args.commit:
        parser.error("--image and --commit are required without --fixture/--proof")
    print(json.dumps({"schema": "lab.margins/1", "commit": args.commit, "image": args.image, "margins": margins(read(args.runs)),
                      "not_numeric": [*NOT_NUMERIC, "rollback"], "not_numeric_because": NOT_NUMERIC_BECAUSE}, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
