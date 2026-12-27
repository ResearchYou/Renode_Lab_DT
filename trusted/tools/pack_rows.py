#!/usr/bin/env python3
"""The `lab batch` pack of a level's proof: one tree per firmware and the rows.

    python3 trusted/tools/pack_rows.py LEVEL OUT

Trees: reference (reference/firmware-l<n>), starter, spin (the reference whose loop never sleeps)
and, at levels 2 and 3, each mutant patch of the list below on the reference.  Every firmware
flies at seeds 1 and 2; mutants and `starter_anyway` with UV_RUN_ANYWAY=1, so that a red host
suite does not hide the run checks.  `*-graded` rows draw their own seeds, as a participant's do
(at level 3 one seed, so reference@s<n> is already a whole evaluation).
"""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MUTANTS = {1: (), 2: ("bad_crc_accepted", "drift_not_corrected", "fault_yellow_steady"),
           3: ("plan_offsets_rotated", "plan_change_mid_green", "preempt_cuts_ped")}
LOOP = {1: "for (;; uv_sleep_until_ms(++now)) {", 2: "for (;; uv_sleep_until_ms(++local)) {",
        3: "for (;; uv_sleep_until_ms(++local)) {"}


def main(level: int, out: Path) -> int:
    starter = ROOT / "firmware" if level == 1 else ROOT / f"levels/{level}/firmware"
    reference = ROOT / f"reference/firmware-l{level}"

    def tree(name: str, source: Path) -> Path:
        shutil.copytree(source, out / name)     # the grader takes only the student files of it
        return out / name

    tree("reference", reference)
    tree("starter", starter)
    spin = tree("spin", reference) / "src/control.c"
    text = spin.read_text()
    assert text.count(LOOP[level]) == 1
    name = "now" if level == 1 else "local"
    spin.write_text(text.replace(LOOP[level], f"for (;; ++{name}) {{\n\t\twhile (uv_now_ms() < {name}) {{\n\t\t}}"))
    for mutant in MUTANTS[level]:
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
        rows += [(f"{mutant}@s{seed}", mutant, f"{one} {anyway}") for mutant in MUTANTS[level]]
    rows.append(("spin-graded", "spin", ""))
    if level < 3:
        rows.append(("reference-graded", "reference", ""))
    if level == 1:
        rows = [r for r in rows if not r[0].startswith("starter")]
    (out / "ROWS.tsv").write_text("".join("\t".join(r) + "\n" for r in rows))
    print(f"{out}: {len(rows)} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(int(sys.argv[1]), Path(sys.argv[2])))
