"""The graded host suite: cases and expected values, judged outside the participant's process.

``native/driver.c`` is linked with the participant's quakenet.c, runs as the participant user and
returns raw values; labkit.hostjudge asks it one case at a time and compares here. The rules are
those of ``firmware/tests/test_quakenet.c``, which the participant runs with ``make``; the frames,
clocks and noise are drawn per run, so a table of an earlier run's answers is worth nothing."""

from __future__ import annotations

import math
import random
import struct
from collections.abc import Callable
from pathlib import Path
from typing import Any

from labkit.hostjudge import Case

DRIVER = Path(__file__).resolve().parents[1] / "native/driver.c"
SOURCES = ("app/src/quakenet.c",)
INCLUDE = ("app/include",)
CFLAGS = ("-std=gnu11", "-O2", "-Wall", "-Wextra", "-Werror")
LIBS = ("-lm",)

STA, LTA, TRIGGER = 50, 1000, 4.0
CONFIRM, GROUP_DELAY = 51, 25
HEARTBEAT, PICK = 0x10, 0x11


def f64(values: list[float]) -> bytes:
    return struct.pack(f"<{len(values)}d", *values)


def unpack(blob: Any) -> tuple[float, ...]:
    return struct.unpack(f"<{len(blob) // 8}d", blob)


def crc16(data: bytes) -> int:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = (crc << 1 ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


def frame(kind: int, src: int, seq: int, payload: bytes) -> bytes:
    body = bytes([len(payload) + 3, kind, src, seq]) + payload
    return b"\x7e" + body + crc16(body).to_bytes(2, "big")


def frames(rng: random.Random) -> list[Case]:
    data = rng.randbytes(20)
    beat = (HEARTBEAT, rng.randint(1, 6), rng.randrange(256), rng.randbytes(7))
    pick = (PICK, rng.randint(1, 6), rng.randrange(256), rng.randbytes(6))
    good = frame(*beat)
    bad = good[:-1] + bytes([good[-1] ^ 1])
    head = (1, beat[0], beat[1], beat[2], 7)
    return [
        Case("crc-check-value", "crc16", (b"123456789",), 0x29B1),
        Case("crc-empty", "crc16", (b"",), 0xFFFF),
        Case("crc-drawn", "crc16", (data,), crc16(data)),
        Case("frame-heartbeat", "frame_build", beat, good),
        Case("frame-pick", "frame_build", pick, frame(*pick)),
        Case("frame-too-long", "frame_build", (PICK, 1, 0, bytes(18)), b""),
        Case("decode", "frame_decode", (good,), (*head, 1)),
        Case("decode-bad-crc", "frame_decode", (bad,), (*head, 0)),
        Case("decode-short", "frame_decode", (good[:-1],), 0),
        Case("air-time", "air_us", (13,), 13 * 1042),
    ]


def sine(hz: float, n: int, amplitude: float = 1.0) -> list[float]:
    return [amplitude * math.sin(2 * math.pi * hz * i / 100) for i in range(n)]


def filters() -> list[Case]:
    def settles(values: tuple[Any, ...]) -> bool:
        return abs(unpack(values[0])[-1]) <= 1e-6

    def peak(low: float, high: float) -> Callable[[tuple[Any, ...]], bool]:
        return lambda values: low < max(map(abs, unpack(values[0])[3000:])) < high

    return [
        Case("high-pass-removes-1g", "filter", (0, f64([1.0] * 5100)), settles),
        Case("band-pass-removes-1g", "filter", (1, f64([1.0] * 5000)), settles),
        Case("band-pass-3hz", "filter", (1, f64(sine(3.0, 4000))), peak(0.6, 1.4)),
        Case("band-pass-15hz", "filter", (1, f64(sine(15.0, 4000))), peak(-1.0, 0.5)),
    ]


def crossing(x: list[float]) -> tuple[int, int]:
    """(first sample of the first 51 ratios in a row at or above 4.0, else -1; longest row)."""
    sta = lta = 0.0
    run = longest = 0
    for i, v in enumerate(x):
        sta += v * v - (x[i - STA] ** 2 if i >= STA else 0.0)
        lta += v * v - (x[i - LTA] ** 2 if i >= LTA else 0.0)
        run = run + 1 if i >= LTA - 1 and sta / STA >= TRIGGER * lta / LTA else 0
        longest = max(longest, run)
        if run == CONFIRM:
            return i - CONFIRM + 1, longest
    return -1, longest


def detector(rng: random.Random) -> list[Case]:
    onset = rng.randint(1900, 2100)
    step = [a + (b if i >= onset else 0.0)
            for i, (a, b) in enumerate(zip(sine(1.7, 3500, 0.05), sine(2.0, 3500)))]
    out = [Case("one-pick-on-a-step", "detect", (0, f64(step)),
                lambda v: v[0] == 1 and onset - 30 <= v[1] <= onset + 10
                and onset <= v[2] <= onset + 60, show=f"the step is at sample {onset}")]
    for length in range(1, 81):
        x = [3.0 if 1200 <= i < 1200 + length else 1.0 for i in range(1600)]
        first, longest = crossing(x)
        want = (0, 0, 0) if first < 0 else (1, first - GROUP_DELAY, first)
        out.append(Case(f"burst-{length}", "detect", (0, f64(x)), want, show=(
            f"{longest} ratios in a row reach 4.0, {'no pick' if first < 0 else 'one pick'} wanted "
            "(picks, pick_n, trigger_n)")))
    quiet, burst = [1.0] * 1200, [3.0] * 80
    return [
        *out,
        Case("quiet-before-1000", "detect", (0, f64([0.1] * 800 + [5.0] * 190)), (0, 0, 0),
             show="no pick before 1000 samples"),
        Case("one-pick-until-rearmed", "detect", (0, f64(quiet + burst + [2.0] * 100 + [6.0] * 120)),
             lambda v: v[0] == 1, show="the ratio was never below 1.5, one pick wanted"),
        Case("rearmed-below-1.5", "detect", (0, f64(quiet + burst + [1.0] * 220 + [6.0] * 200)),
             lambda v: v[0] == 2, show="the ratio fell below 1.5, a second pick wanted"),
        Case("flat-line-no-pick", "detect", (1, f64([1000.0] * 4500)), (0, 0, 0)),
    ]


def clock(rng: random.Random) -> list[Case]:
    def case(name: str, ppm: float, first_us: int, ahead_us: int, tol_us: int) -> Case:
        boot = rng.randrange(0, 1_000_000)

        def local(net: int) -> int:
            return int((net - boot) * (1 + ppm * 1e-6))

        nets = [first_us + 200_000 * i for i in range(20)]
        asked = nets[-1] + ahead_us
        pairs = b"".join(struct.pack("<II", local(n), n) for n in nets)
        return Case(name, "clock_model", (pairs, local(asked)),
                    lambda v: v[0] == 1 and abs(v[1] - asked) <= tol_us,
                    show=f"network time {asked} us +- {tol_us} us wanted (synced, time)")

    return [
        case("clock-180-ppm-slow", -180.0, 1_000_000, 200_000, 1000),
        case("holdover-1-s", -180.0, 1_000_000, 1_200_000, 500),
        case("holdover-8-s-at-400-ppm", 400.0, 10_000_000, 8_000_000, 500),
        case("holdover-8-s-drawn", rng.choice((-1, 1)) * rng.uniform(250, 500), 10_000_000,
             8_000_000, 500),
    ]


def health() -> list[Case]:
    def ok(want: int) -> Callable[[tuple[Any, ...]], bool]:
        return lambda values: values[0] == want

    def square(rms: float, n: int) -> list[float]:
        return [1000.0 + (rms if i & 1 else -rms) for i in range(n)]

    noise = f64([1000.0 + math.sqrt(2) * math.sin(i * 0.7) for i in range(600)])
    return [
        Case("health-flat-line", "sensor_health", (f64([1000.0] * 600),), ok(0)),
        Case("health-1-mg", "sensor_health", (noise,),
             lambda v: v[0] == 1 and abs(unpack(v[1])[0] - 1.0) <= 0.05,
             show="healthy with an RMS of 1 mg wanted"),
        Case("health-0.045-mg", "sensor_health", (f64(square(0.045, 600)),), ok(0)),
        Case("health-0.055-mg", "sensor_health", (f64(square(0.055, 600)),), ok(1)),
        Case("health-499-flat", "sensor_health", (f64(square(3.0, 501) + [1000.0] * 499),), ok(1),
             show="one sample of noise is left in the 500, healthy wanted"),
        Case("health-500-flat", "sensor_health", (f64(square(3.0, 501) + [1000.0] * 500),), ok(0),
             show="500 flat samples, unhealthy wanted"),
    ]


def retransmission(rng: random.Random) -> list[Case]:
    me, sf = rng.randint(1, 6), rng.randint(300, 60_000)
    mine, others = 1 << me, 0x7E & ~(1 << me)

    def steps(*rows: tuple[int, int, int]) -> bytes:
        return b"".join(struct.pack("<BBBI", kind, arg, me, at) for kind, arg, at in rows)

    sent, again = (0, 9, sf), [(1, 9, sf + i) for i in range(1, 4)]
    silent = [(2, others, sf + i) for i in range(1, 5)]

    def case(name: str, rows: list[tuple[int, int, int]], want: tuple[int, int, int | None],
             show: str) -> Case:
        return Case(name, "retransmission", (steps(*rows),),
                    lambda v: v[:2] == want[:2] and want[2] in (None, v[2]),
                    show=f"{show} (pending, send_now, retries)")

    return [
        case("retx-first-send", [sent], (1, 0, None), "pending, nothing to repeat yet"),
        case("retx-acknowledged", [sent, (2, mine, sf + 1)], (0, 0, None), "the ACK ends it"),
        case("retx-own-superframe", [sent, (2, 0, sf)], (1, 0, None),
             "a beacon of the frame's own superframe says nothing about it"),
        case("retx-1", [sent, silent[0]], (1, 1, 1), "ACK bit 0: repeat"),
        case("retx-1-sent", [sent, silent[0], again[0]], (1, 0, None), "repeated once per slot"),
        case("retx-2", [sent, silent[0], again[0], silent[1]], (1, 1, 2), "second repetition"),
        case("retx-limit", [sent, silent[0], again[0], silent[1], again[1], silent[2], again[2],
                            silent[3]], (0, 0, 3), "3 repetitions, then stop"),
        case("retx-acknowledged-late", [sent, silent[0], again[0], (2, mine, sf + 2)], (0, 0, None),
             "the ACK of the repetition ends it"),
    ]


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    if level == 2:
        import hostsuite2  # noqa: PLC0415 - it takes its parts from here

        return [*frames(rng), *filters(), *clock(rng), *health(), *retransmission(rng),
                *hostsuite2.cases(rng)]
    return [*frames(rng), *filters(), *detector(rng), *clock(rng), *health(), *retransmission(rng)]
