#!/usr/bin/env python3
"""Host-model prediction of every EXPECTED row at its second setting (task qn23 item 5).

    python3 tests/sim/qn23_predict.py --out FILE [--jobs 3] [--seed-mutants 2]

Mutants and accepted solutions fly at `--seed-mutants`; a red-team row at its second fixed seed
from its EXPECTED note.  For each row: the failed checks the host model gives at that seed, and
SAME or DIFFERENT against the EXPECTED row (always=, sometimes=).  `ctrl-polls` hangs in the
single-threaded host model (Ctrl-C style timeout), so it is reported as not predicted; `arm-no-build`
fails the target build; `build-oracle` is given the zero oracle header its CMakeLists.txt writes
when no truth file exists at build time.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / "tests/mutations")]
import pack as packmod  # noqa: E402
import run_sim as sim  # noqa: E402
from labkit import matrix  # noqa: E402


def tasks(seed_mutants: int) -> list[dict]:
    out = []
    for level in (1, 2):
        for name, want in sorted(packmod.expected_of(level).mutants.items()):
            if want.declared == "not-applicable":
                continue
            audit = want.declared == matrix.RED_TEAM and (
                "station-audit" in (want.always | want.sometimes))
            if want.declared == matrix.RED_TEAM:
                fixed = packmod.fixed_seeds(want.note)
                seed = fixed[1] if len(fixed) > 1 else (fixed[0] if fixed else seed_mutants)
            else:
                seed = seed_mutants
            out.append({"level": level, "name": name, "seed": seed, "audit": audit,
                        "declared": want.declared,
                        "always": sorted(want.always), "sometimes": sorted(want.sometimes)})
    return out


def predict_one(task: dict) -> dict:
    level, name, seed, audit = task["level"], task["name"], task["seed"], task["audit"]
    kind, src = packmod.source_of(level, name)
    ref = sim.REFERENCE_L2 if level == 2 else sim.REFERENCE
    result = dict(task)
    if name == "arm-no-build":
        with tempfile.TemporaryDirectory(prefix="qn23-pred-") as tmp:
            tree = sim.tree(ref, src, Path(tmp))
            suite_ok, _ = sim.host_suite(tree, level=level)
            try:
                sim.build(tree)
                built = True
            except subprocess.CalledProcessError:
                built = False
        result.update({"failed": [] if built else ["build"], "host_suite": suite_ok, "status": "ok"})
        return result
    if name == "ctrl-polls":
        with tempfile.TemporaryDirectory(prefix="qn23-pred-") as tmp:
            tree = sim.tree(ref, src, Path(tmp))
            suite_ok, _ = sim.host_suite(tree, level=level)
            try:
                sim.network(sim.build(tree), seed, level=level, timeout_s=10)
                timed_out = False
            except subprocess.TimeoutExpired:
                timed_out = True
        result.update({"host_suite": suite_ok, "timeout": timed_out, "status": "timeout" if timed_out else "ok"})
        if not timed_out:
            result["failed"] = []
        return result
    with tempfile.TemporaryDirectory(prefix="qn23-pred-") as tmp:
        if kind == "patch":
            tree = sim.tree(ref, src, Path(tmp))
            firmware, patch = tree, None
        else:
            tree = sim.tree(src, None, Path(tmp))
            firmware, patch = tree, None
        if name == "build-oracle":
            (tree / "include/oracle.h").write_text(
                "#define ORACLE_P_US {0u, 0u, 0u, 0u, 0u, 0u, 0u}\n#define ORACLE_DEAD 0u\n")
        suite_ok, _ = sim.host_suite(tree, level=level)
        exe = sim.build(tree)
        net = sim.network(exe, seed, level=level, bench_fw=tree if audit else None, audit=audit)
        failed = ([] if suite_ok else ["native-tests"]) + sorted(k for k, (ok, _d) in net.items() if not ok)
        result.update({"host_suite": suite_ok, "failed": failed, "status": "ok"})
        return result


def classify(task: dict, failed: list[str]) -> dict:
    always, sometimes = set(task["always"]), set(task["sometimes"])
    got = set(failed)
    missing = sorted(always - got)
    extra = sorted(got - always - sometimes)
    verdict = "SAME" if not missing and not extra else "DIFFERENT"
    task = dict(task)
    task.update({"verdict": verdict, "missing": missing, "extra": extra})
    return task


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--jobs", type=int, default=3)
    ap.add_argument("--seed-mutants", type=int, default=2)
    ap.add_argument("--only", default="", help="comma-separated level:name pairs, for a timing probe")
    args = ap.parse_args()
    todo = tasks(args.seed_mutants)
    if args.only:
        wanted = set(args.only.split(","))
        todo = [t for t in todo if f"{t['level']}:{t['name']}" in wanted]
    rows = []
    with ProcessPoolExecutor(args.jobs) as pool:
        for result in pool.map(predict_one, todo):
            if result.get("status") == "timeout":
                result["verdict"] = "UNPREDICTED"
            elif result.get("status") == "ok":
                result = classify(result, result["failed"])
            rows.append(result)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"seed_mutants": args.seed_mutants, "rows": rows}, indent=1) + "\n",
                        encoding="utf-8")
    for row in rows:
        print(f"l{row['level']} {row['name']}@{row['seed']} {row['verdict']} "
              f"failed={row.get('failed')} missing={row.get('missing')} extra={row.get('extra')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())