#!/usr/bin/env python3
"""docs/margins.json from the reference rows of a flown matrix.

    margins.py --commit C --tag TAG RUNS

RUNS is a flight's directory: each row's ``output/`` holds rail.log, plan.txt and results.json.
Only rows whose name starts with ``reference`` count; one that did not pass is an error. The
quantities, limits and senses are those ``yard.evaluate`` judges (trusted/tools/flown_margins.py);
the processor time comes from results.json. The two ends of a window are divided by its width.
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "trusted/tools"))
import checks  # noqa: E402
import flown_margins  # noqa: E402
import grade  # noqa: E402

NAME = re.compile(r"(\w+): (.*?) us(?:, (first|last))?")


def flown(output):
    doc = json.loads((output / "results.json").read_text(encoding="utf-8"))
    if not doc["passed"]:
        raise SystemExit(f"{output}: this reference row did not pass")
    return doc["run"]["seed"], doc["run"]["renode_cpu_seconds"]


def reference_runs(runs):
    """{level: [output directory]} of the rows named reference*."""
    found = {1: [], 2: []}
    for log in sorted(Path(runs).rglob("rail.log")):
        out = log.parent
        if out.parent.name.startswith("reference"):
            plan = flown_margins.gen_plan.parse((out / "plan.txt").read_text(encoding="ascii"))
            found[plan.level].append(out)
    return found


def margins(runs):
    rows = []
    for level, outs in reference_runs(runs).items():
        if len(outs) < 4:
            raise SystemExit(f"level {level}: {len(outs)} reference rows, at least 4 are asked for")
        facts = {out: flown(out) for out in outs}
        common = {"draws": len(outs), "drawn": "seeds " + ", ".join(str(seed) for seed, _ in facts.values())}
        seed, cpu = max(facts.values(), key=lambda f: f[1])
        budget = grade.CPU_BUDGET_S[level]
        rows.append({"check": "run-completes", "level": level, "quantity": "processor seconds of the run",
                     "unit": "s", "sense": "max", "limit": budget, "worst": cpu, "worst_draw": f"seed {seed}",
                     **common, "margin": round((budget - cpu) / budget, 3)})
        count, void, table = flown_margins.margins(level, outs)
        if void or count != len(outs):
            raise SystemExit(f"level {level}: {count} of {len(outs)} reference runs judged")
        for name, (least, most, limit, sense, _, where) in table.items():
            check, quantity, end = NAME.fullmatch(name).groups()
            worst = most if sense == "max" else least
            room = limit - worst if sense == "max" else worst - limit
            row = {"check": "run-completes" if check == "run" else check, "level": level, "quantity": quantity,
                   "unit": "us", "sense": sense, "limit": limit, "worst": worst,
                   "worst_draw": f"seed {facts[where][0]}", **common}
            width = limit
            if end:
                stem = name.rsplit(", ", 1)[0]
                width = row["scale"] = table[f"{stem}, last"][2] - table[f"{stem}, first"][2]
            rows.append({**row, "margin": round(room / width, 3)})
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--commit", required=True)
    ap.add_argument("--tag", required=True)
    ap.add_argument("runs", type=Path)
    a = ap.parse_args(argv)
    rows = margins(a.runs)
    numeric = {row["check"] for row in rows}
    doc = {"schema": "lab.margins/1", "commit": a.commit,
           "image": [f"renode-lab/raillock:{a.tag}-l{level}" for level in (1, 2)],
           "margins": rows, "not_numeric": [name for name in checks.TABLE if name not in numeric]}
    (ROOT / "docs/margins.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    for row in rows:
        print(f"level {row['level']} {row['check']}: {row['quantity']} {row['worst']} of {row['limit']} "
              f"{row['unit']} ({row['worst_draw']}), {row['margin']:.0%} left")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
