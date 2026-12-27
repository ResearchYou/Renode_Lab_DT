"""The token chain and the step mix, in Python. trusted/renode/OvenBench.cs computes the same.

cage.py (the host model in the hub) has no token chain: this file is its Python side.
"""
from __future__ import annotations

import hashlib

TOKEN_MASK = 0x1FFFFFFF
M32 = 0xFFFFFFFF


def key_of(seed: int) -> int:
    return int.from_bytes(hashlib.sha256(b"timecage-key %d" % seed).digest()[:4], "big")


def token(key: int, j: int, n: int, k: int) -> int:
    """x = H(key, j, n, k), without the flag bits."""
    h = key
    for v in (j, n, k):
        h = ((h ^ v) * 0x9E3779B1) & M32
        h ^= h >> 15
        h = (h * 0x85EBCA77) & M32
        h ^= h >> 13
    return h & TOKEN_MASK


def mix(x: int, iters: int) -> int:
    """The work of one step (cage.c, cage_mix)."""
    for i in range(iters):
        x = ((x ^ (x >> 15)) * 0x2C1B3C6D + i) & M32
    return x
