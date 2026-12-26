# cg06: prediction of the level 2 checks and the level 2 reference gateway

Written before any level 2 flight of `accepted/l2_poll` (the level 2 checks of
`trusted/tools/cg_checks.py` are new in this task; `accepted/poll_200` and
`accepted/threads_450` are the level 1 gateways). Level 2 plan: `trusted/model/cg_plan.py`
level 2, seeds 1 to 1000, run in the host twin (`trusted/tools/twin_run.py --level 2`).

## The level 2 gateway `accepted/l2_poll`

Predicted seeds of 1000 that pass all fifteen checks at level 2: **1000 of 1000**.
Basis: per client a queue of 8 parsed requests holds every pipeline of the plan (largest is
8), the bus is freed before each request (flush, then 2.5 ms of silence), the reply time-out
is 300 ms (inside R9's 200 to 500 ms), unit 0 is sent without waiting and rests 100 ms,
reserved units 248 to 255 are answered 0x0A at parse time, wrong protocol ids are skipped,
wrong lengths close only that connection, and round robin serves the other client's request
after at most one pipeline transaction. No plan or trusted-node fault is predicted.

## Smallest margins expected over the 1000 seeds

| rule | check limit | expected worst value | predicted smallest margin |
|---|---:|---|---:|
| R16 other client during a stall | 250 ms | reply delay of the poll 5 to 40 ms + 3 ms gateway silence + 2 ms frame end + quanta, about 50 ms | about 195 ms |
| R18 0x06 answer | 100 ms | the queue of 8 holds every pipeline of the plan, so no 0x06 is sent; if a 9th queued request occurred it is answered at parse, under 5 ms | about 95 ms (not exercised by this plan) |
| R20 next bus frame after a broadcast | 95 ms | 100 ms rest (the 500 us tick makes it 100 to 101 ms) + 3 ms silence before the next request, about 104 ms | about 8 ms |
| R21 0x0A for a reserved unit | 100 ms | answered at parse while no other transaction overlaps (reserved requests are at 48.8 and 49.3 s), under 2 ms | about 98 ms |
| R17 reconnect accepted | 500 ms | SYN and SYNACK on the twin bus 200 us; the board's first connect measured 200 us in cg02/cg05 | about 499 ms (twin) |

## The two level 1 gateways at level 2

Predicted failing checks in 200 of 200 seeds each (they must fail level 2):

| gateway | predicted failing checks | why |
|---|---|---|
| `accepted/poll_200` | `queue`, `broadcast`, `bad-requests` | it forwards unit 0 like any unit and answers 0x0B after its 200 ms time-out (broadcast); it serves the pipeline from the buffer before reading the other client (R19, queue); it forwards reserved unit ids and answers 0x0B (bad-requests) |
| `accepted/threads_450` | `queue`, `broadcast`, `bad-requests` | same broadcast and reserved behaviour; one bus mutex per thread lets one client's pipeline run ahead of the other client's request (R19, queue) |

Predicted passing at level 2 for both: `late-reply` (both flush the receive side before a
send, and their time-out ends before the 600 ms late reply, so the repeated request gets
its own fresh reply), `stalled-client` (poll_200 polls without blocking on a partial
request; threads_450 gives each client a thread), `reconnect` (both close on EOF and hold no
old reply), and the level 1 checks whose requests they answered at level 1.