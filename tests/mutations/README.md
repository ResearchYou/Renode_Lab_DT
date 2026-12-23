# YubiKey level 3 mutation patches

Each patch applies with `git apply` to a fresh copy of `reference/` (paths
`a/reference/firmware/main.c`, `b/reference/firmware/main.c`) and changes one
behaviour the problem statement requires. The statement sentence each mutant
violates (from `ide/problem/problem.md` and `scenario.yaml`):

- `state_ram_only` - "Implement `persist_state` and `restore_state` in `firmware/main.c` so the counter and replay ring in flash sector 1 survive the power cut after request 6." (nothing is written to flash)
- `ring_not_restored` - "Restore the highest-counter record at boot and rebuild the replay ring from the newest records." (counter restored, ring left empty)
- `counter_not_restored` - "the counter must continue from where it was instead of starting over." (ring restored, counter starts over)
- `seq_is_identity` - "The identity of an AUTH request is the pair (nonce, challenge). The HID sequence number is transport only: never compare it."
- `nonce_only_identity` - "A request with a nonce already in the ring but a different challenge is NOT a replay."
- `challenge_prefix` - "The identity of an AUTH request is the pair (nonce, challenge)." (challenge compared on fewer than all 32 bytes)
- `no_stale_rule` - "Stale rule: once the ring is full, a request whose nonce is lower than the lowest nonce among the 8 stored pairs is also a replay (it is older than anything the token still remembers; the honest host sends increasing nonces)."
- `stale_when_not_full` - "Stale rule: once the ring is full, a request whose nonce is lower than the lowest nonce among the 8 stored pairs is also a replay" (applied before the ring is full)
- `ring_7` - "The token remembers the last `TOKEN_REPLAY_WINDOW` = 8 accepted pairs in a ring."
- `replay_before_touch` - "Precedence when several errors apply. The checks run in this order, and the first that fails is returned: 1. bad CRC: `ERR_CRC`; 2. unknown command: `ERR_CMD`; 3. no touch: `ERR_TOUCH`; 4. replay: `ERR_REPLAY`." (replay before touch)
- `cmd_before_crc` - "Level 2.1 required: errors checked in order CRC, command, touch, replay; a rejected request changes neither counter nor ring." (command before CRC)
- `reject_counts` - "A rejected request changes neither the counter nor the ring." (a rejected AUTH increments the counter)
- `touch_not_required` - "`AUTH`: requires touch presence, refuses replayed requests, increments a monotonic counter, and returns a MAC over `challenge || nonce || counter` using a resident secret."
- `erase_every_auth` - "erasing sector 1 on every AUTH passes the request checks and wears real flash out: the `flash_wear` check counts sector erases during the run and passes when the count is at most 4 (the reference's 2 plus 2). Append to a blank slot and erase only when the sector is full."
- `reads_slot_0` - "Restore the highest-counter record at boot and rebuild the replay ring from the newest records." (the first valid slot is loaded instead of the newest)
- `crc_not_checked` - "Precedence when several errors apply. The checks run in this order, and the first that fails is returned: 1. bad CRC: `ERR_CRC`; ..." (request validation is skipped, so a bad CRC is processed)
- `unknown_cmd_ok` - "Precedence when several errors apply. The checks run in this order, and the first that fails is returned: ... 2. unknown command: `ERR_CMD`; ..." (an unknown command answers `OK`)
- `stale_boundary_low` - "Stale rule: once the ring is full, a request whose nonce is lower than the lowest nonce among the 8 stored pairs is also a replay" (a nonce equal to the lowest stored nonce is rejected as stale too)
- `counter_stuck` - "`AUTH`: requires touch presence, refuses replayed requests, increments a monotonic counter, and returns a MAC over `challenge || nonce || counter` using a resident secret." (an accepted AUTH does not increment the counter)
- `auth_always_replay` - "A request whose pair is in the ring is a replay." (every AUTH after the first answers `ERR_REPLAY`)
- `info_needs_touch` - "An info request is answered without touch." (GET_INFO without touch answers `ERR_TOUCH`)
- `no_boot_line` - "the boot line is not printed after the reset" (`TOKEN: boot YK-MOCK challenge-response` is omitted, so `token_boot` fails)

## Why the two appended requests are there (yk-12)

The first 24 requests could not separate two wrong behaviours, so requests 25
and 26 were appended after `AUTH_FRESH`:

- `BAD_CRC_UNKNOWN_CMD` (request 25): command `0x7F` (unknown), nonce
  `0x103`, challenge seed `0x23`, touch present, broken CRC; expected
  `ERR_CRC` counter 15. Before it, `BAD_CRC_REPLAY` was a known `AUTH` with a
  bad CRC and `UNKNOWN_CMD` had a valid CRC, so checking command before CRC
  returned the same status on both. This row has both errors at once:
  reference (CRC first) answers `ERR_CRC`; `cmd_before_crc` answers `ERR_CMD`;
  `crc_not_checked` answers `ERR_CMD` as well (and also fails
  `BAD_CRC_REPLAY`).
- `RING_HOLDS_EIGHT` (request 26): replays `(nonce 0x104, challenge seed 0x24)`,
  the pair of `AUTH_104`, with touch; expected `ERR_REPLAY` counter 15. On
  paper, the accepted pairs in order are `AUTH_FIRST` `(0x100,0x20)`,
  `AUTH_101`..`AUTH_103`, `LOW_NONCE_NOT_FULL` `(0x0FF,0x1F)`,
  `NONCE_NEW_CHALLENGE` `(0x103,0x33)`, `NONCE_LAST_BYTE` `(0x103,0x23 with
  last byte XOR 0x01)`, `AUTH_104`..`AUTH_109`, `STALE_BOUNDARY`
  `(0x103,0x43)` and `AUTH_FRESH` `(0x10A,0x2A)`; every rejected request
  leaves the ring alone. The reference's 8-entry ring holds the last 8 of
  those: `AUTH_104` through `AUTH_FRESH`, including `(0x104,0x24)`. The
  7-entry ring of `ring_7` holds only the last 7: `AUTH_105` through
  `AUTH_FRESH`, so `(0x104,0x24)` has been dropped. The stale rule does not
  rescue `ring_7`: the lowest stored nonce in both rings is `0x103` (from
  `STALE_BOUNDARY`), and `0x104 < 0x103` is false, so the nonce is not stale.
  Reference therefore answers `ERR_REPLAY`, while `ring_7` accepts `OK` with
  counter 16 and fails the check. `seq_is_identity` (matches the HID sequence
  only, and row 26 uses sequence 25 which no accepted row has) and
  `reject_counts` (increments the counter on a rejected AUTH) also fail this
  row.
