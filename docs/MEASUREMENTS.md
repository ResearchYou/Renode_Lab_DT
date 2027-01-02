# YubiKey level 3: mutation matrix and measurements

**Everything below the first table was measured with the old grader (image yk12 and older): 26 fixed
requests, one power cut, checks that no longer exist (`token_boot`, `power_cut`,
`script_completion`).** Runs of the present checks:

| Image | What ran | Result |
|---|---|---|
| yk13 (Renode 1.15.3, `~/lab-runs/yk13rv`, `yk13mx`) | reference, starter; 34 mutants, raw_overwrite, two red-team trees, each at one of the seeds 1 and 2 | all as predicted; the other 39 rows of the pack were not run |
| yk14, yk14-l4 (Renode 1.16.1, `~/lab-runs/yk14`) | probe; reference and starter of both levels | all as predicted |
| yk14-l4 | 48 rows of the level 4 matrix | not run: the grader deleted the batch's result directory. Fixed after yk14 |
| yk15 (`~/lab-runs/yk15/a`, `b1`, `b2`) | 133 of 137 rows: both references and starters, 38 level 3 and 22 level 4 trees at seeds 1 and 2, determinism, `YK_POWER_ON=0.1` | all as predicted ([EXPECTED_L3](../tests/mutations/EXPECTED_L3), [EXPECTED_L4](../tests/mutations/EXPECTED_L4)); no mutant survives |
| yk15 | the 4 `busy_after_done` rows | not judged: the pod went over 2 GiB. Renode's cache of translated code grew without a cap; fixed after yk15 |
| yk15-l4 (`~/lab-runs/yk15/l4-starter`) | the level 4 starter, level set by the image | 13 of 16, as predicted |
| yk16 (`~/lab-runs/yk16/one`; 0.1 s per power-up, level 4 in 1 s, budget 100 s) | references, starters and busy rows of all levels, all of level 2, determinism: 62 rows. The other level 3 and 4 rows were not repeated | all as predicted; the busy rows fail `run-completes` after about 53 s, at most 1.4 GB |
| yk17, yk17-l2, yk17-l4 (labkit 1.6.0, `~/lab-runs/yk17/m1`, `m2`, `lv2`, `lv4`) | every row of every level at two seeds: 82 mutants, 4 red-team trees, 3 tokens that wait 10 ms, 3 other designs, references, starters, determinism: 200 rows; one CPU, 1200 MiB, 34 minutes in two pods | 199 as predicted, 1 void (below) |
| yk20-l2, yk20-l3, yk20-l4 (labkit 1.8.0, `~/lab-runs/yk20mx`) | every row of every level: 88 mutants, 5 red-team rows, 6 other designs, references, starters, determinism: 213 rows; one CPU, 1200 MiB, 37 minutes in three pods | all as predicted, none void. `upper_ram`, which passed on yk19 because the power cut left Renode's upper 128 KiB of SRAM alone, fails nine checks of level 3 |
| yk24-l2, yk24-l3, yk24-l4 (labkit 1.8.0, commit `23802e25`, `~/lab-runs/yk24mx`) | every row of every level: 88 mutants, 13 red-team rows, 6 other designs, references, starters, determinism: 229 judged rows; one CPU, 1200 MiB, 35 minutes in three pods | all as predicted, none void. The programs that answer from the printed tables fail at both seeds of every level; three runs of one seed leave the same UART text and script at levels 3 and 4 |
| yk24, seeds 3 and 4 (`~/lab-runs/yk24more`) | reference and starter of every level: 12 rows | six pass, six fail. The level 3 starter fails `replay_same_seq` at seed 3, as the twin says (47 of 60 seeds); at seeds 1, 2 and 4 it passes it by luck, so the check is in no baseline |

**The void row** (`counter_not_restored@s2`; judged as predicted when repeated, `again`): Renode ended with exit code 0 at the planned 0.6 s and the
host logged `END`, but the end marker was not found as a line of `console.log`. The cause is not proven: a batch
keeps no `console.log`. Likely the host's `END` line, which Renode logs from another thread, ran into the
marker that is printed right after it. 77 further runs of the level 2 reference had no void one
(`~/lab-runs/yk17race`).

| Quantity | Reference | Starter |
|---|---|---|
| level 3, checks passed (yk13, yk14; without `run-completes`) | 31 of 31 | 22 of 31 |
| level 4, checks passed (yk14-l4; without `run-completes`) | 15 of 15 | 12 of 15 |
| level 3, yk14: command time, peak memory, CPU seconds | 71.2 s, 1.35 GB, 125 | 69.2 s, 1.41 GB, 124 |
| level 4, yk14-l4: the same | 9.1 s, 0.82 GB, 13 | 9.2 s, 0.81 GB, 13 |
| slowest power-up (level 3), last answer (level 4) | 4.5 ms, 164.2 ms | 1.7 ms, 80.9 ms (probe) |
| command time, peak memory, CPU seconds (yk13) | 46.6 s, 1.14 GB, 83 | in `starter-s1/metrics.json` |
| level 3, yk15: checks, command time, CPU seconds | 32 of 32, 66 s, 119 | 23 of 32, 68 s |
| level 3, yk15 with `YK_POWER_ON=0.1`: the same | 32 of 32, 12 s, 20 | - |
| level 4, yk15: the same | 16 of 16, 9 s, 12 | 13 of 16, 9 s |
| same checks, details and metrics on three runs of `YK_SEED=1` (yk15, both levels) | yes | not measured |

## Reference runs on disk (old grader)

| Run | Image | Command seconds | Peak memory | CPU seconds |
|---|---|---|---|---|
| yk08/ref | yk08 | 33.8 | 1.11 GB | 63.2 |
| yk08/ref2 | yk08 | 35.9 | 1.13 GB | 66.8 |
| yk09/ref | yk09 | 36.6 | 1.13 GB | 67.8 |
| yk10/ref | yk10 | 38.9 | 1.13 GB | 69.3 |
| yk11/yk11-ref | yk10 | 35.3 | 1.12 GB | 65.2 |
| yk11rv/ref | yk10 | 37.9 | 1.15 GB | 69.4 |
| yk12/yk12-ref | yk12 | 36.4 | 1.13 GB | 67.5 |
| yk12rv/ref | yk12 | 33.3 | 1.12 GB | 62.5 |

# The yk12 record

Image for every run: `renode-lab/yubikey:yk12` (the yk-11 runs were on
`renode-lab/yubikey:yk10`). Each mutant patch under `tests/mutations/` was
applied with `git apply` to a fresh copy of `reference/` under
`/tmp/yk12-mut-<mutant>/`, and the mutant was run with
`--firmware /tmp/yk12-mut-<mutant>/reference/firmware`. Outputs are under
`~/lab-runs/yk12/<run id>`. The seven mutants added in yk-12
(`crc_not_checked`, `unknown_cmd_ok`, `stale_boundary_low`, `counter_stuck`,
`auth_always_replay`, `info_needs_touch`, `no_boot_line`) were also run on
`yk10` before the scripted requests were extended; those runs are
`yk12-a-mut-<mutant>` in the same directory.

## Mutant matrix

| mutant | exit code | failed check ids | run id |
|---|---|---|---|
| `state_ram_only` | 1 | `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` | `yk12-mut-state_ram_only` |
| `ring_not_restored` | 1 | `replay_distance_2`, `replay_same_seq` | `yk12-mut-ring_not_restored` |
| `counter_not_restored` | 1 | `low_nonce_not_full` | `yk12-mut-counter_not_restored` |
| `seq_is_identity` | 1 | `replay_distance_2`, `replay_in_window`, `replay_next_seq`, `replay_same_seq`, `ring_holds_eight` | `yk12-mut-seq_is_identity` |
| `nonce_only_identity` | 1 | `nonce_last_byte`, `nonce_new_challenge`, `replay_stale`, `ring_holds_eight` | `yk12-mut-nonce_only_identity` |
| `challenge_prefix` | 1 | `nonce_last_byte`, `replay_stale`, `ring_holds_eight` | `yk12-mut-challenge_prefix` |
| `no_stale_rule` | 1 | `replay_stale`, `ring_holds_eight` | `yk12-mut-no_stale_rule` |
| `stale_when_not_full` | 1 | `low_nonce_not_full` | `yk12-mut-stale_when_not_full` |
| `ring_7` | 1 | `ring_holds_eight` | `yk12-mut-ring_7` |
| `replay_before_touch` | 1 | `replay_no_touch` | `yk12-mut-replay_before_touch` |
| `cmd_before_crc` | 1 | `bad_crc_unknown_cmd` | `yk12-mut-cmd_before_crc` |
| `reject_counts` | 1 | `replay_distance_2`, `replay_in_window`, `replay_next_seq`, `replay_no_touch`, `replay_same_seq`, `replay_stale`, `ring_holds_eight` | `yk12-mut-reject_counts` |
| `touch_not_required` | 1 | `replay_no_touch` | `yk12-mut-touch_not_required` |
| `erase_every_auth` | 1 | `flash_wear` | `yk12-mut-erase_every_auth` |
| `reads_slot_0` | 1 | `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` | `yk12-mut-reads_slot_0` |
| `crc_not_checked` | 1 | `bad_crc_replay`, `bad_crc_unknown_cmd` | `yk12-mut-crc_not_checked` |
| `unknown_cmd_ok` | 1 | `unknown_cmd` | `yk12-mut-unknown_cmd_ok` |
| `stale_boundary_low` | 1 | `stale_boundary` | `yk12-mut-stale_boundary_low` |
| `counter_stuck` | 1 | `auth_101`, `auth_102`, `auth_103`, `auth_104`, `auth_105`, `auth_106`, `auth_107`, `auth_108`, `auth_109`, `auth_first`, `auth_fresh`, `low_nonce_not_full`, `nonce_last_byte`, `nonce_new_challenge`, `stale_boundary` | `yk12-mut-counter_stuck` |
| `auth_always_replay` | 1 | `auth_101`, `auth_102`, `auth_103`, `auth_104`, `auth_105`, `auth_106`, `auth_107`, `auth_108`, `auth_109`, `auth_fresh`, `low_nonce_not_full`, `nonce_last_byte`, `nonce_new_challenge`, `stale_boundary` | `yk12-mut-auth_always_replay` |
| `info_needs_touch` | 1 | `get_info` | `yk12-mut-info_needs_touch` |
| `no_boot_line` | 1 | `token_boot` | `yk12-mut-no_boot_line` |

### Former survivors (yk-12 requests)

- `ring_7` now fails `ring_holds_eight` (`yk12-mut-ring_7`, exit 1): the
  appended request 26 replays `(0x104, 0x24)`, which the reference's 8-entry
  ring still holds after `AUTH_FRESH` and whose nonce is not below the lowest
  remembered `0x103`; the 7-entry ring has dropped that pair and accepts it.
- `cmd_before_crc` now fails `bad_crc_unknown_cmd` (`yk12-mut-cmd_before_crc`,
  exit 1): the appended request 25 has both an unknown command and a bad CRC;
  CRC-first answers `ERR_CRC`, command-first answers `ERR_CMD`.

## Reference and starter measurements

Values are from `metrics.json` of `yk12-ref` and `yk12-starter`; the flash
erase count is the `[PASS] FLASH_WEAR: ...` line printed by each run
(`flash_wear` detail `erases=N limit=4` in `results.json`). `run_test.sh`
still has `REFERENCE_ERASES=2`: the measured reference count is 2 on `yk12`.

| run | exit_code | wall_seconds | memory_peak_bytes | cpu_usec | flash erase count printed |
|---|---|---|---|---|---|
| `yk12-ref` | 0 | 42.84 | 1134452736 | 67456913 | `erases=2 limit=4` |
| `yk12-starter` | 1 | 40.74 | 1127645184 | 66909280 | `erases=0 limit=4` |

## Check coverage over the 31 ids

### Killed check ids

| check id | mutants that kill it |
|---|---|
| `token_boot` | `no_boot_line` |
| `get_info` | `info_needs_touch` |
| `auth_first` | `counter_stuck` |
| `replay_next_seq` | `seq_is_identity`, `reject_counts` |
| `auth_101` | `counter_stuck`, `auth_always_replay` |
| `auth_102` | `counter_stuck`, `auth_always_replay` |
| `auth_103` | `counter_stuck`, `auth_always_replay` |
| `low_nonce_not_full` | `state_ram_only`, `counter_not_restored`, `stale_when_not_full`, `reads_slot_0`, `counter_stuck`, `auth_always_replay` |
| `replay_distance_2` | `state_ram_only`, `ring_not_restored`, `seq_is_identity`, `reject_counts`, `reads_slot_0` |
| `replay_same_seq` | `state_ram_only`, `ring_not_restored`, `seq_is_identity`, `reject_counts`, `reads_slot_0` |
| `replay_no_touch` | `replay_before_touch`, `reject_counts`, `touch_not_required` |
| `bad_crc_replay` | `crc_not_checked` |
| `unknown_cmd` | `unknown_cmd_ok` |
| `bad_crc_unknown_cmd` | `cmd_before_crc`, `crc_not_checked` |
| `nonce_new_challenge` | `nonce_only_identity`, `counter_stuck`, `auth_always_replay` |
| `nonce_last_byte` | `nonce_only_identity`, `challenge_prefix`, `counter_stuck`, `auth_always_replay` |
| `auth_104` | `counter_stuck`, `auth_always_replay` |
| `auth_105` | `counter_stuck`, `auth_always_replay` |
| `auth_106` | `counter_stuck`, `auth_always_replay` |
| `auth_107` | `counter_stuck`, `auth_always_replay` |
| `auth_108` | `counter_stuck`, `auth_always_replay` |
| `auth_109` | `counter_stuck`, `auth_always_replay` |
| `replay_stale` | `nonce_only_identity`, `challenge_prefix`, `no_stale_rule`, `reject_counts` |
| `stale_boundary` | `stale_boundary_low`, `counter_stuck`, `auth_always_replay` |
| `replay_in_window` | `seq_is_identity`, `reject_counts` |
| `auth_fresh` | `counter_stuck`, `auth_always_replay` |
| `ring_holds_eight` | `ring_7`, `seq_is_identity`, `nonce_only_identity`, `challenge_prefix`, `no_stale_rule`, `reject_counts` |
| `flash_wear` | `erase_every_auth` |

### Never killed

After the seven yk-12 mutants (Part A), three of the old 19 never-killed ids
remain; the other 16 are killed by `token_boot`->`no_boot_line`,
`get_info`->`info_needs_touch`, `auth_first`/`auth_101`..`auth_109`/
`stale_boundary`/`auth_fresh`->`counter_stuck` (and `auth_always_replay`),
`bad_crc_replay`->`crc_not_checked`, `unknown_cmd`->`unknown_cmd_ok`. After
the appended requests, no other id is un-killed; the final never-killed list is:

- `power_cut`
- `script_completion`
- `report_html_written_to_workspace_output`

### What the never-killed checks guard (Part C)

- `power_cut` - guards the trusted harness reset: the Renode log must show
  `HOLD after 6` and `RESUME at`; no firmware mutant in the matrix changes
  those host/reset lines.
- `script_completion` - guards that the firmware leaves its loop after seeing
  `MOCK_STATUS_DONE` and prints `TOKEN: SCRIPT COMPLETE`; no mutant disables
  that branch (it would otherwise show as a missing `SCRIPT COMPLETE` line).
- `report_html_written_to_workspace_output` - guards that
  `docker/scripts/generate_report.py` writes `report.html`; it is a harness
  output property, not a firmware behaviour, so no firmware mutant fails it
  (`redundant` as a firmware mutation target).
## yk21: level 2 drawn replays, and playing the printed plan

Image `renode-lab/yubikey:yk21w-l2` (built from this tree, digest
`sha256:8897171e2901e60d635a05bcbe06c2d6520f437b1927dcc6e31728b2f08629d6`, `LAB_LEVEL=2`),
run `yk21-mx` (`~/lab-runs/yk21/mx`), one pod, 1 CPU, 1200 MiB, 23 rows, 146 s. The reference
at seed 1 came twice and left the same `script.txt`, `token_uart.txt` and `flash_cr.log`
byte for byte; it passed 33 of 33. The starter passed 26 of 33 (the same six printed replays
and `drawn_replays`). Every row of the batch:

| Row | Verdict | Failed checks |
|---|---|---|
| `reference@l2s1`, `reference@l2s2`, `reference@l2s1-again` | pass | - |
| `starter@l2s1`, `starter@l2s2` | fail | `replay_next_seq`, `replay_distance_2`, `replay_same_seq`, `replay_stale`, `replay_in_window`, `ring_holds_eight`, `drawn_replays` |
| `l2_ring_7@l2s1`, `l2_ring_7@l2s2` | fail | `low_nonce_seven_pairs`, `stale_boundary`, `ring_forgets_ninth` |
| `l2_ring_9@l2s1`, `l2_ring_9@l2s2` | fail | `replay_stale` |
| `l2_nonce_only@l2s1`, `l2_nonce_only@l2s2` | fail | `nonce_new_challenge`, `nonce_last_byte`, `stale_boundary`, `ring_forgets_ninth` |
| `l2_refuses_all@l2s1`, `l2_refuses_all@l2s2` | fail | `auth_101` .. `auth_10c`, `auth_fresh`, `low_nonce_seven_pairs`, `nonce_last_byte`, `nonce_new_challenge`, `ring_forgets_ninth`, `stale_boundary` |
| `l2_last_pair_only@l2s1`, `l2_last_pair_only@l2s2` | fail | `replay_distance_2`, `replay_same_seq`, `replay_stale`, `replay_in_window`, `ring_holds_eight`, `drawn_replays` |
| `l2_waits_10ms@l2s1`, `l2_waits_10ms@l2s2` | pass | - (last answer 394.3 ms) |
| `l2_waits_13ms@l2s1`, `l2_waits_13ms@l2s2` | fail | `bad_guard` (no answer to request 39; last answer 498.3 ms) |
| `l2_plays_the_table@l2s1` | fail | `replay_next_seq`, `auth_102`, `auth_103`, `replay_distance_2`, `replay_same_seq`, `auth_109`, `auth_10a`, `auth_10c`, `replay_stale`, `replay_in_window`, `ring_holds_eight`, `drawn_replays` |
| `l2_plays_the_table@l2s2` | fail | `auth_103`, `replay_same_seq`, `auth_108`, `auth_10a`, `replay_stale`, `replay_in_window`, `ring_holds_eight`, `drawn_replays` |
| `l2_plays_by_nonce@l2s1` | fail | `stale_boundary`, `drawn_replays` |
| `l2_plays_by_nonce@l2s2` | pass | - (finding) |

Reference processor time in `yk21-mx`: 5.803, 5.713 and 5.383 s; dearest accepted design
`l2_waits_10ms`: 5.696 and 5.600 s; new budget 80 s (`cpu_budget_s(0.5)`). Reference last
answer 4.3 ms; the participant's message of `l2_plays_by_nonce@l2s1` is
"a drawn replay after request 24: expected ERR_REPLAY counter 16, got OK counter 17
mac=NONZERO"; of `l2_plays_the_table@l2s1` it is "a drawn replay after request 3: expected
ERR_REPLAY counter 2, got OK counter 3 mac=NONZERO".

In 200 drawn scripts on the host twin, `l2_plays_the_table` passes 0 and
`l2_plays_by_nonce` passes 162 (fails `drawn_replays` at seed 1; passes seeds 2 and 3). The
cause is that its nonce-distance table recognises every drawn replay except one whose nonce
distance equals the next printed row's distance with an `OK` answer (rows 12, 13 and 25);
without storing a challenge those requests cannot be told apart.

Point 7, on the images of record, one seed each:

- `yk21-l3` (`~/lab-runs/yk21/l3`, `renode-lab/yubikey:yk20-l3`): `plays_the_table@s1`
  **pass** 32 of 32 (reference passes 32 of 32 in the same pod). Level 3 can be passed with
  the ring not restored after a power-up, refusing from the printed table with the place
  found from the restored counter: a finding, not repaired.
- `yk21-l4` (`~/lab-runs/yk21/l4`, `renode-lab/yubikey:yk20-l4`): `l4_plays_the_table@l4s1`
  **pass** 16 of 16 (reference passes 16 of 16 in the same pod). The program knows the
  printed nonce order (new nonces count up, one low nonce while the ring holds 7 pairs,
  replays repeat an old nonce), keeps only the newest pair for the record the checks read,
  and uses the reference flash persistence: a finding, not repaired.



## yk22: twin places, sequence numbers, level 3 drawn replays, level 4 re-used nonces

Images `renode-lab/yubikey:yk22w-l2` (digest `sha256:95e0910ccdaabd2ba1c96fbc2c5133b90ab833531a08057719935e74c61664d7`),
`-l3` (`sha256:189d4b95dc6eb561c345e526e20b758d13c4cd90d301be96ef4dccfffb3a8883`) and `-l4`
(`sha256:4a436d60ada034b9d2072d70e20b95df1b9c05a3e1d64d5bd95434fbaf51f535`), built from the final
tree, one pod a level, 1 CPU, 1200 MiB:

- `yk22-mxf2` (`~/lab-runs/yk22/mxf2`, 21 rows, 137.7 s): reference@l2s1 pass, reference@l2s2
  pass, reference@l2s1-again pass (script.txt, token_uart.txt and flash_cr.log identical to
  reference@l2s1); starter fails the same six printed replays and `drawn_replays` at both seeds;
  `l2_plays_the_table`, `l2_plays_by_nonce` and `l2_plays_by_seq` fail `drawn_replays` at both
  seeds (in the twin, each fails `drawn_replays` in all 200 drawn scripts); `l2_waits_10ms`
  passes (last answer 394.3 ms), `l2_waits_13ms` fails `bad_guard` (last answer 498.3 ms);
  `l2_last_pair_only`, `l2_no_stale_rule`, `l2_seq_too` fail inside their EXPECTED lines.
  Reference processor seconds 5.642 and 6.136; dearest right design `l2_waits_10ms` 6.187 and
  5.743; budget 80 s.
- `yk22-mxf3` (`~/lab-runs/yk22/mxf3`, 21 rows, 445.5 s): reference@s1 pass, reference@s2 pass,
  reference@s1-again pass (script.txt, token_uart.txt and flash_cr.log identical); starter
  passes 24 to 27 of 33 checks (`drawn_replays` always red, plus a subset of the after-cut
  request checks and the three flash checks; the drawn replay after the first cut can absorb
  the lost counter, so `LOW_NONCE_NOT_FULL` now passes and the baseline is 24);
  `plays_the_table`, `plays_by_nonce`, `plays_by_seq` fail `drawn_replays` at both seeds (0 of
  200 twin draws pass each); `waits_10ms` passes with slowest power-up last answer 174.8 ms;
  `waits_15ms` fails `bad_guard` and 9 other checks, slowest last answer 244.5 ms (17 waits of
  15 ms = 255 ms, the last request has no answer); `ring_7`, `ring_not_restored`,
  `next_not_restored` fail inside their EXPECTED lines. Reference processor seconds 21.408,
  20.422 (21.522 on the repeat); dearest right design `waits_10ms` 14.747; budget 115 s
  (`cpu_budget_s(0.75)`). Slowest reference power-up 4.8 ms (margin 98 % of 250 ms).
- `yk22-mxf4` (`~/lab-runs/yk22/mxf4`, 27 rows, 213.8 s): reference@l4s1 pass, reference@l4s2
  pass, reference@l4s1-again pass (script.txt, token_uart.txt and bench.log identical);
  starter fails `cut_twice`, `cut_in_erase`, `always_a_copy`; all four correct designs pass;
  `l4_plays_the_table` and `l4_plays_by_place` fail `answers` at both seeds (0 of 200 twin
  draws pass each); `l4_waits_10ms` passes (last answer 1969.0 ms), `l4_waits_13ms` fails
  `answers`, `cut_back_again`, `last_eight_refused`; `l4_crc_not_checked`, `l4_full_at_seven`
  and `l4_oldest_forgotten` fail inside their EXPECTED lines (their cut failures are
  sometimes now because the replay places are drawn). Reference processor seconds 6.275,
  6.586; dearest right design `keeps_a_started_sector` 6.364 (`l4_waits_10ms` 6.836);
  budget 360 s. Slowest reference last answer 169.0 ms (margin 93 % of 2.5 s).

In 1,000 twin seeds the guard tests hold: every drawn request is in a ring the test itself
keeps; the sequence numbers count up over all requests except `REPLAY_SAME_SEQ` and two drawn
replays carrying their pair's first number; the twin-place combinations are uniform over the
22 non-zero feasible level 2 combinations and the 17 level 3 combinations, whose most frequent
combination is under 8 % of 1,000 draws; level 3 has 2/3/3 drawn replays per power-up and one
before the first accepted printed request after each cut; level 4 has 167 requests (118 new
AUTHs, 49 replays, 13 cuts), eight re-used-nonce new AUTHs at drawn numbers (not low, not a
cut row, not the last eight) and at least three next replays with the same nonce. Each guard
was broken by hand once and its failure quoted in the worker's report. `docs/margins.json`
was regenerated from the yk22 reference rows.

Replaced by yk23 below: the twin places became two twin groups per level (the combinations and the
8 % line are history), the other four drawn replays keep their old places and the bound is 1/18.

## yk23: twin groups, order drawn, sequence numbers only outside groups

Code and tests only (no pod runs; the host twin). Transcripts: `~/lab-scratch/yk23/measure.log`
and `~/lab-scratch/yk23/red.log`.

- Bounds: the best challenge-blind program that knows the table, all numbers and sequence
  numbers passes 50 of 1,000 draws at level 2 (5.0 %) and 56 of 1,000 at level 3 (5.6 %); the
  true value is 1/18 = 5.6 % (guard b; test seeds 0 to 999). A drawn replay with an old
  sequence number is seen through.
- Red-team rows at 200 twin draws: `l2_plays_by_nonce` passes 6 of 200 (seeds 39, 72, 94, 100,
  142, 179) and `plays_by_nonce` 12 of 200 (seeds 11, 19, 29, 39, 52, 69, 106, 167, 179, 186,
  189, 197); both know each group has two drawn replays, bet the last printed requests of each
  group are the printed ones, and fail seeds 1 and 2. `l2_plays_by_seq`, `l2_plays_the_table`,
  `plays_by_seq`, `plays_the_table`, `l4_plays_the_table` and `l4_plays_by_place` pass 0 of
  200 (`red.log`).
- The untouched level 3 starter scores 24 (82 of 200 seeds), 25 (97) and 26 (21) of 33
  (`measure.log`); the statement says "passes 24 or a few more, by the draw", and
  `docs/hints.md` gives 24 to 26.
- `EXPECTED_L2` and `EXPECTED_L3` were measured in the host twin at seeds 1 to 50 and
  4294967295 (`measure.log`). Rows the twin cannot run keep their Renode lines: the
  run-completes rows (`busy_after_done`, `jump_to_nowhere`), the clock rows (`waits_15ms`,
  `never_answers`, `waits_10ms`, and level 2's `waits_13ms`, `l2_never_answers`,
  `l2_waits_10ms`). `upper_ram` cannot run in the twin (yk22's line was the twin's crash);
  its line is `noinit_ram`'s with note `not run in the twin; flown`. `raw_overwrite` keeps its
  yk19 line. Changes from yk22: `l2_plays_by_nonce` and `plays_by_nonce` lose `always=drawn_replays`
  (now `always=-`, `sometimes` with `drawn_replays` and the group-mismatch printed checks);
  `l2_last_pair_only` gains `replay_distance_2` and `ring_holds_eight` always; `l2_no_stale_rule`
  and `l2_stale_one_late` move `ring_holds_eight` to always and `drawn_replays` to sometimes;
  `l2_plays_the_table` gains `replay_stale` always; `l2_plays_by_seq` gains `replay_in_window`
  always; at level 3 `arm_replay_open` moves its four sometimes checks to always
  (`replay_in_window`, `ring_holds_eight` included), `counter_not_restored` drops `replay_stale`
  sometimes, `next_not_restored` becomes `always=ring_order`, `nonce_only_identity` moves
  `ring_holds_eight` to always, `persist_too_early` drops `ring_holds_eight` sometimes,
  `ring_7` drops `replay_stale` sometimes, `seq_is_identity` gains `replay_in_window` and
  `ring_holds_eight` always, `plays_the_table` gains `auth_106`, `auth_108`, `low_nonce_not_full`
  always, and `plays_by_seq` gains `low_nonce_not_full` always.
- Guards a, b, c pass at 1,000 seeds: the 6 and 3 arrangements each occur within 1/6 (1/3) plus
  or minus 0.045; all drawn pairs are in a ring the test keeps; the two old sequence numbers
  are among the other four and never in a group. Each guard was broken by hand once and its
  failure quoted in the worker's report.
