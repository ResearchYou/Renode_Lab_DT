#!/usr/bin/env python3
"""How far two readings of the same stuck points agree, from ``agreement.csv``.

    python3 factory/results/feedback/agreement.py          # one block per sample
    python3 factory/results/feedback/agreement.py --json

``agreement.csv`` is the record: both codes of every point that was read twice, as they were given.
How each sample was drawn, and why ``self_80`` says nothing, is in ``CODEBOOK.md``.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import mine_feedback as mf

AGREEMENT_FILE = Path(__file__).resolve().parent / "agreement.csv"
SEED = 20270101
DRAWS = 10_000
Pairs = list[tuple[str, str]]


def load(path: Path) -> dict[str, Pairs]:
    samples: dict[str, Pairs] = defaultdict(list)
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            pair = (row["first_reader_code"], row["second_reader_code"])
            unknown = [code for code in pair if code not in mf.CATEGORIES]
            if unknown:
                raise ValueError(f"unknown code {unknown[0]!r} in {row['session']}#{row['index']}")
            samples[row["sample"]].append(pair)
    return samples


def kappa(pairs: Pairs) -> float:
    """Cohen's kappa; 1 when both readers used one and the same code throughout."""
    n = len(pairs)
    first, second = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    by_chance = sum(first[code] * second[code] for code in first) / (n * n)
    equal = sum(a == b for a, b in pairs) / n
    return 1.0 if by_chance == 1 else (equal - by_chance) / (1 - by_chance)


def measure(pairs: Pairs, draws: int = DRAWS) -> dict[str, Any]:
    """Share of equal codes, kappa and its 95 % bootstrap interval over the points."""
    rng = random.Random(SEED)
    values = sorted(kappa([rng.choice(pairs) for _ in pairs]) for _ in range(draws))
    return {
        "points": len(pairs),
        "equal": sum(a == b for a, b in pairs),
        "kappa": round(kappa(pairs), 3),
        "interval": [round(values[int(0.025 * draws)], 3), round(values[int(0.975 * draws) - 1], 3)],
        "different": [[a, b, n] for (a, b), n in Counter(p for p in pairs if p[0] != p[1]).most_common()],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = {name: measure(pairs) for name, pairs in load(AGREEMENT_FILE).items()}
    if args.json:
        print(json.dumps(result, indent=2))
        return 0
    for name, m in result.items():
        print(f"{name}: {m['equal']} of {m['points']} equal, kappa {m['kappa']} ({m['interval'][0]} to {m['interval'][1]})")
        print("  " + ("; ".join(f"{a} -> {b} {n}" for a, b, n in m["different"]) or "no difference"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
