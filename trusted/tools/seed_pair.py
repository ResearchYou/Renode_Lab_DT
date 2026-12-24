#!/usr/bin/env python3
"""Deterministic seed helpers for the two-flight UnderDeck evaluation.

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


class DotNetRandom:
    """Port of .NET Framework System.Random (subtractive generator)."""

    def __init__(self, seed):
        self.seed_array = [0] * 56
        subtraction = 2147483647 if seed == -2147483648 else abs(int(seed))
        mj = MSEED - subtraction
        if mj < 0:
            mj += MBIG
        self.seed_array[55] = mj
        mk = 1
        for i in range(1, 55):
            ii = (21 * i) % 55
            self.seed_array[ii] = mk
            mk = mj - mk
            if mk < 0:
                mk += MBIG
            mj = self.seed_array[ii]
        for _ in range(4):
            for i in range(1, 56):
                self.seed_array[i] -= self.seed_array[1 + (i + 30) % 55]
                if self.seed_array[i] < 0:
                    self.seed_array[i] += MBIG
        self.inext = 0
        self.inextp = 21

    def _sample(self):
        inext = self.inext + 1
        if inext >= 56:
            inext = 1
        inextp = self.inextp + 1
        if inextp >= 56:
            inextp = 1
        ret = self.seed_array[inext] - self.seed_array[inextp]
        if ret == MBIG:
            ret -= 1
        if ret < 0:
            ret += MBIG
        self.seed_array[inext] = ret
        self.inext = inext
        self.inextp = inextp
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


def main(argv):
    if len(argv) == 2:
        print(second_seed(int(argv[1])))
        return 0
    if len(argv) == 3 and argv[1] == "kind":
        print(fault_kind(int(argv[2])))
        return 0
    print(__doc__.strip().splitlines()[-4], file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
