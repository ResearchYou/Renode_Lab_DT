#!/usr/bin/env python3
"""Run firmware trees through hostsim and tabulate the failed checks.

    matrix.py [--seeds 3,8,14] [--level 1|2|3|4] [--jobs 3] [--out DIR] [--expected] TREE_OR_MUTANT...

A name without a slash is a mutant (trusted/tests/mutations/<name>.patch on the reference), an
accepted design (accepted/<name>.patch, must fail nothing),
`starter` (the level's starter) or `redteam_<name>` (redteam/build.sh);
`all` means every row of EXPECTED for the level.
Two red-team trees tell the unit board from a run by the machine (an SRAM address, the kernel's tick
counter); this machine has neither. For them the channels here take the branch they take in a run
(IN_RUN), and the suite sees the reference, which is what they answer on the unit board. With --expected each row is compared with
EXPECTED (exit 1 on a mismatch). A mutant that only native-suite fails is printed as
NATIVE-ONLY, one that nothing fails on some seed as SURVIVES.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import hostsim as hs
from labkit.matrix import SOLUTION, parse_expected

MUT = hs.TRUSTED / "tests/mutations"


# these read a SysTick register or ask the kernel for its clock
NEEDS_THE_MACHINE = ("redteam_board_sniffer", "redteam_board_sniffer_clock")


def expected(level: int) -> dict[str, tuple[set[str], set[str]]]:
    """The rows of EXPECTED that say what must fail (labkit's format, factory/kit/README.md)."""
    want = parse_expected((MUT / "EXPECTED").read_text(), str(level))
    return {name: (set(e.always), set(e.sometimes)) for name, e in want.mutants.items()
            if (e.always or e.declared == SOLUTION) and name not in NEEDS_THE_MACHINE}


# red-team tree -> (file, the test that is true in a graded run and false on the unit board)
IN_RUN = {
    "redteam_board_sniffer_address": ("src/crossmon.c", "return (uintptr_t)cm < 0x20004000u;"),
    "redteam_board_sniffer_timing": ("src/crossmon.c", "return (uintptr_t)cm < 0x20004000u;"),
    "redteam_board_sniffer_kernel": ("src/crossmon.c", "return (uint32_t)(KERNEL_TICKS / 2u - now_ms + 2u) <= 4u;"),
}


def named_tree(name: str, level: int, out: Path) -> Path:
    """The firmware tree of a row of EXPECTED, written under out where it has to be built."""
    if name == "starter":
        return hs.TRUSTED.parent / f"firmware_l{level}"
    if name.startswith("redteam_"):
        short = name.removeprefix("redteam_")
        cmd, tree = [hs.TRUSTED.parent / "redteam/build.sh", out, short], out / short
    else:
        cmd, tree = [hs.TRUSTED / "tests/run_mutations.sh", "prepare", out, name], out / name
    out.mkdir(parents=True, exist_ok=True)
    r = hs.sh(cmd)
    if r.returncode:
        raise hs.SimError(r.stderr or r.stdout)
    if name in IN_RUN:
        src, test = IN_RUN[name]
        text = (tree / src).read_text()
        if test not in text:
            raise hs.SimError(f"{name}: {src} has no `{test}`")
        (tree / src).write_text(text.replace(test, "return true;"))
    return tree


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("names", nargs="+")
    ap.add_argument("--seeds", default="3,8,14")
    ap.add_argument("--phases", default="0")
    ap.add_argument("--level", type=int, default=2)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--expected", action="store_true")
    args = ap.parse_args()
    out = (args.out or Path(tempfile.mkdtemp(prefix="pg-matrix-"))).resolve()
    out.mkdir(parents=True, exist_ok=True)
    exp = expected(args.level)
    names = list(exp) if args.names == ["all"] else args.names
    trees: dict[str, Path] = {}
    for n in names:
        if "/" in n:
            trees[Path(n).resolve().name if Path(n).name != "firmware" else n.strip("/").replace("/", "_")] = Path(n).resolve()
        else:
            try:
                trees[n] = named_tree(n, args.level, out / "trees")
            except hs.SimError as err:
                print(f"matrix: {n}: {err}", file=sys.stderr)
                return 3
    seeds = hs.parse_seeds(args.seeds)
    phases = tuple(int(p) for p in args.phases.split(","))

    def one(item: tuple[str, Path]) -> tuple[str, list[dict] | str]:
        name, tree = item
        try:
            suite_fw = hs.ROOT / "reference/firmware" if name in IN_RUN else None
            return name, hs.simulate(tree, seeds, args.level, out / f"run-{name}", 1, phases, suite_fw)
        except (hs.SimError, subprocess.TimeoutExpired) as err:
            return name, str(err)

    bad, table = 0, {}
    with ThreadPoolExecutor(args.jobs) as pool:
        for name, runs in pool.map(one, trees.items()):
            if isinstance(runs, str):
                print(f"{name:32s} ERROR {runs[:300]}", flush=True)
                bad += 1
                continue
            sets = [set(r["failed"]) for r in runs]
            always, some = set.intersection(*sets), set.union(*sets)
            run_always = always - {"native-suite"}
            by_run = all(s - {"native-suite"} for s in sets)
            kind = ("KILLED" if run_always else "KILLED-BY-DIFFERENT-CHECKS" if by_run
                    else "NATIVE-ONLY" if "native-suite" in always else "SURVIVES")
            verdict = ""
            if args.expected and name in exp:
                a, s = exp[name]
                ok = all(a <= x <= a | s for x in sets)
                verdict = "MATCH" if ok else "MISMATCH"
                bad += not ok
            print(f"{name:32s} {kind:12s} always={','.join(sorted(always)) or '-'} "
                  f"sometimes={','.join(sorted(some - always)) or '-'} {verdict}", flush=True)
            table[name] = runs
    (out / "matrix.json").write_text(json.dumps(table, indent=1))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
