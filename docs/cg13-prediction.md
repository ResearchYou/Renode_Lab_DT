# cg13: prediction of the twelve cluster rows (six `arm_` split mutants)

Written 2026-12-26 14:51 +02:00, before the first cluster row, at tree `ed48b30d`.  The rows run
on the images of record `renode-lab/coldgate:cg12-l1` and `renode-lab/coldgate:cg12-l2`; no
image is built in this task (`trusted/mutations/` is not copied into the image).  The packs are
prepared from the six `arm_` patches with `labkit.matrix prepare`, one pack per level, rows
`<patch>@s1` (`CG_SEED=1`) and `<patch>@s2` (`CG_SEED=2`).  `CG_RUN_ANYWAY` is not used:
`trusted/tools/grade.py`'s `participant_steps` returns `"host suite"` only when the host suite
is red, and these trees build and pass the host suite on the host (78 of 78 cases each), so
the emulated run proceeds without the switch.

All six patches are `#if defined(__arm__)` twins of an existing wrong pure function: the host
(`#else`) branch is the accepted code, so `native-tests` passes at every seed and is not in
any `always=`; the board branch is the wrong code of the patch's non-split twin.  The predicted
run checks are the non-split twin's matrix result at seeds 1 and 2 (`docs/cg12-mismatches.md`
and `~/lab-runs/cg11/compare-l1.txt`, `compare-l2.txt`) without `native-tests`.

## Per patch

| patch | level | base | function | non-split twin: cg11/cg12 run checks at s1, s2 | predicted failing checks at every seed (run checks only) |
|---|---:|---|---|---|---|
| `arm_own_tid` | 1 | `poll_200` | `mbap_build` | `own_tid`: `broken-reply,mbap,no-answer,own-answer,replies` | `broken-reply,mbap,no-answer,own-answer,replies` |
| `arm_crc_init_0` | 1 | `poll_200` | `crc16_modbus` | `crc_init_0`: `no-answer,own-answer,replies,rtu-request` | `no-answer,own-answer,replies,rtu-request` |
| `arm_no_crc_check` | 1 | `poll_200` | `rtu_check` | `no_crc_check`: `broken-reply` | `broken-reply` |
| `arm_unit_fixed_in_answer` | 2 | `l2_poll` | `mbap_build` | `unit_fixed_in_answer`: `mbap` (level 1 base; the level 2 checks read the PDU) | `mbap` |
| `arm_no_address_check` | 2 | `l2_poll` | `rtu_check` | `no_address_check`: `broken-reply` (level 1 base; the level 2 checks read valid replies) | `broken-reply` |
| `arm_crc_high_first` | 2 | `l2_poll` | `rtu_build` | `crc_high_first`: `no-answer,own-answer,replies,rtu-request` (level 1 base) | `bad-requests,broadcast,broken-reply,late-reply,no-answer,own-answer,queue,reconnect,replies,rtu-request,stalled-client` |

For `arm_crc_high_first` at level 2 the bad CRC makes both devices reject every request and the
gateway reject every reply.  The five level 1 checks above fail as for the twin; `mbap` passes
(headers are right), `two-clients` passes (the gateway answers 0x0B within 2 s) and `bus-timing`
passes (the gateway's frames keep the silence and are spaced by the 300 ms timeout).  The six
level 2 checks all fail: `late-reply` (neither the device's late frame nor its own reply),
`stalled-client` (stall answered without its device), `reconnect` (`after_reconn` answered
without its device), `queue` (pipeline answered without its device), `broadcast` (no device REQ
line for the broadcast and `bcast_follow` without its device) and `bad-requests` (`after_reconn`
answered without its device); `broken-reply` also fails because the 300 ms bus timeout of
`l2_poll` (against 200 ms at `poll_200`) puts the 0x0B past the 502 ms window.

`native-tests`: predicted to pass for all six (78 of 78 host suite cases right).

## Predicted rows

Each row runs on the image of its level, both seeds; verdict `fail`, exit code 1,
`run-completes` and `native-tests` pass.

| level | label | tree | seed | pred exit | pred verdict | pred failing checks |
|---:|---|---|---:|---:|---|---|
| 1 | `arm_own_tid@s1` | `poll_200` + overlay `arm_own_tid` | 1 | 1 | fail | `broken-reply,mbap,no-answer,own-answer,replies` |
| 1 | `arm_own_tid@s2` | `poll_200` + overlay `arm_own_tid` | 2 | 1 | fail | `broken-reply,mbap,no-answer,own-answer,replies` |
| 1 | `arm_crc_init_0@s1` | `poll_200` + overlay `arm_crc_init_0` | 1 | 1 | fail | `no-answer,own-answer,replies,rtu-request` |
| 1 | `arm_crc_init_0@s2` | `poll_200` + overlay `arm_crc_init_0` | 2 | 1 | fail | `no-answer,own-answer,replies,rtu-request` |
| 1 | `arm_no_crc_check@s1` | `poll_200` + overlay `arm_no_crc_check` | 1 | 1 | fail | `broken-reply` |
| 1 | `arm_no_crc_check@s2` | `poll_200` + overlay `arm_no_crc_check` | 2 | 1 | fail | `broken-reply` |
| 2 | `arm_unit_fixed_in_answer@s1` | `l2_poll` + overlay `arm_unit_fixed_in_answer` | 1 | 1 | fail | `mbap` |
| 2 | `arm_unit_fixed_in_answer@s2` | `l2_poll` + overlay `arm_unit_fixed_in_answer` | 2 | 1 | fail | `mbap` |
| 2 | `arm_no_address_check@s1` | `l2_poll` + overlay `arm_no_address_check` | 1 | 1 | fail | `broken-reply` |
| 2 | `arm_no_address_check@s2` | `l2_poll` + overlay `arm_no_address_check` | 2 | 1 | fail | `broken-reply` |
| 2 | `arm_crc_high_first@s1` | `l2_poll` + overlay `arm_crc_high_first` | 1 | 1 | fail | `bad-requests,broadcast,broken-reply,late-reply,no-answer,own-answer,queue,reconnect,replies,rtu-request,stalled-client` |
| 2 | `arm_crc_high_first@s2` | `l2_poll` + overlay `arm_crc_high_first` | 2 | 1 | fail | `bad-requests,broadcast,broken-reply,late-reply,no-answer,own-answer,queue,reconnect,replies,rtu-request,stalled-client` |