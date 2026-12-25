#!/usr/bin/env python3
"""The rows of a pack that no run on disk has answered for this build yet.

    python3 factory/bin/missing_rows.py gridsync:gs03-l1 PACK/ROWS.tsv > PACK/todo.tsv
    lab batch --image renode-lab/gridsync:gs03-l1 --pack PACK --rows PACK/todo.tsv ...

Runs count as they do in item (l) of the gate: by the digest of the newest build of the tag, void and stopped
rows not at all. A row is dropped when its label has a verdict, or when its name has verdicts at as many
settings as the pack asks for; the second is wrong for an attack judged at seeds EXPECTED does not fix, so
give that one a pack of its own. A batch that is still waiting is not on disk: ask its owner first.

    python3 factory/bin/missing_rows.py --exact halo:hc23-l1 PACK/ROWS-p8750.tsv

With --exact only the first rule holds: a row is dropped when its own label has a verdict. Use it for every
ROWS file that holds a part of a matrix (one phase, one seed, the pair's second row): the count per name is
taken from the file given, so the other phase's verdicts would empty it (HALO hc23, 25 December: 0 of 47).
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import lab_runs
from labkit import matrix


def missing(rows: list[str], outcomes: dict[str, dict[str, matrix.Outcome]], exact: bool = False) -> list[str]:
    """The lines of ROWS.tsv, in their order, that still need a run."""
    split = [(line, *line.split("\t")[0].partition("@")[::2]) for line in rows if line.strip() and not line.startswith("#")]
    judged = {name: {s for s, o in runs.items() if not o.unjudged} for name, runs in outcomes.items()}
    room = Counter(name for _, name, _ in split)
    for name in room:
        room[name] -= 0 if exact else len(judged.get(name, ()))
    kept = []
    for line, name, setting in split:
        if setting not in judged.get(name, ()) and room[name] > 0:
            room[name] -= 1
            kept.append(line)
    return kept


def main(argv: list[str], runs_root: Path = lab_runs.RUNS_ROOT) -> int:
    exact = "--exact" in argv
    argv = [a for a in argv if a != "--exact"]
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    image, rows = argv[0], Path(argv[1]).read_text(encoding="utf-8").splitlines()
    facts, _, outcomes = lab_runs.image_facts(runs_root, image, lab_runs.load_metrics(runs_root), lab_runs.load_builds(runs_root))
    if not facts["digest"]:
        print(f"missing_rows: no build and no run of {image} is on disk", file=sys.stderr)
        return 2
    kept = missing(rows, outcomes, exact)
    print("# label\ttree\tenvironment", *kept, sep="\n")
    print(f"missing_rows: {len(kept)} of {sum(bool(r.strip()) and not r.startswith('#') for r in rows)} rows need a run on "
          f"{image} {facts['digest'][7:19]}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
