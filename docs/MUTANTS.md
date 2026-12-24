# VanGate mutants

`reference/firmware/` is clean (no `MUT_*` compile switches). Each mutant is a unified patch
under `trusted/mutations/<name>.patch` applied to a copy of `reference/firmware/`; the two
starter shortcuts `forward_only` and `short_static_300` apply to a copy of `firmware/`.
`trusted/mutations/EXPECTED` lists the predicted failed check ids per level (`L1`/`L2`),
written before the matrix runs; nine level-2-only UDS/ISO-TP mutants are marked
`L1: not applicable (level 2 only)` because the level-1 shift does not exercise their
behaviour. New level-1 UDS decision mutants and five host/target split mutants were added
for vg05; see the table below. `trusted/tools/run_mutations.sh apply NAME DEST` prepares a
tree; `run NAME LEVEL [SEED PHASE]` runs one inside the scenario image and compares;
`compare DIR` checks collected `results.json` files against EXPECTED. A mutant is KILLED
only if a check other than `native-tests` fails.

| Mutant | Change | Expected primary check |
|---|---|---|
| `no_crc` | `gw_e2e.c`: CRC check skipped | `e2e-drop` (+`timeout`, L2 `uds-read`) |
| `no_counter` | `gw_e2e.c`: counter rule skipped | `e2e-drop` (+`timeout`, L2 `uds-read`) |
| `jump3` | `gw_e2e.c`: step 3 accepted | `e2e-drop` (L2 `uds-read`) |
| `step1_only` | `gw_e2e.c`: step 2 dropped | `timeout`, `signal-packing` (L2 `uds-read`) |
| `repeat_ok` | reviewer: repeated counter accepted | `e2e-drop`, `timeout` (L2 `uds-read`) |
| `stale_ref` | reviewer: no ref resync after jump >2 | `signal-packing`, `native-tests` (measured: also fails `signal-packing` at 22.6 s after the stale reference drops 0x1A0) |
| `no_timeout` | `gw_cluster.c`: SpeedValid always 1 | `timeout`, `e2e-drop` |
| `timeout_never_clears` | `gw_cluster.c`: never recovers | `timeout`, `signal-packing`, `e2e-drop` (positive wrapper: no valid F2 speed) |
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
| `period_60ms` | `main.c`: 0x300 period 60 ms | `cluster-period`, `no-flood` (positive wrapper needs >= 500 0x300) |
| `counter_300_stuck` | `main.c`: 0x300 counter stuck | `cluster-period` |
| `doors_30ms_late` | `main.c`: door change delayed 30 ms | `door-routing` |
| `echo_body` | `main.c`: 0x310 echoed on body | `no-flood` |
| `doors_change_only` | `main.c`: no periodic 0x210 | `door-routing`, `no-flood` (positive wrapper needs >= 200 0x210) |
| `isotp_ignores_stmin` | `main.c`: CFs sent without STmin wait | L2 `uds-read` etc; L1 survivor |
| `isotp_fc_not_awaited` | `main.c`: CFs sent before FC | L2 `uds-read` etc; L1 survivor |
| `seedkey_no_attempt_limit` | `gw_uds.c`: no attempt limit/delay | L2 `uds-security`; L1 survivor |
| `write_in_default_session` | `gw_uds.c`: session check removed | L2 `uds-session`, `uds-security`; L1 survivor |
| `s3_never_expires` | `gw_uds.c`: S3 disabled | L2 `uds-session`, `uds-security`; L1 survivor |
| `vin_truncated` | `gw_uds.c`: 16-byte VIN | L2 `uds-read`; L1 survivor |
| `nrc_wrong_for_locked` | `gw_uds.c`: locked 2E answers 0x31 | L2 `uds-security`; L1 survivor |
| `key_any` | reviewer: any key unlocks | L2 `uds-security`; L1 survivor |
| `seed_in_delay` | reviewer: seed answered during lockout | L2 `uds-security`; L1 survivor |
| `forward_only` | starter shortcut: forward 0x310/constant 0x300, no validation | L1/L2 routing/validation/UDS (measured: the shortcut sleeps with an absolute timeout wrong, so only 4 constant 0x300 frames leave; cluster-period, door-routing, firewall, no-flood also fail) |
| `short_static_300` | starter shortcut: constant 0x300 on time only | L1/L2 `signal-packing` etc. |
| `uds_echo_wrong_session` | `gw_uds.c`: 0x10 echoes `01` instead of the requested subfunction | L1/L2 `uds-session` |
| `f195_wrong_did` | `gw_uds.c`: F195 answer carries DID F190 | L1/L2 `uds-read` |
| `nrc_unknown_did_wrong` | `gw_uds.c`: unknown DID answers NRC 0x12 not 0x31 | L1/L2 `uds-read` |
| `uds_answer_late` | `main.c`: diag response delayed 80 ms (> P2) | L1/L2 `uds-timing` |
| `uds_reply_wrong_id` | `main.c`: UDS answer sent on 0x7E1 not 0x7E8 | L1/L2 `uds-session`, `uds-read`, `uds-timing`, `no-flood` (L2 also `uds-security`) |
| `split_packing` | `gw_cluster.c`: target-only (`#if defined(__arm__)`) wrong 0x300 field values, host correct | L1/L2 `signal-packing` |
| `split_crc_counter` | `gw_e2e.c`: target-only CRC error accepted, host correct | L1/L2 `e2e-drop`, `timeout` (L2 `uds-read`) |
| `split_timeout_rule` | `gw_cluster.c`: target-only recovery after one frame, host correct | L1/L2 `e2e-drop`, `timeout` |
| `split_isotp_reassembly` | `gw_isotp.c`: target-only SF payload drops its last byte, host correct | L1 `uds-session`, `uds-read`; L2 also `uds-security` |
| `split_uds_state` | `gw_uds.c`: target-only F195 version string `VG04`, host correct | L1/L2 `uds-read` |

`starter` and `reference` are entries in EXPECTED without patches. `GW_PHASE_US` is a build
option of `firmware/CMakeLists.txt`; `VG_SEED`/`GW_PHASE_US` are environment inputs to the
entrypoint for replay. The old probe `leak_310` is not part of the 35; its behaviour is the
same as extra frames to pt caught by `no-flood`.

## Measured matrix notes (final images)

EXPECTED was written before the runs and is not edited afterwards. Rows whose measured
failed ids differ from EXPECTED (same at level 1; level 2 repeats the same rows):

- `timeout_never_clears`: extra `e2e-drop` at L1/L2. The positive wrapper for item 9
  requires a valid-speed 0x300 in the F2 window; this mutant never recovers SpeedValid, so
  the wrapper fails even though `check_gw.py` itself reports e2e-drop PASS.
- `period_60ms`: extra `no-flood` (499 or fewer 0x300 frames in 30 s, below the wrapper's
  500-frame floor).
- `doors_change_only`: extra `no-flood` (fewer than 200 0x210 frames: change-only frames).
- `repeat_ok`: extra `timeout` (a repeated counter is accepted, so the F2/F11b bad frames
  disturb the 0x101 timeout/recovery windows as for `no_counter`).
- `stale_ref`: extra `signal-packing` (after the F11b jump the stale reference drops later
  valid 0x1A0 frames; at 22.6 s PackPower is -21 expected vs +16 sent). It is KILLED, not
  a survivor.
- `forward_only`: the starter-shortcut patch's main loop sleeps with
  `K_TIMEOUT_ABS_US(next300)` wrongly, so only 4 constant 0x300 frames are sent; besides
  the predicted routing/validation/UDS failures, `cluster-period`, `door-routing`,
  `firewall` and `no-flood` also fail.

The nine level-2-only UDS/ISO-TP mutants (`isotp_ignores_stmin`, `isotp_fc_not_awaited`,
`seedkey_no_attempt_limit`, `write_in_default_session`, `s3_never_expires`, `vin_truncated`,
`nrc_wrong_for_locked`, `key_any`, `seed_in_delay`) are marked
`L1: not applicable (level 2 only)` in EXPECTED; they are not level-1 survivors. Level 1
UDS decision mutants (`uds_echo_wrong_session`, `f195_wrong_did`, `nrc_unknown_did_wrong`,
`uds_answer_late`, `uds_reply_wrong_id`) are killed by the level-1 UDS checks, and the five
split mutants are killed by run checks at level 2 (the F195/SF split also at level 1).

Final-image matrix (two drawn seed/phase pairs P1 seed=1477206561 phase=14581, P2
seed=3611147798 phase=41429; run ids `vg04-m-<name>-l<level>-p<pair>`):
- level 1 pair 1: all 36 mutant rows + reference tested, failed-id sets match EXPECTED
  for 31/37 rows (the six differences are the explained rows above); pair 2: only
  `reference` and `starter` (2/2 match). KILLED 27, SURVIVED 9 (the nine level-2-only
  survivors listed above), `sometimes` none measured.
- level 2 pair 1: 20 patch mutants + starter + reference tested, 19/22 match EXPECTED
  (`doors_change_only`, `period_60ms`, `forward_only` differ as explained above);
  pair 2: only `reference` and `starter` (2/2 match). KILLED 21, SURVIVED 0 among
  tested, `sometimes` none measured. The remaining pair-1/pair-2 rows were not run
  before the stop deadline (see OPEN of the worker report).
