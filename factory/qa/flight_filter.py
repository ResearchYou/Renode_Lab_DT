#!/usr/bin/env python3
"""Second filter for UnderDeck mutants: two offline flights per host-suite survivor.

    flight_filter.py --tree DIR --mutants mutants-underdeck.json [--seeds 301,302] --out DIR
    flight_filter.py --tree DIR --patches            # calibration on the hand-written matrix

The scenario ships an exact port of its plant (trusted/tools/offline_sim.py) that flies the C
modules through ctypes. A flight costs seconds here and minutes on the cluster, so every survivor
of the host suite can be flown, and only what survives both is worth a Renode run. The offline
flight does not run the hub driver, the scheduler or the motor writer: it never replaces the
final run, and `loop-timing` is not judged.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

MODULES = ("fusion.c", "control.c", "health.c")
SOURCE = Path("reference/firmware/src")
NOT_JUDGED = {"loop-timing"}


def build(tree: Path, sources: Path, target: Path) -> str:
    """Compile the three modules into a shared library; returns the first error line or ''."""
    done = subprocess.run(["cc", "-shared", "-fPIC", "-O2", "-std=c11", "-w",
                           f"-I{tree / 'trusted/native/include'}", *(str(sources / m) for m in MODULES),
                           "-lm", "-o", str(target)], capture_output=True, text=True, check=False)
    return "" if done.returncode == 0 else (done.stderr.splitlines() or ["compile error"])[0]


def fly(tree: Path, library: Path, seed: int, work: Path) -> dict[str, tuple[bool, str]]:
    """One offline flight judged by the scenario's own validator."""
    tools = str(tree / "trusted/tools")
    if tools not in sys.path:
        sys.path.insert(0, tools)
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "kit"))
    import offline_sim  # type: ignore[import-not-found]
    import validate  # type: ignore[import-not-found]

    sim = offline_sim.PlantSim(seed, lib=offline_sim.Lib(library)).run(keep_rows=True)
    flight = work / f"flight-{seed}"
    flight.mkdir()
    with (flight / "plant.csv").open("w", newline="") as out:
        out.write(f"# seed={seed}\n")
        writer = csv.DictWriter(out, fieldnames=list(sim.rows[0]))
        writer.writeheader()
        writer.writerows(sim.rows)
    (flight / "events.log").write_text("".join(f"{t},{n},{a}\n" for t, n, a in sorted(sim.events, key=lambda e: e[0])))
    return {c: (bool(r[0]), str(r[1])) for c, r in validate._evaluate_flight(flight).items()
            if c not in NOT_JUDGED}


def judge(job: tuple[str, str, dict[str, str], tuple[int, ...]]) -> tuple[str, dict[str, object]]:
    """(name, {check: seeds that failed}) for one set of changed module texts."""
    tree_text, name, texts, seeds = job
    tree = Path(tree_text)
    with tempfile.TemporaryDirectory(prefix="qa-flight-") as tmp:
        work = Path(tmp)
        for module in MODULES:
            (work / module).write_text(texts.get(module) or (tree / SOURCE / module).read_text())
        error = build(tree, work, work / "fw.so")
        if error:
            return name, {"error": error}
        failed: dict[str, list[int]] = {}
        details: dict[str, str] = {}
        for seed in seeds:
            # NaN altitude and the like end the simulation: that is a failed flight
            try:
                verdicts = fly(tree, work / "fw.so", seed, work)
            except (ValueError, OverflowError, ZeroDivisionError) as exc:
                failed.setdefault("simulation", []).append(seed)
                details["simulation"] = repr(exc)
                break
            for check, (ok, detail) in verdicts.items():
                if not ok:
                    failed.setdefault(check, []).append(seed)
                    details.setdefault(check, detail[:200])
            if failed:  # one failed flight fails the evaluation; the next would only cost time
                break
        return name, {"failed": failed, "details": details}


def from_mutants(tree: Path, path: Path, operators: set[str] | None = None) -> dict[str, dict[str, str]]:
    out = {}
    for m in json.loads(path.read_text()):
        if operators and m["operator"] not in operators:
            continue
        lines = (tree / SOURCE / m["file"]).read_text().split("\n")
        lines[m["line"] - 1] = m["text"]
        key = f"{Path(m['file']).stem}_{m['line']}_{m['column']}_{m['operator']}" + "b" * m["variant"]
        out[key] = {m["file"]: "\n".join(lines)}
    return out


def from_patches(tree: Path) -> dict[str, dict[str, str]]:
    """Hand-written patches that touch only the three modules."""
    out = {}
    for patch in sorted((tree / "trusted/mutations").glob("*.patch")):
        touched = {Path(n).name for n in re.findall(r"^\+\+\+ (?:b/)?(\S+)", patch.read_text(), re.M)}
        if not touched <= set(MODULES):
            continue
        with tempfile.TemporaryDirectory() as tmp:
            for module in MODULES:
                (Path(tmp) / module).write_text((tree / SOURCE / module).read_text())
            text = re.sub(r"^(---|\+\+\+) (?:[ab]/)?(?:\S*/)?(\S+)", r"\1 \2", patch.read_text(), flags=re.M)
            done = subprocess.run(["patch", "-p0", "-s"], input=text, text=True, cwd=tmp,
                                  capture_output=True, check=False)
            if done.returncode == 0:
                out[patch.stem] = {m: (Path(tmp) / m).read_text() for m in touched}
    return out


def outcome(result: dict[str, object]) -> str:
    """killed or survived. An evaluation of this scenario is both flights, one with a stuck and
    one with a missing barometer, so a check that fails in either flight fails the evaluation."""
    if "error" in result:
        return "not built"
    failed = result["failed"]
    assert isinstance(failed, dict)
    return "killed" if failed else "survived"


def render(commit: str, seeds: tuple[int, ...], results: dict[str, dict[str, object]], title: str) -> str:
    count = Counter(outcome(r) for r in results.values())
    lines = [f"# {title}", "", f"Reference `{commit}`, offline flights at seeds {', '.join(map(str, seeds))}: "
             f"{len(results)} mutants, " + ", ".join(f"{v} {k}" for k, v in count.items()) + ".", "",
             "| Mutant | Outcome | Checks that fail in the first failed flight (seed) |", "|---|---|---|"]
    rank = {"survived": 0, "killed": 1, "not built": 2}
    for name, result in sorted(results.items(), key=lambda kv: rank[outcome(kv[1])]):
        failed = result.get("failed", {})
        assert isinstance(failed, dict)
        text = ", ".join(f"{c} ({' '.join(map(str, s))})" for c, s in sorted(failed.items()))
        lines.append(f"| {name} | {outcome(result)} | {text or result.get('error', 'none')} |")
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--tree", type=Path, required=True)
    parser.add_argument("--commit", default="?")
    parser.add_argument("--seeds", default="301,302")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--mutants", type=Path)
    source.add_argument("--patches", action="store_true")
    parser.add_argument("--operators", default="", help="fly only the mutants of these operators")
    parser.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    tree = args.tree.resolve()
    seeds = tuple(int(s) for s in args.seeds.split(","))
    cases = from_patches(tree) if args.patches else from_mutants(
        tree, args.mutants, set(args.operators.split(",")) if args.operators else None)
    jobs = [(str(tree), name, texts, seeds) for name, texts in {"reference": {}, **cases}.items()]
    results = {}
    with ProcessPoolExecutor(max_workers=args.jobs) as pool:
        for name, result in pool.map(judge, jobs):
            results[name] = result
            print(f"{len(results)}/{len(jobs)} {name}: {outcome(result)}", flush=True)
    reference = results.pop("reference")
    if outcome(reference) != "survived":
        print(f"flight_filter: the reference itself fails offline: {reference}", file=sys.stderr)
        return 2
    stem = "flights-underdeck-patches" if args.patches else "flights-underdeck"
    title = ("Hand-written UnderDeck mutants, offline" if args.patches
             else "UnderDeck survivors of the host suite, flown offline")
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / f"{stem}.md").write_text(render(args.commit, seeds, results, title), encoding="utf-8")
    (args.out / f"{stem}.json").write_text(json.dumps(results, indent=1) + "\n", encoding="utf-8")
    print(Counter(outcome(r) for r in results.values()))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
