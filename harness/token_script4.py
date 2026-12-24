#!/usr/bin/env python3
"""The host script of a level 4 run: 118 new AUTHs, replays between them, 13 power cuts.

Each cut names a flash operation, never a time, so it does not depend on how fast the firmware
is. Every kind of cut happens in every run; the seed draws the places inside a record, the
order of the first five and all data (nonces, challenges, sequence numbers).

    token_script4.py --seed 7 --out /tmp/yk-run

writes script.txt (read by harness/renode/peripherals/PowerCutBench.cs) and the RAM fill images.
"""

from __future__ import annotations

import argparse
import random
from dataclasses import dataclass
from pathlib import Path

import token_script as ts

# Both sectors together hold 106 records: every token has to erase a sector in every run, also
# one that prepares both at its first boot. The rest is for what follows the second change.
AUTHS = 118
RECORD_WORDS = 77
LOW_AFTER = 7           # a new AUTH with a low nonce while the ring holds 7 pairs: not stale yet
FIRST_CUT, LAST_CUT = 11, 35            # AUTHs between which the first seven cuts fall
SECTOR_CUTS_FROM = 40   # the cuts around an erase wait from this AUTH on for the next one
OTHER_SECTOR_AT = 75    # by now every token has changed the sector once
SECOND_ERASE_FROM = 88  # and none has done so twice
BACK_AGAIN_AT = 114     # now every token has

# Cut tag -> where the power fails, as the participant reads it.
CUTS = {
    "FIRST_WORD": "in the first word of a record",
    "MID_RECORD": "in the middle of a record",
    "LAST_WORD": "in the last word of a record",
    "TWICE": "in a second write right after power-on",
    "IN_ERASE": "in the middle of an erase",
    "AFTER_ERASE": "in the first word written after the interrupted erase",
    "NEW_SECTOR": "in the middle of the record written after that",
    "OTHER_SECTOR": "in a record after the first change of sector",
    "BACK_AGAIN": "in a record after the second change of sector",
}


@dataclass(frozen=True)
class Row:
    request: ts.Request
    kind: str               # "new", "low" (new, with a low nonce) or "replay"
    of: int = 0             # for a replay: the number of the row it repeats
    cuts: tuple[str, ...] = ()


def cut_plan(rng: random.Random) -> dict[int, tuple[str, ...]]:
    """Cuts per AUTH number."""
    middle = rng.sample(range(2, RECORD_WORDS), 8)
    early = [("op:1:FIRST_WORD",),
             (f"op:{RECORD_WORDS}:LAST_WORD",),
             (f"op:{middle[0]}:MID_RECORD",),
             (f"op:{middle[1]}:MID_RECORD", f"op:{middle[2]}:TWICE"),
             (f"op:{middle[3]}:MID_RECORD", f"op:{middle[4]}:TWICE")]
    rng.shuffle(early)
    # At least three AUTHs apart: one to recover, one to show that the token goes on.
    step = (LAST_CUT - FIRST_CUT) // (len(early) - 1)
    plan = {FIRST_CUT + i * step + rng.randrange(step - 2): cuts for i, cuts in enumerate(early)}
    plan[SECTOR_CUTS_FROM] = ("erase:0:IN_ERASE", "word:1:AFTER_ERASE",
                              f"word:{middle[5]}:NEW_SECTOR")
    plan[OTHER_SECTOR_AT] = (f"op:{middle[6]}:OTHER_SECTOR",)
    plan[SECOND_ERASE_FROM] = ("erase:0:IN_ERASE",)
    plan[BACK_AGAIN_AT] = (f"op:{middle[7]}:BACK_AGAIN",)
    return plan


def build(seed: int) -> list[Row]:
    rng = random.Random(f"yubikey4-{seed}")
    plan = cut_plan(rng)
    base = rng.randrange(0x00000100, 0x7FFFFF00)
    rows: list[Row] = []
    first_seq = rng.randrange(256)
    accepted: list[int] = []            # row numbers

    def add(label: str, nonce: int, challenge: bytes, kind: str, of: int = 0,
            cuts: tuple[str, ...] = ()) -> None:
        expected = "ERR_REPLAY" if kind == "replay" else "OK"
        seq = (first_seq + len(rows)) & 0xFF
        rows.append(Row(ts.Request(label, seq, ts.CMD_AUTH, nonce, challenge, True, expected, "",
                                   bool(cuts)), kind, of, cuts))
        if kind != "replay":
            accepted.append(len(rows))

    def replay(back: int) -> None:
        of = accepted[-back]
        old = rows[of - 1].request
        add(f"REPLAY_OF_{of}", old.nonce, old.challenge, "replay", of)

    for number in range(1, AUTHS + 1):
        if number == LOW_AFTER + 1:
            add("LOW_NONCE_SEVEN_PAIRS", base - 1, rng.randbytes(32), "low")
            continue
        add(f"AUTH_{number}", base + number, rng.randbytes(32), "new", cuts=plan.get(number, ()))
        if number < SECTOR_CUTS_FROM and (number in plan or number == FIRST_CUT - 1):
            replay(ts.RING_SIZE)        # the oldest pair: a ring of 7 has lost it
        elif number % 2 and SECTOR_CUTS_FROM < number <= AUTHS - ts.RING_SIZE:
            replay(rng.randrange(2, ts.RING_SIZE + 1))
    for back in range(ts.RING_SIZE, 0, -1):
        replay(back)
    return rows


def script_text(rows: list[Row]) -> str:
    return "".join(f"{r.request.label} {int(r.request.touch)} {','.join(r.cuts) or '-'} "
                   f"{r.request.frame().hex().upper()}\n" for r in rows)


def write_run(seed: int, out: Path) -> None:
    (out / "script.txt").write_text(script_text(build(seed)), encoding="ascii")
    ts.write_ram_fill(out)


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
