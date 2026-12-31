#!/usr/bin/env python3
"""docs/margins.json from the reference rows of a flown matrix.

    margins.py --commit C --tag TAG RUNS

RUNS is a flight's directory: each row's ``output/`` holds cargo.log, plan.txt and results.json.
Only rows whose name starts with ``reference`` count; one that did not pass is an error.
"""
import argparse
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
import checks  # noqa: E402
import flown_margins  # noqa: E402
import grade  # noqa: E402

CHIP_PAGES = 256
MOUNT_US = 1_000_000            # the bench offers requests after 1 s, ready or not
DROPPED_US = 500_000            # level 1: the bench drops a request after 500 ms
ANSWER_US, ERASES = 400_000, 250        # R12, R13
NUMERIC = {"answers", "answer-time", "erases", "run-completes"}


def limits(level):
    """(check, quantity, unit, limit, value of a run) of every numeric limit of the level."""
    rows = [("run-completes", "processor seconds of the run", "s", grade.CPU_BUDGET_S[level], lambda r: r["cpu"]),
            ("answers", "supply back to ready", "us", MOUNT_US, lambda r: r["mount"])]
    if level == 1:
        rows += [("answers", "longest answer", "us", DROPPED_US, lambda r: r["answer"]),
                 ("answers", "pages programmed, nothing is erased", "pages", CHIP_PAGES, lambda r: r["pages"])]
    else:
        rows += [("answer-time", "longest answer", "us", ANSWER_US, lambda r: r["answer"]),
                 ("erases", "erase commands", "erases", ERASES, lambda r: r["erases"])]
    return rows


def flown(output):
    doc = json.loads((output / "results.json").read_text(encoding="utf-8"))
    if not doc["passed"]:
        raise SystemExit(f"{output}: this reference row did not pass")
    answer, erases, pages, mount = flown_margins.flown(output)
    return {"seed": doc["run"]["seed"], "cpu": doc["run"]["renode_cpu_seconds"], "answer": answer,
            "erases": erases, "pages": pages, "mount": mount}


def margins(runs):
    out = []
    found = {1: [], 2: []}
    for log in sorted(Path(runs).rglob("cargo.log")):
        if log.parent.parent.name.startswith("reference"):
            found[flown_margins.level_of(log.parent)].append(flown(log.parent))
    for level, rows in found.items():
        if len(rows) < 4:
            raise SystemExit(f"level {level}: {len(rows)} reference rows, at least 4 are asked for")
        for check, quantity, unit, limit, value in limits(level):
            worst = max(rows, key=value)
            out.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max",
                        "limit": limit, "worst": round(value(worst), 3), "worst_draw": f"seed {worst['seed']}",
                        "draws": len(rows), "drawn": "seeds " + ", ".join(str(r["seed"]) for r in rows),
                        "margin": round((limit - value(worst)) / limit, 3)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("runs", type=Path)
    a = ap.parse_args(argv)
    doc = {"schema": "lab.margins/1", "commit": a.commit,
           "image": [f"renode-lab/cargolog:{a.tag}-l{level}" for level in (1, 2)],
           "margins": margins(a.runs), "not_numeric": [name for name in checks.TABLE if name not in NUMERIC]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for row in doc["margins"]:
        print(f"level {row['level']} {row['check']}: {row['quantity']} {row['worst']} of {row['limit']} "
              f"{row['unit']} ({row['worst_draw']}), {row['margin']:.0%} left")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
