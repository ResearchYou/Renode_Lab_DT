#!/usr/bin/env python3
"""The `lab batch` pack of the first rows of one TideMark level.

    python3 trusted/tools/pack.py LEVEL OUT
    lab batch --image renode-lab/tidemark:<tag>-l<LEVEL> --rows OUT/ROWS.tsv --pack OUT --out RUNS ...

reference at seeds 1, 2, 3, 977, 4242 and seed 1 again (the pair); the level's starter at
seeds 1, 2, 3; a silent driver (the level 1 starter, whose tm24_run only sleeps) at seed 1;
three wrong drivers (reference plus trusted/mutations/<name>.patch) at seeds 1 and 2.
The silent and the wrong drivers have TM_RUN_ANYWAY=1, so a red host suite still reaches
the run checks; the starter and the reference are graded as a participant is.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
APPLY = ROOT / "trusted" / "tools" / "apply_patch.py"
STARTER = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
SILENT = ROOT / "firmware"
VARIANTS = {1: ("no_id_check", "reset_nowait", "two_frames"),
            2: ("no_retry", "fifo_per_sample", "drain_delayed_6ms")}
REFERENCE_SEEDS = (1, 2, 3, 977, 4242)


def rows(level: int) -> list[tuple[str, str, str]]:
    out = [(f"reference@s{s}", "reference", f"TM_SEED={s}") for s in REFERENCE_SEEDS]
    out.append(("reference@s1-again", "reference", "TM_SEED=1"))
    out += [(f"starter@s{s}", "starter", f"TM_SEED={s}") for s in (1, 2, 3)]
    out.append(("silent@s1", "silent", "TM_SEED=1 TM_RUN_ANYWAY=1"))
    out += [(f"{name}@s{s}", name, f"TM_SEED={s} TM_RUN_ANYWAY=1")
            for name in VARIANTS[level] for s in (1, 2)]
    return out


def write_pack(level: int, out: Path) -> int:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    out.mkdir(parents=True, exist_ok=True)
    reference = ROOT / "reference" / f"firmware-l{level}"
    shutil.copytree(reference, out / "reference")
    shutil.copytree(STARTER[level], out / "starter")
    shutil.copytree(SILENT, out / "silent")
    for name in VARIANTS[level]:
        shutil.copytree(reference, out / name)
        subprocess.run([sys.executable, str(APPLY), str(ROOT / "trusted/mutations" / f"{name}.patch"),
                        str(out / name)], check=True)
    table = rows(level)
    lines = ["# label\ttree\tenvironment", *("\t".join(row) for row in table)]
    (out / "ROWS.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(table)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("level", type=int, choices=(1, 2))
    parser.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    print(f"{write_pack(args.level, args.out)} rows in {args.out / 'ROWS.tsv'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
