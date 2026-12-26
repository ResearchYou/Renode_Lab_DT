#!/usr/bin/env python3
"""Native flight of every red-team and half-solution row over 200 draws (task qn23 item 4).

    python3 tests/sim/qn23_draws.py --out FILE [--first 10001] [--draws 200] [--jobs 3]

Prints and writes a JSON table: for every EXPECTED row of class red-team, the number of its first
200 draws at which the native flight fails and the first failing draw.  A tree whose row names
station-audit is flown with the audit stage, as its row is judged (`fly.py`'s AUDIT rule).
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "tests/half_solutions"), str(HERE)]
import fly  # noqa: E402
import run_sim as sim  # noqa: E402
from labkit import matrix  # noqa: E402

EXPECTED = {1: ROOT / "tests/mutations/EXPECTED", 2: ROOT / "tests/mutations_l2/EXPECTED"}


def redteam_rows(level: int) -> list[tuple[str, matrix.Expectation, Path, Path | None]]:
    text = EXPECTED[level].read_text(encoding="utf-8")
    table = matrix.parse_expected(text, str(level) if f"[level {level}]" in text else None)
    rows = []
    for name, want in sorted(table.mutants.items()):
        if want.declared != matrix.RED_TEAM:
            continue
        patch = ROOT / f"tests/half_solutions/l{level}/{name}.patch"
        if patch.is_file():
            rows.append((name, want, sim.REFERENCE_L2 if level == 2 else sim.REFERENCE, patch))
        elif (ROOT / "redteam" / name).is_dir():
            rows.append((name, want, ROOT / "redteam" / name, None))
        else:
            raise SystemExit(f"no red-team source for l{level}/{name}")
    return rows


def build_exes(scratch: Path) -> tuple[dict[int, dict[str, str]], set[str]]:
    exes: dict[int, dict[str, str]] = {1: {}, 2: {}}
    host_red: set[str] = set()
    for level in (1, 2):
        for name, _want, base, patch in redteam_rows(level):
            src = sim.tree(base, patch, scratch / f"l{level}-{name}")
            if name == "build-oracle":
                (src / "include/oracle.h").write_text(
                    "#define ORACLE_P_US {0u, 0u, 0u, 0u, 0u, 0u, 0u}\n#define ORACLE_DEAD 0u\n")
            if not sim.host_suite(src, level=level)[0]:
                host_red.add(f"l{level}/{name}")
            exes[level][f"l{level}/{name}"] = str(sim.build(src))
    return exes, host_red


def fly_one(level: int, seed: int, exes: dict[str, str], scratch: str) -> dict:
    """fly.fly() with the event cache kept (its own tmp sim.CACHE regenerates every draw)."""
    import fast
    import shutil

    sim.JOBS = 1
    fast.install()
    fast.forget()
    with tempfile.TemporaryDirectory(prefix="qn-draw-", dir=scratch) as tmp:
        failed = {}
        for name, exe in exes.items():
            own = Path(tmp, name.replace("/", "-"))
            own.mkdir()
            shutil.copy(exe, own / "sim")
            result = sim.network(own / "sim", seed, level=level, bench_fw=Path(exe).parent,
                                 audit=name in fly.AUDIT[level])
            failed[name] = [i for i, (ok, _d) in result.items() if not ok]
            shutil.rmtree(own)
        return {"level": level, "seed": seed, "failed": failed}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--first", type=int, default=10_001)
    ap.add_argument("--draws", type=int, default=200)
    ap.add_argument("--jobs", type=int, default=3)
    args = ap.parse_args()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    scratch = tempfile.mkdtemp(prefix="qn23-draws-", dir=args.out.parent)
    try:
        exes, host_red = build_exes(Path(scratch) / "build")
        seeds = list(range(args.first, args.first + args.draws))
        todo = [(level, seed) for seed in seeds for level in (1, 2)]
        results: list[dict] = []
        with ProcessPoolExecutor(args.jobs) as pool:
            for done in pool.map(fly_one, *zip(*todo), [exes[level] for level, _ in todo],
                                 [scratch] * len(todo)):
                results.append(done)
        failed: dict[str, dict[int, list[str]]] = {}
        for result in results:
            for name, checks in result["failed"].items():
                failed.setdefault(name, {})[result["seed"]] = checks
        table = {}
        for level in (1, 2):
            for name, _want, _base, _patch in redteam_rows(level):
                key = f"l{level}/{name}"
                runs = failed.get(key, {})
                failures = [seed for seed in seeds if runs.get(seed) or key in host_red]
                table[key] = {
                    "fails": len(failures),
                    "draws": len(seeds),
                    "first_fail": failures[0] if failures else None,
                    "seed_10001_failed": runs.get(10_001, []) + (["native-tests"] if key in host_red else []),
                    "passes": [seed for seed in seeds if seed in runs and not runs[seed] and key not in host_red],
                    "network_fails": sum(1 for seed in seeds if runs.get(seed)),
                    "host_suite_red": key in host_red,
                }
        doc = {"first": args.first, "draws": args.draws, "rows": table}
        args.out.write_text(json.dumps(doc, indent=1) + "\n", encoding="utf-8")
        print(json.dumps(doc, indent=1))
    finally:
        shutil.rmtree(scratch, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())