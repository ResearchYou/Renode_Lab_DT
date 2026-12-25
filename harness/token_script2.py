#!/usr/bin/env python3
"""The host script of level 2 (the course's level 2.1): the replay rules, no power cut.

As in token_script.py, every nonce, challenge and sequence number is drawn after the build.
The low nonce comes when the ring holds 7 pairs, the largest number that is not full.
"""

from __future__ import annotations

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


def build(seed: int) -> list[ts.Request]:
    return ts.build(seed, ROWS, cut_after=())


def write_run(seed: int, out: Path) -> None:
    (out / "script.txt").write_text(ts.script_text(build(seed)), encoding="ascii")
    ts.write_ram_fill(out)
