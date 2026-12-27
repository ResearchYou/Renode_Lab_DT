#!/usr/bin/env python3
"""The `lab batch` pack of a level's proof: one tree per firmware and the rows.

    python3 trusted/tools/pack_rows.py LEVEL OUT

Trees: reference (reference/firmware-l<n>), starter and each mutant patch of the level on the
reference (spin, whose loop never sleeps, among them).  Every firmware
flies at seeds 1 and 2; mutants and `starter_anyway` with UV_RUN_ANYWAY=1, so that a red host
suite does not hide the run checks.  `*-graded` rows draw their own seeds, as a participant's do
(above level 1 one seed).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
def mutants(level: int) -> list[str]:
    """The patches of the level; spin has rows of its own."""
    return sorted(p.stem for p in (ROOT / f"trusted/mutations/l{level}").glob("*.patch") if p.stem != "spin")


def main(level: int, out: Path) -> int:
    starter = ROOT / "firmware" if level == 1 else ROOT / f"levels/{level}/firmware"
    reference = ROOT / f"reference/firmware-l{level}"

    def tree(name: str, source: Path) -> Path:
        shutil.copytree(source, out / name)     # the grader takes only the student files of it
        return out / name

    tree("reference", reference)
    tree("starter", starter)
    names = mutants(level)
    for mutant in [*names, *(["spin"] if "spin" not in names else [])]:
        patch = ROOT / f"trusted/mutations/l{level}/{mutant}.patch"
        subprocess.run(["patch", "-s", "-p1", "-i", str(patch)], cwd=tree(mutant, reference), check=True)
    rows = []
    anyway = "UV_RUN_ANYWAY=1"
    for seed in (1, 2):
        one = f"UV_SEED={seed}"
        rows.append((f"reference@s{seed}", "reference", one))
        rows.append((f"starter@s{seed}", "starter", one))
        if level > 1:
            rows.append((f"starter_anyway@s{seed}", "starter", f"{one} {anyway}"))
        rows.append((f"spin@s{seed}", "spin", one))
        rows += [(f"{mutant}@s{seed}", mutant, f"{one} {anyway}") for mutant in names]
    rows.append(("spin-graded", "spin", ""))
    rows.append(("reference-graded", "reference", ""))
    if level == 1:
        rows += [(f"starter_anyway@s{seed}", "starter", f"UV_SEED={seed} {anyway}") for seed in (1, 2)]
    (out / "ROWS.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    print(f"{out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]), Path(sys.argv[2])))
