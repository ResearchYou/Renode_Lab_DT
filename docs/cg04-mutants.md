# cg04: measured level 1 verdicts of the SPEC section 6 wrong gateways

Flights of `trusted/mutations/*.patch` at level 1, seeds 1 to 200 in chunks of 100 (one
twin run per seed, logs of a killed seed deleted after judging). The prediction is
`trusted/mutations/EXPECTED` (commit `a47a1d4d`), not edited after the flights. A seed
whose run does not reach all four END lines is reported in `err` with its first error and
is not counted as killed by a check. Raw per-seed lines: `~/lab-scratch/cg04/flight_seeds.tsv`;
summary: `~/lab-scratch/cg04/flight_summary.json`.

| mutant | base | changed | run-completes | two-clients | mbap | rtu-request | bus-timing | replies | no-answer | broken-reply | own-answer | err | passed all | predicted always met |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| always_0b | poll_200 | 2 | 0 | 0 | 0 | 200 | 200 | 200 | 200 | 0 | 200 | 0 | 0/200 | yes |
| one_client | poll_200 | 4 | 0 | 200 | 200 | 200 | 0 | 0 | 200 | 200 | 200 | 0 | 0/200 | yes |
| own_tid | poll_200 | 7 | 0 | 0 | 78 | 78 | 0 | 78 | 78 | 78 | 78 | 122 | 0/200 | no |
<!-- own_tid first error seed 1: scada.log has no END line; panel.log has no END line -->
| length_is_pdu | poll_200 | 4 | 0 | 0 | 78 | 78 | 0 | 78 | 78 | 78 | 78 | 122 | 0/200 | no |
<!-- length_is_pdu first error seed 3: scada.log has no END line; panel.log has no END line -->
| unit_fixed_in_answer | poll_200 | 2 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/200 | yes |
| one_recv_one_request | poll_200 | 7 | 0 | 107 | 200 | 200 | 0 | 0 | 0 | 0 | 200 | 0 | 0/200 | yes |
| crc_high_first | poll_200 | 4 | 0 | 0 | 0 | 200 | 0 | 199 | 200 | 0 | 200 | 0 | 0/200 | no |
| crc_init_0 | poll_200 | 2 | 0 | 0 | 0 | 200 | 0 | 200 | 200 | 0 | 200 | 0 | 0/200 | yes |
| address_fixed_1 | poll_200 | 2 | 0 | 0 | 0 | 200 | 0 | 200 | 200 | 0 | 200 | 0 | 0/200 | yes |
| pdu_truncated_12 | poll_200 | 10 | 0 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 200 | 0 | 0/200 | yes |
| no_silence | threads_450 | 1 | 0 | 0 | 0 | 200 | 200 | 0 | 158 | 0 | 35 | 0 | 0/200 | yes |
| silence_1ms | threads_450 | 2 | 0 | 0 | 0 | 200 | 200 | 0 | 158 | 0 | 37 | 0 | 0/200 | yes |
| sleep_between_bytes | threads_450 | 7 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 0 | 0/200 | yes |
| no_wait_for_reply | poll_200 | 2 | 0 | 0 | 0 | 200 | 200 | 200 | 200 | 0 | 200 | 0 | 0/200 | yes |
| reply_is_first_read | poll_200 | 6 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 0/200 | yes |
| exception_becomes_0b | poll_200 | 3 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 0/200 | yes |
| no_crc_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0/200 | yes |
| no_address_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0/200 | yes |
| no_function_check | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0/200 | yes |
| timeout_100ms | threads_450 | 2 | 0 | 0 | 0 | 49 | 200 | 200 | 200 | 0 | 198 | 0 | 0/200 | yes |
| timeout_2s | poll_200 | 2 | 0 | 200 | 0 | 0 | 0 | 0 | 200 | 86 | 0 | 0 | 0/200 | no |
| silent_no_response | poll_200 | 7 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 200 | 0 | 0 | 0/200 | no |
| code_04_for_timeout | poll_200 | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 200 | 0 | 0 | 0/200 | yes |
| answer_to_last_accepted | poll_200 | 4 | 0 | 141 | 141 | 141 | 0 | 0 | 141 | 141 | 141 | 59 | 0/200 | no |
<!-- answer_to_last_accepted first error seed 1: scada.log has no END line -->
| route_by_tid | poll_200 | 13 | 0 | 0 | 200 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0/200 | yes |
| retry_once | poll_200 | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 200 | 200 | 0 | 0/200 | yes |
| periodic_poll | poll_200 | 8 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 0 | 200 | 0 | 0/200 | yes |

`changed` is added plus removed lines of the patch. Each check column is the number of
seeds of 200 at which that check failed (judged seeds; the `err` seeds have no END and
are not counted as killed). `passed all` is seeds where every check passed.

## Findings (rule 7)

None: no mutant passed every check at any seed (all 0/200).

## Differences between EXPECTED and the measurement

One line per difference: `mutant check measured/200 predicted->measured` where P pass,
S sometimes, A always.

- `own_tid` `mbap` 78/200 A->S: tid is the gateway's own counter; 122 seeds have no END because the client matches no response and waits 1 s per request past 32.5 s, so mbap fails only on the 78 judged seeds
- `own_tid` `rtu-request` 78/200 P->S: same 122 error seeds; on the 78 judged seeds the 1 s timeouts leave late planned requests unsent
- `own_tid` `replies` 78/200 P->S: same 122 error seeds; responses with an unknown tid log n=-1, so on the 78 judged seeds no plan n has a judged reply and R6/R7/R8 never happen
- `own_tid` `no-answer` 78/200 P->S: same 122 error seeds; dead responses log n=-1, so no dead request has a response on the 78 judged seeds
- `own_tid` `broken-reply` 78/200 P->S: same 122 error seeds; broken responses log n=-1, no response on the 78 judged seeds
- `own_tid` `own-answer` 78/200 P->S: same 122 error seeds; answered requests have no RX with their n on the 78 judged seeds
- `length_is_pdu` `mbap` 78/200 A->S: length one short; 122 seeds have no END because the client consumes one byte less and the leftover shifts the next frame, so timeouts push END past 32.5 s; header fails on the 78 judged seeds
- `length_is_pdu` `rtu-request` 78/200 P->S: same 122 error seeds; on the 78 judged seeds client timeout drift leaves late requests off the bus
- `length_is_pdu` `replies` 78/200 P->S: same 122 error seeds; on the 78 judged seeds shifted responses mismatch the device PDU (seed 1 facts 47)
- `length_is_pdu` `no-answer` 78/200 P->S: same 122 error seeds; lost dead responses on the 78 judged seeds
- `length_is_pdu` `broken-reply` 78/200 P->S: same 122 error seeds; lost broken responses on the 78 judged seeds
- `length_is_pdu` `own-answer` 78/200 P->S: same 122 error seeds; answered requests without a parsed response on the 78 judged seeds
- `one_recv_one_request` `two-clients` 107/200 P->S: split requests get no answer and the client waits 1 s each; two lost splits in a row leave a TX with no RX for over 2 s (seed 2 scada TX at 3.98 s)
- `crc_high_first` `replies` 199/200 A->S: a swapped CRC is accepted only when its two bytes are equal; seed 190 had two such replies (one cut exception and one whole), which satisfied R6/R7/R8; 199 seeds fail with no judged reply
- `no_silence` `rtu-request` 200/200 P->A: with silence below 1750 us a device glues the previous reply and the next request into one frame (off!=0), so G holds a composite hex and the planned frame is not on the bus
- `no_silence` `no-answer` 158/200 P->S: same gluing: a dead request glued to a preceding device reply is not matched as its own frame on 158 seeds (never on the bus)
- `no_silence` `own-answer` 35/200 P->S: same overlap drops pending replies or loses the device TX record: 35 seeds answer without their device (seed 6 n=54 exc01)
- `silence_1ms` `rtu-request` 200/200 P->A: same gluing: 1 ms silence is under the device's 1750 us frame end, so replies and requests merge and G misses planned frames
- `silence_1ms` `no-answer` 158/200 P->S: same gluing: 158 seeds lose a dead request frame (never on the bus)
- `silence_1ms` `own-answer` 37/200 P->S: same overlap drops pending replies or loses the device TX record on 37 seeds
- `no_wait_for_reply` `rtu-request` 200/200 P->A: requests every ~2.5 ms while replies arrive late; the far device logs reply+request glued, so no plan frame matches G and some requests miss on the bus (seed 1 n=132 b2b)
- `timeout_100ms` `rtu-request` 49/200 P->S: when 100 ms releases the bus before a delayed reply, the next request reaches the device first and replaces the pending reply; on 49 seeds a planned request is not matched on the bus
- `timeout_100ms` `bus-timing` 200/200 S->A: always fails, not sometimes: a request at 103500 us after the previous frame with no reply (R11) and gap=1000 us when a cut reply meets the next request
- `timeout_2s` `rtu-request` 0/200 A->P: passes: despite the 2 s waits the backlog drains before 32.5 s and every planned request reaches the bus
- `timeout_2s` `broken-reply` 86/200 A->S: only fails on the 86 seeds where a broken request's 0x0B waits behind a 2 s dead wait for more than 502 ms (seed 1 bad_crc after 1013502 us)
- `timeout_2s` `own-answer` 0/200 A->P: passes: late responses still carry the right tid and PDU and the client logs them while the tid is in its sent ring
- `silent_no_response` `rtu-request` 0/200 A->P: passes: the 1 s client timeouts on dead and broken requests overlap the plan's ~700 ms gaps, so every planned request is still sent before 32.5 s
- `silent_no_response` `own-answer` 0/200 A->P: passes: DEAD and BROKEN are excluded from answered and all answered normal requests still get their device reply
- `answer_to_last_accepted` `two-clients` 141/200 A->S: 59 seeds have no END because the scada never gets a response and waits 1 s per request past 32.5 s; 141 judged seeds fail
- `answer_to_last_accepted` `mbap` 141/200 A->S: same 59 error seeds; on the 141 judged seeds the scada responses arrive at the panel with unknown tids (n=-1)
- `answer_to_last_accepted` `rtu-request` 141/200 A->S: same 59 error seeds; the delayed scada never reaches all its planned requests on 141 judged seeds
- `answer_to_last_accepted` `no-answer` 141/200 A->S: same 59 error seeds; scada dead requests have no response on the 141 judged seeds
- `answer_to_last_accepted` `broken-reply` 141/200 A->S: same 59 error seeds; scada broken requests have no response on the 141 judged seeds
- `answer_to_last_accepted` `own-answer` 141/200 A->S: same 59 error seeds; scada answered requests have no response on the 141 judged seeds

Error seeds (no END line, first error per mutant):
- `own_tid`: 122/200, first seed 1: scada.log has no END line; panel.log has no END line
- `length_is_pdu`: 122/200, first seed 3: scada.log has no END line; panel.log has no END line
- `answer_to_last_accepted`: 59/200, first seed 1: scada.log has no END line


## Note on the `one_client` patch flown at 05:55

The `one_client` row of the 200-seed table above was flown with a changed patch, the second
version: after the first accept it closed the listener. The first version withheld accept while
the first client slot was occupied and kept the listener open; with it, panel requests waited
out their 1 s timeouts and panel.log had no END line on 55 seeds, so panel retries never logged
END. Before the 05:55:40 re-flight the patch was changed to close the listener so panel could
reconnect and log END: EXPECTED did not change because the prediction class was the same. In
cg05 item 4 the patch is restored to the first version, and with the client stopping at end_ms
its panel log ends in END as well.
