#!/usr/bin/env python3
"""Judge the host model both ways: the Plant itself, and its logs written and read back.

    python3 trusted/tools/proof_host.py --seeds 20 --work DIR

Also prints the closest pair of contact edges over the reference seeds.  Exit code 1 if any
case differs.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "model"))
import corridor  # noqa: E402


def one(work, seed, level, mut=None, alt=None):
    """(None or a description of the difference, verdict of the plant)."""
    plant = corridor.Plant(seed, level=level, mut=mut, alt=alt).run()
    failed, metrics = corridor.evaluate(plant)
    shutil.rmtree(work, ignore_errors=True)
    corridor.write_logs(plant, work)
    verdict, failed2, metrics2, reason = corridor.judge_dir(work, seed, level)
    want = corridor.verdict(failed, metrics)
    same = (verdict == want and failed2 == failed and metrics2 == metrics)
    if same:
        return None, want
    keys = sorted(k for k in set(metrics) | set(metrics2) if metrics.get(k) != metrics2.get(k))
    return (f"plant {want} {sorted(failed)}; logs {verdict} {sorted(failed2)} {reason}; "
            f"metrics differ: {keys}"), want


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    ap.add_argument("--work", type=Path, required=True)
    a = ap.parse_args(argv)
    bad = 0
    for level in corridor.LEVELS:
        verdicts, equal, closest = {}, 0, None
        for seed in range(1, a.seeds + 1):
            diff, verdict = one(a.work, seed, level)
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
            equal += diff is None
            if diff:
                print(f"DIFF level={level} seed={seed}: {diff}")
            end = corridor.END_US[level]
            d = corridor.draw(seed, level)
            for node in range(4):
                times = [t for t, _ in corridor.button_edges(d, node, end)]
                for x, y in zip(times, times[1:]):
                    closest = min(closest or (y - x, seed, node), (y - x, seed, node))
        bad += a.seeds - equal
        print(f"reference level={level} equal={equal}/{a.seeds} verdicts={verdicts} "
              f"closest_edges_us={closest[0]} (seed {closest[1]} node {closest[2]})")
    rows = [(level, name, None) for level, ms in corridor.MUTANTS.items() for name, *_ in ms]
    rows += [(level, None, alt) for level in (2, 3) for alt in corridor.ALTS]
    equal, total, verdicts = 0, 0, {}
    for level, mut, alt in rows:
        for seed in (1, 2):
            diff, verdict = one(a.work, seed, level, mut, alt)
            total += 1
            equal += diff is None
            verdicts[verdict] = verdicts.get(verdict, 0) + 1
            if diff:
                print(f"DIFF level={level} {mut or alt} seed={seed}: {diff}")
    bad += total - equal
    print(f"mutants and alternatives equal={equal}/{total} verdicts={verdicts}")
    shutil.rmtree(a.work, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
