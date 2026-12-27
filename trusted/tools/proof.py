#!/usr/bin/env python3
"""The reference proof of one level from a pod's output: every run s<seed> judged, the worst
value of each timed quantity with its seed and margin (the model's worst over the same seeds
beside it), the runs' cost, the cut words and the repeated pair compared.

    proof.py OUTPUT_DIR --level L
"""
from __future__ import annotations

import argparse
import re
import statistics
from collections import Counter
from pathlib import Path

import judge
from judge import gen_plan, watch

LONGEST = "longest healthy job, us (limit: the reference's supervision time)"


def flown_margins(run: Path):
    plan = gen_plan.plan_from_text((run / "plan.txt").read_text(encoding="ascii"))
    worst = watch.margins_of((run / "bench.log").read_text(encoding="ascii").splitlines())
    if plan["level"] == 2:
        # the log has no job ends: the longest drawn duration, an upper bound
        worst[LONGEST] = (max(j[2] for j in plan["jobs"]), watch.SUP_US)
    return worst


def cost(run: Path):
    """(wall s, processor s, peak kB) from /usr/bin/time -v."""
    t = (run / "time.txt").read_text()
    wall = re.search(r"Elapsed \(wall clock\).*: ([\d:.]+)", t).group(1)
    secs = 0.0
    for part in wall.split(":"):
        secs = secs * 60 + float(part)
    cpu = sum(float(re.search(k + r" time \(seconds\): ([\d.]+)", t).group(1)) for k in ("User", "System"))
    return secs, cpu, int(re.search(r"Maximum resident set size.*: (\d+)", t).group(1))


def cut_words(run: Path):
    """(words after which the cut fell, the next boot reported the previous newest record)."""
    lines = (run / "bench.log").read_text(encoding="ascii").splitlines()
    words = next((int(x.split("words=")[1]) for x in lines if x.split()[1] == "CUT"), None)
    verdict = judge.judge(run)
    return words, verdict.get("cut") == "pass"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path)
    ap.add_argument("--level", type=int, required=True, choices=(1, 2))
    a = ap.parse_args(argv)
    runs = sorted((p for p in a.output.iterdir() if re.fullmatch(r"s\d+", p.name)), key=lambda p: int(p.name[1:]))
    passed, ok, worst, model, costs, cuts, reported = Counter(), 0, {}, {}, [], Counter(), 0
    for run in runs:
        seed = int(run.name[1:])
        verdicts = judge.judge(run)
        ok += all(r == "pass" for r in verdicts.values())
        for check, result in verdicts.items():
            passed[check] += result == "pass"
            if result != "pass":
                print(f"seed {seed}: {check} {result}")
        for name, (value, limit) in flown_margins(run).items():
            if name not in worst or value > worst[name][0]:
                worst[name] = (value, limit, seed)
        for name, (value, _) in watch.margins(seed, a.level).items():
            model[name] = max(value, model.get(name, 0))
        costs.append(cost(run))
        if a.level == 2:
            words, good = cut_words(run)
            cuts[words] += 1
            reported += good
    print(f"level {a.level}: {ok} of {len(runs)} runs pass every check")
    print("per check: " + " ".join(f"{c} {passed[c]}/{len(runs)}" for c in watch.checks(a.level)))
    print("| quantity | limit | twin worst | seed | margin | model worst |\n|---|---:|---:|---:|---:|---:|")
    for name, (value, limit, seed) in sorted(worst.items()):
        print(f"| {name} | {limit} | {value} | {seed} | {100 * (limit - value) / limit:.1f} % | {model.get(name, '-')} |")
    for i, label in enumerate(("Renode wall s", "processor s", "peak RSS kB")):
        v = [c[i] for c in costs]
        print(f"{label}: min {min(v):.2f} median {statistics.median(v):.2f} max {max(v):.2f}")
    if a.level == 2:
        print("cut after words: " + " ".join(f"{w}: {n}" for w, n in sorted(cuts.items(), key=str))
              + f"; previous record reported and cut passed: {reported} of {len(runs)}")
    for name in ("bench.log", "store.txt"):
        pair = [a.output / p / name for p in ("pair_a", "pair_b")]
        if all(p.is_file() for p in pair):
            print(f"pair: {name} {'identical' if pair[0].read_bytes() == pair[1].read_bytes() else 'DIFFERENT'}")
    return 0 if ok == len(runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
