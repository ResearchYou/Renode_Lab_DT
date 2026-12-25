#!/usr/bin/env python3
"""Native margins of the detector over many run seeds, without Renode.

    python3 tests/margins/sweep.py --seeds 200 [--station reference/station] [--raw]

For every seed the script draws the run as the harness does (trusted/gen/draw_run.py), feeds each
station's stream to that tree's own quakenet.c (tests/margins/pick_sim.c) and prints the pick
error against the true P arrival. --raw takes every drawn event, without the qualification of
draw_run.py: what a correct station would meet if any event were accepted. Clock error, slot
waiting and the radio are not modelled: they need the network run. Outside the image set LABKIT_DIR
(gen_resc.py needs labkit).
"""

from __future__ import annotations

import argparse
import random
import statistics
import subprocess
import sys
import tempfile
from functools import partial
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/gen"), str(ROOT / "trusted/tools")]

import draw_run  # noqa: E402
import gen_resc  # noqa: E402
import quake_gen as qg  # noqa: E402


def build(station: Path, out: Path) -> Path:
    exe = out / "pick_sim"
    subprocess.run(["cc", "-O2", "-I", str(station / "include"), "-o", str(exe),
                    str(ROOT / "tests/margins/pick_sim.c"), str(station / "src/quakenet.c"),
                    "-lm"], check=True)
    return exe


def picks_of(exe: Path, z_ug: list[int]) -> list[int]:
    out = subprocess.run([str(exe)], input="\n".join(map(str, z_ug)), text=True,
                         capture_output=True, check=True).stdout
    return [int(line.split()[0]) for line in out.splitlines()]


def one(exe: Path, raw: bool, seed: int) -> tuple[int, str, int, dict[str, float | None]]:
    """(seed, dead station, candidates tried, error in ms per station; None = no PICK)."""
    if raw:
        event_seed, dead, tried, dead_from = seed, qg.DEFAULT_DEAD, 1, 0.0
        drift = draw_run.draw_drift(random.Random(f"raw-drift-{seed}"))
    else:
        d = draw_run.draw(seed)
        event_seed, dead, tried, drift = d.event_seed, d.dead, d.candidates, d.drift_ppm
        dead_from = d.dead_from_s
    rng = random.Random(event_seed)
    ev = qg.draw_event(rng)
    noise, works = qg.draw_noise(rng), qg.draw_works(rng)
    errors: dict[str, float | None] = {}
    for name in qg.STATIONS:
        samples, facts = qg.station_stream(name, ev, rng, draw_run.RUN_SECONDS, dead,
                                           noise[name], works=works, dead_from=dead_from)
        k = int(name[1:])
        skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[k])
        picks = picks_of(exe, [z for _x, _y, z in samples[skip:]])
        errors[name] = ((draw_run.sample_net_s(k, picks[0], drift[name]) - float(facts["p_s"])) * 1000.0
                        if picks else None)
    return seed, dead, tried, errors


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seeds", type=int, default=100)
    parser.add_argument("--station", type=Path, default=ROOT / "reference/station")
    parser.add_argument("--raw", action="store_true")
    args = parser.parse_args()
    limit = draw_run.PICK_LIMIT_MS
    with tempfile.TemporaryDirectory() as tmp:
        exe = build(args.station.resolve(), Path(tmp))
        with Pool(4) as pool:
            runs = pool.map(partial(one, exe, args.raw), range(1, args.seeds + 1))
    failing = dead_picks = missing = 0
    errors: list[float] = []
    for _seed, dead, _tried, errs in runs:
        dead_picks += errs[dead] is not None
        alive = [e for name, e in errs.items() if name != dead]
        missing += sum(e is None for e in alive)
        good = [e for e in alive if e is not None]
        errors += good
        failing += len(good) < len(alive) or any(abs(e) > limit for e in good)
    errors.sort()
    worst = max(abs(e) for e in errors)
    print(f"runs {len(runs)}, runs a station fails {failing}, PICKs from the dead sensor "
          f"{dead_picks}, working stations without a PICK {missing}")
    print(f"pick error ms: min {errors[0]:+.1f}, median {statistics.median(errors):+.1f}, "
          f"max {errors[-1]:+.1f}, worst |e| {worst:.1f} of {limit:.0f} "
          f"(margin {100 * (1 - worst / limit):.0f} %)")
    print(f"candidates per run: mean {statistics.mean(r[2] for r in runs):.1f}, "
          f"max {max(r[2] for r in runs)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
