#!/usr/bin/env python3
"""Level 2 over many events: python3 tests/margins/sweep_l2.py [--seeds 60] [--raw 400]

Drawn runs: the specified solution (140 samples, 0.8 Hz) and other corners of the high-pass against
the limits, and how often one constant would pass. Raw events (no rule but the time of the P): how
often a correct station would fail without the rules of draw_run.py. Needs LABKIT_DIR."""

from __future__ import annotations

import argparse
import math
import random
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/gen"), str(ROOT / "trusted/tools")]
import draw_run as dr  # noqa: E402
import gen_resc  # noqa: E402
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402

CORNERS = (0.075, 0.3, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2)


def stations(event_seed: int, dead: str, drift: dict[str, int], dead_from: float = 1.0) -> list[dict]:
    rng = random.Random(event_seed)
    ev = qg.draw_event(rng)
    sites, knock = qg.draw_sites(rng), qg.draw_knock(rng)
    weights = qg.draw_p_weights(event_seed)
    out = []
    for name, site in sites.items():
        samples, facts = qg.station_stream(name, ev, rng, dr.RUN_SECONDS, dead,
                                           qg.NOISE_RMS_G * site, knock, site, weights=weights[name],
                                           dead_from=dead_from)
        if name == dead:
            continue
        k = int(name[1:])
        z = [s[2] for s in samples][gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k]):]
        y = replay.band_passed_mg(z)
        pick = replay.specified_pick(replay.ratios_of(y), replay.CONFIRM_L2)
        row: dict = {"pick": pick}
        if pick is not None:
            want = facts["pd_true_cm"] * 1e4 * qg.z_pd_share(weights[name])
            row |= {"err": (dr.sample_net_s(k, pick, drift[name]) - facts["p_s"]) * 1000.0, "pd": want,
                    "peak": 10 * replay.peak(y, pick, replay.PEAK_SAMPLES),
                    "ratio": {c: replay.peak(replay.displacement_um(z, c), pick, 300) / want
                              for c in CORNERS}}
        out.append(row)
    return out


def drawn(seed: int) -> list[dict]:
    d = dr.draw(seed, level=2)
    return stations(d.event_seed, d.dead, d.drift_ppm, d.dead_from_s)


def raw(seed: int) -> list[dict]:
    rng = random.Random(f"raw-{seed}")
    while True:
        event = rng.getrandbits(32)
        ev = qg.draw_event(random.Random(event))
        if max(qg.arrival_times(*p, ev)[0] for p in qg.STATIONS.values()) <= dr.LAST_P_S_L2:
            return stations(event, rng.choice(qg.DEAD_CHOICES_L2), dr.draw_drift(rng))


def off(row: dict, corner: float) -> float:
    return abs(math.log(row["ratio"][corner])) / math.log(dr.PD_FACTOR)


def constant(runs: list[list[dict]], key: str, factor: tuple[float, float]) -> float:
    values = sorted({r[key] for run in runs for r in run})
    return max(sum(all(r[key] * factor[0] <= c <= r[key] * factor[1] for r in run)
                   for run in runs) / len(runs) for c in values)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, default=60)
    ap.add_argument("--raw", type=int, default=400)
    args = ap.parse_args()
    with Pool(3) as pool:
        runs = pool.map(drawn, range(1, args.seeds + 1))
        loose = pool.map(raw, range(args.raw))
    rows = [r for run in runs for r in run]
    print(f"{len(runs)} drawn runs, {len(rows)} stations: pick {min(r['err'] for r in rows):+.1f} .. "
          f"{max(r['err'] for r in rows):+.1f} ms (limit 100)")
    for c in CORNERS:
        worst = max(off(r, c) for r in rows)
        print(f"  high-pass {c:5.3f} Hz: Pd / true {min(r['ratio'][c] for r in rows):.2f} .. "
              f"{max(r['ratio'][c] for r in rows):.2f}, margin {100 * (1 - worst):4.0f} %, fails "
              f"{sum(any(off(r, c) > 1 for r in run) for run in runs)} runs")
    print(f"  one constant passes: Pd in {constant(runs, 'pd', (1 / dr.PD_FACTOR, dr.PD_FACTOR)):.0%}"
          f", peak in {constant(runs, 'peak', (0.8, 1.2)):.0%} of the runs")

    def bad(test) -> int:  # type: ignore[no-untyped-def]
        return sum(any(test(r) for r in run) for run in loose)

    print(f"{len(loose)} raw events: no pick {bad(lambda r: r['pick'] is None)}, pick off by more "
          f"than 100 ms {bad(lambda r: r['pick'] is not None and abs(r['err']) > 100)}, right pick "
          "but Pd off by more than the factor "
          f"{bad(lambda r: r['pick'] is not None and abs(r['err']) <= 100 and off(r, 0.8) > 1)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
