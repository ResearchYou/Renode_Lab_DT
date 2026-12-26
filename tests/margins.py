#!/usr/bin/env python3
"""How far the reference stays from every limit, over many draws: writes docs/margins.json
and the table in docs/INSTRUCTOR.md.

    python tests/margins.py [--seeds 2001 2200] [--jobs 4]
    python tests/margins.py --runs RUN_DIR [RUN_DIR ...]

Without --runs the values come from the host twin (the C of the reference on the Python model), not from
Renode. With --runs they come from the reference runs' results.json under each directory (reference@*/).
The reference was designed on seeds 1 to 60, and its level 2 gains corrected after a look at 1001 to 1200;
the default twin seeds are others.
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
RENODE_COMMIT = "981b720"
RENODE_IMAGE = ["gridsync:gs07-l1", "gridsync:gs07-l2"]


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
        mine = [r for r in rows if (r["check"], r["quantity"]) == key]
        any_ = mine[0]
        sign = "<" if any_["sense"] == "max" else ">"
        unit = "" if any_["unit"] == "1" else f" {any_['unit']}"
        cells = []
        for level in (1, 2):
            values = [r["worst"] for r in mine if r["level"] == level]
            if not values:
                cells.append("")
            else:
                cells.append(f"{(max(values) if any_['sense'] == 'max' else min(values)):g}")
        lines.append(f"| `{key[0]}` | {key[1]} | {sign} {any_['limit']:g}{unit} | {cells[0]} | {cells[1]} |"
                     f" {min(r['margin'] for r in mine):.0%} |")
    return "\n".join(lines)


TWIN_BASES = ((61001, 62000), (68001, 69000))


def twin_request_rate() -> tuple[int, int, int]:
    """Worst level 1 request-rate count over TWIN_BASES, its seed and the failed-check count."""
    with ProcessPoolExecutor(max_workers=2) as pool:
        parts = list(pool.map(share, [(1, a, b) for a, b in TWIN_BASES]))
    key = ("request-rate", "most Delay_Req in a second", "1", "max", 12)
    worst, failed = None, 0
    for (found, bad), (first, last) in zip(parts, TWIN_BASES):
        failed += sum(bad.values())
        value, seed = found[key]
        if worst is None or value > worst[0] or (value == worst[0] and seed < worst[1]):
            worst = (value, seed)
    return int(worst[0]), int(worst[1]), failed


def twin_row(template_rows: list[dict]) -> dict:
    """The level 1 request-rate row measured on the host twin beside its image row."""
    base = next(row for row in template_rows
                if row["check"] == "request-rate" and row["level"] == 1
                and row["quantity"] == "most Delay_Req in a second")
    worst, seed, failed = twin_request_rate()
    if failed:
        raise ValueError(f"the twin failed {failed} checks on the reference over {TWIN_BASES}")
    draws = sum(last - first + 1 for first, last in TWIN_BASES)
    limit = base["limit"]
    return {**base, "worst": round(worst, 3), "worst_draw": f"seed {seed}", "draws": draws,
            "drawn": f"twin, reference/firmware-l1 seeds {', '.join(f'{a} to {b}' for a, b in TWIN_BASES)} ({draws} draws)",
            "margin": round((limit - worst) / abs(limit), 4)}


def read_renode_runs(dirs: list[Path], template_rows: list[dict]) -> list[dict]:
    """Read every reference@*/results.json under dirs; a failed, void or incomplete run is an error."""
    paths = sorted({path for folder in dirs for path in Path(folder).rglob("reference@*/results.json")})
    if not paths:
        raise ValueError(f"no reference@*/results.json under {', '.join(map(str, dirs))}")
    runs = []
    for path in paths:
        label = path.parent.name
        try:
            doc = json.loads(path.read_text())
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"{label} ({path}): unreadable results.json: {exc}") from exc
        if doc.get("void"):
            raise ValueError(f"{label} ({path}): void run")
        if doc.get("verdict") != "pass" or doc.get("passed") is not True:
            raise ValueError(f"{label} ({path}): did not pass (verdict {doc.get('verdict')!r})")
        run = doc.get("run") or {}
        if not isinstance(run.get("seed"), int) or not isinstance(run.get("level"), int):
            raise ValueError(f"{label} ({path}): run has no seed or level")
        level, seed = run["level"], run["seed"]
        metrics = {}
        for metric in doc.get("metrics") or []:
            if "name" in metric:
                metrics[metric["name"]] = metric.get("value")
        needed = [row for row in template_rows if row["level"] == level]
        if not needed:
            raise ValueError(f"{label} ({path}): no margin row is defined for level {level}")
        for row in needed:
            name = f"{row['check']}.{row['quantity']}"
            value = metrics.get(name)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                raise ValueError(f"{label} ({path}): lacks the number for {name}")
        runs.append({"label": label, "path": path, "level": level, "seed": seed, "values": metrics})
    return runs


def rows_from_runs(runs: list[dict], template_rows: list[dict]) -> list[dict]:
    """Worst value of every template row over the runs, taking the level from each run."""
    ordered = sorted(runs, key=lambda run: (run["level"], run["seed"], run["label"], str(run["path"])))
    levels = sorted({row["level"] for row in template_rows})
    for level in levels:
        if not any(run["level"] == level for run in ordered):
            raise ValueError(f"no Renode run read for level {level}")
    by_level = {level: [run for run in ordered if run["level"] == level] for level in levels}
    rows = []
    for template in template_rows:
        level, sense = template["level"], template["sense"]
        name = f"{template['check']}.{template['quantity']}"
        candidates = by_level[level]
        worst_run = candidates[0]
        worst = worst_run["values"][name]
        for run in candidates[1:]:
            value = run["values"][name]
            if (sense == "max" and value > worst) or (sense == "min" and value < worst):
                worst_run, worst = run, value
        room = ((template["limit"] - worst) if sense == "max" else (worst - template["limit"])) / abs(template["limit"])
        seeds = [run["seed"] for run in candidates]
        rows.append({"check": template["check"], "level": level, "quantity": template["quantity"],
                     "unit": template["unit"], "sense": sense, "limit": template["limit"],
                     "worst": round(worst, 3), "worst_draw": f"seed {worst_run['seed']}",
                     "draws": len(candidates),
                     "drawn": f"Renode, seeds {', '.join(map(str, seeds))}",
                     "margin": round(room, 4)})
    return rows


def renode_rows(rows: list[dict]) -> list[dict]:
    """The rows measured in Renode: the template without the twin row a previous --runs added."""
    return [row for row in rows if not str(row.get("drawn", "")).startswith("twin")]


def emit(rows: list[dict], failures: dict, document: dict) -> None:
    """Write docs/margins.json and the table in docs/INSTRUCTOR.md."""
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "margins.json").write_text(json.dumps(document, indent=1) + "\n")
    page = ROOT / "docs" / "INSTRUCTOR.md"
    head, _, rest = page.read_text().partition("<!-- margins -->\n")
    page.write_text(f"{head}<!-- margins -->\n{table(rows)}\n<!-- /margins -->" + rest.partition("<!-- /margins -->")[2])
    for row in rows:
        print(f"L{row['level']} {row['check']:17} {row['quantity']:34} {row['worst']:>10} of {row['limit']:<8}"
              f" {row['unit']:4} margin {row['margin']:.0%} ({row['worst_draw']})")
    print("failed checks:", failures)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", nargs=2, type=int, default=(2001, 2200))
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--runs", nargs="+", type=Path)
    parser.add_argument("--no-twin", action="store_true", help="with --runs, leave out the twin row")
    args = parser.parse_args()
    if args.runs:
        template = json.loads((ROOT / "docs" / "margins.json").read_text())
        measured = renode_rows(template["margins"])
        try:
            runs = read_renode_runs(args.runs, measured)
            rows = rows_from_runs(runs, measured)
            if not args.no_twin:
                twin = twin_row(measured)
                at = next(i for i, row in enumerate(rows)
                          if (row["check"], row["level"], row["quantity"]) ==
                          (twin["check"], twin["level"], twin["quantity"]))
                rows.insert(at + 1, twin)
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        failures = {str(level): 0 for level in sorted({run["level"] for run in runs})}
        document = {"schema": "lab.margins/1", "commit": RENODE_COMMIT, "image": RENODE_IMAGE,
                    "failed_checks": failures, "margins": rows,
                    "not_numeric": template.get("not_numeric", NOT_NUMERIC)}
        emit(rows, failures, document)
        return 0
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
    emit(rows, failures, document)
    return int(any(failures.values()))


if __name__ == "__main__":
    sys.exit(main())
