#!/usr/bin/env python3
"""How far the reference stays from every limit, over many draws: writes docs/margins.json
and the table in docs/INSTRUCTOR.md.

    python3 tests/margins.py [--seeds 2001 2100] [--jobs 4]
    python3 tests/margins.py --runs ~/lab-runs/gv08mx --tag gv08 --commit 89382773

The second form is the one for an image: it reads the metrics of every reference row a flight of `fly-matrix` left
(l<level>-*/output/batch/reference@s*), against the limits the first form wrote. In the first form the values come from the host twin (the C of the reference on the Python codec), not from Renode; the time to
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


def flown(out: Path, tag: str, commit: str) -> dict:
    """docs/margins.json with every worst value measured again on the images TAG-l1 and TAG-l2."""
    document = json.loads((ROOT / "docs/margins.json").read_text())
    runs = {level: {} for level in (1, 2)}
    for level, by_seed in runs.items():
        for path in out.glob(f"l{level}-*/output/batch/reference@s*/results.json"):
            seed = path.parent.name.removeprefix("reference@s")
            if not seed.isdigit():
                continue  # -again
            run = json.loads(path.read_text())
            if run["verdict"] != "pass" or run["run"]["seed"] != int(seed) or run["run"]["level"] != level:
                raise SystemExit(f"{path}: not a passed run of level {level} at seed {seed}")
            by_seed[int(seed)] = {m["name"]: m for m in run["metrics"]}
        if not by_seed:
            raise SystemExit(f"{out}: no reference row of level {level}")
    for row in document["margins"]:
        metric, by_seed = f"{row['check']}.{row['quantity']}", runs[row["level"]]
        target = f"< {row['limit']:.4g}"
        if any(run[metric]["target"] != target for run in by_seed.values()):
            raise SystemExit(f"{metric}: the limit is not {target} any more; write the file from the twin first")
        worst, seed = max((run[metric]["value"], -seed) for seed, run in by_seed.items())
        row.update(worst=worst, worst_draw=f"seed {-seed}", draws=len(by_seed), margin=round((row["limit"] - worst) / abs(row["limit"]), 4),
                   drawn=f"Renode, seeds {', '.join(map(str, sorted(by_seed)))}; the seeds 2001 to 2100 among them are those where the host twin was worst in 100")
    document.update(commit=commit, image=[f"garavoce:{tag}-l{level}" for level in runs], failed_checks=0)
    return document


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", nargs=2, type=int, default=(2001, 2100))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--runs", type=Path, help="a flight's directory: read the reference rows instead of the twin")
    parser.add_argument("--tag")
    parser.add_argument("--commit")
    args = parser.parse_args()
    if args.runs:
        if not (args.tag and args.commit):
            parser.error("--runs needs --tag and --commit")
        document = flown(args.runs.expanduser(), args.tag, args.commit)
        (ROOT / "docs/margins.json").write_text(json.dumps(document, indent=1) + "\n")
        print(table(document["margins"]))
        return 0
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
