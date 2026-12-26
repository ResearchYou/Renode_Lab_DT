#!/usr/bin/env python3
"""Draw the event of one graded run from a seed and write its RESD files and truth.json.

    python3 draw_run.py --seed 7 --out /tmp/run --seconds 45

The seed gives an endless sequence of candidate events; the first one the *specified* detector
can be graded on is used, so a seed always names the same run. Why a candidate is refused:

  late      a P arrival after LAST_P_S: the retransmissions of its PICK would miss the end;
  slot      no station whose PICK is never acknowledged (F6) has a P that leads to a PICK due together
            with a HEARTBEAT. It sends that PICK in four consecutive superframes; one of them must be a
            heartbeat superframe, or a station that drops or postpones the HEARTBEAT behind a PICK passes;
  accuracy  the detector of the statement, sample by sample, picks a working station more than
            QUALIFY_MS from the true P. The limit of pick-accuracy is 100 ms; QUALIFY_MS leaves a
            correct station 25 % of it. Without this rule 38 % of the drawn events (400 seeds)
            failed a station that does exactly what the statement says;
  near      no working station's specified pick is SLOW_MS or more late, or none of them loses the
            limit of 100 ms with a trigger ratio of NEAR_RATIO: a group delay of 19 samples for 25, or
            that ratio for 4.0, would pass;
  quiet     no working station has a noise excursion of at least MIN_EXCURSION samples at or above
            ratio 4.0 before its P, so a detector without the confirmation rule would pass.

The pump at S5 and the lid at S1 or S4 (quake_gen.py, F9 and F10) need no rule: every draw has them.

Level 2 (--level 2) has another sequence and other rules, because its reference confirms with 140
samples and measures the displacement: ``late`` is LAST_P_S_L2, ``slot`` takes that detector's
delay, ``accuracy`` also wants the ratio of every P at or above 4.0 for CONFIRM_L2 samples and a
third, and the specified displacement within PD_FACTOR ** 0.75 of the true one; ``quiet`` wants the
knock (F8) to hold the ratio for MIN_KNOCK samples or more, so that level 1's detector picks it,
and one that wants 95 samples as well; ``constant`` wants the largest Pd of the working stations to be more
than PD_RANGE times the smallest, so that no constant Pd is right at all of them; ``near`` wants a station whose displacement with a corner of
NEAR_CORNER_HZ is off by more than NEAR_PD_FACTOR.

Also drawn: the noise floor of every station (quake_gen.py), the drift of every station's crystal
(draw_drift), how many copies of each station's PICK stay unacknowledged (F6, draw_nacks), the
station whose sensor dies and when (F2), and the first superframe of the beacon gap (F5).
The gap starts one superframe after a heartbeat superframe and is a whole number of heartbeat
periods long, so the last missing beacon is always that of a heartbeat superframe and the
longest holdover is always measured.
"""

from __future__ import annotations

import argparse
import json
import math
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
SLOW_MS = 45.0  # a group delay of 19 is 60 ms short: 105
NEAR_RATIO = 6.0
NEAR_MS = 105.0
JUDGE_S = 6  # after the P
# Boot of the station up to its CTRL write, measured: the seed 1 run of the reference is this
# much later than the replay at all five working stations (26.5 against 25.2 ms and so on).
CTRL_DELAY_S = 0.0013
F5_SKIPS = 40                    # 8 s: four heartbeats, the last one 8 s after the last beacon
F5_FIRST_SF = (81, 91, 101)      # 16.2, 18.2 or 20.2 s; the gap ends by 28.2 s, before any P
MAX_CANDIDATES = 20000           # most are refused before any sample is generated
# Every station's crystal is drawn anew, so that no table of drifts from an earlier run does: 2 ms in the
# 8 s gap are 250 ppm, and a table passes only if all six stations are that close to it. One station at least
# runs DRIFT_FAST_PPM fast or more: without it a clock model with no drift would pass some runs (at
# +350 ppm it starts 0.7 ms before its slot at the end of the gap).
F4_STATION, F7_STATION = "S4", "S1"
NACK_NEVER = 3  # the retransmissions a station is allowed
DRIFT_MAX_PPM = 550
DRIFT_FAST_PPM = 350
# From the P to the superframe of the first PICK: the crossing is 0.25 s after the pick (which is
# QUALIFY_MS early or late), its confirmation 0.5 s later, the FIFO burst up to 0.25 s and the
# next slot up to 0.2 s after that.
PICK_SENT_S = (0.75 - QUALIFY_MS / 1000, 0.75 + QUALIFY_MS / 1000 + 0.45)
LAST_P_S_L2 = 40.0  # the AMP may come 5 s after the P
PICK_SENT_S_L2 = tuple(s + (replay.CONFIRM_L2 - replay.QN_STA_SAMPLES - 1) / qg.RATE_HZ
                       for s in PICK_SENT_S)
MIN_P_RUN = 187     # a detector that confirms with 140 has a quarter of it to spare
MIN_KNOCK, MAX_KNOCK = 97, 105
PD_FACTOR = 1.5     # check_core.py's limit
# Level 2: between the largest and the smallest Pd of the working stations of a run. A constant c is within
# PD_FACTOR of every station only if max / PD_FACTOR <= c <= min * PD_FACTOR, so more than PD_FACTOR ** 2
# leaves no constant in any run.
PD_RANGE = PD_FACTOR ** 2
# Level 2: between the largest and the smallest Pd per peak of the working stations. More than
# PD_FACTOR ** 2 = 2.25, so that no constant times the peak is right at every station of a run.
PD_SPREAD = 2.4
NEAR_CORNER_HZ, NEAR_PD_FACTOR = 0.3, 1.6
# Level 2: at one station at least the largest of the second that ends with the confirmation differs from
# the peak of the second after the pick by this factor, so that the wrong window shows.
LATE_PEAK_FACTOR = 1.25
# The corners the statement of level 2 admits, from 0.7 to 1.0 Hz (the ends first: they fail soonest). At every
# station of a run each of them, in the hints' arrangement and in replay.displacement_leaky_um(), keeps
# RIGHT_MARGIN of the limit (in the logarithm).
RIGHT_CORNERS_HZ = (0.7, 1.0, 0.8, 0.9)
RIGHT_MARGIN = 0.15
F7_FIRST_CUT = (2, 3, 4)  # superframe 10 * value - 1; the last of the four is 69, before the gap
F7_NACKS = (1, 2, 3)  # copies of S1's PICK left unacknowledged: S1 can not know how many it sends


@dataclass
class Draw:
    seed: int
    event_seed: int
    dead: str
    f5_first_sf: int
    candidates: int
    replay_err_ms: dict[str, float] = field(default_factory=dict)
    longest_excursion: int = 0
    level: int = 1
    f7_cut: int = 0
    f7_nacks: int = 0
    drift_ppm: dict[str, int] = field(default_factory=dict)
    pick_nacks: dict[str, int] = field(default_factory=dict)
    dead_from_s: float = 0.0


def draw_nacks(rng: random.Random, dead: str, f7_nacks: int = 0) -> dict[str, int]:
    """F6: copies of each station's PICK that are not acknowledged; NACK_NEVER: none is. S4's first
    copy is F4's, so it loses one at least; S1 of level 2 is F7's (f7_nacks). One working station at
    least loses them all, or no run would see whether a station stops after three retransmissions."""
    while True:
        nacks = {name: rng.randint(1 if name == F4_STATION else 0, NACK_NEVER) for name in qg.STATIONS}
        if f7_nacks:
            nacks[F7_STATION] = f7_nacks
        if any(never(nacks, dead, f7_nacks)):
            return nacks


def never(nacks: dict[str, int], dead: str, f7_nacks: int = 0) -> list[str]:
    """The working stations of which F6 acknowledges no copy."""
    return [name for name, n in nacks.items()
            if n == NACK_NEVER and name != dead and not (f7_nacks and name == F7_STATION)]


def draw_drift(rng: random.Random) -> dict[str, int]:
    """The drift of every station's crystal in ppm."""
    while True:
        drift = {name: rng.randint(-DRIFT_MAX_PPM, DRIFT_MAX_PPM) for name in qg.STATIONS}
        if max(drift.values()) >= DRIFT_FAST_PPM:
            return drift


def sample_net_s(station: int, k: int, ppm: int) -> float:
    """Network time a correct station gives its sample k: CTRL + (k + 1) * 10 ms in local time."""
    return (gen_resc.BOOT_OFFSET_MS[station] / 1000.0 + CTRL_DELAY_S
            + (k + 1) / qg.RATE_HZ * (1.0 - ppm * 1e-6))


def judged_seconds(name: str, ev: qg.Event, seconds: float) -> float:
    """As far as a stream is judged: every rule looks at the pick and the 3 s behind it. The S wave comes
    9 s after the P or later."""
    return min(seconds, math.ceil(qg.arrival_times(*qg.STATIONS[name], ev)[0]) + JUDGE_S)


def judge_station(station: int, z_ug: list[int], p_s: float,
                  ppm: int) -> tuple[str, float, int, bool]:
    """Replay the specified detector on what QnAccel delivers: (reason or "", pick error in ms,
    longest run of ratios >= 4.0 before the P, whether NEAR_RATIO for 4.0 fails here)."""
    skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station])
    ratios = replay.ratios_for_samples_ug(z_ug[skip:])
    pick = replay.specified_pick(ratios)
    if pick is None:
        return "accuracy", float("inf"), 0, False
    err_ms = (sample_net_s(station, pick, ppm) - p_s) * 1000.0
    longest = run = 0
    for k, ratio in enumerate(ratios):
        if sample_net_s(station, k, ppm) >= p_s:
            break
        run = run + 1 if ratio >= replay.QN_TRIGGER_RATIO else 0
        longest = max(longest, run)
    near = replay.specified_pick([x * replay.QN_TRIGGER_RATIO / NEAR_RATIO for x in ratios])
    fails = near is None or abs((sample_net_s(station, near, ppm) - p_s) * 1000.0) > NEAR_MS
    return ("accuracy" if abs(err_ms) > QUALIFY_MS else ""), err_ms, longest, fails


def pd_per_peak(station: int, z_ug: list[int], pd_um: float) -> float:
    """um of Pd per 0.1 mg of the PICK's peak, for a station that passed judge_station_l2()."""
    z = z_ug[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station]):]
    pick = replay.specified_pick(replay.ratios_for_samples_ug(z), replay.CONFIRM_L2)
    return pd_um / (10.0 * replay.peak(replay.band_passed_mg(z), pick, replay.PEAK_SAMPLES))


def late_peak(station: int, z_ug: list[int]) -> float:
    """The largest of the last second before the detector confirms, as a part of the PICK's peak."""
    z = z_ug[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station]):]
    y = replay.band_passed_mg(z)
    pick = replay.specified_pick(replay.ratios_of(y), replay.CONFIRM_L2)
    confirmed = pick + replay.QN_STA_GROUP_DELAY_SAMPLES + replay.CONFIRM_L2
    return (replay.peak(y, confirmed - replay.PEAK_SAMPLES, replay.PEAK_SAMPLES)
            / replay.peak(y, pick, replay.PEAK_SAMPLES))


def judge_station_l2(station: int, z_ug: list[int], p_s: float, pd_um: float,
                     ppm: int) -> tuple[str, float, int, bool]:
    """judge_station() with the detector and the displacement of level 2's reference; the last field:
    whether a corner of NEAR_CORNER_HZ fails here."""
    z = z_ug[gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[station]):]
    ratios = replay.ratios_for_samples_ug(z)
    pick = replay.specified_pick(ratios, replay.CONFIRM_L2)
    if pick is None:
        return "accuracy", float("inf"), 0, False
    err_ms = (sample_net_s(station, pick, ppm) - p_s) * 1000.0
    crossing = pick + replay.QN_STA_GROUP_DELAY_SAMPLES
    held = next((i for i, x in enumerate(ratios[crossing:]) if x < replay.QN_TRIGGER_RATIO), 9999)
    longest = run = 0
    for ratio in ratios[:crossing]:
        run = run + 1 if ratio >= replay.QN_TRIGGER_RATIO else 0
        longest = max(longest, run)
    if abs(err_ms) > QUALIFY_MS or held < MIN_P_RUN or longest > MAX_KNOCK:
        return "accuracy", err_ms, longest, False
    seen = z[:pick + replay.PD_SAMPLES]  # the filters are causal: nothing behind the window changes it
    measured = replay.peak(replay.displacement_um(seen), pick, replay.PD_SAMPLES)
    off = abs(math.log(measured / pd_um))
    for corner in RIGHT_CORNERS_HZ:
        for design in (replay.displacement_um, replay.displacement_leaky_um):
            other = replay.peak(design(seen, corner), pick, replay.PD_SAMPLES)
            if abs(math.log(other / pd_um)) > (1.0 - RIGHT_MARGIN) * math.log(PD_FACTOR):
                return "corner", err_ms, longest, False
    near = replay.peak(replay.displacement_um(seen, NEAR_CORNER_HZ), pick, replay.PD_SAMPLES)
    return ("displacement" if off > 0.75 * math.log(PD_FACTOR) else ""), err_ms, longest, (
        abs(math.log(near / pd_um)) > math.log(NEAR_PD_FACTOR))


def pick_meets_heartbeat(p_s: float, sent_s: tuple[float, ...] = PICK_SENT_S) -> bool:
    """Whether one of the four superframes from the first PICK on is a heartbeat superframe, for
    every instant a correct station can send that PICK."""
    first, last = (int((p_s + d) / 0.2) for d in sent_s)
    return all(any((sf + i) % 10 == 0 for i in range(4)) for sf in range(first, last + 1))


def judge_event(event_seed: int, dead: str, seconds: float, drift: dict[str, int],
                unacked: list[str], dead_from: float = 0.0) -> tuple[str, dict[str, float], int]:
    rng = random.Random(event_seed)
    ev = qg.draw_event(rng)
    if max(qg.arrival_times(x, y, ev)[0] for x, y in qg.STATIONS.values()) > LAST_P_S:
        return "late", {}, 0
    if not any(pick_meets_heartbeat(qg.arrival_times(*qg.STATIONS[s], ev)[0]) for s in unacked):
        return "slot", {}, 0
    noise, works = qg.draw_noise(rng), qg.draw_works(rng)
    near = False
    errors: dict[str, float] = {}
    longest = 0
    dead_z: list[int] | None = None
    for name in qg.STATIONS:
        seconds_name = (dead_from if dead_from > 0.0 else 0.0) if name == dead \
            else judged_seconds(name, ev, seconds)
        samples, facts = qg.station_stream(name, ev, rng, seconds_name, dead,
                                           noise[name], works=works, z_only=True, dead_from=dead_from)
        if name == dead:
            skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[int(name[1:])])
            dead_z = [z for _x, _y, z in samples[skip:]]
            continue
        reason, errors[name], excursion, fails = judge_station(
            int(name[1:]), [z for _x, _y, z in samples], float(facts["p_s"]), drift[name])
        if reason:
            return reason, errors, longest
        longest, near = max(longest, excursion), near or fails
    if not near or max(errors.values()) < SLOW_MS:
        return "near", errors, longest
    if longest < MIN_EXCURSION:
        return "quiet", errors, longest
    if dead_z and replay.specified_pick(replay.ratios_for_samples_ug(dead_z)) is not None:
        return "deadpick", errors, longest
    return "", errors, longest


def judge_event_l2(event_seed: int, dead: str, seconds: float, drift: dict[str, int],
                   unacked: list[str], dead_from: float = 0.0) -> tuple[str, dict[str, float], int]:
    rng = random.Random(event_seed)
    ev = qg.draw_event(rng)
    if max(qg.arrival_times(x, y, ev)[0] for x, y in qg.STATIONS.values()) > LAST_P_S_L2:
        return "late", {}, 0
    if not any(pick_meets_heartbeat(qg.arrival_times(*qg.STATIONS[s], ev)[0], PICK_SENT_S_L2)
               for s in unacked):
        return "slot", {}, 0
    sites = qg.draw_sites(rng)
    knock = qg.draw_knock(rng)
    errors: dict[str, float] = {}
    shut, near = 0, False
    weights = qg.draw_p_weights(event_seed)
    pds = [qg.pd_true_cm(ev.magnitude, qg.hypocentral_km(*qg.STATIONS[name], ev)) * sites[name]
           * qg.z_pd_share(weights[name]) for name in qg.STATIONS if name != dead]
    if max(pds) <= PD_RANGE * min(pds):  # one constant Pd would do; known before any sample
        return "constant", errors, 0
    passed: list[tuple[int, list[int], float]] = []
    dead_z: list[int] | None = None
    for name in qg.STATIONS:
        seconds_name = (dead_from if dead_from > 0.0 else 0.0) if name == dead \
            else judged_seconds(name, ev, seconds)
        samples, facts = qg.station_stream(name, ev, rng, seconds_name, dead,
                                           qg.NOISE_RMS_G * sites[name], knock, sites[name], z_only=True,
                                           weights=weights[name], dead_from=dead_from)
        z = [z for _x, _y, z in samples]
        if name == dead:
            skip = gen_resc.accel_skip(gen_resc.BOOT_OFFSET_MS[int(name[1:])])
            dead_z = z[skip:]
            continue
        pd_um = float(facts["pd_true_cm"]) * 1e4 * qg.z_pd_share(weights[name])
        reason, errors[name], excursion, fails = judge_station_l2(
            int(name[1:]), z, float(facts["p_s"]), pd_um, drift[name])
        if reason:
            return reason, errors, excursion
        near = near or fails
        if name == qg.F8_STATION:
            shut = excursion
        passed.append((int(name[1:]), z, pd_um))
    ratios = [pd_per_peak(*station) for station in passed]
    if max(ratios) < PD_SPREAD * min(ratios):
        return "spectrum", errors, shut
    late = [late_peak(station, z) for station, z, _pd in passed]
    if 1.0 / LATE_PEAK_FACTOR < min(late) and max(late) < LATE_PEAK_FACTOR:
        return "window", errors, shut
    if shut < MIN_KNOCK:
        return "quiet", errors, shut
    if not near:
        return "near", errors, shut
    if dead_z and replay.specified_pick(replay.ratios_for_samples_ug(dead_z),
                                        replay.CONFIRM_L2) is not None:
        return "deadpick", errors, shut
    return "", errors, shut


def draw(seed: int, seconds: float = RUN_SECONDS, level: int = 1) -> Draw:
    if level == 2:
        return draw_l2(seed, seconds)
    rng = random.Random(f"quakenet-run-{seed}")
    dead = rng.choice(qg.DEAD_CHOICES)
    dead_from = round(rng.uniform(*qg.DEATH_S), 2)
    f5_first_sf = rng.choice(F5_FIRST_SF)
    drift = draw_drift(rng)
    nacks = draw_nacks(rng, dead)
    for n in range(1, MAX_CANDIDATES + 1):
        event_seed = rng.getrandbits(32)
        reason, errors, longest = judge_event(event_seed, dead, seconds, drift, never(nacks, dead), dead_from)
        if not reason:
            return Draw(seed, event_seed, dead, f5_first_sf, n, errors, longest, drift_ppm=drift,
                        pick_nacks=nacks, dead_from_s=dead_from)
    raise RuntimeError(f"seed {seed}: no usable event in {MAX_CANDIDATES} candidates")


def draw_l2(seed: int, seconds: float) -> Draw:
    rng = random.Random(f"quakenet-l2-run-{seed}")
    dead = rng.choice(qg.DEAD_CHOICES_L2)
    dead_from = round(rng.uniform(*qg.DEATH_S), 2)
    f5_first_sf, f7_cut = rng.choice(F5_FIRST_SF), rng.choice(F7_FIRST_CUT)
    f7_nacks = rng.choice(F7_NACKS)
    drift = draw_drift(rng)
    nacks = draw_nacks(rng, dead, f7_nacks)
    for n in range(1, MAX_CANDIDATES + 1):
        event_seed = rng.getrandbits(32)
        reason, errors, shut = judge_event_l2(event_seed, dead, seconds, drift,
                                              never(nacks, dead, f7_nacks), dead_from)
        if not reason:
            return Draw(seed, event_seed, dead, f5_first_sf, n, errors, shut, 2, f7_cut,
                        f7_nacks, drift, nacks, dead_from)
    raise RuntimeError(f"seed {seed}: no usable event of level 2")


def write(d: Draw, out_dir: Path, seconds: float = RUN_SECONDS) -> dict:
    truth = qg.generate(d.event_seed, out_dir, seconds, d.dead, d.level, d.dead_from_s)
    truth["run"] = {
        "seed": d.seed, "event_seed": d.event_seed, "candidates": d.candidates,
        "replay_err_ms": {k: round(v, 1) for k, v in sorted(d.replay_err_ms.items())},
        "longest_excursion": d.longest_excursion,
    }
    truth["f4"] = truth["f5"] = truth["f6"] = True
    truth["pick_nacks"] = d.pick_nacks
    for name, ppm in d.drift_ppm.items():
        truth["stations"][name]["drift_ppm"] = ppm
    truth["f5_first_sf"] = d.f5_first_sf
    truth["f5_skips"] = F5_SKIPS
    if d.level == 2:
        truth["level"] = 2
        truth["f7_cut"], truth["f7_nacks"] = d.f7_cut, d.f7_nacks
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
    parser.add_argument("--level", type=int, choices=(1, 2), default=1)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    truth = write(draw(args.seed, args.seconds, args.level), args.out, args.seconds)
    ev = truth["event"]
    print(f"run seed {args.seed}: event seed {truth['run']['event_seed']} (candidate "
          f"{truth['run']['candidates']}), M {ev['magnitude']:.2f}, origin {ev['origin_s']:.2f} s, "
          f"sensor of {truth['dead_station']} dies at {truth['dead_from_s']:.2f} s, "
          f"beacon gap from sf {truth['f5_first_sf']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
