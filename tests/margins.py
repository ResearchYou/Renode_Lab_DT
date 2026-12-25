#!/usr/bin/env python3
"""How far the reference stays from every limit, over many draws: writes docs/margins.json
and the table in docs/INSTRUCTOR.md.

    python tests/margins.py [--seeds 2001 2200] [--jobs 4]

The values come from the host twin (the C of the reference on the Python model), not from Renode. The
reference was designed on seeds 1 to 60, and its level 2 gains corrected after a look at 1001 to 1200; the
default seeds are others.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "host_twin"))
import host_twin as twin  # noqa: E402

NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes"]


def share(job: tuple[int, int, int]) -> tuple[dict, dict]:
    """Worst value of every quantity, and failures per check, over seeds first..last."""
    level, first, last = job
    worst: dict[tuple, tuple[float, int]] = {}
    failed: Counter = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        built = twin.build(ROOT / "reference" / f"firmware-l{level}", level, Path(tmp))
        for seed in range(first, last + 1):
            for finding in twin.checks.judge(twin.run(built, level, seed, Path(tmp))):
                failed[finding.id] += not finding.ok
                for m in finding.margins:
                    key = (finding.id, m.quantity, m.unit, m.sense, m.limit)
                    old = worst.get(key)
                    if old is None or (m.worst > old[0] if m.sense == "max" else m.worst < old[0]):
                        worst[key] = (m.worst, seed)
    return worst, dict(failed)


def table(rows: list[dict]) -> str:
    lines = ["| Check | Quantity | Limit | Worst, level 1 | Worst, level 2 | Smallest margin |", "|---|---|---|---|---|---|"]
    for key in dict.fromkeys((r["check"], r["quantity"]) for r in rows):
        mine = {r["level"]: r for r in rows if (r["check"], r["quantity"]) == key}
        any_ = next(iter(mine.values()))
        sign = "<" if any_["sense"] == "max" else ">"
        unit = "" if any_["unit"] == "1" else f" {any_['unit']}"
        cells = [f"{mine[n]['worst']:g}" if n in mine else "" for n in (1, 2)]
        lines.append(f"| `{key[0]}` | {key[1]} | {sign} {any_['limit']:g}{unit} | {cells[0]} | {cells[1]} |"
                     f" {min(r['margin'] for r in mine.values()):.0%} |")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    first, last = args.seeds
    count = last - first + 1
    step = -(-count // args.jobs)
    rows, failures = [], {}
    with ProcessPoolExecutor(args.jobs) as pool:
        for level in (1, 2):
            jobs = [(level, a, min(a + step - 1, last)) for a in range(first, last + 1, step)]
            worst: dict[tuple, tuple[float, int]] = {}
            failed: Counter = Counter()
            for part, bad in pool.map(share, jobs):
                failed.update(bad)
                for key, value in part.items():
                    old = worst.get(key)
                    if old is None or (value[0] > old[0] if key[3] == "max" else value[0] < old[0]):
                        worst[key] = value
            failures[str(level)] = sum(failed.values())
            for (check, quantity, unit, sense, limit), (value, seed) in worst.items():
                room = (limit - value if sense == "max" else value - limit) / abs(limit)
                rows.append({"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": sense,
                             "limit": round(limit, 6), "worst": round(value, 3), "worst_draw": f"seed {seed}",
                             "draws": count, "drawn": f"host twin, seeds {first} to {last}, three nodes each",
                             "margin": round(room, 4)})
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"],
                            capture_output=True, text=True).stdout.strip()
    document = {"schema": "lab.margins/1", "commit": commit, "image": "host twin of gridsync:gs04-l1 and gs04-l2",
                "failed_checks": failures, "margins": rows, "not_numeric": NOT_NUMERIC}
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "margins.json").write_text(json.dumps(document, indent=1) + "\n")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(rows)}\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    for row in rows:
        print(f"L{row['level']} {row['check']:17} {row['quantity']:34} {row['worst']:>10} of {row['limit']:<8}"
              f" {row['unit']:4} margin {row['margin']:.0%} ({row['worst_draw']})")
    print("failed checks:", failures)
    return int(any(failures.values()))


if __name__ == "__main__":
    sys.exit(main())
