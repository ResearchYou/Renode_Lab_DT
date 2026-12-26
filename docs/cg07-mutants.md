# cg07: measured level 2 verdicts of the 17 level 2 wrong gateways

Flights of `trusted/mutations/l2/*.patch` against `accepted/l2_poll/src`, level 2, seeds 1 to
1000 in chunks of 100 (one twin run per seed, logs of judged seeds deleted). Prediction:
`trusted/mutations/l2/EXPECTED` and `docs/cg07-prediction.md` (commit `26ebb94e`, 2026-12-26
07:13:44 +0200), not edited after the flights; first mutant flight 2026-12-26 07:13:51 +0200.
Raw summary JSON per mutant under `~/lab-scratch/cg07/l2/flight_l2_<name>/summary.json`.

`changed` is added plus removed lines of the patch. `no END` is seeds without a complete four-node
run. `passed all` is seeds passing all fifteen checks. Classification: `as predicted` when the
measured failing checks and their always/some class match the prediction, `other check` when the
measured failing checks differ, `SURVIVES n of 1000` when any seed passes all fifteen (none did).

| row | mutant | changed | run-completes | two-clients | mbap | rtu-request | bus-timing | replies | no-answer | broken-reply | own-answer | late-reply | stalled-client | reconnect | queue | broadcast | bad-requests | no END | passed all | verdict |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| 30 | no_flush_before_send | 1 | 0 | 0 | 0 | 127 | 1000 | 1000 | 0 | 0 | 113 | 1000 | 1000 | 0 | 1000 | 0 | 0 | 0 | 0/1000 | other check |
| 31 | blocking_recv_exact | 3 | 0 | 345 | 0 | 0 | 0 | 208 | 972 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 0/1000 | other check |
| 32 | no_close_on_eof | 14 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 1000 | 0 | 0/1000 | as predicted |
| 33 | buffer_kept_across_connections | 2 | 0 | 0 | 116 | 0 | 2 | 0 | 0 | 0 | 222 | 0 | 0 | 1000 | 0 | 0 | 1000 | 0 | 0/1000 | other check |
| 34 | drop_when_full | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0/1000 | as predicted |
| 35 | lifo_queue | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0/1000 | as predicted |
| 36 | fifo_global | 17 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0/1000 | as predicted |
| 37 | broadcast_waits_reply | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 | as predicted |
| 38 | no_turnaround | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 | as predicted |
| 39 | reserved_to_bus | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 | as predicted |
| 40 | protocol_id_ignored | 3 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 | as predicted |
| 48 | turnaround_50ms | 2 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0/1000 | as predicted |
| 49 | busy_but_served | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0/1000 | as predicted |
| 50 | bad_length_closes_both | 6 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0/1000 | other check |
| 51 | stall_closes_client | 15 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0 | 0/1000 | as predicted |
| 52 | old_reply_to_new_connection | 5 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0 | 0 | 0 | 0/1000 | as predicted |
| 53 | reserved_silent | 1 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 1000 | 0 | 0/1000 | as predicted |
| 29 | level1_reference: accepted/poll_200 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 200 | 0 | 0/200 | copied from cg06 |
| 29 | level1_reference: accepted/threads_450 | - | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 200 | 0 | 0 | 200 | 0 | 0/200 | copied from cg06 |

Row 29's two lines are copied from `cg06.md` (level 2 seeds 1 to 200): `accepted/poll_200`
fails `queue`, `broadcast`, `bad-requests`; `accepted/threads_450` fails `reconnect`, `broadcast`,
`bad-requests`; both 0/200 pass, not re-flown.

## Level 1 seeds 1 to 200 (nine checks)

All 17 level 2 mutants were predicted to pass all nine checks at level 1. Measured passed of 200:
`l2_queue4` 200, and every mutant 200 except `blocking_recv_exact` **165** (fails `replies` on
35 seeds: the blocking recv delays a pending reply by the split pause of the other client, up to
50 ms plus the bus end, over R7's 52 ms).

## Findings (rule 7)

None: no mutant passed all fifteen checks at any seed (all 0/1000); no `SURVIVES` row, so item 4
has no survivor seeds to keep.

## Rows not `as predicted`

- `bad_length_closes_both` extra `rtu-request` 1000/1000: closing both slots also drops the
  other client's in-flight poll before its frame reaches the bus ("n=311 poll: not on the bus");
  predicted `two-clients` sometimes did not fail (0/1000) because the next reconnect's response
  falls inside the 2 s window.
- `blocking_recv_exact` extra `no-answer` 972/1000: the other client's request during a stall is
  answered more than 1.2 s after its TX; predicted `two-clients` (345) and `replies` (208) did
  fail sometimes. At level 1 it also fails `replies` on 35/200 seeds.
- `buffer_kept_across_connections` `bad-requests` failed 1000/1000 (predicted sometimes) and it
  also fails `mbap` 116, `own-answer` 222, `bus-timing` 2: the un-cleared partial bytes are parsed
  as extra or shifted ADUs on later connections, producing wrong and unsolicited answers.
- `no_flush_before_send` misses predicted `reconnect`, `broadcast`, `bad-requests` (0/1000) and
  adds `bus-timing` 1000, `rtu-request` 127, `own-answer` 113: the stale bytes are answered at once
  (next request before the reply, and one byte at a time), and once the stale backlog is drained
  the later reconnect/broadcast/bad-request phases run normally.
