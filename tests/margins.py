#!/usr/bin/env python3
"""How far the reference stays from every numeric limit: writes docs/margins.json and the Margins table
of docs/INSTRUCTOR.md.

    python3 -B tests/margins.py --commit SHA --image NAME:TAG ... --runs BATCH_DIR ... [--seeds 2001 2200]

The host model flies the reference over the seeds (the design used 1 to 1000 for its mutants) at both
levels; --runs are `lab batch` directories with reference rows, whose bench.log is measured by the same
function against the plan of their seed. One row per limit and level.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted" / "tools"))
import flown_margins  # noqa: E402

parti, LIMITS = flown_margins.parti, flown_margins.LIMITS
# check, quantity of parti.measure (its limits: flown_margins.LIMITS), levels
ROWS = (
    ("honest", "honest start after offer", (1, 2)),
    ("honest", "answer after the plugin's own time", (1, 2)),
    ("report", "fault report after the fault", (1, 2)),
    ("object", "fault report after the fault", (2,)),
    ("held", "valve after the answer", (1, 2)),
    ("restart", "restart after a fault", (1,)),
    ("backoff", "back-off after a fault", (2,)),
    ("deadline", "deadline after the start", (2,)),
    ("heartbeat", "heartbeat gap", (1, 2)),
)
# A word, a command or a count is right or wrong.
NOT_NUMERIC = ["build", "host-tests", "trusted-inputs", "run-completes", "unprivileged", "wall-write", "wall-read",
               "range", "copy", "quarantine", "once"]


def flown(folder: Path) -> list[tuple[int, str, dict[str, tuple[int, int]]]]:
    """(level, draw, measures) of every reference row; a row that did not pass is an error."""
    out = []
    for row in sorted((folder / "output" / "batch").glob("reference@s*")):
        if row.name.endswith("-again"):
            continue
        doc = json.loads((row / "results.json").read_text(encoding="utf-8"))
        if doc["verdict"] != "pass":
            raise SystemExit(f"{row}: the reference did not pass")
        level, seed = int(doc["scenario"]["variant"].rsplit("-", 1)[1]), int(doc["run"]["seed"])
        lines = (row / "output" / "bench.log").read_text(encoding="ascii").splitlines()
        out.append((level, f"Renode seed {seed}", parti.measure(parti.draw(level, seed), lines)))
    return out


def rows(draws: list[tuple[int, str, dict[str, tuple[int, int]]]], drawn: str) -> list[dict]:
    out = []
    for check, quantity, levels in ROWS:
        for level in levels:
            found = [(got[quantity], name) for at, name, got in draws if at == level and quantity in got]
            for sense, limit in zip(("min", "max"), LIMITS[quantity]):
                if limit is None:
                    continue
                worst, name = (min((lo, n) for (lo, _), n in found) if sense == "min"
                               else max((hi, n) for (_, hi), n in found))
                distance = worst - limit if sense == "min" else limit - worst
                out.append({"check": check, "level": level, "quantity": quantity, "unit": "us", "sense": sense,
                            "limit": limit, "worst": worst, "worst_draw": name, "draws": len(found), "drawn": drawn,
                            "margin": round(distance / limit, 4)})
    return out


def table(found: list[dict]) -> list[str]:
    return ["| Level | Check | Quantity | Limit | Worst | Worst draw | Draws | Margin |", "|---|---|---|---|---|---|---|---|",
            *(f"| {r['level']} | `{r['check']}` | {r['quantity']} | {'at most' if r['sense'] == 'max' else 'at least'} "
              f"{r['limit']} us | {r['worst']} us | {r['worst_draw']} | {r['draws']} | {100 * r['margin']:.1f} % |"
              for r in found)]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--image", action="append", required=True)
    ap.add_argument("--runs", nargs="+", type=Path, required=True)
    ap.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    args = ap.parse_args(argv)
    first, last = args.seeds
    draws = []
    for level in (1, 2):
        for seed in range(first, last + 1):
            plan = parti.draw(level, seed)
            lines = parti.fly(plan, "reference")
            if parti.failed(lines, plan):
                raise SystemExit(f"the model's reference failed at level {level}, seed {seed}")
            draws.append((level, f"model seed {seed}", parti.measure(plan, lines)))
    for folder in args.runs:
        draws += flown(folder)
    names = ", ".join(f"~/lab-runs/{p.parent.name}/{p.name}" for p in args.runs)
    found = rows(draws, f"model seeds {first} to {last} and the reference rows of {names}")
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--verify", f"{args.commit}^{{commit}}"],
                            capture_output=True, text=True, check=True).stdout.strip()
    doc = {"schema": "lab.margins/1", "commit": commit, "image": args.image, "margins": found, "not_numeric": NOT_NUMERIC}
    (ROOT / "docs" / "margins.json").write_text(json.dumps(doc, indent=1) + "\n", encoding="ascii")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    before, rest = page.read_text(encoding="utf-8").split("<!-- margins -->\n")
    page.write_text(before + "<!-- margins -->\n" + "\n".join(table(found)) + "\n<!-- /margins -->"
                    + rest.split("<!-- /margins -->")[1], encoding="utf-8")
    print("\n".join(table(found)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
