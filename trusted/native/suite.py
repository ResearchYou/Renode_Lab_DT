"""Cases of the PartiSafe host suite for the pure functions of ps_pure.c (SPEC section 7).

Expected values come from trusted/model/parti.py. Inputs are drawn with the run's
``random.SystemRandom``, so a table from an earlier report is worth nothing. The driver returns
raw values and labkit.hostjudge decides. The suite judges the table "The corners of the pure
functions" and nothing else: no size 0 for ps_region_size, no call of ps_after_fault after a
quarantine without a release, and at level 1 only the range of each wait.

A case's id starts with its function: size, legal, layout, classify or fault (ps_after_fault and
ps_release). The level is that of the build: compile ps_pure.c with -DPS_LEVEL=<level>.
"""

from __future__ import annotations

import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
for candidate in (HERE.parents[1] / "model", HERE.parents[2] / "trusted" / "model"):
    if (candidate / "parti.py").is_file() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))
import parti  # noqa: E402

from labkit.hostjudge import Case  # noqa: E402

QUARANTINE = 0xFFFFFFFF
KIND = {parti.MEMORY: 0, parti.OBJECT: 1, parti.STACK_F: 2, parti.OTHER: 3}   # enum ps_kind
WAIT_MS = {1: (0, parti.RESTART_MAX // 1000),
           2: (parti.BACKOFF_MIN // 1000, parti.BACKOFF_MAX // 1000)}
SRAM = 0x20000000

Region = tuple[int, int]        # base, size


def _size_cases(rng: random.Random) -> list[Case]:
    lengths = [1, 31, 32, 33, 64, 65, 200, 256, 257]
    lengths += [rng.randrange(1, 65537) for _ in range(8)]
    return [Case(f"size-{i:02d}-{n}", "size", (n,), parti.region_size(n))
            for i, n in enumerate(lengths)]


def _aligned(rng: random.Random, size: int) -> int:
    return SRAM + size * rng.randrange(1, 64)


def _legal_cases(rng: random.Random) -> list[Case]:
    rows: list[tuple[str, int, int]] = []
    for size in [32, 1 << 20] + [1 << rng.randrange(5, 21) for _ in range(6)]:
        rows.append(("right", _aligned(rng, size), size))
    rows.append(("size0", _aligned(rng, 32), 0))
    rows.append(("size16", _aligned(rng, 32), 16))
    rows.append(("size48", 768 * rng.randrange(1, 1000), 48))      # a multiple of 48, too
    for name in ("off32", "off32", "half", "half"):
        size = 1 << rng.randrange(7, 17)
        off = 32 if name == "off32" else size // 2
        rows.append((name, _aligned(rng, size) + off, size))
    size = 1 << rng.randrange(6, 17)
    rows.append(("off1", _aligned(rng, size) + 1, size))
    size = 3 << rng.randrange(5, 12)
    rows.append(("three", size * rng.randrange(1, 1000), size))
    size = 32 * rng.choice((5, 7, 25, 31))
    rows.append(("odd", size * rng.randrange(1, 1000), size))
    size = (1 << rng.randrange(6, 17)) + 32
    rows.append(("plus32", _aligned(rng, size), size))
    size = 1 << rng.randrange(1, 4)
    rows.append(("tiny", _aligned(rng, 32), size))
    return [Case(f"legal-{i:02d}-{name}", "legal", (base, size),
                 int(parti.region_legal(base, size))) for i, (name, base, size) in enumerate(rows)]


def _layouts(rng: random.Random) -> list[tuple[str, list[Region], list[Region]]]:
    size = 1 << rng.randrange(7, 13)
    base = SRAM + size * rng.randrange(16, 64)
    end = base + size
    grant: Region = (base, size)
    other: Region = (base + 4 * size, size)         # a second legal grant, clear of the first

    def length() -> int:
        return rng.randrange(2, 301)

    def clear(k: int) -> Region:
        """A kept range that neither grant comes near."""
        return (base + (8 + 2 * k) * size + rng.randrange(1, size // 2), rng.randrange(1, size // 2))

    n = rng.randrange(1, size - 40)
    inside = (base + n, rng.randrange(1, 32))
    a, b = length(), length()
    covering = (base - a, a + size + b)
    low = length()
    high = length()
    bad = rng.choice(((base, 48), (base + size // 2, size), (base, size + 32), (base, 16)))
    last = (other[0] + rng.randrange(0, size - 16), rng.randrange(1, 16))
    return [
        ("kept-inside-grant", [grant], [inside]),
        ("grant-inside-kept", [grant], [covering]),
        ("one-byte-low", [grant], [(base - low + 1, low)]),
        ("one-byte-high", [grant], [(end - 1, high)]),
        ("touching-low", [grant], [(base - low, low)]),
        ("touching-high", [grant], [(end, high)]),
        ("illegal-beside-legal", [bad, other], [clear(0)]),
        ("last-of-three", [grant, other], [clear(0), clear(1), last]),
        ("second-grant", [grant, other], [(other[0] - low + 1, low)]),
        ("no-kept", [grant, other], []),
        ("all-clear", [grant, other], [clear(0), clear(1), clear(2)]),
        ("illegal-no-kept", [(base + size // 2, size)], []),
    ]


def _layout_cases(rng: random.Random) -> list[Case]:
    out = []
    for i, (name, grants, keeps) in enumerate(_layouts(rng)):
        args = [len(grants), len(keeps)] + [x for region in grants + keeps for x in region]
        out.append(Case(f"layout-{i:02d}-{name}", "layout", tuple(args),
                        int(parti.layout_ok(grants, keeps))))
    return out


def _classify_cases() -> list[Case]:
    return [Case(f"classify-{r:02d}", "classify", (r,), KIND[parti.classify(r)])
            for r in range(41)]


# --- ps_after_fault and ps_release ----------------------------------------------------------
# A sequence is a list of fault times in ms, with None where the operator releases.

def _level1_sequences(rng: random.Random) -> list[tuple[str, list[int | None]]]:
    def times(n: int, start: int, gap) -> list[int | None]:
        out = [start]
        while len(out) < n:
            out.append(out[-1] + gap())
        return out

    out = [("close", times(rng.randrange(4, 7), rng.randrange(1, 100_000),
                           lambda: rng.randrange(1, 61)))]         # all within 300 ms
    for name in ("drawn-a", "drawn-b"):
        out.append((name, times(rng.randrange(4, 7), rng.randrange(1, 100_000),
                                lambda: rng.randrange(20, 1500))))
    return out


def _drawn_sequence(rng: random.Random) -> list[int | None]:
    """3..8 faults; a release follows every quarantine that is not the last call."""
    faults = rng.randrange(3, 9)
    t = rng.randrange(1, 100_000)
    seq: list[int | None] = []
    history: list[int] = []
    for i in range(faults):
        seq.append(t)
        history, quarantine = parti.after_fault(history, t)
        if i + 1 < faults and (quarantine or rng.randrange(8) == 0):
            seq.append(None)
            history = []
        t += rng.choice((rng.randrange(1, 500), rng.randrange(400, 700),
                         rng.randrange(1100, 5000)))
    return seq


def _level2_sequences(rng: random.Random) -> list[tuple[str, list[int | None]]]:
    def start() -> int:
        return rng.randrange(1, 100_000)

    t, d = start(), rng.randrange(1, 1000)
    exact = [t, t + d, t + 1000]
    t, d = start(), rng.randrange(1, 1001)
    over = [t, t + d, t + 1001]
    t, d = start(), rng.randrange(10, 400)
    released = [t, t + d, None, t + d + rng.randrange(10, 400)]
    t = start()
    again: list[int | None] = [t, t + rng.randrange(1, 300), t + rng.randrange(300, 500), None]
    slow = t + 500 + rng.randrange(1, 100)
    for _ in range(3):
        again.append(slow)
        slow += rng.randrange(501, 900)
    out = [("exactly-1000", exact), ("one-over", over), ("sliding", [0, 900, 1800, 1900]),
           ("release-forgets", released), ("release-after-quarantine", again)]
    return out + [(f"drawn-{i}", _drawn_sequence(rng)) for i in range(5)]


def _wait(lo: int, hi: int):
    def ok(values) -> bool:
        return len(values) == 1 and lo <= values[0] <= hi
    return ok


def _fault_cases(rng: random.Random, level: int) -> list[Case]:
    sequences = _level1_sequences(rng) if level == 1 else _level2_sequences(rng)
    lo, hi = WAIT_MS[level]
    out = []
    for i, (name, seq) in enumerate(sequences):
        group = f"fault-{i:02d}-{name}"
        history: list[int] = []
        for k, now in enumerate(seq):
            if now is None:
                out.append(Case(f"{group}-{k}-release", "release", (), (), group=group))
                history = []
                continue
            history, quarantine = parti.after_fault(history, now)
            if level == 2 and quarantine:
                expect, show = QUARANTINE, f"at {now} ms: want PS_QUARANTINE"
            else:
                expect, show = _wait(lo, hi), f"at {now} ms: want a wait of {lo}..{hi} ms"
            out.append(Case(f"{group}-{k}", "after_fault", (now,), expect, group=group, show=show))
    return out


def cases(rng: random.Random | None = None, level: int = 1) -> list[Case]:
    """All host-suite cases of a level, drawn anew at each call."""
    if level not in (1, 2):
        raise ValueError(f"level must be 1 or 2, not {level!r}")
    rng = rng if rng is not None else random.SystemRandom()
    return (_size_cases(rng) + _legal_cases(rng) + _layout_cases(rng) + _classify_cases()
            + _fault_cases(rng, level))
