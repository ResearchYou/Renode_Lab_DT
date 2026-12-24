# VanGate mutants

`reference/firmware/` is clean (no `MUT_*` compile switches). Each mutant is a unified patch
under `trusted/mutations/<name>.patch` applied to a copy of `reference/firmware/`; the two
starter shortcuts `forward_only` and `short_static_300` apply to a copy of `firmware/`.
`trusted/mutations/EXPECTED` lists the predicted failed check ids per level (`L1`/`L2`),
written before the matrix runs. `trusted/tools/run_mutations.sh apply NAME DEST` prepares a
tree; `run NAME LEVEL [SEED PHASE]` runs one inside the scenario image and compares;
`compare DIR` checks collected `results.json` files against EXPECTED. A mutant is KILLED
only if a check other than `native-tests` fails.

| Mutant | Change | Expected primary check |
|---|---|---|
| `no_crc` | `gw_e2e.c`: CRC check skipped | `e2e-drop` (+`timeout`, L2 `uds-read`) |
| `no_counter` | `gw_e2e.c`: counter rule skipped | `e2e-drop` (+`timeout`, L2 `uds-read`) |
| `jump3` | `gw_e2e.c`: step 3 accepted | `e2e-drop` (L2 `uds-read`) |
| `step1_only` | `gw_e2e.c`: step 2 dropped | `timeout`, `signal-packing` (L2 `uds-read`) |
| `repeat_ok` | reviewer: repeated counter accepted | `e2e-drop` (L2 `uds-read`) |
| `stale_ref` | reviewer: no ref resync after jump >2 | `native-tests` only (survivor) |
| `no_timeout` | `gw_cluster.c`: SpeedValid always 1 | `timeout`, `e2e-drop` |
| `timeout_never_clears` | `gw_cluster.c`: never recovers | `timeout`, `signal-packing` |
| `recover_after_one` | `gw_cluster.c`: recovery after one frame | `timeout`, `e2e-drop` |
| `timeout_50ms` | `gw_cluster.c`: 50 ms timeout | `timeout` (L2 `uds-read`) |
| `speed_truncated_div` | `gw_cluster.c`: /100 truncated | `signal-packing` |
| `speed_little_endian` | `gw_cluster.c`: wrong byte order | `signal-packing` |
| `packi_unsigned` | `gw_cluster.c`: PackI unsigned | `signal-packing` |
| `battlow_on_rounded` | `gw_cluster.c`: BattLow on rounded SoC | `signal-packing` |
| `brakewarn_never` | `gw_cluster.c`: BrakeWarn always 0 | `signal-packing` |
| `doors_no_counter` | `gw_doors.c`: counter never increments | `door-routing` |
| `no_dlc_crc_130_1a0` | `main.c`: only 0x101 validated | `e2e-drop` |
| `forward_all` | `main.c`: every body frame forwarded to pt | `firewall`, `no-flood` (L2 `uds-read`) |
| `use_body_pt_ids` | `main.c`: body 0x101/0x130 accepted | `firewall` (L2 `uds-read`) |
| `period_60ms` | `main.c`: 0x300 period 60 ms | `cluster-period` |
| `counter_300_stuck` | `main.c`: 0x300 counter stuck | `cluster-period` |
| `doors_30ms_late` | `main.c`: door change delayed 30 ms | `door-routing` |
| `echo_body` | `main.c`: 0x310 echoed on body | `no-flood` |
| `doors_change_only` | `main.c`: no periodic 0x210 | `door-routing` |
| `isotp_ignores_stmin` | `main.c`: CFs sent without STmin wait | L2 `uds-read` etc; L1 survivor |
| `isotp_fc_not_awaited` | `main.c`: CFs sent before FC | L2 `uds-read` etc; L1 survivor |
| `seedkey_no_attempt_limit` | `gw_uds.c`: no attempt limit/delay | L2 `uds-security`; L1 survivor |
| `write_in_default_session` | `gw_uds.c`: session check removed | L2 `uds-session`, `uds-security`; L1 survivor |
| `s3_never_expires` | `gw_uds.c`: S3 disabled | L2 `uds-session`, `uds-security`; L1 survivor |
| `vin_truncated` | `gw_uds.c`: 16-byte VIN | L2 `uds-read`; L1 survivor |
| `nrc_wrong_for_locked` | `gw_uds.c`: locked 2E answers 0x31 | L2 `uds-security`; L1 survivor |
| `key_any` | reviewer: any key unlocks | L2 `uds-security`; L1 survivor |
| `seed_in_delay` | reviewer: seed answered during lockout | L2 `uds-security`; L1 survivor |
| `forward_only` | starter shortcut: forward 0x310/constant 0x300, no validation | L1/L2 routing/validation/UDS |
| `short_static_300` | starter shortcut: constant 0x300 on time only | L1/L2 `signal-packing` etc. |

`starter` and `reference` are entries in EXPECTED without patches. `GW_PHASE_US` is a build
option of `firmware/CMakeLists.txt`; `VG_SEED`/`GW_PHASE_US` are environment inputs to the
entrypoint for replay. The old probe `leak_310` is not part of the 35; its behaviour is the
same as extra frames to pt caught by `no-flood`.
