# cg07: prediction of the level 2 wrong gateways and of `accepted/l2_queue4`

Written from the code and the checks only, before any mutant was flown. `trusted/mutations/l2/EXPECTED`
holds the same prediction in the machine format. The 17 patches are against `accepted/l2_poll/src`
(SPEC section 6 rows 30 to 40 and 48 to 53). All 17 are predicted to **pass all nine level 1
checks at level 1**: the level 1 plan ends at 32 s and has no late reply, stall, pipeline,
broadcast, reserved unit, wrong protocol id or wrong length, and no close before the end; the
only level 1 stimulus that touches a level 2 path is the split request (pauses up to 50 ms),
which does not reach the 500 ms stall limit and only delays a split request's own service.

Notation: A = predicted to fail at every seed of 1000, S = predicted to fail at some seeds,
N = predicted to pass at every seed.

| row | mutant | A (all 1000) | S (some) | N (none) | note |
|---:|---|---|---|---|---|
| 30 | `no_flush_before_send` | late-reply,replies,stalled-client,reconnect,queue,broadcast,bad-requests | - | run-completes,two-clients,mbap,rtu-request,bus-timing,no-answer,broken-reply,own-answer | stale reply bytes are read as the next reply and drained one byte per transaction |
| 31 | `blocking_recv_exact` | stalled-client | two-clients,replies | rc,mbap,rtu-request,bus-timing,no-answer,broken-reply,own-answer,late-reply,reconnect,queue,broadcast,bad-requests | the other client waits out a 1 to 3 s stall; a reply pending at the stall can exceed 2 s or 52 ms |
| 32 | `no_close_on_eof` | reconnect,bad-requests | - | rc,two-clients,mbap,rtu-request,bus-timing,replies,no-answer,broken-reply,own-answer,late-reply,stalled-client,queue,broadcast | EOF keeps the slot occupied and the socket open, so no new connection is served |
| 33 | `buffer_kept_across_connections` | reconnect | bad-requests | rc,two-clients,mbap,rtu-request,bus-timing,replies,no-answer,broken-reply,own-answer,late-reply,stalled-client,queue,broadcast | half-request bytes stay in the slot's buffer and prefix the next connection's bytes |
| 34 | `drop_when_full` | queue | - | all others | queue of 4 drops the 5th request silently (the last 4 of pipe8) |
| 35 | `lifo_queue` | queue | - | all others | each client's pipeline is sent newest first |
| 36 | `fifo_global` | queue | - | all others | arrival-order queue makes the other client wait behind the whole pipeline |
| 37 | `broadcast_waits_reply` | broadcast | - | all others | unit 0 waits 300 ms and then gets 0x0B |
| 38 | `no_turnaround` | broadcast | - | all others | next bus frame about 2.5 ms after the broadcast |
| 39 | `reserved_to_bus` | bad-requests | - | all others | reserved units are sent on the bus and get 0x0B instead of 0x0A |
| 40 | `protocol_id_ignored` | bad-requests | - | all others | the wrong-protocol ADU is served and reaches the bus |
| 48 | `turnaround_50ms` | broadcast | - | all others | next bus frame about 52.5 ms after the broadcast (limit 95 ms) |
| 49 | `busy_but_served` | queue,own-answer | - | all others | 5th request answered 0x06 at once and still queued and served later |
| 50 | `bad_length_closes_both` | own-answer | two-clients | rc,mbap,rtu-request,bus-timing,replies,no-answer,broken-reply,late-reply,stalled-client,reconnect,queue,broadcast,bad-requests | the other client's in-flight poll loses its response; its TX gap can pass 2 s near the end |
| 51 | `stall_closes_client` | stalled-client | - | all others | every stall pause is over 500 ms, so the client is closed mid-stall with no response |
| 52 | `old_reply_to_new_connection` | reconnect | - | all others | the late reply of a reconn_bus request arrives on the new connection |
| 53 | `reserved_silent` | bad-requests | - | all others | reserved units get no answer at all |

Row 29 (`level1_reference`, the level 1 gateways at level 2) is copied from cg06.md, not re-flown:

| row | gateway | measured failing checks (200 of 200 seeds) |
|---:|---|---|
| 29 | `accepted/poll_200` | queue, broadcast, bad-requests |
| 29 | `accepted/threads_450` | reconnect, broadcast, bad-requests |

Predicted rule 7 findings: none; `bad_length_closes_both` fails `own-answer` at every seed because
the other client's poll is in flight when both connections close.

## `accepted/l2_queue4`

A copy of `accepted/l2_poll/src` with the queue of 4 parsed requests (`QUEUE_MAX 4`). The 4-request
pipelines fit the queue and are served; the 8-request pipeline queues 4, answers 4 with 0x06 at
once and serves the first 4. Predicted in the twin at level 2, seeds 1 to 1000: **1000 of 1000
pass all fifteen checks**; per seed 4 pipeline ADUs are answered 0x06, the largest RX - TX of a
0x06 is under 5 ms (reply reached as soon as the segment is parsed), and the smallest number
served in a pipeline is 4. At level 1, seeds 1 to 200, predicted 200 of 200 pass all nine checks.

## Six cluster rows (level 2, `--cpu 2 --mem 3Gi`, output under `~/lab-runs/cg07/`)

Predicted exit code 0 for every row; predicted failing checks from the table above:

| row | seed | predicted failing checks | twin failing checks same seed |
|---|---:|---|---|
| `accepted/l2_queue4` | 1 | none (15 pass) | none |
| `accepted/l2_queue4` | 2 | none (15 pass) | none |
| `no_turnaround` | 1 | broadcast | broadcast |
| `blocking_recv_exact` | 1 | stalled-client (and replies/two-clients if that seed has them) | stalled-client |
| `drop_when_full` | 1 | queue | queue |
| `old_reply_to_new_connection` | 1 | reconnect | reconnect |
