#!/usr/bin/env python3
"""The host script of one run: which requests are sent, and what a correct token answers.

The nonces, the challenges and the first sequence number are drawn from a seed after the
participant's firmware is built, so no firmware can hold an answer that was computed before
the run. The rule each row probes, and so the checks a wrong firmware fails, do not depend on
the draw.

    token_script.py --seed 7 --out /tmp/yk-run

writes script.txt (read by harness/renode/peripherals/MockUSBHIDHost.cs) and the RAM fill images.
"""

from __future__ import annotations

import argparse
import random
import struct
from dataclasses import dataclass
from pathlib import Path

REPORT_SIZE = 64
RING_SIZE = 8
CMD_GET_INFO = 0x01
CMD_AUTH = 0x02
CMD_UNKNOWN = 0x7F
STATUS = {"OK": 0, "ERR_CRC": 1, "ERR_CMD": 2, "ERR_TOUCH": 3, "ERR_REPLAY": 4}
STATUS_NAME = {code: name for name, code in STATUS.items()}
GET_INFO_MAC = b"YKMOCK1\x00\x01\x02" + bytes(22)

# The same bytes as resident_secret in firmware/main.c (the participant has them).
RESIDENT_SECRET = bytes.fromhex(
    "8d3477105ac91142a1e0632f9bd27c084491b635ef2019aa6cde03578814f12b")

# label, command, nonce offset from the drawn base, challenge name, touch, status, fault.
# "a.last" is challenge a with 0x01 XORed into its last byte. A wrong value is the nearest
# wrong value: REPLAY_STALE is one below the lowest nonce in the ring, STALE_BOUNDARY is that
# nonce, and a bad CRC-8 or guard differs from the right one in one bit.
ROWS = (
    ("GET_INFO", CMD_GET_INFO, None, None, False, "OK", ""),
    ("AUTH_FIRST", CMD_AUTH, 0x00, "c100", True, "OK", ""),
    ("REPLAY_NEXT_SEQ", CMD_AUTH, 0x00, "c100", True, "ERR_REPLAY", ""),
    ("AUTH_101", CMD_AUTH, 0x01, "c101", True, "OK", ""),
    ("AUTH_102", CMD_AUTH, 0x02, "c102", True, "OK", ""),
    ("AUTH_103", CMD_AUTH, 0x03, "c103", True, "OK", ""),
    ("LOW_NONCE_NOT_FULL", CMD_AUTH, -1, "c0ff", True, "OK", ""),
    ("REPLAY_DISTANCE_2", CMD_AUTH, 0x01, "c101", True, "ERR_REPLAY", ""),
    ("REPLAY_SAME_SEQ", CMD_AUTH, 0x02, "c102", True, "ERR_REPLAY", "same_seq"),
    ("REPLAY_NO_TOUCH", CMD_AUTH, 0x03, "c103", False, "ERR_TOUCH", ""),
    ("BAD_CRC_REPLAY", CMD_AUTH, 0x03, "c103", True, "ERR_CRC", "bad_crc"),
    ("UNKNOWN_CMD", CMD_UNKNOWN, 0x03, "c103", False, "ERR_CMD", ""),
    ("NONCE_NEW_CHALLENGE", CMD_AUTH, 0x03, "c103b", True, "OK", ""),
    ("NONCE_LAST_BYTE", CMD_AUTH, 0x03, "c103.last", True, "OK", ""),
    ("AUTH_104", CMD_AUTH, 0x04, "c104", True, "OK", ""),
    ("AUTH_105", CMD_AUTH, 0x05, "c105", True, "OK", ""),
    ("AUTH_106", CMD_AUTH, 0x06, "c106", True, "OK", ""),
    ("AUTH_107", CMD_AUTH, 0x07, "c107", True, "OK", ""),
    ("AUTH_108", CMD_AUTH, 0x08, "c108", True, "OK", ""),
    ("AUTH_109", CMD_AUTH, 0x09, "c109", True, "OK", ""),
    ("REPLAY_STALE", CMD_AUTH, 0x02, "c102", True, "ERR_REPLAY", ""),
    ("STALE_BOUNDARY", CMD_AUTH, 0x03, "c103c", True, "OK", ""),
    ("REPLAY_IN_WINDOW", CMD_AUTH, 0x04, "c104", True, "ERR_REPLAY", ""),
    ("AUTH_FRESH", CMD_AUTH, 0x0A, "c10a", True, "OK", ""),
    ("BAD_CRC_UNKNOWN_CMD", CMD_UNKNOWN, 0x03, "c103", True, "ERR_CRC", "bad_crc"),
    ("RING_HOLDS_EIGHT", CMD_AUTH, 0x04, "c104", True, "ERR_REPLAY", ""),
    ("RING_ORDER", CMD_AUTH, 0x09, "c109", True, "ERR_REPLAY", ""),
    ("BAD_GUARD", CMD_AUTH, 0x0B, "c10b", True, "ERR_CRC", "bad_guard"),
)
LABELS = tuple(row[0] for row in ROWS)
SAME_SEQ_AS = "AUTH_102"

# The power is cut after AUTH_103, with a ring that is not full, and after AUTH_109, with a
# full ring whose oldest pair is not in slot 0. The places are fixed: the check that fails
# for a lost counter is the first one after a cut, and it has to be the same on every run.
CUT_AFTER = ("AUTH_103", "AUTH_109")


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def lab_mac(nonce: int, challenge: bytes, counter: int) -> bytes:
    """make_lab_mac of firmware/main.c."""
    mask = 0xFFFFFFFF
    state = [0x243F6A88, 0x85A308D3, 0x13198A2E, 0x03707344,
             0xA4093822, 0x299F31D0, 0x082EFA98, 0xEC4E6C89]
    for i, word in enumerate(struct.unpack("<8I", RESIDENT_SECRET)):
        state[i] ^= word ^ nonce ^ counter
    for rnd in range(4):
        for i in range(32):
            lane = i & 7
            value = (state[lane] + challenge[i] + RESIDENT_SECRET[(i + rnd) & 31]) & mask
            bits = ((i + rnd) & 7) + 3
            value = ((value << bits) | (value >> (32 - bits))) & mask
            state[lane] = value ^ ((state[(lane + 1) & 7] + 0x9E3779B9 + rnd) & mask)
    return struct.pack("<8I", *state)


@dataclass(frozen=True)
class Request:
    label: str
    seq: int
    command: int
    nonce: int
    challenge: bytes
    touch: bool
    expected: str
    fault: str
    cut_after: bool
    drawn_after: int | None = None    # level 2: printed request this drawn replay followed

    @property
    def is_auth(self) -> bool:
        return self.command == CMD_AUTH

    def frame(self) -> bytes:
        body = bytes((0x59, 0x4B, 0x01, self.seq, self.command, 0))
        body += struct.pack("<I", self.nonce) + self.challenge + bytes(20)
        crc = crc8(body) ^ (0x01 if self.fault == "bad_crc" else 0)
        return body + bytes((crc, 0x7F if self.fault == "bad_guard" else 0x7E))


def build(seed: int, rows: tuple = ROWS, cut_after: tuple[str, ...] = CUT_AFTER) -> list[Request]:
    rng = random.Random(f"yubikey-{seed}")
    base = rng.randrange(0x00000100, 0x7FFFFF00)
    names = {row[3].split(".")[0] for row in rows if row[3]}
    challenges = {name: rng.randbytes(32) for name in sorted(names)}
    first_seq = rng.randrange(256)

    requests: list[Request] = []
    seqs: dict[str, int] = {}
    fresh = 0
    for label, command, offset, name, touch, expected, fault in rows:
        if fault == "same_seq":
            seq = seqs[SAME_SEQ_AS]
        else:
            seq = (first_seq + fresh) & 0xFF
            fresh += 1
        seqs[label] = seq
        challenge = rng.randbytes(32) if name is None else challenges[name.split(".")[0]]
        if name and name.endswith(".last"):
            challenge = challenge[:-1] + bytes((challenge[-1] ^ 0x01,))
        nonce = 0 if offset is None else base + offset
        requests.append(Request(label, seq, command, nonce, challenge, touch, expected, fault,
                                label in cut_after))
    return requests


def cut_rows(requests: list[Request]) -> list[int]:
    """1-based numbers of the requests a power cut follows."""
    return [number for number, req in enumerate(requests, 1) if req.cut_after]


def ring_after(requests: list[Request], count: int) -> list[Request]:
    """The accepted pairs a correct token remembers after the first `count` requests."""
    accepted = [r for r in requests[:count] if r.is_auth and r.expected == "OK"]
    return accepted[-RING_SIZE:]


def script_text(requests: list[Request]) -> str:
    return "".join(
        f"{r.label} {int(r.touch)} {int(r.cut_after)} {r.frame().hex().upper()}\n"
        for r in requests)


def write_ram_fill(out: Path) -> None:
    # RAM holds garbage after a power cut. Renode's `machine Reset` keeps it, so the reset
    # macro in the Renode script overwrites both RAMs with these.
    (out / "ram_a5_128k.bin").write_bytes(b"\xa5" * 0x20000)
    (out / "flash0_ff_16k.bin").write_bytes(b"\xff" * 0x4000)      # level 4
    (out / "registers_00_1k.bin").write_bytes(bytes(0x400))         # level 4
    (out / "ccm_a5_64k.bin").write_bytes(b"\xa5" * 0x10000)


def write_run(seed: int, out: Path) -> None:
    (out / "script.txt").write_text(script_text(build(seed)), encoding="ascii")
    write_ram_fill(out)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    write_run(args.seed, args.out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
