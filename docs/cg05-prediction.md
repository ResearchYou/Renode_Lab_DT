# cg05: prediction of the 28 level 1 mutants at 1000 seeds and the six cluster rows

Written before the cg05 flights (the 28 mutants are `trusted/mutations/*.patch` against
`EXPECTED` commit `4f725616`, 2026-12-26T06:13:44+02:00). The cg04 measured table is the
baseline; Parts 1 to 3 change it as follows: the client stops at `end_ms` and ends every log
(no `err` seeds), a never-sent request is charged to the check that owns its event kind, the
plan gains 3 subset read pairs (6 requests) in the mixed window, `read_cache_1s` row 26 exists,
and `rtu-request` counts a request seen by a device's REQ line as on the bus.

Notation: A = fails at all 1000 seeds, S = fails at some seeds, N = fails at none. The
predicted passing count is seeds where every check passes (all 0; no rule 7 candidate).

| mutant | A (all 1000) | S (some) | N (none) | pred pass/1000 | change from cg04 measured table |
|---|---|---|---:|---:|---|
| always_0b | rtu-request,bus-timing,replies,no-answer,own-answer | - | rc,two,mbap,brk | 0 | no check class changes; err 0 remains |
| one_client | two-clients,mbap,rtu-request,replies,no-answer,broken-reply,own-answer | - | rc,bus | 0 | replies 0 -> A (panel exc01/exc02 unsent); no err; rtu still A because panel TX requests are not on the bus |
| own_tid | mbap,replies,no-answer,broken-reply,own-answer | - | rc,two,rtu,bus | 0 | rtu 78/200 -> N (unsent skipped, sent frames on bus); rep/noa/brk 78/200 -> A; err 122 -> 0 |
| length_is_pdu | mbap,replies,no-answer,broken-reply,own-answer | - | rc,two,rtu,bus | 0 | rtu 78/200 -> N; rep/noa/brk 78/200 -> A; err 122 -> 0 |
| unit_fixed_in_answer | mbap | - | all others | 0 | unchanged |
| one_recv_one_request | mbap,rtu-request,own-answer | two-clients | rc,bus,replies,no-answer,broken-reply | 0 | same classes (two-clients S); no err |
| crc_high_first | rtu-request,no-answer,own-answer | replies | rc,two,mbap,bus,brk | 0 | replies stays S (A in EXPECTED but 199/200 measured; ~5 seeds with a CRC-symmetric reply pass replies) |
| crc_init_0 | rtu-request,replies,no-answer,own-answer | - | rc,two,mbap,bus,brk | 0 | unchanged |
| address_fixed_1 | rtu-request,replies,no-answer,own-answer | - | rc,two,mbap,bus,brk | 0 | unchanged |
| pdu_truncated_12 | rtu-request,own-answer | - | rc,two,mbap,bus,replies,noa,brk | 0 | unchanged |
| no_silence | bus-timing | no-answer,own-answer | rc,two,mbap,rtu-request,replies,brk | 0 | rtu-request 200/200 -> N (REQ lines and glued-prefix CRC); noa/own stay S |
| silence_1ms | bus-timing | no-answer,own-answer | rc,two,mbap,rtu-request,replies,brk | 0 | rtu-request 200/200 -> N; noa/own stay S |
| sleep_between_bytes | bus-timing | - | all others | 0 | unchanged |
| no_wait_for_reply | bus-timing,replies,no-answer,own-answer | rtu-request | rc,two,mbap,brk | 0 | rtu-request A -> S (glued requests with a REQ line now count; a reply after the request can still hide one) |
| reply_is_first_read | replies | - | all others | 0 | unchanged |
| exception_becomes_0b | replies | - | all others | 0 | unchanged |
| no_crc_check | broken-reply | - | all others | 0 | unchanged |
| no_address_check | broken-reply | - | all others | 0 | unchanged |
| no_function_check | broken-reply | - | all others | 0 | unchanged |
| timeout_100ms | bus-timing,replies,no-answer | own-answer | rc,two,mbap,rtu-request,brk | 0 | rtu-request 49/200 -> N (requests with a REQ line count); bus A stays, rep/noa A stay |
| timeout_2s | two-clients,no-answer | broken-reply | rc,mbap,rtu-request,bus,replies,own-answer | 0 | rtu/own stay N; broken S; no err |
| silent_no_response | no-answer,broken-reply | - | rc,two,mbap,rtu-request,bus,replies,own-answer | 0 | unchanged; with end_ms the last requests are still sent (no err expected) |
| code_04_for_timeout | no-answer,broken-reply | - | all others | 0 | unchanged |
| answer_to_last_accepted | two-clients,mbap,broken-reply,own-answer | replies,no-answer | rc,rtu-request,bus | 0 | rtu 141/200 -> N; rep 0 -> S and noa 141/200 -> S (starved scada exc/dead requests are sometimes sent, sometimes never sent); brk/own -> A; err 59 -> 0 |
| route_by_tid | mbap,own-answer | - | all others | 0 | unchanged |
| read_cache_1s | own-answer,rtu-request | no-answer,broken-reply | rc,two,mbap,bus,replies | 0 | new row (EXPECTED line committed before any flight); the 3 subset pairs always fail own-answer and rtu-request |
| retry_once | no-answer,broken-reply,own-answer | - | all others | 0 | unchanged |
| periodic_poll | bus-timing,own-answer | - | all others | 0 | unchanged |

Predicted rule 7 findings: none (no mutant is predicted to pass every check at 20 or more of
1000 seeds; every mutant has at least one check it always fails or one it fails at all draws).

## Six cluster rows (level 1, `--cpu 2 --mem 3Gi`, output under `~/lab-runs/cg05/`)

Predicted exit code 0 for every row (Renode reaches its end; checks are judged by
`cg_checks.py`). Predicted checks and Renode wall seconds:

| row | seed | predicted failing checks | predicted wall s |
|---|---:|---|---:|
| accepted/poll_200 | 1 | none (all 9 pass) | 80 to 90 |
| accepted/poll_200 | 2 | none (all 9 pass) | 80 to 90 |
| accepted/threads_450 | 1 | none (all 9 pass) | 85 to 95 |
| smoke/gw | 1 | mbap,no-answer,broken-reply | 70 to 85 |
| own_tid | 1 | mbap,replies,no-answer,broken-reply,own-answer | 80 to 90 |
| silence_1ms | 1 | bus-timing,no-answer | 80 to 90 |

For the three accepted rows, `twin_compare.py` is predicted to show every answer byte-equal
and the same device order with no notes; per quantity (median / largest |twin-board| in us),
from docs/TWIN.md: poll_200 rows tx_rx ~1-2 / ~1000, silence ~18 / ~2500 (under 10 ms ~8 /
~1000), pause 0 / ~19, connect 0 / 200 at reconnects; threads_450 seed 1 tx_rx ~98 / ~1001,
silence ~17 / ~970 (short silences 2500 to 3100 on the board against 2900 or 3000 in the
twin, still above 1900), pause 0 / ~19, connect 0 / 200.
