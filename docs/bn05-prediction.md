# bn05 prediction, written before the first image build (28 December, relay time 05:29)

Rows are per check. `P` pass, `F` fail, `V` void, `-` not run. Level 1 order: build, host-tests,
trusted-inputs, frame-check, turn, token, one-frame, poll-answer, reply, outbox, ignores, frame-gap,
run-completes. Level 2 appends lost-token, retry, search, new-master, poll-rate, postponed,
deferred, sole. "Graded" is without `TK_RUN_ANYWAY`; where the host suite is green, graded and
run-anyway rows are the same. Seeds 1 and 2 (and the drawn seed) give the same row.

## Level 1

| Firmware | Graded | Run anyway, not `P` |
|---|---|---|
| reference, `poller_1ms`, `waits_10ms` | all `P` | - |
| untouched starter | build `P`, trusted-inputs `P`, host-tests `F`, rest `-` | host-tests and frame-check, turn, token, one-frame, poll-answer, reply, outbox, ignores, frame-gap `F`; run-completes `P`; no `V` |
| never-sleeping | build, host, trusted `P`; run-completes `F`; rest `-` | same |
| `header_unchecked` | host-tests `F`, rest `-` | host-tests, turn, ignores `F` |
| `stale_value` | reply, frame-gap `F` | same |
| `data_crc_high_first` | host-tests `F`, rest `-` | host-tests, frame-check `F` |

## Level 2

| Firmware | Graded | Run anyway, not `P` |
|---|---|---|
| reference, `relative_waits`, `regen_by_token`, `single_reader` (E2) | all `P` | - |
| untouched starter | build `P`, trusted-inputs `P`, host-tests `F`, rest `-` | see below |
| never-sleeping | build, host, trusted `P`; run-completes `F`; rest `-` | same |
| `no_regen` | lost-token `F` | same |
| `search_stops` | outbox, lost-token, search, poll-rate, postponed, deferred, sole `F` | same |
| `one_deferred_slot` | deferred `F` | same |
| `sole_never_polls` | sole `F` | same |

D6, level 2 starter run anyway, passes of 20 seeds: build 20, host-tests 0, lost-token, retry,
search, new-master, poll-rate, postponed, deferred, sole 0; turn 0; ignores 8; trusted-inputs,
frame-check, token, one-frame, poll-answer, reply, outbox, frame-gap, run-completes 20.

## Cost

| | Level 1 | Level 2 |
|---|---:|---:|
| processor budget, s | 50 | 110 |
| evaluation wall s, reference | 30 | 45 |
| evaluation wall s, never-sleeping | 75 | 140 |
| peak memory, never-sleeping, GiB | 1.9 | 2.5 |
| typed lines `tk_frame.c` + `turnkeeper.c` | 89 + 70 = 159 | 5 + 181 = 186 |
| image size, MB | 9270 | 9270 |
