#!/usr/bin/env python3
"""Arithmetic behind pinvault/SPEC.md section 3 (standard library only): python3 pin_numbers.py"""
import random
from math import comb

PINS, FREE, LOCK_S, SHIFT_S = 10 ** 6, 5, 30, 8 * 3600
CYCLES, REC_PER_PAGE, PAGES, ENDURANCE = 15, 256, 2, 10_000


def tail(n, k, p):
    return sum(comb(n, i) * p ** i * (1 - p) ** (n - i) for i in range(k, n + 1))


def guesses(seconds, free=FREE, lock=LOCK_S):
    return free + int(seconds // lock)


def quad_statistic(cost, cycles=CYCLES, p_isr=0.0, seed=1, draws=2000):
    """Worst |S| over draws. A cycle is four wrong entries in ABBA (even cycles) or BAAB (odd):
    A matches no leading digit, B matches g of 1..5. cost(position, matching, entry index) is in
    instructions; an interrupt adds 100 to 600 with probability p_isr per entry.
    D = B entries minus A entries; S = (median D over ABBA + median D over BAAB) / 4. For a
    constant-time compare every term that depends only on the position or the index cancels."""
    rng, worst, low = random.Random(seed), 0.0, 1e9
    for _ in range(draws):
        d = {0: [], 1: []}
        n = 0
        for c in range(2 * cycles):
            kind, g, sums = c % 2, rng.randint(1, 5), [0, 0]
            for pos, b in enumerate((0, 1, 1, 0) if kind == 0 else (1, 0, 0, 1)):
                t = cost(pos, g if b else 0, n)
                if rng.random() < p_isr:
                    t += rng.randint(100, 600)
                sums[b] += t
                n += 1
            n += 1  # the right PIN that ends the cycle
            d[kind].append(sums[1] - sums[0])
        med = [sorted(d[k])[cycles // 2] for k in (0, 1)]
        # position terms enter the two medians with opposite signs, the leak with the same sign
        s = abs(med[0] + med[1]) / 4
        worst, low = max(worst, s), min(low, s)
    return low, worst


if __name__ == "__main__":
    n = guesses(SHIFT_S)
    print(f"guesses in one 8 h shift: {n}, success {n / PINS:.2e}; without the lock at 4 entries/s: {4 * SHIFT_S / PINS:.3f}")
    print(f"30 s against 20 s lock: {guesses(SHIFT_S, lock=20) / PINS:.2e}; NIST's 100 failures reached after {(100 - FREE) * LOCK_S / 60:.1f} min")
    for p in (0.02, 0.05, 0.10):
        print(f"honest user, error rate {p}: lock-out on one visit {p ** FREE:.1e}, with a limit of 3: {p ** 3:.1e}")
    recs = 40 * 365 * 10 * 2
    print(f"records in 10 years: {recs}, erases per page {recs / REC_PER_PAGE / PAGES:.0f} of {ENDURANCE}; "
          f"least records per erase that lasts 10 years: {recs / ENDURANCE / PAGES:.1f}")
    print(f"P(8 or more of 15 cycles hit by an interrupt), 4 x 3 % per cycle: {tail(CYCLES, 8, 0.12):.1e}")
    base = lambda pos, g, i: 900 + 40 * (pos == 3) + 11 * i
    print("S, instructions per entry, lowest..highest of 2000 draws, 3 % of entries interrupted:")
    for name, extra in (("constant time, log scanned linearly", 0), ("1 instruction per matching digit", 1),
                        ("early exit of the probe, 6 per digit", 6)):
        lo, hi = quad_statistic(lambda pos, g, i: base(pos, g, i) + extra * g, p_isr=0.03)
        print(f"  {name:40s} {lo:6.2f} .. {hi:6.2f}")
