#!/usr/bin/env python3
"""docs/margins.json from the reference rows of a flown matrix.

    margins.py --commit C --tag TAG RUNS

RUNS is a flight's directory: each row's ``output/`` holds stage.log, plan.txt and results.json.
Only rows whose name starts with ``reference`` count; one that did not pass is an error. The numbers
and the limits are the ones the judge compares (stage.evaluate); the processor time is the grader's.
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

gen_plan, judge = flown_margins.gen_plan, flown_margins.judge
CPU = "run-completes: processor seconds of the run s"
QUANTITIES = {
    1: (CPU, "idle: busy share", "deadline: move time us", "pause: before a reversal us"),
    2: (CPU, "idle: busy share", "deadline: move time us", "pause: before a reversal us", "home: fast approach steps/s",
        "home: back-off steps", "home: slow approach steps/s", "home: closed before the answer us",
        "home: steps from the switch", "home: steps between two homes", "path: steps off the line",
        "stop: steps after STOP", "slip: steps after the slip")}
UNITS = ("steps/s", "us", "s", "share")          # the last word of a name; everything else counts steps


def split(name):
    """(check, quantity, unit) of one of the judge's names."""
    check, quantity = name.split(": ", 1)
    words = quantity.split()
    if words[-1] in UNITS:
        return check, " ".join(words[:-1]), words[-1]
    return check, quantity, "steps"


def flown(output):
    """(level, seed, {name: (value, limit, sense)}) of one reference run."""
    doc = json.loads((output / "results.json").read_text(encoding="utf-8"))
    if not doc["passed"]:
        raise SystemExit(f"{output}: this reference row did not pass")
    plan = gen_plan.parse((output / "plan.txt").read_text(encoding="ascii"))
    numbers = {CPU: (doc["run"]["renode_cpu_seconds"], grade.CPU_BUDGET_S[plan.level], "max")}
    flown_margins.stage.evaluate(judge.read_log(output / "stage.log"), plan, numbers)
    return plan.level, doc["run"]["seed"], numbers


def margins(runs):
    found = {1: [], 2: []}
    for log in sorted(Path(runs).rglob("stage.log")):
        if log.parent.parent.name.startswith("reference"):
            level, seed, numbers = flown(log.parent)
            found[level].append((seed, numbers))
    out = []
    for level, rows in found.items():
        if len(rows) < 4:
            raise SystemExit(f"level {level}: {len(rows)} reference rows, at least 4 are asked for")
        names = {name for _, numbers in rows for name in numbers}
        if names != set(QUANTITIES[level]):
            raise SystemExit(f"level {level}: the judge's quantities changed: {sorted(names ^ set(QUANTITIES[level]))}")
        for name in QUANTITIES[level]:
            check, quantity, unit = split(name)
            judged = [(seed, *numbers[name]) for seed, numbers in rows if name in numbers]
            seed, value, limit, sense = min(judged, key=lambda r: flown_margins.room(*r[1:]))
            out.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
                        "limit": round(limit, 3), "worst": round(value, 3), "worst_draw": f"seed {seed}",
                        "draws": len(judged), "drawn": "seeds " + ", ".join(str(r[0]) for r in judged),
                        "margin": round(flown_margins.room(value, limit, sense), 3)})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("runs", type=Path)
    a = ap.parse_args(argv)
    rows = margins(a.runs)
    numeric = {row["check"] for row in rows}
    doc = {"schema": "lab.margins/1", "commit": a.commit,
           "image": [f"renode-lab/slidestage:{a.tag}-l{level}" for level in (1, 2)],
           "margins": rows, "not_numeric": [name for name in checks.TABLE if name not in numeric]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"level {row['level']} {row['check']}: {row['quantity']} {row['worst']} of {row['limit']} "
              f"{row['unit']} ({row['worst_draw']}), {row['margin']:.0%} left")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
