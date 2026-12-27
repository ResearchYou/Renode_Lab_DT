#!/usr/bin/env python3
"""How far the reference stays from every numeric limit: docs/margins.json and the table in
docs/INSTRUCTOR.md, from the `reference@*` rows of `lab batch --full-output`.

    python3 tests/margins.py --commit SHA --tag tm08 ~/lab-runs/tm08/rows-l1 ~/lab-runs/tm08/rows-l2
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOT_NUMERIC = ["build", "host-tests", "trusted-inputs", "identity", "prom-crc", "raw-one-frame", "fifo-config",
               "run-completes"]
# (check, quantity, key of the worst value in run.margins[check], limit, unit, sense)
ROWS = (
    ("reset-timing", "quiet time after the reset frame", "worst", 2800, "us", "min"),
    ("busy-read", "trigger to raw read", "min_wait_us", 4100, "us", "min"),
    ("busy-read", "trigger period deviation", "max_period_dev_us", 5000, "us", "max"),
    ("line-period", "line period deviation", "worst", 5000, "us", "max"),
    ("line-period", "data lines in 10 s", "lines", 75, "lines", "min"),
    ("line-values", "T against the latch time", "worst", 1500, "us", "max"),
    ("protocol", "longest frame", "worst", 97, "bytes", "max"),
    ("fifo-drain", "interrupt to drain frame", "worst", 5000, "us", "max"),
    ("fifo-overrun", "highest FIFO level", "worst", 12, "samples", "max"),
    ("fifo-samples", "T against the push time", "worst", 1500, "us", "max"),
    ("por-recovery", "brown-out to FAULT POR", "notice_us", 50000, "us", "max"),
    ("por-recovery", "brown-out to the next sample", "resume_us", 100000, "us", "max"),
    ("boot-retry", "boot window end to first data", "worst", 100000, "us", "max"),
)


def reference_rows(dirs: list[Path]) -> list[dict]:
    rows = []
    for top in dirs:
        for path in sorted(Path(top).glob("**/reference@*/output/results.json")):
            doc = json.loads(path.read_text())
            margins = {k: dict(v) for k, v in doc["run"]["margins"].items()}
            for check in doc["checks"]:
                found = re.match(r"(\d+) data lines", check["detail"])
                if check["id"] == "line-period" and found:
                    margins["line-period"]["lines"] = int(found[1])
            rows.append({"level": doc["run"]["level"], "seed": doc["run"]["seed"],
                         "passed": doc["passed"], "margins": margins})
    return rows


def margin_rows(runs: list[dict]) -> list[dict]:
    out = []
    for check, quantity, key, limit, unit, sense in ROWS:
        for level in (1, 2):
            values = [(r["margins"][check][key], r["seed"]) for r in runs
                      if r["level"] == level and key in r["margins"].get(check, {})]
            if not values:
                continue
            worst, seed = (min if sense == "min" else max)(values, key=lambda v: v[0])
            margin = (worst - limit if sense == "min" else limit - worst) / limit
            seeds = sorted({s for _, s in values})
            out.append({"check": check, "level": level, "quantity": quantity, "unit": unit,
                        "sense": sense, "limit": limit, "worst": worst, "worst_draw": f"seed {seed}",
                        "draws": len(values), "drawn": "Renode, seeds " + ", ".join(map(str, seeds))
                        + " (seed 1 twice)", "margin": round(margin, 4)})
    return out


def table(rows: list[dict]) -> str:
    lines = ["| Check | L | Quantity | Limit | Reference worst | Draw | Margin |",
             "|---|---|---|---|---|---|---|"]
    for r in rows:
        sign = "<=" if r["sense"] == "max" else ">="
        note = " (under 25 %)" if r["margin"] < 0.25 else ""
        lines.append(f"| `{r['check']}` | {r['level']} | {r['quantity']} | {sign} {r['limit']} {r['unit']} "
                     f"| {r['worst']} | {r['worst_draw']} | {r['margin']:.1%}{note} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--commit", required=True)
    ap.add_argument("--tag", required=True)
    a = ap.parse_args(argv)
    runs = reference_rows(a.runs)
    if not runs or not all(r["passed"] for r in runs):
        raise SystemExit("no reference rows, or one that did not pass")
    rows = margin_rows(runs)
    doc = {"schema": "lab.margins/1", "commit": a.commit,
           "image": [f"tidemark:{a.tag}-l1", f"tidemark:{a.tag}-l2"], "margins": rows,
           "not_numeric": NOT_NUMERIC}
    (ROOT / "docs" / "margins.json").write_text(json.dumps(doc, indent=1) + "\n")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(rows)}\n<!-- /margins -->"
                    + rest.partition("<!-- /margins -->")[2])
    for r in rows:
        print(f"L{r['level']} {r['check']:13} {r['quantity']:32} {r['worst']:>6} of {r['limit']:<6} "
              f"{r['unit']:7} {r['margin']:.1%}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
