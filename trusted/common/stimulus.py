#!/usr/bin/env python3
"""What the seed of a run decides: pack, fault times and start phase (mirror of stimulus.h).

    stimulus.py <seed>           # the stimulus as text
    stimulus.py <seed> --words   # the words of struct stimulus, for the host twin
    stimulus.py <seed> --phase   # the start phase in us

Seed 0 is the fixed stimulus of the images up to bms12, with start phase 0. Every other value is
drawn from sha256("<seed>:<name>"), so adding a draw does not move the others. Each node of a run
logs `STIM seed=<n> sum=<hex>` over the words it uses; the validator computes the same words from
the seed and gives no verdict when the sums differ.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from collections.abc import Iterable
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import pack_ref  # noqa: E402

ADDRESS = 0x080FC004
MAGIC = 0x56435354
MAX_SEED = 0xFFFFFFFF
STIM_LINE = re.compile(r"^STIM seed=(\d+) sum=([0-9a-f]{8})$")
HOT, AGED = pack_ref.PACK_HOT_CELL, pack_ref.PACK_AGED_CELL
MODULE_3 = range(8, 12)
UNEVEN = 9  # cell 10 rests about 10 mV above its module, too little to be bled (15 mV)
F4_LENGTH_US = 800_000
BOOT_LINES = 200  # the STIM line follows `C READY`


def _fixed_caps() -> list[int]:
    return [10_000 if i == AGED else 20_000 for i in range(pack_ref.PACK_CELLS)]


def _fixed_socs() -> list[int]:
    return [4_400 if i == AGED else 8_800 if i == HOT else 7_000 for i in range(pack_ref.PACK_CELLS)]


@dataclass
class Stimulus:
    seed: int = 0
    phase_us: int = 0  # not among the words: the harness starts n0 this much later
    cap_mah: list[int] = field(default_factory=_fixed_caps)
    soc0_e4: list[int] = field(default_factory=_fixed_socs)
    f4_start_us: int = 22_000_000
    f5_after_us: int = 10_000_000
    f8_after_us: int = 10_150_000
    f9_after_us: int = 18_500_000
    f7_tick: int = 3_340
    f10_tick: int = 2_700
    plateau_tick: int = 0

    @property
    def f4_end_us(self) -> int:
        return self.f4_start_us + F4_LENGTH_US

    @property
    def f7_start_us(self) -> int:
        return self.f7_tick * 10_000

    def words(self) -> list[int]:
        """struct stimulus, in order, with its sum."""
        out = [MAGIC, self.seed, *self.cap_mah, *self.soc0_e4, self.f4_start_us, self.f4_end_us,
               self.f5_after_us, self.f8_after_us, self.f9_after_us, self.f7_tick, self.f10_tick, self.plateau_tick]
        h = 2166136261
        for word in out:
            h = ((h ^ word) * 16777619) & 0xFFFFFFFF
        return [*out, h]

    def pack_params(self) -> pack_ref.PackParams:
        params = pack_ref.pack_default_params()
        params.cap_ah = [mah / 1000.0 for mah in self.cap_mah]
        params.soc0 = [e4 / 10000.0 for e4 in self.soc0_e4]
        params.plateau_tick = self.plateau_tick
        return params


def draw(seed: int) -> Stimulus:
    """The ranges, and what each leaves of the limits, are in docs/INSTRUCTOR.md section 4."""
    if not 0 <= seed <= MAX_SEED:
        raise ValueError(f"the seed must be 0..{MAX_SEED}: {seed}")
    if seed == 0:
        return Stimulus()

    def pick(name: str, low: int, high: int) -> int:
        digest = hashlib.sha256(f"{seed}:{name}".encode()).digest()
        return low + int.from_bytes(digest[:8], "big") % (high - low + 1)

    caps = [mah + mah // 1000 * pick(f"cap{i}", -30, 30) for i, mah in enumerate(_fixed_caps())]
    caps[HOT] = 20_000  # its capacity moves the peak of the charge, which has 27 mV to the next step
    for i in MODULE_3:  # one capacity, so that the charge keeps the distance of cell 10
        caps[i] = caps[MODULE_3[0]]
    ordinary = pick("charge", 6_930, 7_000)  # 72 % is the nominal charge; lower and a right BMU is over 3.75 points off
    socs = [ordinary] * pack_ref.PACK_CELLS
    socs[UNEVEN] += 110
    socs[AGED] = _fixed_socs()[AGED]
    socs[HOT] = pick("charge13", 8_770, 8_830)
    f5 = 10_000_000 + 10_000 * pick("f5", 0, 200)
    f7 = pick("f7", 3_340, 3_390)
    return Stimulus(
        seed=seed, phase_us=100 * pick("phase", 0, 999), cap_mah=caps, soc0_e4=socs,
        f4_start_us=21_600_000 + 10_000 * pick("f4", 0, 140), f5_after_us=f5,
        f8_after_us=f5 + 10_000 * pick("f8", 15, 50), f9_after_us=18_000_000 + 10_000 * pick("f9", 0, 130),
        f7_tick=f7, f10_tick=pick("f10", 2_670, 2_730),
        plateau_tick=f7 + 25)


def node_line(lines: Iterable[str]) -> tuple[int, str] | None:
    """(seed, sum) of a node's STIM line; None for a node that logged none (images up to bms12)."""
    found = next((m for m in map(STIM_LINE.match, islice(lines, BOOT_LINES)) if m), None)
    return (int(found[1]), found[2]) if found else None


def of_run(nodes: Iterable[Iterable[str]]) -> tuple[Stimulus, str | None]:
    """The stimulus of a run from the lines of its trusted nodes, and what is wrong with it."""
    seen = {node_line(lines) for lines in nodes}
    if seen <= {None}:
        return Stimulus(), None
    if len(seen) != 1:
        return Stimulus(), "the trusted nodes do not agree on the seed of the run"
    seed, total = seen.pop()  # type: ignore[misc]
    stimulus = draw(seed)
    if f"{stimulus.words()[-1]:08x}" != total:
        return Stimulus(), f"the trusted nodes did not use the stimulus of seed {seed}"
    return stimulus, None


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("seed", type=int)
    parser.add_argument("--words", action="store_true")
    parser.add_argument("--phase", action="store_true")
    args = parser.parse_args()
    if not 0 <= args.seed <= MAX_SEED:
        parser.error(f"BMS_SEED must be 0..{MAX_SEED}: {args.seed}")
    stimulus = draw(args.seed)
    print(*stimulus.words() if args.words else [stimulus.phase_us] if args.phase else [stimulus])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
