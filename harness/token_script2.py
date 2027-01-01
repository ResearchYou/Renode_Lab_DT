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

DRAWN_CHECK = ts.DRAWN_CHECK
DRAWN_REPLAYS = ts.DRAWN_REPLAYS
# Places are gaps after a printed request. The last printed request stays the last request.
GAPS = tuple(range(2, len(ROWS)))            # after requests 2 .. 30
EARLY = tuple(range(2, 7))                   # before request 7
MIDDLE = tuple(range(17, 24))                # between requests 16 and 24
LATE = tuple(range(29, len(ROWS)))           # after request 28, before requests 30 and 31
MAX_PER_GAP = 2                              # two may follow each other
# Twin places: gaps right before the printed requests 12, 13 and 25, which are accepted
# although their nonce is already in the ring.
TWIN_GAPS = (11, 12, 24)
NON_TWIN = tuple(gap for gap in GAPS if gap not in TWIN_GAPS)


def drawn_label(after: int) -> str:
    return ts.drawn_label(after)


def _places(rng: random.Random) -> list[int]:
    """Eight gap positions, twin places included, with the corner rules of yk21.

    The count at each twin place is 0, 1 or 2, drawn uniformly over every combination that
    leaves room for the four corner draws (one before 7, two between 16 and 24, one after 28).
    """
    combos = [(a, b, c) for a in range(3) for b in range(3) for c in range(3)
              if (a, b, c) != (0, 0, 0) and a + b + c <= 4]
    counts: Counter = Counter(dict(zip(TWIN_GAPS, rng.choice(combos))))
    left = DRAWN_REPLAYS - sum(counts.values())
    # The corner rules of yk21: at least one early, two in the middle, one late.
    counts[rng.choice(EARLY)] += 1
    for _ in range(2):
        counts[rng.choice(MIDDLE)] += 1
    counts[rng.choice(LATE)] += 1
    left -= 4
    pool = [gap for gap in NON_TWIN for _ in range(MAX_PER_GAP - counts[gap])]
    for gap in rng.sample(pool, left):
        counts[gap] += 1
    return sorted(counts.elements())


def twin_counts(requests: list[ts.Request]) -> tuple[int, int, int]:
    """(count before 12, before 13, before 25) of the drawn replays."""
    counts = Counter(r.drawn_after for r in requests if r.drawn_after is not None)
    return tuple(counts[gap] for gap in TWIN_GAPS)


def build(seed: int) -> list[ts.Request]:
    # The printed rows keep the same drawn base nonce and challenges as on yk20/yk21; their
    # sequence numbers are those of the whole script now.
    printed, first_seq = ts.printed_requests(seed, ROWS, cut_after=())
    rng = random.Random(f"yubikey-drawn-{seed}")
    places = _places(rng)
    at_gap = Counter(places)
    requests: list[ts.Request] = []
    for number, request in enumerate(printed, 1):
        requests.append(request)
        if not at_gap[number]:
            continue
        ring = ts.ring_after(printed, number)
        following = printed[number] if number < len(printed) else None
        for _ in range(at_gap[number]):
            if number in TWIN_GAPS:
                candidates = [r for r in ring if r.nonce == following.nonce]
                source = rng.choice(candidates)
            else:
                source = rng.choice(ring)
            requests.append(ts.Request(
                drawn_label(number), 0, CMD_AUTH, source.nonce, source.challenge, True,
                "ERR_REPLAY", "", False, drawn_after=number, twin=number in TWIN_GAPS,
                source=source.label))
    return ts.number_requests(requests, first_seq, rng)


def write_run(seed: int, out: Path) -> None:
    (out / "script.txt").write_text(ts.script_text(build(seed)), encoding="ascii")
    ts.write_ram_fill(out)
