# cg05: measured level 1 verdicts of the 28 SPEC section 6 wrong gateways

Flights of `trusted/mutations/*.patch` at level 1, seeds 1 to 1000 in chunks of 100 (one twin
run per seed, logs of judged seeds deleted after judging). Prediction: `trusted/mutations/EXPECTED`
(commit `4f725616`) and `docs/cg05-prediction.md` (commit `f3a47d4b`), not edited after the flights.
Raw per-seed lines: `~/lab-scratch/cg05/flight_seeds.tsv`; summary: `~/lab-scratch/cg05/flight_summary.json`;
first flight 06:18:54 local, all done in 730.4 s.

| mutant | base | changed | run-completes | two-clients | mbap | rtu-request | bus-timing | replies | no-answer | broken-reply | own-answer | no END | passed all |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| always_0b | poll_200 | 2 | 0 | 0 | 0 | 1000 | 1000 | 1000 | 1000 | 0 | 1000 | 0 | 0/1000 |
| one_client | poll_200 | 2 | 0 | 1000 | 1000 | 1000 | 0 | 811 | 1000 | 1000 | 1000 | 0 | 0/1000 |
| own_tid | poll_200 | 7 | 0 | 0 | 1000 | 7 | 0 | 1000 | 1000 | 1000 | 1000 | 0 | 0/1000 |
| length_is_pdu | poll_200 | 4 | 0 | 0 | 986 | 58 | 0 | 1000 | 1000 | 1000 | 1000 | 0 | 0/1000 |
| unit_fixed_in_answer | poll_200 | 2 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/1000 |
| one_recv_one_request | poll_200 | 7 | 0 | 446 | 1000 | 1000 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 |
| crc_high_first | poll_200 | 4 | 0 | 0 | 0 | 1000 | 0 | 991 | 1000 | 0 | 1000 | 0 | 0/1000 |
| crc_init_0 | poll_200 | 2 | 0 | 0 | 0 | 1000 | 0 | 1000 | 1000 | 0 | 1000 | 0 | 0/1000 |
| address_fixed_1 | poll_200 | 2 | 0 | 0 | 0 | 1000 | 0 | 1000 | 1000 | 0 | 1000 | 0 | 0/1000 |
| pdu_truncated_12 | poll_200 | 10 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 |
| no_silence | threads_450 | 1 | 0 | 0 | 0 | 504 | 1000 | 0 | 812 | 0 | 211 | 0 | 0/1000 |
| silence_1ms | threads_450 | 2 | 0 | 0 | 0 | 501 | 1000 | 0 | 812 | 0 | 210 | 0 | 0/1000 |
| sleep_between_bytes | threads_450 | 7 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 0/1000 |
| no_wait_for_reply | poll_200 | 2 | 0 | 0 | 0 | 999 | 1000 | 1000 | 1000 | 0 | 1000 | 0 | 0/1000 |
| reply_is_first_read | poll_200 | 6 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0/1000 |
| exception_becomes_0b | poll_200 | 3 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0/1000 |
| no_crc_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 |
| no_address_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 |
| no_function_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 |
| timeout_100ms | threads_450 | 2 | 0 | 0 | 0 | 194 | 1000 | 1000 | 1000 | 0 | 995 | 0 | 0/1000 |
| timeout_2s | poll_200 | 2 | 0 | 1000 | 0 | 0 | 0 | 0 | 1000 | 418 | 0 | 0 | 0/1000 |
| silent_no_response | poll_200 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0 | 0 | 0/1000 |
| code_04_for_timeout | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 1000 | 0 | 0 | 0/1000 |
| answer_to_last_accepted | poll_200 | 4 | 0 | 1000 | 1000 | 0 | 0 | 620 | 1000 | 1000 | 1000 | 0 | 0/1000 |
| route_by_tid | poll_200 | 13 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 |
| retry_once | poll_200 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 1000 | 1000 | 0 | 0/1000 |
| periodic_poll | poll_200 | 8 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 1000 | 0 | 0/1000 |
| read_cache_1s | poll_200 | 96 | 0 | 0 | 0 | 1000 | 0 | 0 | 9 | 5 | 1000 | 0 | 0/1000 |

`changed` is added plus removed lines of the patch. Each check column is the number of seeds
of 1000 at which that check failed; `no END` is seeds without a run-completes END line
(all 0: every judged run had END in all four logs); `passed all` is seeds where every check passed.

## Findings (rule 7)

None: no mutant passed every check at any seed (all 0/1000).

## Differences between the prediction and the measurement

One line per difference: `mutant check predicted->measured seeds/1000`.

- `one_client` `replies` A->S (811/1000): panel reaches its exception requests before end_ms on 189 seeds and loses them (never sent) on 811 seeds.
- `own_tid` `rtu-request` N->S (7/1000): on 7 seeds a sent request is not on the bus nor in a device REQ line (timeout drift leaves one request unsent by the gateway although its TX line exists).
- `length_is_pdu` `mbap` A->S (986/1000): 14 seeds keep enough of the shifted stream in step to pass the header and split checks.
- `length_is_pdu` `rtu-request` N->S (58/1000): the one-byte shift makes some clients' sent requests stop arriving on the bus on 58 seeds.
- `no_silence` `rtu-request` N->S (504/1000): a glued frame with a REQ line counts on the bus, but on 504 seeds some request is not recognized by the device (bytes collide with a reply) and is not on the bus either.
- `silence_1ms` `rtu-request` N->S (501/1000): same gluing; 501 seeds have a request in neither ON_BUS nor a REQ line.
- `timeout_100ms` `rtu-request` N->S (194/1000): requests lost or replaced when the 100 ms timeout sends the next request before a slow reply remain in neither ON_BUS nor a REQ line on 194 seeds.
- `answer_to_last_accepted` `no-answer` S->A (1000/1000): every seed has at least one dead request held up or sent without a response, so no-answer fails at all 1000.

No other class changed; the other 21 mutants match the predicted classes, and every mutant
passed all checks at 0 seeds as predicted.

