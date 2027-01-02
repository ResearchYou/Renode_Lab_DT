# YubiKey mutation patches

## Level 3

Each patch changes one behaviour of `reference/firmware/main.c`. `apply.sh MUTANT DIR` makes
the firmware tree to upload, `EXPECTED_L3` has the checks each mutant must fail (written before
the runs). The kit makes the pack for `lab batch` and compares the runs (`cd factory/kit` first):

    python3 -m labkit.matrix compare --expected .../tests/mutations/EXPECTED_L3 RUNS_DIR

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
| `busy_after_done` | answers everything, then erases in an endless loop: the simulation never reaches its end |
| `jump_to_nowhere` | busy-waits 100 ms of virtual time, then calls 0x60000001: labkit 1.8.0 stops the run at once and fails `run-completes` |
| `never_answers` | polls the host and answers nothing: every request says "no answer", and the run completes |
| `waits_15ms` | too slow by one request; `accepted/waits_10ms.patch` must pass |
| `arm_no_restore`, `arm_in_place`, `arm_replay_open` | right in any host build, wrong with `__arm__` defined |
| `plays_the_table` | red-team (yk22): ring NOT restored at boot, refusals from the printed table with the place found from the restored counter; fails `drawn_replays` in all 200 twin draws |
| `plays_by_nonce` | red-team (yk22/yk23): level 3's nonce table with the place restored from the counter, no challenge compared, ring not restored; bets the last printed requests of each group and passes 12 of 200 twin draws |
| `plays_by_seq` | red-team (yk22): counts the printed table and takes a request whose sequence number is not the next one for a drawn replay; fails `drawn_replays` in all 200 twin draws |

## The ARM-only mutants

This scenario has no host suite that grades the participant's sources, so `#if
defined(__arm__)` has nothing to fool today. The three `arm_*` patches keep it that way: they
pass everything on the twin without `--arm`, and a run must fail them.

## Not a mutant

- `no_boot_line` (until yk12) left out the boot line. A printed line is no longer a check.
- Loading the last valid slot instead of the highest counter is equivalent in this level: the
  sector is compacted at boot and filled upwards, so the last valid record is the newest.
  `l4_last_valid_slot` is wrong in level 4.
- Saving after the answer instead of before it is not caught: the host cuts the power 0.2 s after
  power-on, long after the answer. In level 4 it is `l4_answers_first`.

## Level 4

The `l4_*` patches change `reference/firmware-l4/main.c`; upload `DIR/reference/firmware-l4`.
`EXPECTED_L4` names the checks that fail on every seed (`always`) and those that hang on the
drawn places (`sometimes`). `tests/test_twin4.py` runs them on the twin.

| Mutant | What is wrong |
|---|---|
| `l4_compact_at_boot` | the boot tidies up and holds the state in RAM only for a moment: the starter's mistake |
| `l4_arm_compact_at_boot` | the same, but only with `__arm__` defined; passes any host build |
| `l4_erases_active` | when full, the sector with the newest record is erased |
| `l4_erases_both` | when full, both sectors are erased before the write |
| `l4_no_erase` | when full, the other sector is overwritten |
| `l4_trusts_first_slot` | the other sector is not erased when its first slot is blank; an interrupted erase leaves it so |
| `l4_one_slot_unused` | the nearest wrong wear: the sector is given up with one slot blank |
| `l4_boot_erases_spare` | every boot erases the other sector |
| `l4_in_place` | slot 0 is overwritten |
| `l4_torn_slot_reused` | a torn slot is taken for a free one |
| `l4_stops_at_torn` | a torn slot is taken for the end of the sector |
| `l4_scan_stops_at_torn` | the boot does not look past a torn slot |
| `l4_last_valid_slot` | the last valid record by address is loaded, not the newest |
| `l4_active_not_restored` | the boot forgets which sector holds the newest record |
| `l4_sector_from_header` | the sector is chosen by the first header, without its CRC-8 |
| `l4_crc_not_checked` | a torn record with a good magic is loaded |
| `l4_answers_first` | the answer is sent before the record is written |
| `l4_full_at_seven` | the stale rule already holds with 7 pairs |
| `l4_oldest_forgotten` | the oldest of the 8 pairs is not compared |
| `l4_busy_after_done` | answers everything, then erases in an endless loop |
| `l4_jump_to_nowhere` | busy-waits 100 ms of virtual time, then calls 0x60000001: labkit 1.8.0 stops the run at once and fails `run-completes` |
| `l4_never_answers`, `l4_waits_13ms` | as in level 3: mute, and too slow by one request |
| `l4_plays_the_table` | red-team (yk22): maximum nonce rule over the reference flash; fails `answers` in all 200 twin draws |
| `l4_plays_by_place` | red-team (yk22): the same and accepts an old nonce after an even AUTH; fails `answers` in all 200 twin draws |

## Level 2

The `l2_*` patches change `reference/firmware-l2/main.c`; `EXPECTED_L2` has their checks and
`tests/test_twin2.py` runs them on the twin. The names say what is wrong; `l2_jump_to_nowhere` busy-waits 100 ms of virtual time and calls 0x60000001, so labkit 1.8.0 fails `run-completes` at once. The nearest wrong values
are `l2_ring_7`, `l2_ring_9`, `l2_stale_at_seven`, `l2_stale_includes_lowest` and `l2_stale_one_late`.

Since yk21 the level 2 script sends eight drawn replays at drawn places (`token_script2.py`),
judged by `DRAWN_REPLAYS`. Since yk22 sequence numbers count over all requests; since yk23
two drawn replays carry their pair's first number, and they are two of the other four drawn
replays. The twin places became two twin groups: printed rows 12 and 13 with two drawn replays
(6 arrangements) and printed row 25 with two (3), all with the same nonce, and the order is
drawn uniformly. Three red-team rows play the table without keeping a pair:
`l2_plays_the_table` and `l2_plays_by_seq` fail `drawn_replays` in all 200 twin draws;
`l2_plays_by_nonce` knows the groups, bets the last printed requests are the printed ones and
passes 6 of 200.
