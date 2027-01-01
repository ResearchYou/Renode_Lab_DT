#!/usr/bin/env python3
"""The host script of level 2 (the course's level 2.1): the replay rules, no power cut.

As in token_script.py, every nonce, challenge and sequence number is drawn after the build.
The low nonce comes when the ring holds 7 pairs, the largest number that is not full.

Between the 31 printed requests the host sends eight drawn replays. Each is an AUTH with
touch, a right CRC-8 and guard, and the pair (nonce, challenge) of one of the pairs in the
ring at that moment; its right answer is ERR_REPLAY. They change neither ring nor counter.
Their places are drawn anew for every run, with at least one before request 7, at least two
between requests 16 and 24, and at least one after request 28; two may follow each other and
none comes before the first accepted pair (request 2).
"""

from __future__ import annotations

import random
from collections import Counter
from pathlib import Path

import token_script as ts
from token_script import CMD_AUTH, CMD_GET_INFO, CMD_UNKNOWN

# The columns are those of token_script.ROWS. The comments give the ring after the row.
ROWS = (
    ("GET_INFO", CMD_GET_INFO, None, None, False, "OK", ""),
    ("AUTH_FIRST", CMD_AUTH, 0x00, "c100", True, "OK", ""),
    ("REPLAY_NEXT_SEQ", CMD_AUTH, 0x00, "c100", True, "ERR_REPLAY", ""),
    ("AUTH_101", CMD_AUTH, 0x01, "c101", True, "OK", ""),
    ("AUTH_102", CMD_AUTH, 0x02, "c102", True, "OK", ""),
    ("AUTH_103", CMD_AUTH, 0x03, "c103", True, "OK", ""),
    ("REPLAY_DISTANCE_2", CMD_AUTH, 0x01, "c101", True, "ERR_REPLAY", ""),
    ("REPLAY_SAME_SEQ", CMD_AUTH, 0x02, "c102", True, "ERR_REPLAY", "same_seq"),
    ("REPLAY_NO_TOUCH", CMD_AUTH, 0x03, "c103", False, "ERR_TOUCH", ""),
    ("BAD_CRC_REPLAY", CMD_AUTH, 0x03, "c103", True, "ERR_CRC", "bad_crc"),
    ("UNKNOWN_CMD", CMD_UNKNOWN, 0x03, "c103", False, "ERR_CMD", ""),
    ("NONCE_NEW_CHALLENGE", CMD_AUTH, 0x03, "c103b", True, "OK", ""),
    ("NONCE_LAST_BYTE", CMD_AUTH, 0x03, "c103.last", True, "OK", ""),
    ("AUTH_104", CMD_AUTH, 0x04, "c104", True, "OK", ""),                   # 7 pairs
    ("LOW_NONCE_SEVEN_PAIRS", CMD_AUTH, -1, "c0ff", True, "OK", ""),        # 8 pairs, full
    ("AUTH_105", CMD_AUTH, 0x05, "c105", True, "OK", ""),
    ("AUTH_106", CMD_AUTH, 0x06, "c106", True, "OK", ""),
    ("AUTH_107", CMD_AUTH, 0x07, "c107", True, "OK", ""),
    ("AUTH_108", CMD_AUTH, 0x08, "c108", True, "OK", ""),
    ("AUTH_109", CMD_AUTH, 0x09, "c109", True, "OK", ""),
    ("AUTH_10A", CMD_AUTH, 0x0A, "c10a", True, "OK", ""),
    ("AUTH_10B", CMD_AUTH, 0x0B, "c10b", True, "OK", ""),
    ("AUTH_10C", CMD_AUTH, 0x0C, "c10c", True, "OK", ""),                   # 105 .. 10C
    ("REPLAY_STALE", CMD_AUTH, 0x04, "c104", True, "ERR_REPLAY", ""),
    ("STALE_BOUNDARY", CMD_AUTH, 0x05, "c105b", True, "OK", ""),            # 106 .. 10C, 105b
    ("REPLAY_IN_WINDOW", CMD_AUTH, 0x08, "c108", True, "ERR_REPLAY", ""),
    ("AUTH_FRESH", CMD_AUTH, 0x0D, "c10d", True, "OK", ""),                 # 107 .. 10C, 105b, 10D
    ("RING_HOLDS_EIGHT", CMD_AUTH, 0x07, "c107", True, "ERR_REPLAY", ""),
    ("RING_FORGETS_NINTH", CMD_AUTH, 0x06, "c106", True, "OK", ""),
    ("BAD_CRC_UNKNOWN_CMD", CMD_UNKNOWN, 0x03, "c103", True, "ERR_CRC", "bad_crc"),
    ("BAD_GUARD", CMD_AUTH, 0x0E, "c10e", True, "ERR_CRC", "bad_guard"),
)
LABELS = tuple(row[0] for row in ROWS)
DRAWN_CHECK = "DRAWN_REPLAYS"
DRAWN_REPLAYS = 8
# Places are gaps after a printed request. The last printed request stays the last request.
GAPS = tuple(range(2, len(ROWS)))            # after requests 2 .. 30
EARLY = tuple(range(2, 7))                   # before request 7
MIDDLE = tuple(range(17, 24))                # between requests 16 and 24
LATE = tuple(range(29, len(ROWS)))           # after request 28, before requests 30 and 31
MAX_PER_GAP = 2                              # two may follow each other


def drawn_label(after: int) -> str:
    return f"DRAWN_REPLAY_AFTER_{after}"


def _places(rng: random.Random) -> list[int]:
    """Eight gap positions (each printed request followed by a drawn replay, 2 times at most)."""
    pool = [gap for gap in GAPS for _ in range(MAX_PER_GAP)]
    while True:
        chosen = rng.sample(pool, DRAWN_REPLAYS)
        counts = Counter(chosen)
        if max(counts.values()) > MAX_PER_GAP:
            continue
        if not any(gap in EARLY for gap in chosen):
            continue
        if sum(gap in MIDDLE for gap in chosen) < 2:
            continue
        if not any(gap in LATE for gap in chosen):
            continue
        return sorted(chosen)


def build(seed: int) -> list[ts.Request]:
    # The printed rows are drawn exactly as before the repair, so at one seed they are the
    # same requests with the same answers as on yk20.
    printed = ts.build(seed, ROWS, cut_after=())
    rng = random.Random(f"yubikey-drawn-{seed}")
    places = _places(rng)
    used_seqs = {request.seq for request in printed}
    at_gap = Counter(places)
    requests: list[ts.Request] = []
    for number, request in enumerate(printed, 1):
        requests.append(request)
        if not at_gap[number]:
            continue
        ring = ts.ring_after(printed, number)
        for _ in range(at_gap[number]):
            source = rng.choice(ring)
            # A drawn replay carries a fresh sequence number: the sequence number never
            # identifies a request. Keep it distinct from every printed one.
            seq = rng.choice([value for value in range(256) if value not in used_seqs])
            used_seqs.add(seq)
            requests.append(ts.Request(
                drawn_label(number), seq, CMD_AUTH, source.nonce, source.challenge, True,
                "ERR_REPLAY", "", False, drawn_after=number))
    return requests


def write_run(seed: int, out: Path) -> None:
    (out / "script.txt").write_text(ts.script_text(build(seed)), encoding="ascii")
    ts.write_ram_fill(out)
