
## Level 3: sessions that end, and security access

<!-- level-intro:begin -->
### What you write at this level

Level 3's own work is the rest of `gw_uds.c`: about 120 lines.

- `gw_uds_tick`: end the 2 s lockout, and end the extended session after 5 s without a
  request — `TODO(level 3)`.
- `gw_uds_handle`: the `27 01`/`27 02` security access with wrong keys and the lockout —
  `TODO(level 3)`.
- `gw_uds_handle`: the `2E D0 10` write in the extended session while unlocked —
  `TODO(level 3)`.

### What is given and already works

Everything of levels 1 and 2 is already written in your starter (rules 1 to 5, the diagnostic
services, the multi-frame sender and the `22 F1 90` and `22 D0 01` answers), with the headers,
`vg_codec.c`, `vg_can.c`, `vg_log.c` and the receive side of `gw_isotp.c`. The starter builds
(`build`) and keeps the grader's inputs unchanged (`trusted-inputs`).

### What is graded

Every check in the table under "Running and reading the report", including the security access
check, and `native-tests`: all of levels 1 and 2 stay graded together with your session,
security and write answers.
<!-- level-intro:end -->

Level 3's work is the rest of `gw_uds.c`: about 120 lines. Everything of levels 1 and 2 is
given and stays graded. Plan 1.5 to 2 hours.

- **End of a session (S3).** When more than 5 s pass between two requests, the extended session has ended before
  the second one is handled: the gateway is in the default session again and the seed is forgotten, while the
  timeout does not clear the unlocked flag or the wrong-key count (a later `10 01` or `10 03` locks it again).
  Any request restarts the 5 s. Requests after 4.9 s and after 5.1 s are both tried.
- **`27 01`, ask for a seed.** Response `67 01` and a new 32-bit seed, big-endian. The seeds are the xorshift32 stream
  `s ^= s << 13; s ^= s >> 17; s ^= s << 5` that starts from `run_seed` (from `0x9E3779B9` if that is 0): step once, then answer
  with `s`. `main.c` hands `run_seed`, drawn for each run, to `gw_uds_init`.
- **`27 02` and 4 bytes, the key.** The right key is `gw_seedkey_compute(seed)` from `include/gw_seedkey.h`, big-endian.
  Right: `67 02`, and the gateway is unlocked. Wrong: `7F 27 35`. The **third** wrong key: `7F 27 36`, and a **lockout of 2 s**
  starts. A seed is good for one key. A key without a seed: `7F 27 22`.
- **Order of the negative answers of `27`.** Length is checked first: a `0x27` request shorter than 2 bytes, a
  `27 01` that is not 2 bytes long, or a `27 02` that is not 6 bytes long gets `7F 27 13`, even during the
  lockout; a subfunction other than `01` or `02` gets `7F 27 12`; then, while the 2 s lockout is active, a
  valid-length `27 01` or `27 02` gets `7F 27 37` before the seed check (so `27 02` without a seed during the
  lockout gets `7F 27 37`, not `7F 27 22`). After the lockout the count of wrong keys starts from 0; a right
  key also sets it to 0.
- **`2E D0 10` and 2 bytes, write the speed offset.** Response `6E D0 10`. Check in this order: shorter than 3 bytes `7F 2E 13`; not in the
  extended session `7F 2E 7F`; not unlocked `7F 2E 33`; another identifier `7F 2E 31`; not 5 bytes long `7F 2E 13`.
- Every `10 01` and `10 03` locks the gateway again and forgets the seed.
