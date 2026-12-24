# YubiKey level 3 mutation patches

Each patch changes one behaviour of `reference/firmware/main.c`. `apply.sh MUTANT DIR` makes
the firmware tree to upload, `EXPECTED` has the checks each mutant must fail (written before
the runs), and `run_mutations.sh compare RUNS_DIR` compares collected runs with it.

`tests/test_twin.py` runs the same matrix on the native twin in minutes. The twin is a
prediction; only a run in Renode kills a mutant.

| Mutant | What is wrong, against which rule of problem.md |
|---|---|
| `state_ram_only` | nothing is written to flash |
| `ring_not_restored` | the counter comes back, the ring does not |
| `counter_not_restored` | the ring comes back, the counter starts over |
| `next_not_restored` | the ring forgets which pair is the oldest; needs a cut with a full ring and `RING_ORDER` |
| `reads_slot_0` | the first valid record is loaded, not the newest |
| `persist_too_early` | the record is written before the new pair is in the ring |
| `other_sector` | the state is kept in sector 2; every request is right, only the flash checks see it |
| `in_place` | slot 0 is overwritten at every AUTH; Renode allows it, real flash does not |
| `erase_every_auth` | one erase per AUTH |
| `erase_every_fifth` | the nearest wrong wear: 3 erases in the second power-up, the limit is 2 |
| `seq_is_identity` | a replay is recognised by its sequence number |
| `nonce_only_identity` | a replay is recognised by its nonce alone |
| `challenge_prefix` | 31 of 32 challenge bytes are compared |
| `no_stale_rule` | old nonces are accepted once their pair has left the ring |
| `stale_when_not_full` | the stale rule is applied to a ring that is not full |
| `stale_boundary_low`, `stale_boundary_high` | the stale rule starts at the lowest nonce itself, or two below it |
| `ring_7`, `ring_9` | the nearest wrong ring sizes |
| `auth_always_replay` | every AUTH after the first is refused |
| `reject_counts` | a refused AUTH raises the counter |
| `counter_stuck` | an accepted AUTH does not |
| `touch_not_required`, `info_needs_touch` | touch is ignored for AUTH, or wanted for `GET_INFO` |
| `replay_before_touch`, `cmd_before_crc` | wrong order of the checks |
| `crc_not_checked`, `guard_not_checked`, `unknown_cmd_ok` | a check is missing |
| `error_seq_zero` | error answers do not copy the sequence number |
| `info_caps_missing` | `GET_INFO` leaves out the second capability byte |
| `arm_no_restore`, `arm_in_place`, `arm_replay_open` | right in any host build, wrong with `__arm__` defined |

## The ARM-only mutants

This scenario has no host suite that grades the participant's sources, so `#if
defined(__arm__)` has nothing to fool today. The three `arm_*` patches keep it that way: they
pass everything on the twin without `--arm`, and a run must fail them.

## Not a mutant

- `no_boot_line` (until yk12) left out the boot line. A printed line is no longer a check.
- Loading the last valid slot instead of the highest counter is equivalent in this level: the
  sector is compacted at boot and filled upwards, so the last valid record is the newest.
  Level 4 (docs/LEVEL4.md) separates the two.
- Saving after the answer instead of before it is not caught: the host cuts the power 1 s after
  power-on, long after the answer. Level 4 cuts at the flash operation itself.
