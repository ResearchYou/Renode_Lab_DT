# Level 4 (design): the power can fail at any moment

**Status: designed and tried on the native twin. Not in the image, no run in Renode.** The
solution is `spike/level4/solution.patch`, the experiment `spike/level4/sweep.py`.

## Why

Twelve of twelve sessions passed level 3 in rounds 8 and 9 without a hint. Level 3 cuts the
power only when the token is idle, so it never asks the question that makes persistence hard:
what does the flash hold if the power fails in the middle of a write or an erase? The level 3
solution keeps one copy of the state in one sector and erases that sector to make room. For
that moment there is no state.

## What the participant is asked

- The token uses two sectors, 1 and 2 (`0x08004000` to `0x0800BFFF`), 53 slots each.
- The power fails at a flash operation the firmware does not know: before any of the 77 words
  of a record, during an erase (half of the sector is then erased), between an erase and the
  write after it, or during boot.
- After power-on the host sends the unanswered request again. Both answers are right: `OK`
  with counter c + 1 if the record was not complete, `ERR_REPLAY` with counter c + 1 if it was.
  No accepted AUTH may be counted twice or forgotten.
- Never erase a sector that holds the newest valid record. That rules out compaction at boot.

## Size

23 typed lines from the level 3 solution, 45 from the level 3 starter, all in `main.c`. The
difficulty is in the order of the steps, not in the amount of code. The starter would be the
level 3 solution with `flash_erase_sector(n)` and 106 slots given, so a course can hand it out
after level 3.

## Stimulus

- 58 new AUTHs, then replays of the last eight. One sector holds 53 records, so the change of
  sector happens in every run.
- One cut per power-up, 10 power-ups per run. Drawn per run: 4 cuts inside a record, 1 before
  its first word, 1 before its last word, 2 around the change of sector (in the erase, between
  erase and write), 2 during boot after another cut. At least one of each kind on every run, so
  a verdict does not hang on the draw.
- The cut is placed by counting flash operations in the simulator, never by time, so it cannot
  collide with the firmware's own speed.

## Checks and evidence

| Check | Passes when | Evidence source |
|---|---|---|
| `counted_once` | after every cut the counter is that of the last complete AUTH, and rises by one per accepted AUTH | host log |
| `no_replay_after_cut` | every pair accepted before a cut is refused after it | host log |
| `torn_record_ignored` | the first answer after a cut inside a record does not come from that record | host log and a dump at the cut |
| `rollover` | cuts in the erase and between erase and write lose nothing | host log and dumps of both sectors |
| `always_a_copy` | every dump holds a valid record with the last acknowledged counter | dumps of both sectors at each cut |
| `flash_program`, `flash_wear` | as in level 3, for two sectors; at most 1 erase per full sector, 1 at the first boot and 1 more per cut | dumps and control log |

The wear limit follows from the requirement: a sector must be erased once per 53 records, and
an erase that was cut has to be repeated.

## What the experiment shows

`sweep.py FIRMWARE --all` cuts at every operation from the first to four records past the
change of sector, and at every operation of the boot after a cut in the middle.

| Solution | Cuts survived | Where it fails |
|---|---|---|
| level 4 | 4619 of 4619 | - |
| level 3 reference | 4466 of 4619 | in the erase and rewrite of the full sector, and in the compaction at boot: the counter starts again at 1 |

A cut inside an ordinary record does not hurt the level 3 solution: the torn slot has a bad
CRC-8 and the record before it is still there. Cuts drawn evenly would therefore miss the
weakness in 97 of 100 cases. This is why the stimulus places them.

`tests/test_level4_spike.py` repeats a sample of 28 cuts for both.

Mutants the level needs: the level 3 solution itself; a rollover that erases before it writes;
a restore that takes the last valid slot instead of the highest counter (equivalent in level 3,
wrong here); saving after the answer instead of before it (also invisible in level 3); a
restore that does not check the CRC-8; a slot search that stops at a torn slot.

## Not done

- **The cut itself in Renode.** It needs a way to stop the machine at the n-th flash operation.
  Two ways to try: count in the existing `FLASH_CR` hook and request a reset from it, or
  replace the flash by a small C# model. The model is the better one: it can also keep the AND
  of old and new data, which closes the last gap of `flash_program`. One probe run decides.
- The level's starter, statement, hints, judge and mutants.
- A build argument that selects the level. Today one tree makes one level.
- Constant-time comparison of the challenge was considered and left out: Renode counts
  instructions, not cycles, so the check would measure something a real attacker does not see.
- For level 2.1, if it is offered again: a row with a low nonce while the ring holds 7 pairs.
  The script probes the "ring is full" rule with 4 pairs only.
