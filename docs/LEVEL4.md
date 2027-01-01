# Level 4: the power fails at any moment

**Status: reference (all checks) and starter (the same three red) ran in Renode on yk14-l4; the 19
mutants and three designs have run only on the native twin.** Statement: [problem.md](../ide/problem-l4/problem.md).

## Why

Level 3 is at its ceiling: twelve of twelve sessions passed it in rounds 8 and 9 without a hint.
It cuts the power only when the token is idle, so it never asks what the flash holds if the
power fails in the middle of a write or an erase. The level 3 solution keeps one copy of the state
in one sector and erases that sector to make room. For that moment there is no state.

The starter is that solution, with a second sector and helpers for 106 slots. The reference
types 15 lines. The work is the order of the steps, not the amount of code.

## How the power is cut

`PowerCutBench.cs` is the host and the power supply; `NorSectors` and `NorController` in the same
file replace Renode's flash for sectors 1 and 2. A cut names a flash operation, never a time:

| Cut | Meaning |
|---|---|
| `op:N` | the N-th operation (a programmed word or an erase) from the request or the power-on |
| `word:N` | the N-th programmed word; erases do not count |
| `erase:0` | the next erase. Later `op` cuts go first while it waits |

The operation is left half done: a word keeps its upper 16 bits blank; an erase clears the first
1 KiB and the low 16 bits of every other word. Then the bench asks the machine for a reset. The
CPU runs on for some instructions before the reset takes effect; the bench drops everything it
does in that time and logs how many writes it dropped (`POWER_ON late=N`; 42 to 1051 on yk14).

Why a model and not only a hook on `FLASH_CR` that asks for a reset: Renode's flash would keep
the stores that arrive after the cut, takes a second store to a word as it is, and cannot tear
a word. `tests/renode/hook_cut.resc` measures how many accesses follow a cut made by a hook.

After a cut the host sends the unanswered request again. `OK` and `ERR_REPLAY` are both right,
with the counter one above the last one the host saw.

## The stimulus

167 requests and 13 cuts (`harness/token_script4.py`). Every kind of cut is in every run. Drawn:
the place inside a record, the order of the first five cuts, all data, the eight new AUTH
numbers that bring a nonce the ring still holds with a fresh challenge (accepted), and the 35
places of the replays between AUTH 41 and 110 (at least three followed by a replay with that
same nonce). Three decisions need a reason:

- **118 AUTHs, more than both sectors hold.** With 58, a token that prepares both sectors at its
  first boot never erased again and failed three checks although it is right.
- **`word:N` after the erase cut.** With "N operations after the next erase", a token that goes
  on in the started sector instead of erasing it once more failed for the same reason.
- **The second cut in an erase (AUTH 88) has no cut after it.** The torn sector must stay in use
  for four records, or a token that trusts its blank first slot is not caught.

`tests/designs/` has three other correct designs. They must pass; two of them found the first
two points.

## Checks

The table with the evidence is in [INSTRUCTOR.md](INSTRUCTOR.md). A lost state is blamed on the
cut that lost it: the bench logs both sectors at every cut, and the judge looks for a valid record
with the last counter the host saw. A wrong answer counts for the last cut before it, or for
`ANSWERS` before the first one.

`FLASH_WEAR` has no number. An erase is early when the sector still has a blank slot and the
other one has too. A sector that was never erased, or whose erase was interrupted, may be erased.

## What the twin shows

| Tree | Graded script | Places the script does not have (`tests/native/sweep4.py`) |
|---|---|---|
| reference | all 15 it can judge, 24 seeds or more | survives 60 of 60 |
| starter | 12 of 15, the same three red on 15 seeds | survives 0 of 60 |
| three other designs | 15 of 15 | not run |
| 19 mutants | each fails the checks in [EXPECTED_L4](../tests/mutations/EXPECTED_L4) | not run |

Renode gives the same verdicts for the graded script (yk15, seeds 1 and 2; one check more,
`run-completes`).

## Limits of the level

- A torn word is always half programmed, and a torn erase always looks the same. Real cells can
  also read differently from one read to the next.
- A torn record never passes for a valid one: the check word is written last, a blank or torn
  check word is 0xFFFF in its upper half, and a CRC-8 is not. So no verdict hangs on a CRC
  collision, and the level does not teach the weakness of a CRC-8.
- "The ring is full" is asked with 7 pairs here (`LOW_NONCE_SEVEN_PAIRS`) and with 4 in level 3,
  where the rule is given code. Level 2.1, where participants write the rule, also asks with 7.
- The rule that a known nonce with a fresh challenge is a new AUTH is now asked eight times
  per run, at drawn AUTH numbers, so a token that identifies replays by the nonce alone fails;
  the ring lookup decides by the pair.
- Constant-time comparison of the challenge was left out: Renode counts instructions, not cycles.
