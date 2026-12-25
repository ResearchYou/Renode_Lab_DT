#!/usr/bin/env python3
"""How far the reference stays from every limit, over many draws: writes docs/margins.json
and the table in docs/INSTRUCTOR.md.

    python3 tests/margins.py [--seeds 2001 2100] [--jobs 4]

The values come from the host twin (the C of the reference on the Python codec), not from Renode; the time to
codec_done is the one measured there. The references were written with a look at seeds 1 to 4, 11 to 13,
101 to 103 and 201 to 204; the default seeds are others.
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

IMAGE = "host twin, not an image"      # the contract wants the tag whose runs gave the numbers: none did
NOT_NUMERIC = ["build", "native-tests", "trusted-inputs", "run-completes"]


def share(job: tuple[int, int, int]) -> tuple[dict, dict]:
    """Worst value of every quantity, and failures per check, over seeds first..last."""
    worst: dict[tuple, tuple[float, int]] = {}
    failed: Counter = Counter()
    with tempfile.TemporaryDirectory() as tmp:
        built = twin.build(ROOT / f"reference/firmware-l{job[2]}", Path(tmp))
        for seed in range(job[0], job[1] + 1):
            for finding in twin.verdict(built, seed, Path(tmp), level=job[2]):
                failed[finding.id] += not finding.ok
                for m in finding.margins:
                    key = (job[2], finding.id, m.quantity, m.unit, m.limit)
                    worst[key] = max(worst.get(key, (float("-inf"), 0)), (m.worst, seed))
    return worst, dict(failed)


def table(rows: list[dict]) -> str:
    lines = ["| Level | Check | Quantity | Limit | Worst | Margin |", "|---|---|---|---|---|---|"]
    lines += [f"| {r['level']} | `{r['check']}` | {r['quantity']} | < {r['limit']:.4g} {r['unit']} | {r['worst']:.3g} | {r['margin']:.0%} |" for r in rows]
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", nargs=2, type=int, default=(2001, 2100))
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    first, last = args.seeds
    step = -(-(last - first + 1) // args.jobs)
    worst: dict[tuple, tuple[float, int]] = {}
    failed: Counter = Counter()
    with ProcessPoolExecutor(args.jobs) as pool:
        for part, bad in pool.map(share, [(a, min(a + step - 1, last), level) for level in (1, 2) for a in range(first, last + 1, step)]):
            failed.update(bad)
            for key, value in part.items():
                worst[key] = max(worst.get(key, value), value)
    rows = [{"check": check, "level": level, "quantity": quantity, "unit": unit, "sense": "max", "limit": round(limit, 6),
             "worst": round(value, 4), "worst_draw": f"seed {seed}", "draws": last - first + 1,
             "drawn": f"host twin, seeds {first} to {last}", "margin": round((limit - value) / abs(limit), 4)}
            for (level, check, quantity, unit, limit), (value, seed) in worst.items()]
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--short", "HEAD"], capture_output=True, text=True).stdout.strip()
    document = {"schema": "lab.margins/1", "commit": commit, "image": IMAGE, "failed_checks": sum(failed.values()),
                "margins": rows, "not_numeric": NOT_NUMERIC}
    (ROOT / "docs/margins.json").write_text(json.dumps(document, indent=1) + "\n")
    page = ROOT / "docs/INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(rows)}\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    print(table(rows))
    print("failed checks:", dict(failed))
    return int(any(failed.values()))


if __name__ == "__main__":
    sys.exit(main())
