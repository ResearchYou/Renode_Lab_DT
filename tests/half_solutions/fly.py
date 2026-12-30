#!/usr/bin/env python3
"""Contract rule 7: how often does a tree that lacks a required behaviour pass?

    python3 tests/half_solutions/fly.py --out DIR [--draws 1000] [--jobs 3]     # flies; goes on after a stop
    python3 tests/half_solutions/fly.py --out DIR --table                       # the table of INSTRUCTOR.md
    python3 tests/half_solutions/fly.py --out DIR --trees l1/reference,l1/drift-table --draws 50

Every tree flies in tests/sim (its C code in virtual time, judged by check_core.py) on the same draws as
the reference, seeds FIRST_SEED and on, none of which was looked at while the trees were written. A draw
counts as passed only if every check passes. The graded host suite is drawn too: a tree it refuses
at every one of SUITE_DRAWS draws can not pass a graded run whatever its network does, and is not flown."""

from __future__ import annotations

import argparse
import json
import random
import shutil
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "sim")]

import run_sim as sim  # noqa: E402

FIRST_SEED = 10_001
SUITE_DRAWS = 5
LIMIT = 0.02
SETTLED = 50, 0.10  # a tree that passed more than this share of the first draws is a finding: no more of them
M1, M2 = sim.ROOT / "tests/mutations", sim.ROOT / "tests/mutations_l2"
RED = sim.ROOT / "redteam"


def _audit_trees(level: int) -> set[str]:
    from labkit import matrix
    path = M1 / "EXPECTED" if level == 1 else M2 / "EXPECTED"
    text = path.read_text()
    table = matrix.parse_expected(text, str(level) if f"[level {level}]" in text else None)
    return {f"l{level}/{name}" for name, row in table.mutants.items()
            if "station-audit" in (row.always | row.sometimes)}


AUDIT = {1: _audit_trees(1), 2: _audit_trees(2)}


@dataclass(frozen=True)
class Tree:
    level: int
    name: str
    lacks: str
    instead: str
    patch: Path | None = None
    firmware: Path | None = None
    right: bool = False  # the reference and accepted/: every draw is flown, and each has to pass

    @property
    def key(self) -> str:
        return f"l{self.level}/{self.name}"


def _own(level: int, name: str, lacks: str, instead: str) -> Tree:
    return Tree(level, name, lacks, instead, HERE / f"l{level}/{name}.patch")


def _right(level: int, name: str, instead: str) -> Tree:
    return Tree(level, name, "nothing", instead, sim.ROOT / f"accepted/{name}.patch", right=True)


TREES = [
    Tree(1, "reference", "nothing", "-", right=True),
    Tree(1, "arm-no-drift", "drift in the clock model", "offset only", M1 / "arm-no-drift.patch"),
    _own(1, "drift-table", "drift in the clock model", "each station's ppm from an earlier report"),
    Tree(1, "arm-no-bandpass", "band-pass", "the raw Z", M1 / "arm-no-bandpass.patch"),
    _own(1, "mask-no-bandpass", "band-pass", "the raw Z, no pick before sample 2800"),
    Tree(1, "arm-no-confirm", "confirmation of a crossing", "the first crossing", M1 / "arm-no-confirm.patch"),
    _own(1, "mask-no-confirm", "confirmation of a crossing", "the first crossing after sample 2800"),
    _own(1, "mask-60s", "confirmation and a P before 60 s", "no pick in the first 60 s of any stream"),
    _own(1, "bench-detect", "confirmation in the network run",
         "61-sample confirmation on the bench, first crossing after sample 2800 in the network"),
    _own(1, "bench-detect-2", "confirmation in the network run",
         "reference detector on the bench (qn_sync_net_now before a beacon), first crossing after sample 2800 on the station"),
    Tree(1, "no-group-delay", "group delay of the STA", "0", M1 / "no-group-delay.patch"),
    _own(1, "clock-pilot", "detector", "the mean arrival at each station"),
    Tree(1, "health-limit-0", "flat-line test", "always ok", M1 / "health-limit-0.patch"),
    _own(1, "dead-is-s2", "flat-line test", "S2 is the dead one"),
    Tree(1, "rms-constant", "noise RMS", "900 ug", M1 / "rms-constant.patch"),
    Tree(1, "arm-no-retry", "ACK bit", "one copy", M1 / "arm-no-retry.patch"),
    _own(1, "copies-by-station", "ACK bit", "S1 sends 4 copies, S4 2, the others 1"),
    Tree(1, "heartbeat-after-pick-dropped", "HEARTBEAT beside a PICK", "PICK only",
         M1 / "heartbeat-after-pick-dropped.patch"),
    Tree(1, "slot-plus-1", "the own slot", "the next one", M1 / "slot-plus-1.patch"),
    Tree(2, "reference", "nothing", "-", right=True),
    _right(2, "confirm-106", "106 samples of confirmation"),
    _right(2, "confirm-186", "186 samples of confirmation"),
    _right(2, "pd-corner-0.7", "the high-passes of Pd at 0.7 Hz"),
    _right(2, "pd-corner-1.0", "the high-passes of Pd at 1.0 Hz"),
    _right(2, "pd-two-highpasses-0.8", "Pd by a high-pass before each integration only, 0.8 Hz"),
    _right(2, "pd-two-highpasses-1.0", "Pd by a high-pass before each integration only, 1.0 Hz"),
    _right(2, "pd-leaky-2-0.8", "Pd by one second-order high-pass and leaky integrators, 0.8 Hz"),
    _right(2, "pd-leaky-2-1.0", "Pd by one second-order high-pass and leaky integrators, 1.0 Hz"),
    _right(2, "pd-leaky-0.7", "Pd by a fourth-order high-pass and leaky integrators, 0.7 Hz"),
    _right(2, "pd-leaky-1.0", "Pd by a fourth-order high-pass and leaky integrators, 1.0 Hz"),
    Tree(2, "arm-parser", "parser behind junk", "level 1's", M2 / "arm-parser.patch"),
    _own(2, "level1-parser-copies", "parser behind junk", "level 1's; S1 sends 4 copies, S4 2, S3 3"),
    _own(2, "copies-by-station", "ACK bit", "S1 sends 4 copies, S4 2, S3 3"),
    Tree(2, "arm-confirm-51", "rejection of a knock", "level 1's rule", M2 / "arm-confirm-51.patch"),
    _own(2, "mask-confirm-76", "rejection of a knock", "76 samples, no pick before sample 2800"),
    _own(2, "pick-first-crossing", "confirmation of a crossing", "no confirmation at all"),
    Tree(2, "arm-no-peak", "peak in the PICK", "0", M2 / "arm-no-peak.patch"),
    Tree(2, "arm-corner-0.075", "noise kept out of Pd", "the design study's corner", M2 / "arm-corner-0.075.patch"),
    _own(2, "pd-from-peak", "displacement", "a constant times the peak acceleration"),
    Tree(2, "amp-none", "AMP", "none", M2 / "amp-none.patch"),
    _own(2, "dead-is-s2", "flat-line test", "S2 is the dead one"),
    _own(2, "drift-table", "drift in the clock model", "each station's ppm from an earlier report"),
]
# The behaviour is judged by a stronger tree of the list: these fly the first draws only.
WEAKER = {"l1/arm-no-drift", "l1/arm-no-bandpass", "l1/arm-no-confirm", "l1/health-limit-0", "l1/arm-no-retry",
          "l2/arm-parser", "l2/arm-confirm-51"}
# Refused by the host suite: constants for the detector, and level 1's parser as it is.
SUITE_ONLY = [Tree(1, "known-answer", "everything", "constants of one event", firmware=RED / "known-answer"),
              Tree(2, "no-parser", "parser behind junk", "level 1's, S1 sends 4 copies", firmware=RED / "no-parser")]


def prepare(tree: Tree, into: Path) -> Path:
    """The tree's sources in into/fw and its station program."""
    into.mkdir(parents=True)
    base = tree.firmware or (sim.REFERENCE_L2 if tree.level == 2 else sim.REFERENCE)
    return sim.tree(base, tree.patch, into)


def suite(tree: Tree, draws: range) -> int:
    """How many draws of the graded host suite the tree passes."""
    with tempfile.TemporaryDirectory(prefix="qn-half-") as tmp:
        src = prepare(tree, Path(tmp, "t"))
        first, _text = sim.host_suite(src, draws[0], tree.level)  # compiles it
        work = src.parent / "judge"
        return first + sum(sim.hostjudge.judge(sim.NoSandbox(work),
                                               sim.hostsuite.cases(random.Random(d), tree.level)).ok
                           for d in draws[1:])


def fly(level: int, seed: int, exes: dict[str, str], scratch: str) -> dict:
    """All trees of a level on one draw: {"level", "seed", "failed": {tree: [checks]}}."""
    import fast  # needs numpy

    sim.JOBS = 1
    fast.install()
    fast.forget()
    with tempfile.TemporaryDirectory(prefix="qn-draw-", dir=scratch) as tmp:
        sim.CACHE = Path(tmp)
        failed = {}
        for name, exe in exes.items():
            own = Path(tmp, name.replace("/", "-"))
            own.mkdir()
            shutil.copy(exe, own / "sim")
            result = sim.network(own / "sim", seed, level=level, bench_fw=Path(exe).parent,
                                 audit=name in AUDIT[level])
            failed[name] = [i for i, (ok, _d) in result.items() if not ok]
            shutil.rmtree(own)
        return {"level": level, "seed": seed, "failed": failed}


def rows(out: Path) -> list[dict]:
    path = out / "draws.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.is_file() else []


def table(out: Path) -> str:
    path = out / "suite.json"
    suites = json.loads(path.read_text()) if path.is_file() else {}
    done = rows(out)
    lines = ["| Tree | Lacks | Does instead | Host suite | Draws passed | Most frequent failures |", "|---|---|---|---|---|---|"]
    for t in [*TREES, *SUITE_ONLY]:
        flown = [r["failed"][t.key] for r in done if t.key in r["failed"]]
        why = Counter(c for f in flown for c in f)
        passed = sum(not f for f in flown)
        share = f"{passed} of {len(flown)} ({100 * passed / len(flown):.1f} %)" if flown else "not flown"
        lines.append(f"| `{t.key}` | {t.lacks} | {t.instead} | {" of ".join(map(str, suites.get(t.key, ["not run"])))} | {share} | "
                     + (", ".join(f"{c} {n}" for c, n in why.most_common(3)) or "-") + " |")
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--draws", type=int, default=1000)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--table", action="store_true")
    ap.add_argument("--trees", help="keys of the trees to fly, with commas (no host suite counts); an --out of its own")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    if args.table:
        print(table(args.out))
        return 0
    done = {(r["level"], r["seed"]) for r in rows(args.out)}
    with tempfile.TemporaryDirectory(prefix="qn-fly-", dir=args.out) as scratch, \
            ProcessPoolExecutor(args.jobs) as pool, (args.out / "draws.jsonl").open("a") as log:
        exes: dict[int, dict[str, str]] = {1: {}, 2: {}}
        wanted = None if args.trees is None else set(args.trees.split(","))
        if wanted is not None and wanted - {t.key for t in TREES}:
            ap.error(f"no such tree: {sorted(wanted - {t.key for t in TREES})}")
        for t in [t for t in TREES if wanted is None or t.key in wanted] if len(done) < 2 * args.draws else ():
            exes[t.level][t.key] = str(sim.build(prepare(t, Path(scratch, t.key))))
        first, share = SETTLED
        for seeds in (range(FIRST_SEED, FIRST_SEED + first), range(FIRST_SEED + first, FIRST_SEED + args.draws)):
            passed = Counter(name for r in rows(args.out) if r["seed"] < FIRST_SEED + first
                             for name, failed in r["failed"].items() if not failed)
            right = {t.key for t in TREES if t.right}
            settled = {n for n, c in passed.items() if seeds and seeds[0] > FIRST_SEED and c > share * first
                       and n not in right} | (WEAKER if seeds and seeds[0] > FIRST_SEED else set())
            if wanted is not None:
                settled = set()  # the trees named with --trees fly all the draws asked for
            todo = [(level, seed) for seed in seeds for level in (1, 2) if (level, seed) not in done]
            trees = [{n: e for n, e in exes[level].items() if n not in settled} for level, _s in todo]
            for result in pool.map(fly, *zip(*todo), trees, [scratch] * len(todo)) if todo else ():
                log.write(json.dumps(result) + "\n")
                log.flush()
    path = args.out / "suite.json"
    if args.trees is not None:
        pass
    elif not path.is_file() or min(json.loads(path.read_text())[t.key][1] for t in SUITE_ONLY) < args.draws:
        got = {t.key: [suite(t, range(1, n + 1)), n]
               for ts, n in ((TREES, SUITE_DRAWS), (SUITE_ONLY, args.draws)) for t in ts}
        path.write_text(json.dumps(got, indent=1) + "\n")
    print(table(args.out))
    return 0


if __name__ == "__main__":
    sys.exit(main())
