# YubiKey level 3: mutation matrix and measurements

Image for every run: `renode-lab/yubikey:yk10`. Each mutant patch under
`tests/mutations/` was applied with `git apply` to a fresh copy of `reference/`
under `/tmp/yk11-mut-<mutant>/`, and the mutant was run with
`--firmware /tmp/yk11-mut-<mutant>/reference/firmware`. Outputs are under
`~/lab-runs/yk11/<run id>`.

## Mutant matrix

| mutant | exit code | failed check ids | run id |
|---|---|---|---|
| `state_ram_only` | 1 | `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` | `yk11-mut-state_ram_only` |
| `ring_not_restored` | 1 | `replay_distance_2`, `replay_same_seq` | `yk11-mut-ring_not_restored` |
| `counter_not_restored` | 1 | `low_nonce_not_full` | `yk11-mut-counter_not_restored` |
| `seq_is_identity` | 1 | `replay_next_seq`, `replay_distance_2`, `replay_same_seq`, `replay_in_window` | `yk11-mut-seq_is_identity` |
| `nonce_only_identity` | 1 | `nonce_new_challenge`, `nonce_last_byte`, `replay_stale` | `yk11-mut-nonce_only_identity` |
| `challenge_prefix` | 1 | `nonce_last_byte`, `replay_stale` | `yk11-mut-challenge_prefix` |
| `no_stale_rule` | 1 | `replay_stale` | `yk11-mut-no_stale_rule` |
| `stale_when_not_full` | 1 | `low_nonce_not_full` | `yk11-mut-stale_when_not_full` |
| `ring_7` | 0 | SURVIVES (defect) | `yk11-mut-ring_7` |
| `replay_before_touch` | 1 | `replay_no_touch` | `yk11-mut-replay_before_touch` |
| `cmd_before_crc` | 0 | SURVIVES (defect) | `yk11-mut-cmd_before_crc` |
| `reject_counts` | 1 | `replay_next_seq`, `replay_distance_2`, `replay_same_seq`, `replay_no_touch`, `replay_stale`, `replay_in_window` | `yk11-mut-reject_counts` |
| `touch_not_required` | 1 | `replay_no_touch` | `yk11-mut-touch_not_required` |
| `erase_every_auth` | 1 | `flash_wear` | `yk11-mut-erase_every_auth` |
| `reads_slot_0` | 1 | `low_nonce_not_full`, `replay_distance_2`, `replay_same_seq` | `yk11-mut-reads_slot_0` |

### Survivors

- `ring_7` (`yk11-mut-ring_7`): exit code 0; `results.json` has `passed: true`,
  score `earned=29` / `possible=29`; `log.txt` has `[PASS] REPLAY_STALE`,
  `[PASS] STALE_BOUNDARY`, `[PASS] REPLAY_IN_WINDOW`, and
  `[PASS] FLASH_WEAR: erases=2 limit=4`. The checks that run after `AUTH_109`
  only replay `(0x100, 0x20)` through the stale rule and `(0x104, 0x24)` from
  inside the ring, plus the new pair `(0x103, 0x43)` on the stale boundary; the
  eighth pair that the reference keeps and the 7-entry ring drops, the pair
  from `NONCE_NEW_CHALLENGE`, is never replayed, and `STALE_BOUNDARY` still has
  nonce `0x103` equal to the lowest remaining nonce.
- `cmd_before_crc` (`yk11-mut-cmd_before_crc`): exit code 0; `results.json` has
  `passed: true`, score `earned=29` / `possible=29`; `log.txt` has
  `[PASS] BAD_CRC_REPLAY` and `[PASS] UNKNOWN_CMD`. `BAD_CRC_REPLAY` is an
  `AUTH` (known command) with a bad CRC, and `UNKNOWN_CMD` has a valid CRC, so
  no scripted request has both an unknown command and a bad CRC; checking the
  command before the CRC returns the same status for every request.

## Reference and starter measurements

Values are from `metrics.json` of `yk11-ref` and `yk11-starter`; the flash erase
count is the `[PASS] FLASH_WEAR: ...` line printed by each run (`flash_wear`
detail `erases=N limit=4` in `results.json`).

| run | exit_code | wall_seconds | memory_peak_bytes | cpu_usec | flash erase count printed |
|---|---|---|---|---|---|
| `yk11-ref` | 0 | 40.96 | 1117040640 | 65168335 | `erases=2 limit=4` |
| `yk11-starter` | 1 | 39.94 | 1113542656 | 65070647 | `erases=0 limit=4` |

## Check coverage over the 29 ids

### Killed check ids

| check id | mutants that kill it |
|---|---|
| `replay_next_seq` | `seq_is_identity`, `reject_counts` |
| `low_nonce_not_full` | `state_ram_only`, `counter_not_restored`, `stale_when_not_full`, `reads_slot_0` |
| `replay_distance_2` | `state_ram_only`, `ring_not_restored`, `seq_is_identity`, `reject_counts`, `reads_slot_0` |
| `replay_same_seq` | `state_ram_only`, `ring_not_restored`, `seq_is_identity`, `reject_counts`, `reads_slot_0` |
| `replay_no_touch` | `replay_before_touch`, `reject_counts`, `touch_not_required` |
| `nonce_new_challenge` | `nonce_only_identity` |
| `nonce_last_byte` | `nonce_only_identity`, `challenge_prefix` |
| `replay_stale` | `nonce_only_identity`, `challenge_prefix`, `no_stale_rule`, `reject_counts` |
| `replay_in_window` | `seq_is_identity`, `reject_counts` |
| `flash_wear` | `erase_every_auth` |

### never killed

Every check id that no mutant fails, in full:

- `token_boot`
- `power_cut`
- `get_info`
- `auth_first`
- `auth_101`
- `auth_102`
- `auth_103`
- `bad_crc_replay`
- `unknown_cmd`
- `auth_104`
- `auth_105`
- `auth_106`
- `auth_107`
- `auth_108`
- `auth_109`
- `stale_boundary`
- `auth_fresh`
- `script_completion`
- `report_html_written_to_workspace_output`

No `auth_1xx` id is killed by any mutant in this matrix; all of them are in the
`never killed` list.