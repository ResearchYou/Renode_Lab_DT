#!/usr/bin/env python3
"""docs/margins.json from the reference rows of a `lab batch`: margins.py OUT... --image TAG... --commit SHA

OUT are the --out directories of packs made by matrix.sh, TAG the image of each level (yubikey:yk24-l2 ...).
The reference and determinism rows count; draws are their different seeds.
SCENARIO_CONTRACT.md, "margins.json", has the format.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness"))
import lab_results  # noqa: E402
import run_lab  # noqa: E402

ROW = re.compile(r"(?:reference|(?:l\d_)?determinism)@\w+")
# level, check (the one that fails first), what is measured, metric of results.json, unit, limit
LIMITS = (
    (2, "bad_guard", "last answer of the session", "session: last answer", "ms", 1000 * lab_results.SESSION_2_S),
    (3, "auth_109", "last answer of the slowest power-up", "slowest power-up: last answer", "ms",
     1000 * lab_results.POWER_ON_S),
    (3, "flash_wear", "erases in one power-up", "most erases in one power-up", "erases", lab_results.judge.ERASES_PER_POWER_UP),
    (4, "last_eight_refused", "last answer of the session", "session: last answer", "ms", 1000 * lab_results.SESSION_S),
    *((level, "run-completes", "processor time of Renode", None, "s", run_lab.cpu_budget_s(lab_results.LEVELS[level].planned_s)) for level in (2, 3, 4)),
)


def references(*outs: Path) -> dict[int, dict[str, dict]]:
    """level -> row -> results.json of every reference run that passed or failed."""
    found: dict[int, dict[str, dict]] = {}
    for path in sorted(path for out in outs for path in out.rglob("results.json")):
        row = next((p for p in path.parts if ROW.fullmatch(p)), None)
        if row:
            doc = json.loads(path.read_text(encoding="utf-8"))
            if doc["verdict"] != "pass":
                raise SystemExit(f"{row}: the reference did not pass ({doc['verdict']})")
            found.setdefault(doc["run"]["level"], {})[row] = doc
    return found


def margins(runs: dict[int, dict[str, dict]]) -> list[dict]:
    rows = []
    for level, check, quantity, metric, unit, limit in LIMITS:
        values = {row: doc["run"]["cpu_seconds"] if metric is None else
                  next(m["value"] for m in doc["metrics"] if m["name"] == metric)
                  for row, doc in runs.get(level, {}).items()}
        if not values:
            raise SystemExit(f"no reference run of level {level}")
        worst = max(values, key=values.get)
        rows.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max",
                     "limit": limit, "worst": values[worst], "worst_draw": f"{worst}, seed {runs[level][worst]['run']['seed']}",
                     "draws": len({runs[level][row]["run"]["seed"] for row in values}), "drawn": "rows " + ", ".join(sorted(values)),
                     "margin": round((limit - values[worst]) / limit, 3)})
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out", type=Path, nargs="+")
    parser.add_argument("--image", required=True, nargs="+")
    parser.add_argument("--commit", required=True)
    args = parser.parse_args()
    rows = margins(references(*args.out))
    checks = {row["id"] for level in lab_results.LEVELS.values() for row in level.rows()}
    doc = {"schema": "lab.margins/1", "commit": args.commit, "image": args.image, "margins": rows,
           "not_numeric": sorted(checks - {row["check"] for row in rows})}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
    for row in rows:
        print(f"level {row['level']} {row['check']}: {row['worst']} of {row['limit']} {row['unit']}, margin {row['margin']:.0%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
