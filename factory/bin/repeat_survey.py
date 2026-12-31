#!/usr/bin/env python3
"""Does a seed repeat a run? Compares the evidence of every run flown more than once on one image.

    python -B factory/bin/repeat_survey.py [--runs ~/lab-runs] [--label reference] > factory/results/REPEAT.md

Two rows belong together when the image digest, the tree and the seed in the label are the same
(`reference@s1` and `reference@s1-again`, also from two batches). Files that hold the wall clock, a path or
a random word of the grader are left out (SKIP); everything else has to be byte for byte the same.
Reads only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from pathlib import Path
from typing import Any

# Renode's own log, reports, the build, host suites, tables, console copies: none is evidence of the emulated run.
SKIP = re.compile(r"^log\.txt$|^meter\.txt$|^trusted-inputs\.txt$|renode|results\.json|report\.html|metrics|build|\.elf$|\.resc$|"
                  r"flash\.|console|stdout|run\.log|summary|table|\.svg$|\.png$|client|native|suite|host")
LARGEST = 60_000_000


def batches(runs: Path) -> Iterator[tuple[dict[str, Any], Path]]:
    for pattern in ("*/*/metrics.json", "*/*/p*/metrics.json", "*/*/*/p*/metrics.json"):
        for path in sorted(runs.glob(pattern)):
            rows = path.parent / "output/batch"
            if rows.is_dir():
                try:
                    yield json.loads(path.read_text()), rows
                except ValueError:
                    continue


def evidence(row: Path) -> dict[str, str]:
    return {path.relative_to(row).as_posix(): hashlib.md5(path.read_bytes()).hexdigest() for path in sorted(row.rglob("*"))
            if path.is_file() and not SKIP.search(path.name) and path.stat().st_size < LARGEST}


def survey(runs: Path, label: str = "reference") -> dict[str, dict[str, Any]]:
    """image tag -> {pairs, files, differ: [label...], names: Counter of the files that differ}"""
    groups: dict[tuple[str, str, str], list[Path]] = defaultdict(list)
    for metrics, rows in batches(runs):
        image = str(metrics.get("image", "")).rpartition("/")[2]
        for row in rows.iterdir():
            if row.is_dir() and row.name.startswith(f"{label}@"):
                groups[image, str(metrics.get("image_id") or image), re.sub(r"-again$", "", row.name)].append(row)
    found: dict[str, dict[str, Any]] = {}
    for (image, _, name), rows_ in sorted(groups.items()):
        if len(rows_) < 2:
            continue
        first, *others = (evidence(row) for row in rows_)
        for other in others:
            common = first.keys() & other.keys()
            if not common:
                continue
            entry = found.setdefault(image, {"pairs": 0, "files": 0, "differ": [], "names": Counter()})
            entry["pairs"] += 1
            entry["files"] += len(common)
            bad = {key.rpartition("/")[2] for key in common if first[key] != other[key]}
            if bad:
                entry["differ"].append(name)
                entry["names"].update(bad)
    return found


def table(found: dict[str, dict[str, Any]]) -> str:
    scenarios: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for image, entry in found.items():
        scenarios[image.partition(":")[0]].append({"image": image, **entry})
    lines = ["| Image name | Images | Pairs of runs | Files compared | Pairs that differ | Which |", "|---|---:|---:|---:|---:|---|"]
    for name, entries in sorted(scenarios.items()):
        which = "; ".join(f"`{e['image'].partition(':')[2]}`: {', '.join(e['differ'])} ({', '.join(sorted(e['names']))})" for e in entries if e["differ"])
        lines.append(f"| {name} | {len(entries)} | {sum(e['pairs'] for e in entries)} | {sum(e['files'] for e in entries)} | "
                     f"{sum(len(e['differ']) for e in entries)} | {which} |")
    lines.append(f"| all | {len(found)} | {sum(e['pairs'] for e in found.values())} | {sum(e['files'] for e in found.values())} | "
                 f"{sum(len(e['differ']) for e in found.values())} | |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=Path, default=Path.home() / "lab-runs")
    parser.add_argument("--label", default="reference")
    args = parser.parse_args(argv)
    print("# Does a seed repeat a run?\n")
    print("Written by [repeat_survey.py](../bin/repeat_survey.py) from every run flown more than once on one image: the same digest,\n"
          f"the same tree (`{args.label}`), the same seed. All evidence files of the emulated run are compared byte for byte; Renode's own log,\n"
          "reports and files with wall-clock times are not evidence and are left out.\n")
    print(table(survey(args.runs, args.label)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
