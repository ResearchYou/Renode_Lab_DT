#!/usr/bin/env python3
"""Draw the event of one graded run from a seed and write its RESD files and truth.json.

    python3 draw_run.py --seed 7 --out /tmp/run --seconds 45

The seed gives an endless sequence of candidate events; the first one the *specified* detector
can be graded on is used, so a seed always names the same run. Why a candidate is refused:

  late      a P arrival after LAST_P_S: the retransmissions of its PICK would miss the end;
  slot      S1's P does not lead to a PICK that falls due together with a HEARTBEAT. S1 sends its
            PICK in four consecutive superframes (F6); one of them must be a heartbeat superframe,
            or a station that drops or postpones the HEARTBEAT behind a PICK passes;
  accuracy  the detector of the statement, sample by sample, picks a working station more than
            QUALIFY_MS from the true P. The limit of pick-accuracy is 100 ms; QUALIFY_MS leaves a
            correct station 25 % of it. Without this rule 38 % of the drawn events (400 seeds)
            failed a station that does exactly what the statement says;
  quiet     no working station has a noise excursion of at least MIN_EXCURSION samples at or above
            ratio 4.0 before its P, so a detector without the confirmation rule would pass.

Also drawn: the noise floor of every station (quake_gen.py), the station with the dead sensor and
the first superframe of the beacon gap (F5).
The gap starts one superframe after a heartbeat superframe and is a whole number of heartbeat
periods long, so the last missing beacon is always that of a heartbeat superframe and the
longest holdover is always measured.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

_GEN = Path(__file__).resolve().parent
for _p in (_GEN, _GEN.parent / "tools"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import gen_resc  # noqa: E402
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402

RUN_SECONDS = 45.0
LAST_P_S = 41.0
PICK_LIMIT_MS = 100.0
QUALIFY_MS = 75.0
MIN_EXCURSION = 20
# Boot of the station up to its CTRL write, measured: the seed 1 run of the reference is this
# much later than the replay at all five working stations (26.5 against 25.2 ms and so on).
CTRL_DELAY_S = 0.0013
F5_SKIPS = 40                    # 8 s: four heartbeats, the last one 8 s after the last beacon
F5_FIRST_SF = (81, 91, 101)      # 16.2, 18.2 or 20.2 s; the gap ends by 28.2 s, before any P
MAX_CANDIDATES = 4000            # most are refused before any sample is generated
F6_STATION = "S1"
# From the P to the superframe of the first PICK: the crossing is 0.25 s after the pick (which is
# QUALIFY_MS early or late), its confirmation 0.5 s later, the FIFO burst up to 0.25 s and the
# next slot up to 0.2 s after that.
PICK_SENT_S = (0.75 - QUALIFY_MS / 1000, 0.75 + QUALIFY_MS / 1000 + 0.45)


@dataclass
class Draw:
    seed: int
    event_seed: int
    dead: str
    f5_first_sf: int
    candidates: int
    replay_err_ms: dict[str, float] = field(default_factory=dict)
    longest_excursion: int = 0


def sample_net_s(station: int, k: int) -> float:
    """Network time a correct station gives its sample k: CTRL + (k + 1) * 10 ms in local time."""
    ppm = gen_resc.DRIFT_PPM[station]
    return (gen_resc.BOOT_OFFSET_MS[station] / 1000.0 + CTRL_DELAY_S
            + (k + 1) / qg.RATE_HZ * (1.0 - ppm * 1e-6))


def judge_station(station: int, z_ug: list[int], p_s: float) -> tuple[str, float, int]:
    """Replay the specified detector on what QnAccel delivers: (reason or "", pick error in ms,
    longest run of ratios >= 4.0 before the P)."""
    skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station])
    ratios = replay.ratios_for_samples_ug(z_ug[skip:])
    pick = replay.specified_pick(ratios)
    if pick is None:
        return "accuracy", float("inf"), 0
    err_ms = (sample_net_s(station, pick) - p_s) * 1000.0
    longest = run = 0
    for k, ratio in enumerate(ratios):
        if sample_net_s(station, k) >= p_s:
            break
        run = run + 1 if ratio >= replay.QN_TRIGGER_RATIO else 0
        longest = max(longest, run)
    return ("accuracy" if abs(err_ms) > QUALIFY_MS else ""), err_ms, longest


def pick_meets_heartbeat(p_s: float) -> bool:
    """Whether one of the four superframes from the first PICK on is a heartbeat superframe, for
    every instant a correct station can send that PICK."""
    first, last = (int((p_s + d) / 0.2) for d in PICK_SENT_S)
    return all(any((sf + i) % 10 == 0 for i in range(4)) for sf in range(first, last + 1))


def judge_event(event_seed: int, dead: str,
                seconds: float) -> tuple[str, dict[str, float], int]:
    rng = random.Random(event_seed)
    ev = qg.draw_event(rng)
    if max(qg.arrival_times(x, y, ev)[0] for x, y in qg.STATIONS.values()) > LAST_P_S:
        return "late", {}, 0
    if not pick_meets_heartbeat(qg.arrival_times(*qg.STATIONS[F6_STATION], ev)[0]):
        return "slot", {}, 0
    noise = qg.draw_noise(rng)
    errors: dict[str, float] = {}
    longest = 0
    for name in qg.STATIONS:
        samples, facts = qg.station_stream(name, ev, rng, seconds, dead, noise[name])
        if name == dead:
            continue
        reason, errors[name], excursion = judge_station(
            int(name[1:]), [z for _x, _y, z in samples], float(facts["p_s"]))
        if reason:
            return reason, errors, longest
        longest = max(longest, excursion)
    return ("quiet" if longest < MIN_EXCURSION else ""), errors, longest


def draw(seed: int, seconds: float = RUN_SECONDS) -> Draw:
    rng = random.Random(f"quakenet-run-{seed}")
    dead = rng.choice(qg.DEAD_CHOICES)
    f5_first_sf = rng.choice(F5_FIRST_SF)
    for n in range(1, MAX_CANDIDATES + 1):
        event_seed = rng.getrandbits(32)
        reason, errors, longest = judge_event(event_seed, dead, seconds)
        if not reason:
            return Draw(seed, event_seed, dead, f5_first_sf, n, errors, longest)
    raise RuntimeError(f"seed {seed}: no usable event in {MAX_CANDIDATES} candidates")


def write(d: Draw, out_dir: Path, seconds: float = RUN_SECONDS) -> dict:
    truth = qg.generate(d.event_seed, out_dir, seconds, d.dead)
    truth["run"] = {
        "seed": d.seed, "event_seed": d.event_seed, "candidates": d.candidates,
        "replay_err_ms": {k: round(v, 1) for k, v in sorted(d.replay_err_ms.items())},
        "longest_excursion": d.longest_excursion,
    }
    truth["f4"] = truth["f5"] = truth["f6"] = True
    truth["f5_first_sf"] = d.f5_first_sf
    truth["f5_skips"] = F5_SKIPS
    # n7 starts the gap at f5_origin_ms + 3000
    truth["f5_origin_ms"] = d.f5_first_sf * 200 - 3000
    (out_dir / "truth.json").write_text(json.dumps(truth, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8")
    return truth


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=float, default=RUN_SECONDS)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    truth = write(draw(args.seed, args.seconds), args.out, args.seconds)
    ev = truth["event"]
    print(f"run seed {args.seed}: event seed {truth['run']['event_seed']} (candidate "
          f"{truth['run']['candidates']}), M {ev['magnitude']:.2f}, origin {ev['origin_s']:.2f} s, "
          f"dead sensor {truth['dead_station']}, beacon gap from sf {truth['f5_first_sf']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
