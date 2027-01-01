#!/usr/bin/env python3
"""Has an accepted design a step in its slice costs that labkit could take for a late loop?

    slice_steps.py DIR [DIR ...]      directories above results.json files (labkit 1.12.0 or newer)

labkit.completion.turned_dear blames the firmware for a budget stop when from some slice on every slice cost more
than LATE_FACTOR times the dearest one before it. A right firmware whose plan has such a step of its own would be
blamed on a slow machine. For every run that passed, this prints the largest step: the cheapest later slice over the
dearest earlier one, for every place where the later ones are at least half of the run's cost. Exit 1 when one is
over half of LATE_FACTOR. It also prints the largest busy share a slice of an accepted run had: `awake` of
labkit.completion.judge (0.5 unless the scenario says more) has to lie above it.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
from labkit.completion import LATE_FACTOR  # noqa: E402


def largest_step(slices: list[float], open_cpu: float) -> float:
    total, best = sum(slices) + open_cpu, 0.0
    for count in range(1, len(slices) + 1):
        dearest = max(slices[1:count] if count >= 3 else slices[:count])
        after = slices[count:] or [open_cpu]
        if dearest > 0 and sum(slices[count:]) + open_cpu >= 0.5 * total:
            best = max(best, min(after) / dearest)
    return best


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__, file=sys.stderr)
        return 2
    found, awake = [], (0.0, "no run has busy shares")
    for folder in argv:
        for path in sorted(Path(folder).rglob("results.json")):
            run = json.loads(path.read_text(encoding="utf-8")).get("run", {})
            slices, open_cpu = run.get("renode_slice_cpu"), run.get("renode_open_cpu")
            if slices and open_cpu is not None and not run.get("ended_early_by"):
                found.append((largest_step(slices, open_cpu), str(path.parent)))
                for machine, row in (run.get("renode_slice_busy") or {}).items():
                    awake = max(awake, (max(row, default=0.0), f"{machine} in {path.parent}"))
    if not found:
        print("no finished run with slice costs: they are kept since labkit 1.11.0")
        return 2
    found.sort(reverse=True)
    for step, name in found[:5]:
        print(f"{step:5.2f}  {name}")
    print(f"{len(found)} finished runs, largest step {found[0][0]:.2f}, the kit blames from {LATE_FACTOR:g} on")
    print(f"largest busy share of a slice {awake[0]:.3f}, {awake[1]}")
    return int(found[0][0] > LATE_FACTOR / 2)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
