
## Level 3: sessions that end, and security access

You write the rest of `gw_uds.c`: about 120 lines. Everything of levels 1 and 2 is given and stays graded. Plan 1.5
to 2 hours.

- **End of a session (S3).** When more than 5 s pass between two requests, the extended session has ended before
  the second one is handled: the gateway is in the default session again. Any request restarts the 5 s. Requests after 4.9 s
  and after 5.1 s are both tried.
- **`27 01`, ask for a seed.** Response `67 01` and a new 32-bit seed, big-endian. The seeds are the xorshift32 stream
  `s ^= s << 13; s ^= s >> 17; s ^= s << 5` that starts from `run_seed` (from `0x9E3779B9` if that is 0): step once, then answer
  with `s`. `main.c` hands `run_seed`, drawn for each run, to `gw_uds_init`.
- **`27 02` and 4 bytes, the key.** The right key is `gw_seedkey_compute(seed)` from `include/gw_seedkey.h`, big-endian.
  Right: `67 02`, and the gateway is unlocked. Wrong: `7F 27 35`. The **third** wrong key: `7F 27 36`, and a **lockout of 2 s**
  starts. A seed is good for one key. A key without a seed: `7F 27 22`.
- **During the lockout** both subfunctions get `7F 27 37`. After it the count of wrong keys starts from 0. A right key also
  sets it to 0.
- Another subfunction of `27`: `7F 27 12`. A wrong length: `7F 27 13`.
- **`2E D0 10` and 2 bytes, write the speed offset.** Response `6E D0 10`. Check in this order: shorter than 3 bytes `7F 2E 13`; not in the
  extended session `7F 2E 7F`; not unlocked `7F 2E 33`; another identifier `7F 2E 31`; not 5 bytes long `7F 2E 13`.
- Every `10 01` and `10 03` locks the gateway again and forgets the seed.
