"""What one run draws: the recording the codec plays into the cabinet, and where its passages are.

    python3 gv_plan.py SEED capture.s16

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
SECONDS = 12
SPEECH_BAND = (300.0, 3400.0)


@dataclass(frozen=True)
class Passage:
    name: str               # as the statement and the report call it
    kind: str               # silence, announcement, loud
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
    def __init__(self, seed: int) -> None:
        self.seed = seed
        r = random.Random(seed)
        self.whine_hz = r.uniform(5000, 7000)
        self.square_hz = r.uniform(700, 1100)
        shift = r.randrange(1, BLOCK)       # so that no passage begins on the edge of a block
        self.samples = SECONDS * FS

        def passage(name: str, kind: str, start: float, end: float, **levels: float) -> Passage:
            return Passage(name, kind, int(start * FS) + (shift if start else 0), int(end * FS) + (shift if end < SECONDS else 0), **levels)

        self.passages = [
            passage("silence at the start", "silence", 0, 1),
            passage("first announcement", "announcement", 1, 4, level_db=-20, whine_db=-20),
            passage("silence between", "silence", 4, 6),
            passage("loud passage", "loud", 6, 8),
            passage("quiet announcement", "announcement", 8, 12, level_db=-30, whine_db=-20),
        ]
        self.capture = self._record(r)

    @property
    def bursts(self) -> int:
        return self.samples // BURST

    def _record(self, r: random.Random) -> array:
        x = [0.0] * self.samples
        for p in self.passages:
            n = p.end - p.start
            if p.kind == "announcement":
                step = 2 * math.pi * self.whine_hz / FS
                phase = r.uniform(0, 2 * math.pi)
                loud, whine = amplitude(p.level_db), amplitude(p.whine_db) * math.sqrt(2)
                x[p.start:p.end] = [loud * v + whine * math.sin(step * i + phase) for i, v in enumerate(speech(r, n))]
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
    save(Plan(int(sys.argv[1])).capture, Path(sys.argv[2]))
