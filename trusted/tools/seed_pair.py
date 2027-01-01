#!/usr/bin/env python3
"""Deterministic seed helpers for the two-flight (three at level 2) UnderDeck evaluation.

The plant's System.Random(Seed) draws the barometer fault kind from the seventh
NextDouble() call.  This module ports the .NET legacy Random generator so the
entrypoint can choose the second flight's seed: the next seed after the first
one whose barometer fault kind is the other kind (normally seed + 1, since
consecutive seeds alternate except for about 10 % of seeds).

Usage:
    seed_pair.py SEED        print the second seed (other fault kind)
    seed_pair.py kind SEED   print "stuck" or "missing" for SEED
"""

import sys

MBIG = 2147483647
MSEED = 161803398


def _int32(value):
    """Two's complement wrap: .NET computes in 32-bit integers without overflow checks."""
    return (value + 0x80000000) % 0x100000000 - 0x80000000


class DotNetRandom:
    """Port of the seeded .NET System.Random (subtractive generator).

    For seeds above 161803398 the first entry is negative and stays so; adding MBIG there, as
    the usual descriptions of the algorithm do, gives another sequence than .NET.
    """

    def __init__(self, seed):
        self.seed_array = [0] * 56
        subtraction = MBIG if seed == -2147483648 else abs(int(seed))
        mj = MSEED - subtraction
        self.seed_array[55] = mj
        mk = 1
        for i in range(1, 55):
            ii = (21 * i) % 55
            self.seed_array[ii] = mk
            mk = _int32(mj - mk)
            if mk < 0:
                mk += MBIG
            mj = self.seed_array[ii]
        for _ in range(4):
            for i in range(1, 56):
                value = _int32(self.seed_array[i] - self.seed_array[1 + (i + 30) % 55])
                self.seed_array[i] = value + MBIG if value < 0 else value
        self.inext = 0
        self.inextp = 21

    def _sample(self):
        self.inext = self.inext % 55 + 1
        self.inextp = self.inextp % 55 + 1
        ret = _int32(self.seed_array[self.inext] - self.seed_array[self.inextp])
        if ret == MBIG:
            ret -= 1
        if ret < 0:
            ret += MBIG
        self.seed_array[self.inext] = ret
        return ret

    def next_double(self):
        return self._sample() * (1.0 / MBIG)


def fault_kind(seed):
    rng = DotNetRandom(seed)
    for _ in range(6):
        rng.next_double()
    return "missing" if rng.next_double() < 0.5 else "stuck"


def second_seed(seed):
    first = int(seed)
    if first < 1 or first >= 2147483647:
        raise ValueError("seed must be in 1..2147483646")
    kind = fault_kind(first)
    candidate = first + 1
    while candidate <= 2147483646 and fault_kind(candidate) == kind:
        candidate += 1
    if candidate > 2147483646:
        raise ValueError("no later seed with the other fault kind")
    return candidate


def third_seed(seed):
    third = second_seed(seed) + 1
    if third > 2147483646:
        raise ValueError("no later seed for the third flight")
    return third


def main(argv):
    if len(argv) == 2:
        print(second_seed(int(argv[1])))
        return 0
    if len(argv) == 3 and argv[1] == "third":
        print(third_seed(int(argv[2])))
        return 0
    if len(argv) == 3 and argv[1] == "kind":
        print(fault_kind(int(argv[2])))
        return 0
    print(__doc__.strip().splitlines()[-4], file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
