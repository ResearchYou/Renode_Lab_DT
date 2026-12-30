"""The host suite's cases of level 2: the beacon parser, the detector as a requirement (bursts of up
to 0.5 s and arrivals, not a count of samples), the peak of the PICK and the displacement of the AMP.

Noise and signals are those of the generator, drawn per run. A drawn case is used only when the
specified solution (replay.py: 140 samples, 0.8 Hz) keeps a quarter of the limit, so a correct
firmware does not depend on the draw."""

from __future__ import annotations

import math
import random
import struct
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "gen"))
import quake_gen as qg  # noqa: E402
import replay  # noqa: E402
from hostsuite import HEARTBEAT, PICK, f64, frame  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

BEACON = 0x01
MAX_BURST_RUN = 105  # of a 0.5 s burst; the reference confirms with 140
MIN_ARRIVAL_RUN = 187
PICK_TOL, PICK_QUALIFY = 10, 7  # samples
PD_FACTOR = 1.5


# --- parser ---------------------------------------------------------------------------------------

def beacon(rng: random.Random, net_us: int | None = None) -> tuple[bytes, tuple[int, int, int]]:
    net = 200_000 * rng.randrange(100, 20_000) if net_us is None else net_us
    fields = (net, net // 200_000 & 0xFFFF, rng.randrange(256))
    return frame(BEACON, 0, fields[1] & 0xFF, struct.pack("<IHB", *fields)), fields


class Air:
    """Bytes on the channel with their local times, and the beacons in them."""

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng
        self.t = rng.randrange(1_000_000, 40_000_000)
        self.data = bytearray()
        self.n = 0
        self.want: list[tuple[int, ...]] = []

    def put(self, data: bytes, pause_us: int = 0) -> Air:
        self.t += pause_us
        for byte in data:
            self.data += struct.pack("<BI", byte, self.t)
            self.n += 1
            self.t += self.rng.randint(1, 9)
        return self

    def beacon(self, pause_us: int = 0, net_us: int | None = None) -> Air:
        data, fields = beacon(self.rng, net_us)
        first = self.t + pause_us
        self.put(data, pause_us)
        self.want.append((self.n - 1, first, *fields))
        return self

    def case(self, name: str, show: str) -> Case:
        want = b"".join(struct.pack("<5I", *w) for w in self.want)
        return Case(f"rx-{name}", "parse", (bytes(self.data),), want, show=(
            f"{show}: {len(self.want)} beacon(s) wanted, each on its last byte, with the time of its "
            "own first byte"))


def completes(whole: bytes) -> bool:
    """Whether a beacon cut from ``whole`` and the first bytes of the next one are ``whole`` again: a last byte of
    the CRC that is a start byte (1 beacon in 256). Two beacons then share a byte and no answer is wrong."""
    return any(whole[n:] == whole[:len(whole) - n] for n in range(len(whole) - 4, len(whole)))


def parser(rng: random.Random) -> list[Case]:
    def junk(n: int) -> bytes:
        return bytes(rng.choice([b for b in range(256) if b != 0x7E]) for _ in range(n))

    def air() -> Air:
        return Air(rng)

    whole = beacon(rng)[0]
    while completes(whole):
        whole = beacon(rng)[0]
    bad = bytearray(whole)
    bad[rng.randrange(5, 14)] ^= 1 << rng.randrange(8)
    out = [
        air().beacon().case("beacon", "a beacon"),
        air().beacon().beacon(199_990).beacon(199_990).case("three", "three beacons"),
        air().put(bytes(bad)).case("bad-crc", "a beacon with a wrong bit"),
        air().put(bytes(bad)).beacon().case("behind-bad-crc", "a beacon behind a damaged one"),
        air().put(frame(BEACON, 3, 1, bytes(7))).beacon(20_000).case(
            "wrong-sender", "a beacon frame of station 3, then one of n7"),
        air().put(frame(BEACON, 0, 1, bytes(5))).case("short", "a beacon type with 5 bytes"),
        air().put(frame(HEARTBEAT, 1, 7, rng.randbytes(7))).beacon(100_000).put(
            frame(PICK, 2, 8, rng.randbytes(6)), 40_000).beacon(100_000).case(
                "station-frames", "frames of stations between two beacons"),
        air().beacon(net_us=0x7E7E7E7E).beacon(net_us=0x017E0A7E).case(
            "start-bytes-inside", "start bytes in the payload"),
        air().put(b"\x7e").beacon().case("behind-start-byte", "a beacon behind a start byte"),
        air().put(b"\x7e" * 5).beacon().case("behind-5-start-bytes", "a beacon behind five"),
        air().put(junk(40)).beacon().case("behind-noise", "a beacon behind 40 bytes of noise"),
        air().put(whole[:6]).beacon(199_990).case("cut-then-pause",
                                                  "a cut beacon, 200 ms, a whole one"),
        air().put(whole[:6]).beacon().beacon(199_990).case("cut-two", "a cut beacon, two whole ones"),
    ]
    out += [air().put(whole[:n]).beacon().case(f"behind-cut-{n}", f"{n} bytes of a beacon, then a "
                                               "whole one") for n in range(1, 14)]
    for claimed in (3, 10, 13, 20):
        out.append(air().put(bytes([0x7E, claimed]) + junk(rng.randint(1, 3))).beacon().case(
            f"behind-length-{claimed}", f"a start byte, a length of {claimed} and fewer bytes"))
    return out


# --- detector, peak, displacement -----------------------------------------------------------------

def noise(rng: random.Random, n: int, floor_mg: float) -> list[float]:
    return [1000.0 + rng.gauss(0.0, floor_mg) for _ in range(n)]


def quantised(z_mg: list[float]) -> list[float]:
    return [qg.quantise_ug(z / 1000.0) / 1000.0 for z in z_mg]


def ratios(z_mg: list[float]) -> list[float]:
    return replay.ratios_for_samples_ug([1000.0 * z for z in z_mg])  # type: ignore[misc]


def longest(values: list[float]) -> int:
    run = most = 0
    for x in values:
        run = run + 1 if x >= replay.QN_TRIGGER_RATIO else 0
        most = max(most, run)
    return most


def floor(rng: random.Random) -> float:
    return 1000.0 * rng.choice(qg.NOISE_FLOORS_G)


def burst(rng: random.Random, seconds: float, least: int = 0) -> tuple[list[float], str]:
    """A quiet station with one burst; the ratio stays at or above 4.0 for ``least`` samples."""
    while True:
        level, peak, hz = floor(rng), rng.uniform(4, 40), rng.uniform(2, 8)
        z = noise(rng, 1700, level)
        k = qg.Knock(12.0 + rng.random(), hz, peak, rng.uniform(0, 6.28))
        for i in range(len(z)):
            u = i / 100 - k.start_s
            if 0 < u < seconds:
                env = min(1.0, u / qg.F8_RISE_S, (seconds - u) / qg.F8_RISE_S)
                z[i] += peak * env * math.sin(2 * math.pi * hz * u + k.phase)
        z = quantised(z)
        run = longest(ratios(z))
        if least <= run <= MAX_BURST_RUN:
            return z, f"{seconds:.2f} s of {hz:.1f} Hz, {peak:.0f} mg over {level:.2f} mg of noise"


def arrival(rng: random.Random, onset: int, n: int, level: float | None = None,
            magnitude: float | None = None) -> tuple[list[float], float, float]:
    """(Z in mg, true vertical Pd in um, noise floor) of a P wave at sample ``onset``."""
    level = floor(rng) if level is None else level
    pd_cm = qg.pd_true_cm(rng.uniform(*qg.MAGNITUDE) if magnitude is None else magnitude,
                          rng.uniform(92, 145))
    pd_g = pd_cm / 100.0 / qg.G_M_S2
    z = noise(rng, n, level)
    for i in range(onset, n):
        z[i] += 1000.0 * qg.Z_SHARE * qg.p_acceleration_g((i - onset) / 100, pd_g, 0.0)
    return quantised(z), pd_cm * 1e4 * qg.z_pd_share(), level


def picked(z: list[float], onset: int) -> bool:
    r = ratios(z)
    pick = replay.specified_pick(r, replay.CONFIRM_L2)
    if pick is None or abs(pick - onset) > PICK_QUALIFY:
        return False
    first = pick + replay.QN_STA_GROUP_DELAY_SAMPLES
    return longest(r[:first]) < 100 and all(x >= 4.0 for x in r[first:first + MIN_ARRIVAL_RUN])


def detector(rng: random.Random) -> list[Case]:
    out: list[Case] = []
    for i, (seconds, least) in enumerate([(0.1, 0), (0.2, 0), (0.3, 51), (0.4, 60), (0.5, 60),
                                          (0.5, 70), (0.5, 80), (0.5, 96), (0.5, 96)]):
        z, text = burst(rng, seconds, least)
        out.append(Case(f"burst-{i + 1}", "detect", (1, f64(z)), (0, 0, 0),
                        show=f"{text}: no pick wanted (picks, pick_n, trigger_n)"))
    while sum(c.id.startswith("arrival") for c in out) < 6:
        onset = rng.randint(1500, 2000)
        z, _pd, level = arrival(rng, onset, onset + 420)
        if picked(z, onset):
            out.append(Case(
                f"arrival-{len(out) - 8}", "detect", (1, f64(z)),
                lambda v, at=onset: v[0] == 1 and abs(v[1] - at) <= PICK_TOL,
                show=f"a P at sample {onset} over {level:.2f} mg of noise: one pick within "
                     f"{PICK_TOL} samples of it wanted"))
    quiet, wave = [1.0] * 1200, [6.0] * 220
    return [
        *out,
        Case("quiet-before-1000", "detect", (0, f64([0.1] * 700 + [5.0] * 290)), (0, 0, 0),
             show="no pick before 1000 samples"),
        Case("one-pick-until-rearmed", "detect",
             (0, f64(quiet + wave + [4.5] * 100 + [14.0] * 190)), lambda v: v[0] == 1,
             show="the ratio was never below 1.5, one pick wanted"),
        Case("rearmed-below-1.5", "detect", (0, f64(quiet + wave + [1.0] * 220 + [14.0] * 210)),
             lambda v: v[0] == 2, show="the ratio fell below 1.5, a second pick wanted"),
        Case("flat-line-no-pick", "detect", (1, f64([1000.0] * 4500)), (0, 0, 0)),
    ]


def peaks(rng: random.Random) -> list[Case]:
    def close(want: float) -> Any:
        return lambda v: abs(v[0] - want) <= max(1.0, 0.03 * want)

    out = []
    for i in range(3):
        onset = rng.randint(1100, 1300)
        z, _pd, _level = arrival(rng, onset, onset + 100 + rng.randint(0, 300))
        want = 10 * replay.peak(replay.band_passed_mg([1000.0 * x for x in z]),  # type: ignore[misc]
                                onset, 100)
        out.append(Case(f"peak-{i + 1}", "pick_peak", (1, f64(z), onset), close(want),
                        show=f"{want:.0f} x 0.1 mg wanted"))
    first, high = rng.randint(1100, 1300), rng.uniform(20, 90)
    for name, at, want in (("sample-before", first - 1, 5.0), ("first-sample", first, high),
                           ("last-sample", first + 99, high), ("sample-after", first + 100, 5.0)):
        x = [5.0 if first <= i < first + 100 else 1.0 for i in range(first + 160)]
        x[at] = -high
        out.append(Case(f"peak-{name}", "pick_peak", (0, f64(x), first), close(10 * want),
                        show=f"{high:.0f} mg at sample {at}, the pick is sample {first}: "
                             f"{10 * want:.0f} x 0.1 mg wanted"))
    return out


def displacements(rng: random.Random) -> list[Case]:
    out: list[Case] = []

    def add(name: str, z: list[float], first: int, want: float, text: str) -> bool:
        ug = [1000.0 * x for x in z]
        for design, corner in replay.RIGHT_PD:  # every design the statement admits is right as well
            got = replay.peak(design(ug, corner), first, 300)  # type: ignore[arg-type]
            share = 0.75 if (design, corner) == (replay.displacement_um, 0.8) else 0.85
            if abs(math.log(got / want)) > share * math.log(PD_FACTOR):
                return False
        out.append(Case(name, "displacement", (f64(z), first),
                        lambda v: want / PD_FACTOR <= v[0] <= want * PD_FACTOR,
                        show=f"{text}: {want:.0f} um within a factor {PD_FACTOR} wanted"))
        return True

    for i, (level, magnitude) in enumerate([(None, None), (None, None), (0.60, 7.0), (1.20, 6.6),
                                            (1.20, 6.4)]):
        while True:
            onset = rng.randint(2000, 2400)
            z, want, noise_mg = arrival(rng, onset, onset + 310 + rng.randint(0, 80), level, magnitude)
            if add(f"pd-{i + 1}", z, onset + rng.randint(-5, 5), want,
                   f"a P over {noise_mg:.2f} mg of noise"):
                break
    # a stronger motion right behind the 3 s, and one in their last half second
    for name, start, factor in (("pd-after-the-window", 3.1, 1.0), ("pd-end-of-the-window", 2.3, 5.0)):
        while True:
            first, um = rng.randint(2000, 2300), rng.uniform(80, 200)

            def moved(k: int) -> float:
                """um * sin at 2 Hz from the pick on, growing fivefold in 0.25 s from ``start``."""
                u = k / 100
                rise = min(1.0, max(0.0, (u - start) / 0.25))
                return (0.0 if u < 0 else min(1.0, u / 0.3) ** 2 * math.sin(4 * math.pi * u)
                        * um * (1 + 4 * rise * rise * (3 - 2 * rise)))

            z = noise(rng, first + 390, 0.6)
            for i in range(first - 1, first + 390):
                k = i - first
                acc = (moved(k + 1) - 2 * moved(k) + moved(k - 1)) * 1e4  # um/s2
                z[i] += acc / (1000 * replay.G_M_S2)
            if add(name, quantised(z), first, um * factor, f"{um:.0f} um of 2 Hz, five times that "
                   f"from {start} s after the pick on"):
                break
    return out


def cases(rng: random.Random) -> list[Case]:
    return [*parser(rng), *detector(rng), *peaks(rng), *displacements(rng)]
