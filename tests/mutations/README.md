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
