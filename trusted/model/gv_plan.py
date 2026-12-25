"""What one run draws: the recording the codec plays into the cabinet, and where its passages are.

    python3 gv_plan.py SEED capture.s16 [LEVEL]

Everything comes from the seed and is written before Renode starts; nothing reacts to the firmware.
Standard library only, so that the author's machine and the image draw alike.
"""

from __future__ import annotations

import math
import random
import sys
from array import array
from dataclasses import dataclass
from pathlib import Path

FS = 16000
BLOCK = 128                 # samples of a half
BURST = 16                  # samples of a millisecond
FULL = 32768.0              # rms of 0 dBFS
SECONDS = {1: 12, 2: 16}  # of a level
UNITY = 4096                # the gain 1.0 (q12)
HUM_DB = {1: ((1, -20.0),), 2: ((1, -20.0), (3, -26.0), (5, -30.0))}    # harmonic of the grid, level
SPEECH_BAND = (300.0, 3400.0)


@dataclass(frozen=True)
class Passage:
    name: str               # as the statement and the report call it
    kind: str               # silence, announcement, loud, losses
    start: int              # sample
    end: int
    level_db: float = 0.0   # rms of the announcement
    whine_db: float = 0.0


def amplitude(db: float) -> float:
    return 10 ** (db / 20) * FULL


def rms_db(values) -> float:
    """Level of an rms in dBFS, -180 for silence."""
    values = list(values)
    mean = sum(v * v for v in values) / len(values)
    return max(-180.0, 10 * math.log10(mean / FULL ** 2)) if mean else -180.0


def _biquad(x: list[float], b: tuple[float, float, float], a: tuple[float, float]) -> list[float]:
    s1 = s2 = 0.0
    out = []
    for v in x:
        y = b[0] * v + s1
        s1 = b[1] * v - a[0] * y + s2
        s2 = b[2] * v - a[1] * y
        out.append(y)
    return out


def _butterworth(x: list[float], hz: float, high: bool) -> list[float]:
    """Fourth order: two sections."""
    c = math.cos(2 * math.pi * hz / FS)
    s = math.sin(2 * math.pi * hz / FS)
    for q in (0.54119610, 1.30656296):
        alpha = s / (2 * q)
        a0 = 1 + alpha
        edge = (1 + c) / 2 if high else (1 - c) / 2
        mid = -(1 + c) if high else 1 - c
        x = _biquad(x, (edge / a0, mid / a0, edge / a0), (-2 * c / a0, (1 - alpha) / a0))
    return x


def speech(r: random.Random, n: int) -> list[float]:
    """A stand-in for speech with rms 1: noise from 300 to 3,400 Hz, four syllables a second."""
    phase = r.uniform(0, 2 * math.pi)
    x = [r.gauss(0, 1) for _ in range(n)]
    x = _butterworth(_butterworth(x, SPEECH_BAND[0], True), SPEECH_BAND[1], False)
    x = [v * (0.6 + 0.4 * math.sin(2 * math.pi * 4 * i / FS + phase)) for i, v in enumerate(x)]
    size = math.sqrt(sum(v * v for v in x) / n)
    return [v / size for v in x]


class Plan:
    def __init__(self, seed: int, level: int = 1) -> None:
        self.seed, self.level = seed, level
        seconds = SECONDS[level]
        r = random.Random(seed)
        self.whine_hz = r.uniform(5000, 7000)
        self.square_hz = r.uniform(700, 1100)
        shift = r.randrange(1, BLOCK)       # so that no passage begins on the edge of a block
        self.grid_hz = r.uniform(49.8, 50.2)
        self.samples = seconds * FS

        def passage(name: str, kind: str, start: float, end: float, **levels: float) -> Passage:
            return Passage(name, kind, int(start * FS) + (shift if start else 0), int(end * FS) + (shift if end < seconds else 0), **levels)

        self.passages = [
            passage("silence at the start", "silence", 0, 1),
            passage("first announcement", "announcement", 1, 4, level_db=-20, whine_db=-20),
            passage("silence between", "silence", 4, 6),
            passage("loud passage", "loud", 6, 8),
            passage("quiet announcement", "announcement", 8, 12, level_db=-30, whine_db=-20),
        ]
        self.gains: list[tuple[int, int]] = []              # (first burst, gain in q12)
        self.losses: list[tuple[int, int, int]] = []        # (not before this burst, position in the buffer, bursts)
        if level == 2:
            self.passages.append(passage("announcement with power cuts", "losses", 12, 16, level_db=-20, whine_db=-20))
            self._events(r)
        self.capture = self._record(r)

    def _events(self, r: random.Random) -> None:
        """Gain changes and clock losses. Values that would let a wrong solution pass by luck are not left to it:
        one step goes from one extreme to the other, and one loss comes in each half, one of them while the
        firmware works on a block."""
        low, high = r.choice((1024, 2048)), r.choice((4096, 8192))
        ends = [1024, 8192]
        if high == ends[0] or r.random() < 0.5:
            ends.reverse()
        if ends[0] == high:
            high = 12288 - high                             # 4096 for 8192
        last = [2048, 4096]
        r.shuffle(last)
        for at, gain in zip((7.0, 8.5, 9.2, 9.9, 10.6, 11.3), (low, high, *ends, *last)):
            self.gains.append((int(at * 1000) + r.randrange(300), gain))
        parts = [r.choice((1, 2)), r.choice((4, 5, 6))]     # bursts of the half that were already written
        r.shuffle(parts)
        for half, (at, part) in enumerate(zip((13.0, 14.4), parts)):
            self.losses.append((int(at * 1000) + r.randrange(400), 8 * half + part, r.randint(30, 60)))

    def gain_at(self, tick: int) -> int:
        return ([UNITY] + [gain for first, gain in self.gains if first <= tick])[-1]

    @property
    def hum_hz(self) -> list[float]:
        return [k * self.grid_hz for k, _ in HUM_DB[self.level]]

    @property
    def bursts(self) -> int:
        return self.samples // BURST

    def _record(self, r: random.Random) -> array:
        x = [0.0] * self.samples
        for p in self.passages:
            n = p.end - p.start
            if p.kind in ("announcement", "losses"):
                step = 2 * math.pi * self.whine_hz / FS
                phase = r.uniform(0, 2 * math.pi)
                loud, whine = amplitude(p.level_db), amplitude(p.whine_db) * math.sqrt(2)
                x[p.start:p.end] = [loud * v + whine * math.sin(step * i + phase) for i, v in enumerate(speech(r, n))]
                for hz, (_, db) in zip(self.hum_hz, HUM_DB[self.level]):
                    step, phase, hum = 2 * math.pi * hz / FS, r.uniform(0, 2 * math.pi), amplitude(db) * math.sqrt(2)
                    x[p.start:p.end] = [v + hum * math.sin(step * i + phase) for i, v in enumerate(x[p.start:p.end])]
            elif p.kind == "loud":
                step = 2 * math.pi * self.square_hz / FS
                x[p.start:p.end] = [32767.0 if math.sin(step * i + 0.1) >= 0 else -32767.0 for i in range(n)]
        return array("h", (max(-32768, min(32767, round(v))) for v in x))


def save(samples: array, path: Path) -> Path:
    data = array("h", samples)
    if sys.byteorder == "big":
        data.byteswap()
    Path(path).write_bytes(data.tobytes())
    return Path(path)


def load(path: Path) -> array:
    data = array("h", Path(path).read_bytes())
    if sys.byteorder == "big":
        data.byteswap()
    return data


if __name__ == "__main__":
    save(Plan(int(sys.argv[1]), int((sys.argv[3:] or [1])[0])).capture, Path(sys.argv[2]))
