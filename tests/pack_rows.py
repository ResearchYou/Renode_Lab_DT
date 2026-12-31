#!/usr/bin/env python3
"""The packs `lab batch` flies on a level's image (mt06, D5).

    PYTHONPATH=trusted python3 -B tests/pack_rows.py --level 1 --part matrix --out PACK
    python3 -B tests/pack_rows.py --level 1 --part named --names NAME [NAME ...] --out PACK

matrix: the reference, every wrong patch of the level (never_sleeps as @a/@b) and every accepted
alternative, at seeds 1 and 2 with SC_SEED and SC_RUN_ANYWAY=1.  The patches are on the
reference's src/; labkit.matrix.prepare wants a whole firmware tree with the patch path at its
root, so the patch headers are staged with src/ and the reference is a firmware tree carrying
the reference's two files.  b2: never_sleeps@a/@b and reference@1/@2 (level 2, item 5).
named: only the patches named with --names, at seeds 1 and 2 (mt08 D3).
margins: the reference at seeds 1..20 and seed 1 again under the kit's labels
reference@s<seed> and reference@s1-again (mt08 D4).
k19: the mt09 proof rows on the labkit 1.9.0 image: the reference at seeds 1..4, the starter as
shipped and after its red host suite (SC_RUN_ANYWAY), jump_to_nowhere, poll_yield, never_sleeps
(spin), commutation_polled_1ms and every accepted alternative at seed 1 (the two 200 us level 2
designs also at seed 2, for the budget).
record: everything an image of record flies, in one pack: the matrix, the reference at seeds 1..20
and seed 1 again, the starter as shipped and flown after its red host suite (mt10).
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KIT = Path(os.environ.get("LABKIT_DIR", Path.home() / "Renode_Lab_DT-factory/factory/kit"))
GIVEN = {1: ROOT / "firmware", 2: ROOT / "levels/2/firmware"}
ON_A_LIMIT = {"limit_every_10ms_same_step", "bang_bang_law", "limit_on_the_line"}
ALT_TREES = {1: ("speed_from_count_10ms", "feed_forward_law", "commutation_in_thread"),
             2: ("speed_from_count_10ms", "feed_forward_law", "commutation_in_thread",
                 "stall_by_current_and_speed", "limit_off_until_look", "limit_every_200us")}


def stage_tree(dest: Path, level: int, student_dir: Path | None = None) -> None:
    shutil.copytree(GIVEN[level], dest, ignore=shutil.ignore_patterns("tests", "__pycache__"))
    src = student_dir or (ROOT / f"reference/firmware-l{level}/src")
    for f in src.glob("*.c"):
        shutil.copyfile(f, dest / "src" / f.name)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    ap.add_argument("--part", required=True,
                    choices=("matrix", "b2", "proof", "graded", "named", "margins", "k19", "record"))
    ap.add_argument("--names", nargs="+", default=[])
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    if a.part == "named" and not a.names:
        raise SystemExit("--part named needs --names NAME [NAME ...]")
    pack = a.out.resolve()
    build = pack.parent / (pack.name + "-stage")
    if build.exists():
        raise SystemExit(f"{build} exists: use a fresh --out")
    build.mkdir(parents=True)
    if a.part == "k19":
        pack.mkdir(parents=True)
        ref = pack / "reference"
        stage_tree(ref, a.level)
        shutil.copytree(GIVEN[a.level], pack / "starter",
                        ignore=shutil.ignore_patterns("tests", "__pycache__"))
        rows = [f"reference@s{seed}\treference\tSC_SEED={seed}" for seed in range(1, 5)]
        rows.append("starter\tstarter\t")
        rows.append("starter-anyway\tstarter\tSC_SEED=1 SC_RUN_ANYWAY=1")
        rows.append("starter-nolimit\tstarter\tSC_SEED=1 SC_RUN_ANYWAY=1 SC_BUSY_LIMIT=0")
        patch_env = "SC_SEED=1"
        for name in ("jump_to_nowhere", "poll_yield", "never_sleeps", "commutation_polled_1ms"):
            d = pack / name
            stage_tree(d, a.level)
            subprocess.run(["git", "apply",
                            str(ROOT / f"trusted/mutations/l{a.level}/{name}.patch")],
                           cwd=d / "src", check=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                                "GIT_CEILING_DIRECTORIES": str(d)})
            rows.append(f"{name}\t{name}\t{patch_env}")
        for name in ALT_TREES[a.level]:
            d = pack / name
            stage_tree(d, a.level, ROOT / f"reference/alternatives-l{a.level}/{name}")
            rows.append(f"{name}@s1\t{name}\tSC_SEED=1")
            if a.level == 2 and name in ("limit_off_until_look", "limit_every_200us"):
                rows.append(f"{name}@s2\t{name}\tSC_SEED=2")
        (pack / "ROWS.tsv").write_text("# label\ttree\tenvironment\n" + "\n".join(rows) + "\n")
        print(f"{len(rows)} rows in {pack}")
        return 0
    if a.part in ("proof", "graded", "margins"):
        pack.mkdir(parents=True)
        ref = pack / "ref"
        stage_tree(ref, a.level)
        rows = []
        if a.part == "proof":
            for seed in range(1, 21):
                rows.append(f"l{a.level}s{seed}-reference\tref\tSC_SEED={seed}")
            rows.append(f"l{a.level}s1-again\tref\tSC_SEED=1")
        elif a.part == "margins":
            for seed in range(1, 21):
                rows.append(f"reference@s{seed}\tref\tSC_SEED={seed}")
            rows.append("reference@s1-again\tref\tSC_SEED=1")
        else:
            never = pack / "never_sleeps"
            stage_tree(never, a.level)
            subprocess.run(["git", "apply",
                            str(ROOT / f"trusted/mutations/l{a.level}/never_sleeps.patch")],
                           cwd=never / "src", check=True,
                           env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                                "GIT_CEILING_DIRECTORIES": str(never)})
            starter = pack / "starter"
            shutil.copytree(GIVEN[a.level], starter,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
            for label in ("a", "b", "c", "d"):
                rows.append(f"starter@{label}\tstarter\t")
            for label in ("a", "b"):
                rows.append(f"reference@{label}\tref\t")
            for label in ("a", "b"):
                rows.append(f"never_sleeps@{label}\tnever_sleeps\t")
        (pack / "ROWS.tsv").write_text("# label\ttree\tenvironment\n" + "\n".join(rows) + "\n")
        print(f"{len(rows)} rows in {pack}")
        return 0
    ref = build / "ref"
    stage_tree(ref, a.level)
    patches = build / "patches"
    patches.mkdir()
    names = []
    if a.part in ("matrix", "named", "record"):
        wanted = set(a.names)
        found = set()
        for p in sorted((ROOT / f"trusted/mutations/l{a.level}").glob("*.patch")):
            if p.stem in ON_A_LIMIT:
                continue
            if a.part == "named" and p.stem not in wanted:
                continue
            found.add(p.stem)
            text = p.read_text()
            text = re.sub(r"^--- a/(?!/?src/)", "--- a/src/", text, flags=re.M)
            text = re.sub(r"^\+\+\+ b/(?!/?src/)", "+++ b/src/", text, flags=re.M)
            (patches / p.name).write_text(text)
            names.append(p.stem)
        if a.part == "named" and found != wanted:
            raise SystemExit(f"no such patches at level {a.level}: {', '.join(sorted(wanted - found))}")
        trees = []
        if a.part in ("matrix", "record"):
            for name in ALT_TREES[a.level]:
                d = build / f"alt-{name}"
                stage_tree(d, a.level, ROOT / f"reference/alternatives-l{a.level}/{name}")
                trees += ["--tree", f"{name}={d}"]
        settings = ["--setting", "s1:SC_SEED=1 SC_RUN_ANYWAY=1",
                    "--setting", "s2:SC_SEED=2 SC_RUN_ANYWAY=1"]
    else:
        trees = []
        d = build / "alt-never_sleeps"
        stage_tree(d, a.level)
        (d / "src/steadycut.c").write_bytes(
            (ROOT / f"reference/firmware-l{a.level}/src/steadycut.c").read_bytes())
        subprocess.run(["git", "apply", str(ROOT / f"trusted/mutations/l{a.level}/never_sleeps.patch")],
                       cwd=d / "src", check=True,
                       env={**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")},
                            "GIT_CEILING_DIRECTORIES": str(d)})
        trees = ["--tree", f"never_sleeps={d}"]
        settings = ["--setting", "1:SC_SEED=1", "--setting", "2:SC_SEED=2"]
    env = {**os.environ, "PYTHONPATH": str(KIT), "PYTHONDONTWRITEBYTECODE": "1"}
    cmd = [sys.executable, "-B", "-m", "labkit.matrix", "prepare", "--reference", str(ref)]
    if names:
        cmd += ["--patches", str(patches)]
    cmd += ["--out", str(pack), *settings, *trees]
    subprocess.run(cmd, check=True, env=env)
    rows = (pack / "ROWS.tsv").read_text().splitlines()
    out = [rows[0]]
    for line in rows[1:]:
        label, tree, envs = line.split("\t")
        if a.part == "named" and label.startswith("reference@"):
            continue
        if label.startswith("never_sleeps@"):
            if a.part in ("matrix", "record"):
                label = "never_sleeps@" + ("a" if label.endswith("@s1") else "b")
            else:
                label = "never_sleeps@" + ("a" if label.endswith("@1") else "b")
            out.append(f"{label}\t{tree}")
        else:
            out.append(line)
    if a.part == "record":
        tree = next(line.split("\t")[1] for line in out if line.startswith("reference@"))
        shutil.copytree(GIVEN[a.level], pack / "starter", ignore=shutil.ignore_patterns("tests", "__pycache__"))
        first = [f"reference@s{seed}\t{tree}\tSC_SEED={seed}" for seed in range(1, 21)]
        first.append(f"reference@s1-again\t{tree}\tSC_SEED=1")
        for seed in (1, 2):
            first.append(f"starter@s{seed}\tstarter\tSC_SEED={seed}")
            first.append(f"starter_anyway@s{seed}\tstarter\tSC_SEED={seed} SC_RUN_ANYWAY=1")
        out[1:] = first + [line for line in out[1:] if not line.startswith("reference@")]
    (pack / "ROWS.tsv").write_text("\n".join(out) + "\n")
    print(f"{len(out) - 1} rows in {pack}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
