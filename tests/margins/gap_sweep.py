#!/usr/bin/env python3
"""qn17 P2: how close before the P may a disturbance come and leave the reference's pick where it was?

    PYTHONPATH=<labkit> python3 tests/margins/gap_sweep.py [--seeds 60]

On the streams of drawn runs (seeds 1 on, level 2 without its own knock) one disturbance is added to
every working station, its start the gap before that station's P arrival, and the specified detector
replayed. Level 2: a knock as F8 draws it (0.5 s, 2-3 Hz, 6-15 mg times the station's gain). Level 1: a
bump of 0.1 s at 5 Hz, 5 times the station's noise, which its 51 samples of confirmation refuse.
A draw counts when at all five stations the pick stays within 1 sample of the undisturbed one."""

from __future__ import annotations

import argparse
import math
import random
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "half_solutions"), str(HERE.parent / "sim")]

import fast  # noqa: E402  (needs numpy)
import run_sim as sim  # noqa: E402

draw_run, gen_resc, replay, qg = sim.draw_run, sim.gen_resc, sim.replay, sim.draw_run.qg
GAPS_S = (2, 4, 6, 8, 10, 11, 12)


def disturbance(level: int, seed: int, truth: dict, name: str):
    """(length in s, ground acceleration in g at u s after the start) at one station."""
    if level == 2:
        k = replace(qg.draw_knock(random.Random(f"quakenet-gap-{seed}")), start_s=0.0)
        gain = truth["stations"][name]["site_gain"]
        return qg.F8_LENGTH_S, lambda u: gain * qg.knock_g(u, k)
    peak = 5.0 * truth["stations"][name]["noise_mg"] / 1000.0
    return 0.1, lambda u: peak * math.sin(2.0 * math.pi * 5.0 * u) if 0.0 < u < 0.1 else 0.0


def sweep(level: int, seed: int, out: Path) -> dict:
    """{gap: (stations that keep the pick, stations)} and how long each disturbance holds the ratio."""
    d = draw_run.draw(seed, level=level)
    knock = qg.draw_knock
    qg.draw_knock = lambda rng: replace(knock(rng), peak_g=0.0)  # without F8
    try:
        truth = draw_run.write(d, out)
    finally:
        qg.draw_knock = knock
    confirm = replay.CONFIRM_L2 if level == 2 else replay.QN_STA_SAMPLES + 1
    kept = {g: [] for g in GAPS_S}
    held = []
    for name in qg.STATIONS:
        if name == d.dead:
            continue
        station = int(name[1:])
        skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station])
        z = replay.station_z_ug(out, station)[skip:]
        pick = replay.specified_pick(replay.ratios_for_samples_ug(z), confirm)
        p_s = truth["stations"][name]["p_s"]
        length, ground = disturbance(level, seed, truth, name)
        for gap in GAPS_S:
            start = p_s - gap
            first = int(start * qg.RATE_HZ) - skip
            disturbed = list(z)
            for i in range(max(0, first - 1), first + int(length * qg.RATE_HZ) + 2):
                disturbed[i] = qg.quantise_ug(disturbed[i] / qg.G_UG + ground((i + skip) / qg.RATE_HZ - start))
            ratios = replay.ratios_for_samples_ug(disturbed)
            got = replay.specified_pick(ratios, confirm)
            kept[gap].append(None if got is None else got - pick)
            if gap == GAPS_S[-1]:
                run = longest = 0
                for x in ratios[first:first + 200]:
                    run = run + 1 if x >= replay.QN_TRIGGER_RATIO else 0
                    longest = max(longest, run)
                held.append(longest)
    return {"kept": kept, "held": held}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=60)
    ap.add_argument("--level", type=int, action="append")
    args = ap.parse_args()
    fast.install()
    for level in args.level or (1, 2):
        got = []
        for seed in range(1, args.seeds + 1):
            fast.forget()
            with tempfile.TemporaryDirectory(prefix="qn-gap-") as tmp:
                got.append(sweep(level, seed, Path(tmp)))
        held = sorted(h for r in got for h in r["held"])
        print(f"level {level}: the disturbance holds the ratio {held[0]} to {held[-1]} samples, "
              f"median {held[len(held) // 2]}; 0 at {held.count(0)} of {len(held)} stations")
        print("| gap s | draws within 1 sample | stations within 1 sample | stations picked | shift in samples |")
        print("|---|---|---|---|---|")
        for gap in GAPS_S:
            draws = sum(all(x is not None and abs(x) <= 1 for x in r["kept"][gap]) for r in got)
            all_ = [x for r in got for x in r["kept"][gap]]
            picked = [x for x in all_ if x is not None]
            print(f"| {gap} | {draws} of {len(got)} | {sum(abs(x) <= 1 for x in picked)} of {len(all_)} | "
                  f"{len(picked)} of {len(all_)} | {min(picked, default=0)} to {max(picked, default=0)} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
