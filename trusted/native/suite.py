"""Host suite of the pure functions (SPEC section 7): its worked examples and drawn cases.

The rings are only those a correct firmware can leave (empty, partly filled, full in order, one
slot torn where the next write was going), so no case pins a next-slot rule. Expected values are
the model's (trusted/model/watch.py).
"""
from __future__ import annotations

import os
import random
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "trusted/model"), os.environ.get("LABKIT_DIR", "/opt/labkit")]
import watch  # noqa: E402
from labkit.hostjudge import Case  # noqa: E402

ILLEGAL = {"kind": 1, "pc": 0x08000404, "lr": 0x08000711, "context": 0, "job": 2, "code": 0}
PANIC = {"kind": 2, "pc": 0x08003012, "lr": 0x08000815, "context": 0, "job": 3, "code": 17}


def pack(words) -> bytes:
    return struct.pack("<%dI" % len(words), *words)


def fault(rng: random.Random) -> dict:
    kind = rng.randrange(1, 6)
    return {"kind": kind, "pc": 0 if kind > 2 else rng.randrange(2**32), "lr": 0 if kind > 2 else rng.randrange(2**32),
            "context": rng.randrange(2), "job": rng.randrange(100), "code": rng.randrange(251) if kind == 2 else 0}


def ring(rng: random.Random, records: int, torn: bool) -> list[int]:
    """The ring after `records` crashes from a drawn first number, then optionally one torn write."""
    store = [0] * watch.RING_WORDS
    first = rng.randrange(1, 1000)

    def put(rec, words):
        at = watch.sw_next_slot(store) * watch.REC_WORDS
        store[at:at + words] = rec[:words]

    for i in range(records):
        put(watch.sw_record_build(first + i, fault(rng)), watch.REC_WORDS)
    if torn:
        put(watch.sw_record_build(first + records, fault(rng)), rng.randrange(2, watch.REC_WORDS - 1))
    return store


def cases(rng: random.Random, level: int = 1) -> list[Case]:
    out: list[Case] = []

    def add(name, call, args, expect):
        out.append(Case(name, call, tuple(args), expect))

    def check(name, words):
        add(f"sw_check {name}", "sw_check", [pack(words)], watch.sw_check(words))

    check("one zero word", [0])
    check("the magic", [watch.MAGIC])
    check("1 2", [1, 2])
    for i in range(4):
        check(f"drawn {i}", [rng.randrange(2**32) for _ in range(rng.randrange(1, 10))])

    def build(name, seq, f):
        add(f"sw_record_build {name}", "sw_record_build",
            [seq, *(f[k] for k in ("kind", "pc", "lr", "context", "job", "code"))],
            pack(watch.sw_record_build(seq, f)))

    build("record 1", 1, ILLEGAL)
    build("record 7", 7, PANIC)
    for i in range(4):
        build(f"drawn {i}", rng.randrange(1, 10**6), fault(rng))

    if level >= 2:
        silent = {"kind": 5, "pc": 0, "lr": 0, "context": 0, "job": 42, "code": 0}
        build("record 8, a silent death", 8, silent)

    def valid(name, words):
        add(f"sw_record_valid {name}", "sw_record_valid", [pack(words)], int(watch.sw_record_valid(words)))

    rec1 = watch.sw_record_build(1, ILLEGAL)
    valid("record 1", rec1)
    valid("nine zero words", [0] * 9)
    for i in range(6):
        words = watch.sw_record_build(rng.randrange(1, 1000), fault(rng))
        valid(f"drawn {i}", words)
        words = list(words)
        words[rng.randrange(9)] ^= 1 << rng.randrange(32)
        valid(f"drawn {i} with one bit changed", words)

    shapes = [("empty", 0, False), ("one torn write only", 0, True), ("two records", 2, False),
              ("full", 4, False), ("gone round", 6, False), ("gone round, torn", 6, True)]
    shapes += [(f"drawn {i}", rng.randrange(0, 12), rng.random() < 0.5) for i in range(8)]
    for name, records, torn in shapes:
        store = ring(rng, records, torn)
        newest = watch.sw_newest(store)
        add(f"sw_newest {name}", "sw_newest", [pack(store)], -1 if newest is None else newest)
        add(f"sw_next_slot {name}", "sw_next_slot", [pack(store)], watch.sw_next_slot(store))

    def frame(name, rec):
        add(f"sw_boot_frame {name}", "sw_boot_frame", [int(rec is not None), pack(rec or [0] * 9)],
            watch.sw_boot_frame(rec))

    frame("no record", None)
    frame("record 1", rec1)
    frame("record 7", watch.sw_record_build(7, PANIC))
    for i in range(3):
        frame(f"drawn {i}", watch.sw_record_build(rng.randrange(1, 10**6), fault(rng)))
    return out
